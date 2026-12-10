# AI Data Analyst
[**Try the Live Demo**](https://keith-ai-data-analyst.streamlit.app/)

Explore the application using synthetic sales data.
No installation or API credentials required.

Upload a CSV or XLSX dataset, ask a business question in plain English, and get a validated, read-only SQL query, an interactive chart, and a short business interpretation grounded in the returned numbers.

An independent, AI-assisted portfolio project. It is not a production enterprise deployment.

**Release v1.0.0.** The default mode is offline mock mode. Mock mode is verified by automated tests. The live OpenAI integration is implemented. (see [Status](#status-and-verification)).

## Business problem and solution

Business teams often wait days for analysts to answer simple questions about sales data, and self-service tools either expose raw SQL or hide the logic. This project explores a middle path: a natural-language question becomes one auditable SQL statement, which must pass a security layer before it runs against an isolated in-memory copy of the uploaded data. The analyst can read the SQL, the result, and the caveats.

## Key features

- **Natural-language analysis:** question → structured query plan → validated SQL → execution → chart → insights.
- **Safe execution:** AST-based SQL allowlist (SQLGlot, DuckDB dialect), external access disabled in DuckDB, configuration locked, bounded results, timeouts.
- **One controlled repair:** a recoverable SQL error gets one model-assisted repair attempt. Security rejections are never repaired.
- **Charts that fit the data:** bar, line, scatter, pie and KPI charts are validated against real column types. Anything that does not fit falls back to a table with a stated reason.
- **Readable output:** snake_case columns become labels, known money columns are formatted as USD, percentages and month-start dates are formatted, and chart axes are titled.
- **Grounded insights:** observations, recommendations and caveats are separated. Mock mode computes period-over-period changes from the returned rows.
- **Manual SQL:** an advanced panel runs the same validated path for analysts who want to write their own query.
- **CSV export, token and cost display, duration reporting.**

## Screenshots

Mock-mode analysis of "How does monthly revenue trend over time?" in the workspace:

![Analysis view with business insights](docs/images/analysis.png)

![Monthly revenue line chart and result table](docs/images/dashboard.png)

## Architecture

```mermaid
flowchart LR
    U[Analyst] -->|question| UI[Streamlit workspace]
    UI -->|schema metadata only| P{AI provider}
    P -->|mock: deterministic| M[Mock planner and insights]
    P -->|openai: structured outputs, store=false| O[OpenAI Responses API]
    P -->|QueryPlan: SQL, chart, explanation| V[SQL validator - SQLGlot AST allowlist]
    V -->|rejected| X[Blocked, no repair]
    V -->|validated SQL| E[Analytics executor - bounded, timed]
    E -->|row cap, timeout| D[(Per-session in-memory DuckDB, external access off)]
    E -->|fails: one repair| P
    E -->|QueryResult| C[Chart validator]
    C --> UI
    E -->|bounded excerpt| P
    P -->|Insight| UI
```

Module map (`src/ai_data_analyst/`):

| Module | Responsibility |
|---|---|
| `ingestion.py` | CSV/XLSX parsing, type, size, row and column limits, column normalization |
| `database.py` | Per-session DuckDB connection, locked engine configuration |
| `sql_validation.py` | SQLGlot AST validation: statement, node, function and table allowlists |
| `analytics.py` | Validated execution with row cap, timeout and safe errors |
| `llm.py`, `mock_provider.py`, `openai_provider.py` | Provider interface, deterministic mock, OpenAI structured outputs |
| `nl_query.py` | Plan → validate → execute → repair (max 1) → insights pipeline |
| `charts.py`, `formatting.py` | Chart validation and fallback, labels and value formatting |
| `app.py` | Streamlit workspace |

## Technology stack

Python 3.13 · uv · Streamlit · DuckDB · pandas · OpenPyXL · SQLGlot · Pydantic · Plotly · OpenAI Python SDK · Ruff · pytest · Docker · GitHub Actions

## Quick start

### Local

```bash
uv sync
uv run streamlit run src/ai_data_analyst/app.py
```

Open http://localhost:8501, click **Load sample sales data**, and choose a suggested question.

### Docker

```bash
docker build -t ai-data-analyst .
docker run --rm -p 8501:8501 ai-data-analyst
```

The image runs as a non-root user, defaults to mock mode, bundles the synthetic sample dataset, and exposes a health check at `/_stcore/health`. No credentials are required.

## Example business questions and actual sample results

All results below were produced in mock mode against the bundled synthetic dataset (1,000 orders, Jan 2024 – Dec 2025), using the SQL shown.

**1. Which region generates the most revenue?**
```sql
SELECT region, SUM(revenue) AS total_revenue FROM dataset GROUP BY region ORDER BY total_revenue DESC
```
Chart: bar. Result: North $329,814.41 · West $307,424.28 · South $306,551.75 · East $272,440.01 · Central $245,746.62.

**2. What are the most profitable product categories?**
```sql
SELECT product_category, SUM(profit) AS total_profit FROM dataset GROUP BY product_category ORDER BY total_profit DESC
```
Chart: bar. Result: Furniture $376,339.47 (58.3% of shown profit) · Electronics $179,803.54 · lowest is Office Supplies at $20,758.26.

**3. How does monthly revenue trend over time?**
```sql
SELECT date_trunc('month', order_date) AS month, SUM(revenue) AS monthly_revenue FROM dataset GROUP BY 1 ORDER BY 1
```
Chart: line over 24 months. Insight: Dec 2025 was $92,250.58, +91.5% versus Nov 2025 ($48,182.83). The largest period-over-period increase was Aug 2025 (+124.5%) and the largest decline was Sep 2024 (−47.8%).

**4. Who are the top 10 customers by revenue?**
```sql
SELECT customer, SUM(revenue) AS total_revenue FROM dataset GROUP BY customer ORDER BY total_revenue DESC LIMIT 10
```
Chart: bar. Result: Lumen Street Shop $115,676.49 (13.3% of the top-10 total shown) to Meadowlark Mercantile $72,292.06 at the tenth position.

**5. What is the overall profit margin?**
```sql
SELECT SUM(profit) AS total_profit, SUM(revenue) AS total_revenue,
       ROUND(SUM(profit) * 100.0 / SUM(revenue), 2) AS profit_margin_pct FROM dataset
```
Display: KPI. Result: total profit $645,705.51, total revenue $1,461,977.07, margin 44.17%.

## Natural language to SQL workflow

1. **Schema, not data.** The model receives the table name, row count, and column names and types. Column names are labelled as untrusted data.
2. **Structured plan.** The provider returns a Pydantic `QueryPlan`: SQL, explanation, chart type, chart columns, or a clarification request when the question cannot be answered reliably.
3. **Validate before execute.** Every SQL string passes `validate_query` and is executed in its regenerated form. Raw model output never reaches DuckDB directly.
4. **One repair.** If DuckDB reports a recoverable error, the model sees the failed SQL and the error once. A second failure stops the pipeline.
5. **Chart validation.** The chart request is checked against the result's real columns and types. Mismatches fall back to a table and say why.
6. **Insights.** The model receives the question, the SQL, and up to 25 bounded rows. Insights must stay within those values and state truncation.

## SQL security architecture

| Layer | Control |
|---|---|
| Statement | Exactly one statement; root must be `SELECT` or `UNION` |
| AST allowlist | Every node must be a structural query node or an allowed function |
| Functions | Explicit allowlist of aggregate, math, string, cast, date and window functions |
| Tables | Only the registered table or a CTE; table functions, file paths, URLs and schema-qualified names are rejected |
| Engine | DuckDB `enable_external_access=false`, extension autoinstall/autoload and community/unsigned extensions disabled, then `lock_configuration=true` |
| Execution | Engine-side row cap (`LIMIT n+1` to detect truncation), 10 s interrupt timeout, 512 MB memory limit, 2 threads |
| Errors | Only DuckDB binder/parser/catalog messages about the user's SQL are shown; other failures return a generic message |

Verified by tests: unauthorized tables, mutations (`DROP`, `DELETE`, `UPDATE`, `INSERT`, `CREATE`, `COPY`, `ATTACH`, `PRAGMA`, `SET`, `INSTALL`, `LOAD`), multi-statement input, comment injection, `read_csv`/`read_parquet`/`read_text`, quoted-path tables, `range`, `glob`, `information_schema`, `duckdb_settings()`, `query()`, and `columns()`. Engine-level tests also confirm that bypassing the validator still fails for file reads, `INSTALL httpfs`, `SET enable_external_access`, and `COPY`.

### Remaining sandbox limitations

- DuckDB runs in the application process. There is no OS-level or container-level isolation beyond the Docker image itself.
- Resource limits are best effort. With external access disabled, DuckDB cannot spill to disk, so very large operations can fail with memory errors.
- The timeout interrupts cooperatively. A query can overrun slightly, and a late timer could interrupt a following query.
- The function allowlist is deliberately conservative. Some valid DuckDB functions (for example `strftime`) are rejected until reviewed.
- XLSX parsing loads the whole workbook into memory. Only the first sheet is read.
- The application has no authentication. Do not expose it publicly with sensitive data.

## Dataset privacy and session isolation

- Uploads are parsed in memory and are **not written to disk**.
- Each browser session gets its own in-memory DuckDB database. Datasets, analysis results, and manual query results live in that session's Streamlit state and are not shared.
- Only schema metadata and a bounded result excerpt are ever eligible to be sent to a provider. In mock mode nothing leaves the process.
- The bundled sample dataset is fully synthetic: fictional customers and products, generated deterministically (seed 42) by `scripts/generate_sample_data.py`.
- Currency formatting applies only to known money column names (for example `revenue`, `profit`). Arbitrary uploaded numeric columns are not assumed to be currency.

## Mock and OpenAI configuration

| Variable | Default | Purpose |
|---|---|---|
| `ADA_AI_PROVIDER` | `mock` | `mock` (offline) or `openai` |
| `ADA_OPENAI_MODEL` | *(none)* | Model name for OpenAI mode. No default is assumed; it must be set explicitly |
| `OPENAI_API_KEY` | *(none)* | Read from the environment only. Never stored in the repository or image |
| `ADA_OPENAI_TIMEOUT_SECONDS` | `30` | Request timeout |
| `ADA_OPENAI_MAX_RETRIES` | `2` | SDK retry count |
| `ADA_INPUT_PRICE_PER_MILLION`, `ADA_OUTPUT_PRICE_PER_MILLION` | *(unset)* | Optional USD prices per 1M tokens. When unset, cost shows "not configured" |

Copy `.env.example` to `.env` for local settings. `.env` is git-ignored. Mock mode requires no variables at all.

OpenAI mode uses the Responses API with Pydantic structured outputs and `store=False`. Prompts, responses, and dataset contents are not logged. Provider errors are generic so that request details and keys are not echoed.

## Testing and CI

```bash
uv run ruff format --check .
uv run ruff check .
uv run pytest
```

- **97 tests** cover ingestion, sessions, SQL validation, engine lock-down, execution limits, the mock provider, mocked OpenAI responses (no network), the pipeline (including the five demo questions, security blocking, repair cap, clarification, insight failure), chart validation and fallback, formatting, cost calculation, and a Streamlit `AppTest` end-to-end flow.
- **GitHub Actions** (`.github/workflows/ci.yml`) runs lint, format check and tests, then builds the Docker image, starts the container in mock mode without any secrets, waits for the health endpoint, and verifies that the sample dataset is present inside the container. The workflow uses `contents: read` permissions only.

## Status and verification

| Area | Status |
|---|---|
| Mock mode, all five demo questions | **Verified** by automated tests and a manual run (SQL, results and chart types as shown above) |
| Streamlit workspace | **Verified** headless startup and an `AppTest` flow; visually verified by the developer |
| Docker image | Defined and checked in CI. **Not built locally** (Docker was not available in the development environment) |
| OpenAI integration | **Implemented and unit-tested with mocked responses only. Not verified against the live API.** No live requests were made. |
| Screenshots | Not included in this repository |

## Known limitations

- Live OpenAI behaviour (prompt quality, structured-output reliability, token usage, cost) is unverified. Set `ADA_OPENAI_MODEL` and pricing yourself after you check them.
- No performance benchmarks are published. Timings shown in the UI describe a single run on the developer machine.
- Mock mode only answers the five demo questions and their close variants. Other questions receive a clarification request.
- Mock time-series insights describe changes between consecutive periods; they do not model seasonality or significance.
- Currency detection is name-based and limited to a fixed list of column names.
- Sorting in result tables is alphabetical for formatted values (they are displayed as text).
- No authentication, rate limiting, or multi-user persistence.
