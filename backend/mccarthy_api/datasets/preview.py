"""Bounded, ownership-checked Parquet preview reads for dataset versions."""

from __future__ import annotations

from datetime import date, datetime

import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]

from mccarthy_api.core.settings import Settings
from mccarthy_api.datasets.storage import StorageUnavailable, resolve_storage_path

MAX_PREVIEW_CELL_CHARACTERS = 200

type PreviewCell = str | int | float | bool | None


def _preview_cell(value: object) -> PreviewCell:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)[:MAX_PREVIEW_CELL_CHARACTERS]


def read_parquet_preview(
    settings: Settings,
    storage_key: str,
    *,
    row_limit: int,
    column_limit: int,
) -> tuple[list[str], list[dict[str, PreviewCell]]]:
    """Read at most the requested rows/columns and bound every returned text cell."""
    path = resolve_storage_path(settings, storage_key)
    if not path.is_file():
        raise StorageUnavailable("The processed dataset snapshot is unavailable.")

    try:
        parquet = pq.ParquetFile(path)
        columns = list(parquet.schema_arrow.names[:column_limit])
        rows: list[dict[str, PreviewCell]] = []
        if not columns:
            return columns, rows
        for batch in parquet.iter_batches(batch_size=row_limit, columns=columns):
            rows.extend(
                {name: _preview_cell(value) for name, value in row.items()}
                for row in batch.to_pylist()
            )
            if len(rows) >= row_limit:
                break
        return columns, rows[:row_limit]
    except (OSError, pa.ArrowException) as exc:
        raise StorageUnavailable("The processed dataset snapshot could not be read.") from exc
