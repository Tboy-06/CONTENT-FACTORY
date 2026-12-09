import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# pytest-asyncio configuration
pytest_plugins = ["pytest_asyncio"]


import pytest


@pytest.fixture(autouse=True)
def _isolate_review_feedback(tmp_path, monkeypatch):
    """Tests must never write fake approvals into the real training data (feedback.jsonl)."""
    from backend.engine import feedback_log

    monkeypatch.setattr(feedback_log, "_feedback_path", lambda: str(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(
        feedback_log,
        "_job_dir",
        lambda job_id: str(tmp_path / "feedback_jobs" / str(job_id)),
    )
