"""Streamlit analytics workspace. Each browser session owns its dataset and analysis state."""

import pandas as pd
import streamlit as st

from ai_data_analyst.analytics import QueryError, QueryResult, run_query
from ai_data_analyst.charts import build_figure
from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatabaseError, DatasetSession
from ai_data_analyst.formatting import display_label, format_table, format_value
from ai_data_analyst.ingestion import IngestionError, load_dataset, normalize_columns
from ai_data_analyst.llm import LLMProvider, ProviderError, create_provider
from ai_data_analyst.nl_query import Analysis, analyze_question
from ai_data_analyst.sample_data import generate_sales_frame

SETTINGS = Settings.from_env()
DATASET_KEY = "dataset_session"
ANALYSIS_KEY = "analysis"
PENDING_KEY = "pending_question"
MANUAL_KEY = "manual_result"
SUGGESTED_QUESTIONS = [
    "Which region generates the most revenue?",
    "What are the most profitable product categories?",
    "How does monthly revenue trend over time?",
    "Who are the top 10 customers by revenue?",
    "What is the overall profit margin?",
]
DEFAULT_MANUAL_SQL = "SELECT region, SUM(revenue) AS total_revenue FROM dataset GROUP BY region"


@st.cache_resource
def _provider() -> tuple[LLMProvider | None, str | None]:
    """Shared, stateless provider. Returns (provider, configuration_error)."""
    try:
        return create_provider(SETTINGS), None
    except ProviderError as exc:
        return None, str(exc)


def _activate(name: str, frame: pd.DataFrame) -> None:
    previous = st.session_state.get(DATASET_KEY)
    if previous is not None:
        previous.close()
    st.session_state[DATASET_KEY] = DatasetSession(frame, SETTINGS)
    st.session_state["dataset_name"] = name
    st.session_state.pop(ANALYSIS_KEY, None)
    st.session_state.pop(MANUAL_KEY, None)


def _sidebar(provider: LLMProvider | None, provider_error: str | None) -> None:
    with st.sidebar:
        st.header("Dataset")
        if st.button("Load sample sales data", width="stretch"):
            try:
                sample = generate_sales_frame()
                sample.columns = normalize_columns(list(sample.columns))
                _activate("sample_sales", sample)
            except DatabaseError as exc:
                st.error(str(exc))
        upload = st.file_uploader("Upload CSV or XLSX", type=["csv", "xlsx"])
        if upload is not None:
            upload_key = f"{upload.name}:{upload.size}"
            if st.session_state.get("upload_key") != upload_key:
                st.session_state["upload_key"] = upload_key
                try:
                    loaded = load_dataset(upload.name, upload.getvalue(), SETTINGS)
                    _activate(loaded.name, loaded.frame)
                except (IngestionError, DatabaseError) as exc:
                    st.error(str(exc))

        session = st.session_state.get(DATASET_KEY)
        if session is not None:
            st.caption(
                f"**{st.session_state['dataset_name']}**: {session.row_count():,} rows, "
                f"{len(session.schema())} columns"
            )
            with st.expander("Schema"):
                st.dataframe(
                    pd.DataFrame(
                        [(display_label(n), t) for n, t in session.schema()],
                        columns=["Column", "Type"],
                    ),
                    hide_index=True,
                    width="stretch",
                )

        st.divider()
        st.subheader("AI provider")
        if provider is None:
            st.error(provider_error or "AI provider unavailable.")
        elif provider.name == "openai":
            st.warning(f"Live OpenAI mode: model `{SETTINGS.openai_model}`.")
            st.caption(
                "Live AI analysis sends the table schema and up to 25 bounded result rows "
                "to OpenAI."
            )
        else:
            st.success("Mock mode: offline, no credentials, no external requests.")


def _run_pending(session: DatasetSession, provider: LLMProvider) -> None:
    question = st.session_state.pop(PENDING_KEY, None)
    if question is None:
        return
    with st.spinner("Analyzing your question..."):
        st.session_state[ANALYSIS_KEY] = analyze_question(question, session, provider, SETTINGS)


