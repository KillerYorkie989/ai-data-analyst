import pandas as pd
import pytest

from ai_data_analyst.config import Settings
from ai_data_analyst.database import DatasetSession
from ai_data_analyst.sample_data import generate_sales_frame


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def sales_frame() -> pd.DataFrame:
    frame = generate_sales_frame()
    frame.columns = [c.lower().replace(" ", "_") for c in frame.columns]
    return frame


@pytest.fixture
def session(sales_frame: pd.DataFrame, settings: Settings):
    dataset = DatasetSession(sales_frame, settings)
    yield dataset
    dataset.close()
