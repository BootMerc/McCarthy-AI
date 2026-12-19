"""Defensive, text-first dataset parsing and Parquet snapshot behavior."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path
from uuid import uuid4

import pyarrow.parquet as pq  # type: ignore[import-untyped]
import pytest

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.ingestion import DatasetValidationError, create_parquet_snapshot
from mccarthy_api.datasets.storage import resolve_storage_path


def make_settings(storage_root: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "development",
        "database_url": "postgresql+psycopg://app:password@localhost:5432/app",
        "redis_url": "redis://localhost:6379/0",
        "storage_root": storage_root,
        "storage_min_free_mb": 1,
    }
    values.update(overrides)
    return Settings(**values)


def _write_xlsx(path: Path) -> None:
    """Create a tiny standards-compliant XLSX workbook with inline strings."""
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>"""
    root_relationships = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""
    workbook = """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets><sheet name="Customers" sheetId="1" r:id="rId1"/></sheets>
</workbook>"""
    workbook_relationships = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>"""
    worksheet = """<?xml version="1.0" encoding="UTF-8"?>
<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <sheetData>
    <row r="1">
      <c r="A1" t="inlineStr"><is><t>customer_id</t></is></c>
      <c r="B1" t="inlineStr"><is><t>amount</t></is></c>
    </row>
    <row r="2">
      <c r="A2" t="inlineStr"><is><t>000123</t></is></c>
      <c r="B2"><v>125</v></c>
    </row>
    <row r="3">
      <c r="A3" t="inlineStr"><is><t>000456</t></is></c>
      <c r="B3"><v>250</v></c>
    </row>
  </sheetData>
</worksheet>"""
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_relationships)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_relationships)
        archive.writestr("xl/worksheets/sheet1.xml", worksheet)


def _snapshot(
    source: Path,
    source_format: str,
    settings: Settings,
    content: bytes,
):
    return create_parquet_snapshot(
        source,
        source_format,
        settings,
        owner_id=uuid4(),
        dataset_id=uuid4(),
        version_id=uuid4(),
        expected_size_bytes=len(content),
        expected_sha256=hashlib.sha256(content).hexdigest(),
        heartbeat=lambda: None,
    )


def test_csv_infers_types_and_preserves_identifier_leading_zeroes(tmp_path: Path) -> None:
    content = (
        b"customer_id,amount,active,joined\n"
        b"001234,12.5,true,2024-06-10\n"
        b"000777,9.25,false,2024-06-11\n"
    )
    source = tmp_path / "customers.csv"
    source.write_bytes(content)
    settings = make_settings(tmp_path / "storage")

    result = _snapshot(source, "csv", settings, content)
    parquet_path = resolve_storage_path(settings, result.storage_key)
    table = pq.read_table(parquet_path)

    assert result.row_count == 2
    assert result.column_count == 4
    assert table.schema.field("customer_id").type == "string"
    assert table.schema.field("amount").type == "double"
    assert table.schema.field("active").type == "bool"
    assert table.schema.field("joined").type == "date32[day]"
    assert table.column("customer_id").to_pylist() == ["001234", "000777"]
    assert table.column("amount").to_pylist() == [12.5, 9.25]
    assert [column["type"] for column in result.profile["columns"]] == [
        "string",
        "float",
        "boolean",
        "date",
    ]


def test_xlsx_uses_calamine_and_writes_a_parquet_snapshot(tmp_path: Path) -> None:
    source = tmp_path / "customers.xlsx"
    _write_xlsx(source)
    content = source.read_bytes()
    settings = make_settings(tmp_path / "storage")

    result = _snapshot(source, "xlsx", settings, content)
    table = pq.read_table(resolve_storage_path(settings, result.storage_key))

    assert result.profile["sheet_name"] == "Customers"
    assert result.row_count == 2
    assert table.column("customer_id").to_pylist() == ["000123", "000456"]
    assert table.column("amount").to_pylist() == [125, 250]


def test_cp1252_csv_is_detected_and_decoded(tmp_path: Path) -> None:
    content = "name,city\nAndré,Montréal\n".encode("cp1252")
    source = tmp_path / "places.csv"
    source.write_bytes(content)
    settings = make_settings(tmp_path / "storage")

    result = _snapshot(source, "csv", settings, content)
    table = pq.read_table(resolve_storage_path(settings, result.storage_key))

    assert table.column("name").to_pylist() == ["André"]
    assert table.column("city").to_pylist() == ["Montréal"]


def test_unterminated_quoted_csv_field_is_rejected(tmp_path: Path) -> None:
    content = b'a,b\n"unterminated,2\n'
    source = tmp_path / "malformed.csv"
    source.write_bytes(content)
    settings = make_settings(tmp_path / "storage")

    with pytest.raises(DatasetValidationError, match="malformed_csv"):
        _snapshot(source, "csv", settings, content)


def test_excel_extension_with_non_workbook_content_is_rejected(tmp_path: Path) -> None:
    content = b"this is not an Excel workbook"
    source = tmp_path / "fake.xlsx"
    source.write_bytes(content)
    settings = make_settings(tmp_path / "storage")

    with pytest.raises(DatasetValidationError, match="file_signature_mismatch"):
        _snapshot(source, "xlsx", settings, content)


def test_row_and_column_limits_are_enforced_before_snapshot_publication(tmp_path: Path) -> None:
    content = b"a,b\n1,2\n3,4\n"
    source = tmp_path / "too-many-rows.csv"
    source.write_bytes(content)
    settings = make_settings(tmp_path / "storage", max_dataset_rows=1)

    with pytest.raises(DatasetValidationError, match="too_many_rows"):
        _snapshot(source, "csv", settings, content)
    assert not list((settings.storage_root / ".staging").glob("*.parquet.part"))

    content = b"a,b\n1,2\n"
    source.write_bytes(content)
    settings = make_settings(tmp_path / "small-width-storage", max_dataset_columns=1)
    with pytest.raises(DatasetValidationError, match="too_many_columns"):
        _snapshot(source, "csv", settings, content)


def test_raw_source_digest_is_rechecked_before_parsing(tmp_path: Path) -> None:
    content = b"id\n00123\n"
    source = tmp_path / "changed.csv"
    source.write_bytes(content + b"tampered")
    settings = make_settings(tmp_path / "storage")

    with pytest.raises(DatasetValidationError, match="raw_file_integrity_failed"):
        create_parquet_snapshot(
            source,
            "csv",
            settings,
            owner_id=uuid4(),
            dataset_id=uuid4(),
            version_id=uuid4(),
            expected_size_bytes=len(content),
            expected_sha256=hashlib.sha256(content).hexdigest(),
            heartbeat=lambda: None,
        )
