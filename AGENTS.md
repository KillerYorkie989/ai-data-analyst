# AGENTS.md

Guidance for AI coding agents working in this repo.

## Goals
- Ship functional features. Prefer small, working increments over plans.
- Minimize token use: read only what a task needs, avoid repeating file contents, keep reports short.

## Rules
- Preserve existing work. Do not rewrite or delete code, data, or config unless the task requires it.
- Avoid unnecessary abstractions and dependencies. Justify any new package.
- Do not commit, push, or deploy unless explicitly asked.
- Never read or print `.env` files or secrets. Only `.env.example` may be edited (credentials stay blank).
- Do not make external network or LLM API calls unless the task asks for them.
- Keep SQL safety in the validation layer (`sql_validation.py`) and the engine lock-down (`database.py`). Never run user SQL without both.

## Layout
- `src/ai_data_analyst/config.py` – limits (`ADA_*` env overrides)
- `ingestion.py` – CSV/XLSX parsing, limits, column normalization
- `database.py` – per-session in-memory DuckDB, locked configuration
- `sql_validation.py` – SQLGlot allowlist validation (DuckDB dialect)
- `analytics.py` – bounded, time-limited query execution
- `sample_data.py` – deterministic synthetic sales data
- `app.py` – Streamlit UI
- `tests/` – pytest; `scripts/generate_sample_data.py` regenerates `data/samples/sample_sales.csv`

## Commands
- Setup: `uv sync`
- Check: `uv run ruff format . && uv run ruff check . && uv run ruff format --check . && uv run pytest`
- Run app: `uv run streamlit run src/ai_data_analyst/app.py`
