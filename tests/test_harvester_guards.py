"""The background harvester pauses while the Studio renders and stops at its size cap.

Imports scripts/dataset_collector.py with CF_TRAINING_DIR pointed at a temp folder, so the
test never touches the real C:\\cf_training.
"""
import importlib
import json
import os
import subprocess
import sys
import time

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture()
def dc(tmp_path, monkeypatch):
    monkeypatch.setenv("CF_TRAINING_DIR", str(tmp_path))
    monkeypatch.syspath_prepend(os.path.join(REPO, "scripts"))
    sys.modules.pop("dataset_collector", None)
    mod = importlib.import_module("dataset_collector")
    assert mod.WORKSPACE_DIR == str(tmp_path)
    yield mod
    sys.modules.pop("dataset_collector", None)


def _write_lock(mod, pid, age=0.0):
    os.makedirs(os.path.dirname(mod.ACTIVE_RENDER_LOCK_FILE), exist_ok=True)
    with open(mod.ACTIVE_RENDER_LOCK_FILE, "w", encoding="utf-8") as f:
        json.dump({"job_id": "7", "stage": "FFMPEG", "pid": pid, "timestamp": time.time() - age}, f)


def test_no_lock_means_no_render(dc):
    assert dc.is_active_video_render_running() is False


def test_live_render_pauses(dc):
    _write_lock(dc, os.getpid())
    assert dc.is_active_video_render_running() is True


def test_lock_from_exited_process_is_ignored_but_kept(dc):
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    _write_lock(dc, p.pid)
    assert dc.is_active_video_render_running() is False
    assert os.path.exists(dc.ACTIVE_RENDER_LOCK_FILE)  # the Studio cleans up its own lock


def test_old_lock_is_ignored(dc):
    _write_lock(dc, os.getpid(), age=3600)
    assert dc.is_active_video_render_running() is False


def test_unreadable_lock_counts_as_rendering_while_fresh(dc):
    os.makedirs(os.path.dirname(dc.ACTIVE_RENDER_LOCK_FILE), exist_ok=True)
    with open(dc.ACTIVE_RENDER_LOCK_FILE, "w", encoding="utf-8") as f:
        f.write("{half written")
    assert dc.is_active_video_render_running() is True


def test_size_cap(dc):
    assert dc.is_dataset_disk_cap_reached(0.001) is False  # no dataset yet
    with open(dc.DATASET_PATH, "w", encoding="utf-8") as f:
        f.write("x" * 2048)
    assert dc.is_dataset_disk_cap_reached(0.001) is True
    assert dc.is_dataset_disk_cap_reached(1.0) is False



def test_background_harvester_logs_to_a_capped_file(dc, tmp_path, monkeypatch):
    """Under pythonw sys.stdout is None; messages go to harvester.log, which stays small."""
    monkeypatch.setattr(dc._CappedLog, "MAX_BYTES", 200)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    dc._log_to_file_without_console()
    for i in range(40):
        print(f"line {i} " + "x" * 20)
    sys.stdout.flush()
    log = tmp_path / "harvester.log"
    assert log.exists() and (tmp_path / "harvester.log.1").exists()
    assert log.stat().st_size < 400
    newest = log.read_text(encoding="utf-8") + (tmp_path / "harvester.log.1").read_text(encoding="utf-8")
    assert "line 39" in newest and "line 0 " not in newest  # old lines rotate out
    sys.stdout._fh.close()
