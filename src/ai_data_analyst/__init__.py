"""AI Data Analyst package."""

import subprocess
import sys
from pathlib import Path


def main() -> None:
    """Launch the Streamlit interface."""
    app = Path(__file__).with_name("app.py")
    subprocess.run(  # noqa: S603 - fixed command with the local app path
        [sys.executable, "-m", "streamlit", "run", str(app)],
        check=False,
    )
