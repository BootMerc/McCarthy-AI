"""Defensive, text-first CSV/Excel ingestion and bounded Parquet snapshot creation."""

from __future__ import annotations

import codecs
import csv
import hashlib
import math
import os
import re
import time as monotonic_time
import unicodedata
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from uuid import UUID, uuid4

import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]
from python_calamine import CalamineWorkbook

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import (
    StorageUnavailable,
    ensure_storage_reserve,
    remove_storage_key,
    resolve_storage_path,
    storage_root,
)

PARQUET_BATCH_ROWS = 5_000
MAX_CSV_SAMPLE_BYTES = 64 * 1024
MAX_CELL_TEXT_BYTES = 4 * 1024 * 1024
MAX_XLSX_UNCOMPRESSED_BYTES = 512 * 1024 * 1024
MAX_XLSX_ENTRIES = 10_000
MAX_XLSX_COMPRESSION_RATIO = 200
MAX_DISTINCT_VALUES_TRACKED = 10_000
MAX_PROFILE_EXAMPLES = 5
MAX_PROFILE_VALUE_LENGTH = 120

Heartbeat = Callable[[], None]
type CellValue = str | int | float | bool | date | datetime | time | None


class DatasetValidationError(ValueError):
    """A source file violates a supported dataset format or configured limit."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class LostIngestionLease(RuntimeError):
    """The durable job lease was reclaimed while this worker was processing."""


@dataclass(frozen=True, slots=True)
class SnapshotResult:
    """Private Parquet artifact metadata and bounded profile for one version."""

    storage_key: str
    size_bytes: int
    row_count: int
    column_count: int
    profile: dict[str, object]


@dataclass(slots=True)
class _ColumnInference:
    candidates: set[str] = field(
        default_factory=lambda: {"boolean", "integer", "float", "date", "datetime"}
    )
    has_leading_zero: bool = False
    has_values: bool = False

    def observe(self, value: str) -> None:
        stripped = value.strip()
        if not stripped:
            return
        self.has_values = True
        if re.fullmatch(r"[+-]?0\d+", stripped):
            self.has_leading_zero = True
        self.candidates.intersection_update(_matching_types(stripped))

    def result(self) -> str:
        if not self.has_values or self.has_leading_zero or not self.candidates:
            return "string"
        for candidate in ("boolean", "integer", "float", "date", "datetime"):
            if candidate in self.candidates:
                return candidate
        return "string"


@dataclass(slots=True)
class _ColumnProfile:
    name: str
    inferred_type: str
    null_count: int = 0
    distinct_values: set[str] = field(default_factory=set)
    distinct_overflow: bool = False
    examples: list[str] = field(default_factory=list)
    frequencies: Counter[str] = field(default_factory=Counter)
    minimum: int | float | str | None = None
    maximum: int | float | str | None = None

    def observe(self, value: object | None, source_text: str) -> None:
        if value is None:
            self.null_count += 1
            return

        display = source_text.strip()
        if display not in self.distinct_values:
            if len(self.distinct_values) < MAX_DISTINCT_VALUES_TRACKED:
                self.distinct_values.add(display)
            else:
                self.distinct_overflow = True
        if display and len(self.examples) < MAX_PROFILE_EXAMPLES and display not in self.examples:
            self.examples.append(display[:MAX_PROFILE_VALUE_LENGTH])
        if (
            self.inferred_type == "string"
            and display
            and (
                display[:MAX_PROFILE_VALUE_LENGTH] in self.frequencies
                or len(self.frequencies) < 100
            )
        ):
            self.frequencies[display[:MAX_PROFILE_VALUE_LENGTH]] += 1

        comparable: int | float | str | None
        if isinstance(value, (date, datetime)):
            comparable = value.isoformat()
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            comparable = value
        else:
            comparable = None
        if comparable is not None:
            if (
                self.minimum is None
                or (
                    isinstance(comparable, str)
                    and isinstance(self.minimum, str)
                    and comparable < self.minimum
                )
                or (
                    isinstance(comparable, (int, float))
                    and isinstance(self.minimum, (int, float))
                    and comparable < self.minimum
                )
            ):
                self.minimum = comparable
            if (
                self.maximum is None
                or (
                    isinstance(comparable, str)
                    and isinstance(self.maximum, str)
                    and comparable > self.maximum
                )
                or (
                    isinstance(comparable, (int, float))
                    and isinstance(self.maximum, (int, float))
                    and comparable > self.maximum
                )
            ):
                self.maximum = comparable

    def as_dict(self) -> dict[str, object]:
        result: dict[str, object] = {
            "name": self.name,
            "type": self.inferred_type,
            "null_count": self.null_count,
            "distinct_count": None if self.distinct_overflow else len(self.distinct_values),
            "distinct_count_lower_bound": (
                MAX_DISTINCT_VALUES_TRACKED if self.distinct_overflow else len(self.distinct_values)
            ),
            "examples": self.examples,
        }
        if self.minimum is not None:
            result["minimum"] = self.minimum
        if self.maximum is not None:
            result["maximum"] = self.maximum
        if self.frequencies:
            result["top_values"] = [
                {"value": value, "count": count}
                for value, count in self.frequencies.most_common(10)
            ]
        return result


def _matching_types(value: str) -> set[str]:
    matching: set[str] = set()
    lowered = value.casefold()
    if lowered in {"true", "false", "yes", "no", "y", "n"}:
        matching.add("boolean")
    if re.fullmatch(r"[+-]?\d+", value):
        try:
            integer = int(value)
        except ValueError:
            pass
        else:
            if -(2**63) <= integer <= (2**63 - 1):
                matching.add("integer")
                matching.add("float")
            else:
                # Do not silently round arbitrary-precision identifiers through float64.
                return set()
    try:
        numeric = float(value)
    except ValueError:
        pass
    else:
        if math.isfinite(numeric):
            matching.add("float")
    try:
        date.fromisoformat(value)
    except ValueError:
        pass
    else:
        matching.add("date")
        matching.add("datetime")
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        pass
    else:
        matching.add("datetime")
    return matching


def _normalise_headers(values: Sequence[str], maximum_columns: int) -> list[str]:
    if not values or not any(value.strip() for value in values):
        raise DatasetValidationError("missing_header")
    if len(values) > maximum_columns:
        raise DatasetValidationError("too_many_columns")

    headers: list[str] = []
    used: set[str] = set()
    for index, raw_value in enumerate(values, start=1):
        cleaned = "".join(
            character
            for character in unicodedata.normalize("NFC", raw_value).strip()
            if not unicodedata.category(character).startswith("C")
        )
        base = (cleaned or f"column_{index}")[:255]
        candidate = base
        suffix = 2
        while candidate in used:
            marker = f"__{suffix}"
            candidate = f"{base[: 255 - len(marker)]}{marker}"
            suffix += 1
        used.add(candidate)
        headers.append(candidate)
    return headers


def _cell_text(value: CellValue) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return ""
    text_value = str(value)
    if len(text_value.encode("utf-8", errors="replace")) > MAX_CELL_TEXT_BYTES:
        raise DatasetValidationError("cell_value_too_large")
    return text_value


def _detect_csv_encoding(path: Path) -> str:
    with path.open("rb") as source:
        sample = source.read(MAX_CSV_SAMPLE_BYTES)
    if sample.startswith(codecs.BOM_UTF32_LE) or sample.startswith(codecs.BOM_UTF32_BE):
        return "utf-32"
    if sample.startswith(codecs.BOM_UTF16_LE) or sample.startswith(codecs.BOM_UTF16_BE):
        return "utf-16"
    if sample.startswith(codecs.BOM_UTF8):
        return "utf-8-sig"
    if b"\x00" in sample:
        raise DatasetValidationError("invalid_csv_encoding")
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        # Windows-created CSV files are frequently encoded as Windows-1252.
        return "cp1252"


def _iter_csv_rows(path: Path) -> Iterator[list[str]]:
    encoding = _detect_csv_encoding(path)
    try:
        with path.open("r", encoding=encoding, errors="strict", newline="") as source:
            sample = source.read(MAX_CSV_SAMPLE_BYTES)
            source.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            reader = csv.reader(source, dialect=dialect, strict=True)
            yield from reader
    except UnicodeDecodeError as exc:
        raise DatasetValidationError("invalid_csv_encoding") from exc
    except csv.Error as exc:
        raise DatasetValidationError("malformed_csv") from exc


def _validate_excel_container(path: Path, source_format: str) -> None:
    with path.open("rb") as source:
        signature = source.read(8)
    if source_format == "xls":
        if signature != bytes.fromhex("D0CF11E0A1B11AE1"):
            raise DatasetValidationError("file_signature_mismatch")
        return

    if not zipfile.is_zipfile(path):
        raise DatasetValidationError("file_signature_mismatch")
    try:
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_XLSX_ENTRIES:
                raise DatasetValidationError("workbook_too_complex")
            names = {entry.filename for entry in entries}
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise DatasetValidationError("file_signature_mismatch")
            if any(name.lower().endswith("vbaproject.bin") for name in names):
                raise DatasetValidationError("macro_workbooks_not_supported")
            total_uncompressed = 0
            for entry in entries:
                if entry.flag_bits & 0x1:
                    raise DatasetValidationError("encrypted_workbooks_not_supported")
                total_uncompressed += entry.file_size
                if (
                    entry.file_size > 1024 * 1024
                    and entry.file_size / max(entry.compress_size, 1) > MAX_XLSX_COMPRESSION_RATIO
                ):
                    raise DatasetValidationError("workbook_compression_limit")
            if total_uncompressed > MAX_XLSX_UNCOMPRESSED_BYTES:
                raise DatasetValidationError("workbook_uncompressed_size_limit")
    except zipfile.BadZipFile as exc:
        raise DatasetValidationError("invalid_workbook") from exc


def _iter_excel_rows(path: Path, source_format: str) -> tuple[str, Iterator[list[str]]]:
    _validate_excel_container(path, source_format)
    try:
        workbook = CalamineWorkbook.from_path(path)
        sheet_name = workbook.sheet_names[0] if workbook.sheet_names else ""
        if not sheet_name:
            workbook.close()
            raise DatasetValidationError("empty_workbook")
        sheet = workbook.get_sheet_by_index(0)
        return sheet_name, _excel_row_iterator(workbook, sheet)
    except DatasetValidationError:
        raise
    except Exception as exc:
        raise DatasetValidationError("invalid_workbook") from exc


def _excel_row_iterator(workbook: CalamineWorkbook, sheet: object) -> Iterator[list[str]]:
    try:
        # Calamine iterates rows from its native reader rather than materialising a DataFrame.
        for row in sheet.iter_rows():  # type: ignore[attr-defined]
            yield [_cell_text(value) for value in row]
    except DatasetValidationError:
        raise
    except Exception as exc:
        raise DatasetValidationError("invalid_workbook") from exc
    finally:
        workbook.close()


def _row_is_blank(row: Sequence[str]) -> bool:
    return not row or all(not value.strip() for value in row)


def _normalise_row(row: Sequence[str], column_count: int) -> list[str]:
    if len(row) > column_count:
        if any(value.strip() for value in row[column_count:]):
            raise DatasetValidationError("inconsistent_row_width")
        row = row[:column_count]
    return [*row, *("" for _ in range(column_count - len(row)))]


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _convert_value(value: str, inferred_type: str) -> object | None:
    if not value.strip():
        return None
    stripped = value.strip()
    if inferred_type == "boolean":
        return stripped.casefold() in {"true", "yes", "y"}
    if inferred_type == "integer":
        return int(stripped)
    if inferred_type == "float":
        return float(stripped)
    if inferred_type == "date":
        return _parse_date(stripped)
    if inferred_type == "datetime":
        return _parse_datetime(stripped)
    return value


def _source_rows(path: Path, source_format: str) -> tuple[str | None, Iterator[list[str]]]:
    if source_format == "csv":
        return None, _iter_csv_rows(path)
    return _iter_excel_rows(path, source_format)


def _scan_source(
    path: Path,
    source_format: str,
    settings: Settings,
    heartbeat: Heartbeat,
) -> tuple[list[str], list[str], int, str | None]:
    sheet_name, rows = _source_rows(path, source_format)
    try:
        raw_header = next(rows, None)
        if raw_header is None:
            raise DatasetValidationError("empty_dataset")
        headers = _normalise_headers(raw_header, settings.max_dataset_columns)
        inference = [_ColumnInference() for _ in headers]
        row_count = 0
        for raw_row in rows:
            if _row_is_blank(raw_row):
                continue
            row = _normalise_row(raw_row, len(headers))
            row_count += 1
            if row_count > settings.max_dataset_rows:
                raise DatasetValidationError("too_many_rows")
            for column, value in zip(inference, row, strict=True):
                column.observe(value)
            heartbeat()
    except StopIteration as exc:
        raise DatasetValidationError("empty_dataset") from exc
    inferred_types = [column.result() for column in inference]
    return headers, inferred_types, row_count, sheet_name


def _sha256_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
                size += len(chunk)
    except FileNotFoundError as exc:
        raise DatasetValidationError("raw_file_missing") from exc
    except OSError as exc:
        raise StorageUnavailable("The source file could not be read.") from exc
    return size, digest.hexdigest()


def _arrow_type(inferred_type: str) -> pa.DataType:
    return {
        "boolean": pa.bool_(),
        "integer": pa.int64(),
        "float": pa.float64(),
        "date": pa.date32(),
        "datetime": pa.timestamp("us", tz="UTC"),
        "string": pa.string(),
    }[inferred_type]


def _write_parquet(
    source_path: Path,
    source_format: str,
    output_path: Path,
    headers: list[str],
    inferred_types: list[str],
    expected_rows: int,
    settings: Settings,
    heartbeat: Heartbeat,
) -> tuple[list[_ColumnProfile], int]:
    schema = pa.schema(
        [
            pa.field(name, _arrow_type(kind), nullable=True)
            for name, kind in zip(headers, inferred_types, strict=True)
        ]
    )
    profiles = [
        _ColumnProfile(name=name, inferred_type=kind)
        for name, kind in zip(headers, inferred_types, strict=True)
    ]
    sheet_name, rows = _source_rows(source_path, source_format)
    second_header = next(rows, None)
    if (
        second_header is None
        or _normalise_headers(second_header, settings.max_dataset_columns) != headers
    ):
        raise DatasetValidationError("source_changed_during_processing")

    processed_rows = 0
    batch: list[list[str]] = []
    writer = pq.ParquetWriter(output_path, schema, compression="zstd", version="2.6")
    try:
        for raw_row in rows:
            if _row_is_blank(raw_row):
                continue
            batch.append(_normalise_row(raw_row, len(headers)))
            heartbeat()
            if len(batch) >= PARQUET_BATCH_ROWS:
                estimated_bytes = sum(len(value.encode("utf-8")) for row in batch for value in row)
                ensure_storage_reserve(settings, estimated_bytes)
                processed_rows += _write_batch(writer, schema, batch, inferred_types, profiles)
                batch.clear()
        if batch:
            estimated_bytes = sum(len(value.encode("utf-8")) for row in batch for value in row)
            ensure_storage_reserve(settings, estimated_bytes)
            processed_rows += _write_batch(writer, schema, batch, inferred_types, profiles)
    finally:
        writer.close()
    if processed_rows != expected_rows:
        raise DatasetValidationError("source_changed_during_processing")
    return profiles, processed_rows


def _write_batch(
    writer: pq.ParquetWriter,
    schema: pa.Schema,
    rows: list[list[str]],
    inferred_types: list[str],
    profiles: list[_ColumnProfile],
) -> int:
    columns: list[pa.Array] = []
    for index, (kind, profile) in enumerate(zip(inferred_types, profiles, strict=True)):
        converted: list[object | None] = []
        for row in rows:
            source_value = row[index]
            value = _convert_value(source_value, kind)
            converted.append(value)
            profile.observe(value, source_value)
        columns.append(pa.array(converted, type=schema.field(index).type))
    writer.write_table(
        pa.Table.from_arrays(columns, schema=schema), row_group_size=PARQUET_BATCH_ROWS
    )
    return len(rows)


def create_parquet_snapshot(
    source_path: Path,
    source_format: str,
    settings: Settings,
    *,
    owner_id: UUID,
    dataset_id: UUID,
    version_id: UUID,
    expected_size_bytes: int,
    expected_sha256: str,
    heartbeat: Heartbeat,
) -> SnapshotResult:
    """Validate, infer, profile and atomically publish one immutable Parquet snapshot."""
    if source_format not in {"csv", "xlsx", "xls"}:
        raise DatasetValidationError("unsupported_file_type")
    actual_size, actual_sha256 = _sha256_file(source_path)
    if actual_size != expected_size_bytes or actual_sha256 != expected_sha256:
        raise DatasetValidationError("raw_file_integrity_failed")

    last_heartbeat = monotonic_time.monotonic()

    def heartbeat_if_due() -> None:
        nonlocal last_heartbeat
        now = monotonic_time.monotonic()
        if now - last_heartbeat >= settings.ingest_heartbeat_interval_seconds:
            heartbeat()
            last_heartbeat = now

    headers, inferred_types, row_count, sheet_name = _scan_source(
        source_path, source_format, settings, heartbeat_if_due
    )
    root = storage_root(settings)
    staging_directory = root / ".staging"
    staging_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    staging_path = staging_directory / f"{uuid4().hex}.parquet.part"
    snapshot_key = f"parquet/{owner_id}/{dataset_id}/{version_id}/{uuid4().hex}.parquet"
    final_path = resolve_storage_path(settings, snapshot_key)

    try:
        ensure_storage_reserve(settings)
        profiles, written_rows = _write_parquet(
            source_path,
            source_format,
            staging_path,
            headers,
            inferred_types,
            row_count,
            settings,
            heartbeat_if_due,
        )
        heartbeat_if_due()
        # Recheck the original bytes after both parsing passes so a changed source
        # can never be published as a snapshot of the recorded upload digest.
        actual_size, actual_sha256 = _sha256_file(source_path)
        if actual_size != expected_size_bytes or actual_sha256 != expected_sha256:
            raise DatasetValidationError("raw_file_integrity_failed")
        with staging_path.open("rb+") as snapshot:
            snapshot.flush()
            os.fsync(snapshot.fileno())
        final_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if final_path.exists():
            raise StorageUnavailable("A generated snapshot key already exists.")
        os.replace(staging_path, final_path)
        try:
            directory_fd = os.open(final_path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
        size_bytes = final_path.stat().st_size
        profile: dict[str, object] = {
            "source_format": source_format,
            "output_format": "parquet",
            "columns": [item.as_dict() for item in profiles],
        }
        if sheet_name:
            profile["sheet_name"] = sheet_name
        return SnapshotResult(
            storage_key=snapshot_key,
            size_bytes=size_bytes,
            row_count=written_rows,
            column_count=len(headers),
            profile=profile,
        )
    except Exception:
        staging_path.unlink(missing_ok=True)
        if final_path.exists():
            remove_storage_key(settings, snapshot_key)
        raise
