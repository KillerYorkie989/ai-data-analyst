from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "src" / "ai_data_analyst" / "app.py"


def _button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_mock_mode_workspace_runs_end_to_end(monkeypatch):
    monkeypatch.delenv("ADA_AI_PROVIDER", raising=False)
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception

    _button(at, "Load sample sales data").click().run()
    assert not at.exception
    _button(at, "How does monthly revenue trend over time?").click().run()

    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "period-over-period" in text
    assert any("Monthly revenue" in m.value for m in at.markdown)
    assert any("Mock mode" in s.value for s in at.sidebar.success)
    names = [name for name, _ in at.session_state["dataset_session"].schema()]
    assert names[:3] == ["order_id", "order_date", "customer"]
