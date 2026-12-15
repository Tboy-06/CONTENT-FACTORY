import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

# Tests render beats, cache clips and build exports. Before anything imports backend.config,
# point its storage root at a throwaway folder: the real C:\cf_training holds the dataset,
# the user's jobs and an LRU cache that a test run could evict.
_TEST_STORAGE = tempfile.mkdtemp(prefix="cf_test_storage_")
os.environ["CF_STORAGE_ROOT"] = _TEST_STORAGE
os.environ.setdefault("CF_TRAINING_DIR", os.path.join(_TEST_STORAGE, "training"))
atexit.register(shutil.rmtree, _TEST_STORAGE, True)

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
