"""Regenerate the deterministic sample sales CSV: uv run python scripts/generate_sample_data.py"""

from pathlib import Path

from ai_data_analyst.sample_data import generate_sales_frame

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "samples" / "sample_sales.csv"


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    generate_sales_frame().to_csv(OUTPUT, index=False, date_format="%Y-%m-%d")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
