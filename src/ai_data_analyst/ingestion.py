"""CSV/XLSX ingestion with type, size, row, column and column-name checks."""

import io
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ai_data_analyst.config import Settings

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}


class IngestionError(ValueError):
    """Raised with a user-safe message when an upload is rejected."""


@dataclass(frozen=True)
class LoadedDataset:
    name: str
    frame: pd.DataFrame
    column_map: dict[str, str]  # original header -> normalized column name


def normalize_columns(columns: list[object]) -> list[str]:
    """Convert headers to unique snake_case identifiers (duplicates get _2, _3, ...)."""
    used: set[str] = set()
    result: list[str] = []
    for position, raw in enumerate(columns, start=1):
        base = re.sub(r"[^0-9a-zA-Z]+", "_", str(raw).strip()).strip("_").lower()
        if not base:
            base = f"column_{position}"
        elif base[0].isdigit():
            base = f"col_{base}"
        candidate, suffix = base, 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate)
        result.append(candidate)
    return result


def _coerce_iso_dates(frame: pd.DataFrame) -> None:
    """Convert text columns whose every non-null value is an ISO-8601 date/datetime."""
    for column in frame.columns:
        if not pd.api.types.is_string_dtype(frame[column]) and frame[column].dtype != object:
            continue
        try:
            frame[column] = pd.to_datetime(frame[column], format="ISO8601")
        except (ValueError, TypeError):
            continue


def load_dataset(filename: str, data: bytes, settings: Settings) -> LoadedDataset:
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise IngestionError("Unsupported file type. Upload a .csv or .xlsx file.")
    if not data:
        raise IngestionError("The file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise IngestionError(f"File exceeds the {settings.max_upload_mb:g} MB upload limit.")

    try:
        if extension == ".csv":
            frame = pd.read_csv(io.BytesIO(data))
        else:
            frame = pd.read_excel(io.BytesIO(data), engine="openpyxl", sheet_name=0)
    except Exception as exc:  # pandas/openpyxl raise many parser-specific errors
        raise IngestionError(
            "Could not parse the file. Check that it is a valid CSV or XLSX."
        ) from exc

    if frame.empty or len(frame.columns) == 0:
        raise IngestionError("The file contains no data rows or columns.")
    if len(frame) > settings.max_rows:
        raise IngestionError(f"File exceeds the {settings.max_rows:,} row limit.")
    if len(frame.columns) > settings.max_columns:
        raise IngestionError(f"File exceeds the {settings.max_columns} column limit.")

    _coerce_iso_dates(frame)
    original = [str(column) for column in frame.columns]
    frame.columns = normalize_columns(original)
    column_map = dict(zip(original, frame.columns, strict=True))
    return LoadedDataset(name=Path(filename).stem, frame=frame, column_map=column_map)
