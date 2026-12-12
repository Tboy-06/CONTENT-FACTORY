"""A save that fails at the rename must not leave its temp file next to the real file
(two such leftovers sat next to harvest_state.json), and a briefly locked file is retried."""
import json
import os

import pytest

from backend.engine import failsafe


def _leftovers(folder):
    return [n for n in os.listdir(folder) if ".tmp." in n]


def test_failed_save_leaves_no_temp_file(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    monkeypatch.setattr(failsafe.os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError("locked")))
    monkeypatch.setattr(failsafe.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        failsafe.atomic_write_json(str(target), {"a": 1})
    assert _leftovers(tmp_path) == []


def test_briefly_locked_file_is_retried(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    real_replace, calls = os.replace, []

    def flaky(src, dst):
        calls.append(src)
        if len(calls) < 3:
            raise PermissionError("in use")
        real_replace(src, dst)

    monkeypatch.setattr(failsafe.os, "replace", flaky)
    monkeypatch.setattr(failsafe.time, "sleep", lambda s: None)
    failsafe.atomic_write_json(str(target), {"a": 2})
    assert json.loads(target.read_text(encoding="utf-8")) == {"a": 2}
    assert len(calls) == 3 and _leftovers(tmp_path) == []


def test_harvester_state_save_cleans_up(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts"))
    dc = pytest.importorskip("dataset_collector")
    monkeypatch.setattr(dc, "STATE_PATH", str(tmp_path / "harvest_state.json"))
    monkeypatch.setattr(dc.os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError("locked")))
    monkeypatch.setattr(dc.time, "sleep", lambda s: None)
    dc.save_harvest_state({"counts": {"total": 1}})  # warns instead of raising
    assert _leftovers(tmp_path) == []
