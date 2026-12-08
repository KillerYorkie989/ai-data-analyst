import io

import pandas as pd
import pytest

from ai_data_analyst.config import Settings
from ai_data_analyst.ingestion import IngestionError, load_dataset, normalize_columns


def xlsx_bytes(frame: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    frame.to_excel(buffer, index=False, engine="openpyxl")
    return buffer.getvalue()


def test_valid_csv_is_normalized(settings: Settings):
    data = b"Order ID,Unit price\n1,2.5\n2,3.5\n"
    loaded = load_dataset("sales.csv", data, settings)
    assert loaded.name == "sales"
    assert list(loaded.frame.columns) == ["order_id", "unit_price"]
    assert len(loaded.frame) == 2


def test_valid_xlsx_loads(settings: Settings):
    frame = pd.DataFrame({"Region": ["North", "South"], "Revenue": [10.0, 20.0]})
    loaded = load_dataset("book.xlsx", xlsx_bytes(frame), settings)
    assert list(loaded.frame.columns) == ["region", "revenue"]
    assert loaded.frame["revenue"].sum() == 30.0


@pytest.mark.parametrize(
    ("filename", "data", "message"),
    [
        ("data.json", b"{}", "Unsupported file type"),
        ("data.exe", b"MZ", "Unsupported file type"),
        ("empty.csv", b"", "empty"),
        ("header_only.csv", b"a,b\n", "no data rows"),
        ("broken.xlsx", b"not a zip file", "Could not parse"),
    ],
)
def test_invalid_files_are_rejected(settings: Settings, filename, data, message):
    with pytest.raises(IngestionError, match=message):
        load_dataset(filename, data, settings)


def test_oversized_file_is_rejected():
    settings = Settings(max_upload_mb=0.0001)
    with pytest.raises(IngestionError, match="upload limit"):
        load_dataset("big.csv", b"a\n" + b"1\n" * 1000, settings)


def test_row_and_column_limits_are_enforced():
    with pytest.raises(IngestionError, match="row limit"):
        load_dataset("rows.csv", b"a\n1\n2\n3\n", Settings(max_rows=2))
    with pytest.raises(IngestionError, match="column limit"):
        load_dataset("cols.csv", b"a,b,c\n1,2,3\n", Settings(max_columns=2))


def test_normalize_columns_handles_duplicates_blanks_and_symbols():
    names = normalize_columns(["Revenue", "revenue", "Revenue!", "", "2024 total", "a_2", "a"])
    assert names == [
        "revenue",
        "revenue_2",
        "revenue_3",
        "column_4",
        "col_2024_total",
        "a_2",
        "a",
    ]
    assert len(set(names)) == len(names)


def test_iso_date_columns_are_typed_as_dates(settings: Settings):
    loaded = load_dataset("d.csv", b"when,label\n2024-01-05,a\n2024-02-10,b\n", settings)
    assert pd.api.types.is_datetime64_any_dtype(loaded.frame["when"])
    assert not pd.api.types.is_datetime64_any_dtype(loaded.frame["label"])
