import datetime as dt

from ai_data_analyst.charts import build_figure, validate_chart

COLUMNS = ["region", "month", "revenue", "profit"]
ROWS = [
    ("North", dt.datetime(2024, 1, 1), 100.0, 40.0),
    ("South", dt.datetime(2024, 2, 1), 80.0, 20.0),
    ("East", dt.datetime(2024, 3, 1), 60.0, 10.0),
]


def test_bar_and_line_are_accepted_when_types_fit():
    assert validate_chart("bar", "region", "revenue", COLUMNS, ROWS).type == "bar"
    assert validate_chart("line", "month", "revenue", COLUMNS, ROWS).type == "line"


def test_inappropriate_charts_fall_back_to_table_with_reason():
    bad_bar = validate_chart("bar", "revenue", "profit", COLUMNS, ROWS)
    assert bad_bar.type == "table" and "category" in bad_bar.fallback_reason
    missing = validate_chart("bar", "no_column", "revenue", COLUMNS, ROWS)
    assert missing.type == "table" and "do not exist" in missing.fallback_reason
    text_value = validate_chart("bar", "revenue", "region", COLUMNS, ROWS)
    assert text_value.type == "table"


def test_pie_requires_non_negative_values_and_few_slices():
    negative = [("a", -1.0), ("b", 2.0)]
    assert validate_chart("pie", "x", "y", ["x", "y"], negative).type == "table"
    ok = [("a", 1.0), ("b", 2.0)]
    assert validate_chart("pie", "x", "y", ["x", "y"], ok).type == "pie"


def test_kpi_requires_single_row_with_numeric_value():
    assert validate_chart("kpi", None, "v", ["v"], [(1.5,)]).type == "kpi"
    assert validate_chart("kpi", None, "v", ["v"], [(1.5,), (2.5,)]).type == "table"


def test_empty_result_falls_back_to_table():
    spec = validate_chart("bar", "region", "revenue", COLUMNS, [])
    assert spec.type == "table" and spec.fallback_reason


def test_figures_are_built_only_for_plot_types():
    assert (
        build_figure(validate_chart("bar", "region", "revenue", COLUMNS, ROWS), COLUMNS, ROWS)
        is not None
    )
    assert build_figure(validate_chart("table", None, None, COLUMNS, ROWS), COLUMNS, ROWS) is None