def _render_analysis(analysis: Analysis) -> None:
    if analysis.clarification:
        st.info(analysis.clarification)
        return
    if analysis.error:
        st.error(analysis.error)
    for note in analysis.notes:
        st.warning(note)
    if analysis.result is None:
        return

    result = analysis.result
    if analysis.insight is not None:
        st.subheader("Business insights")
        observations, recommendations, caveats = st.columns(3)
        with observations:
            st.markdown("**Observations**")
            for item in analysis.insight.observations:
                st.markdown(f"- {item}")
        with recommendations:
            st.markdown("**Recommendations**")
            for item in analysis.insight.recommendations or ["None suggested."]:
                st.markdown(f"- {item}")
        with caveats:
            st.markdown("**Caveats**")
            for item in analysis.insight.caveats or ["None."]:
                st.markdown(f"- {item}")

    st.subheader("Result")
    chart = analysis.chart
    if chart is not None and chart.type == "kpi":
        row = dict(zip(result.columns, result.rows[0], strict=True))
        for column, column_value in row.items():
            if isinstance(column_value, (int, float)):
                st.metric(display_label(column), format_value(column, column_value))
    elif chart is not None and chart.type != "table":
        figure = build_figure(chart, result.columns, result.rows)
        if figure is not None:
            st.plotly_chart(figure, width="stretch")
    elif chart is not None and chart.fallback_reason:
        st.caption(f"Showing a table: {chart.fallback_reason}")

    frame = pd.DataFrame(result.rows, columns=result.columns)
    st.dataframe(format_table(result.columns, result.rows), hide_index=True, width="stretch")
    note = f"{len(result.rows):,} rows in {analysis.duration_ms:.0f} ms"
    if result.truncated:
        note += f" · truncated to {SETTINGS.result_row_limit:,} rows"
    if analysis.repairs:
        note += f" · query repaired {analysis.repairs} time(s)"
    st.caption(note)
    st.download_button(
        "Download result as CSV",
        data=frame.to_csv(index=False).encode("utf-8"),
        file_name="analysis_result.csv",
        mime="text/csv",
    )

    with st.expander("Generated SQL"):
        st.code(analysis.sql or "", language="sql")

    usage = analysis.usage
    cost = usage.estimated_cost(SETTINGS)
    cost_text = f"${cost:.6f}" if cost is not None else "not configured"
    cols = st.columns(4)
    cols[0].metric("Input tokens", f"{usage.input_tokens:,}")
    cols[1].metric("Output tokens", f"{usage.output_tokens:,}")
    cols[2].metric("Est. cost", cost_text)
    cols[3].metric("Duration", f"{analysis.duration_ms:,.0f} ms")


def _ask_section(provider: LLMProvider | None) -> None:
    st.markdown("**Suggested questions**")
    for index, question in enumerate(SUGGESTED_QUESTIONS):
        if st.button(question, key=f"suggest_{index}", disabled=provider is None):
            st.session_state[PENDING_KEY] = question
    question = st.text_input(
        "Ask a business question",
        placeholder="e.g. Which product category has the highest margin?",
        disabled=provider is None,
    )
    if st.button("Analyze", type="primary", disabled=provider is None):
        st.session_state[PENDING_KEY] = question


def _manual_sql(session: DatasetSession) -> None:
    with st.expander("Advanced: manual read-only SQL"):
        sql = st.text_area("SQL", value=DEFAULT_MANUAL_SQL, height=120)
        if st.button("Run SQL"):
            try:
                st.session_state[MANUAL_KEY] = run_query(session, sql, SETTINGS)
            except QueryError as exc:
                st.session_state[MANUAL_KEY] = exc
        outcome = st.session_state.get(MANUAL_KEY)
        if isinstance(outcome, QueryError):
            st.error(str(outcome))
        elif isinstance(outcome, QueryResult):
            st.dataframe(
                format_table(outcome.columns, outcome.rows), hide_index=True, width="stretch"
            )


def main() -> None:
    st.set_page_config(page_title="AI Data Analyst", layout="wide")
    provider, provider_error = _provider()
    _sidebar(provider, provider_error)

    st.title("AI Data Analyst")
    st.caption(
        "Ask business questions about your sales data. Answers are generated as read-only SQL, "
        "checked by a safety layer, executed in an isolated in-memory database, and summarized."
    )

    session = st.session_state.get(DATASET_KEY)
    if session is None:
        st.info("Load the sample sales data or upload a CSV/XLSX file to begin.")
        return

    _ask_section(provider)
    if provider is not None:
        _run_pending(session, provider)
    analysis = st.session_state.get(ANALYSIS_KEY)
    if analysis is not None:
        _render_analysis(analysis)
    _manual_sql(session)


main()
