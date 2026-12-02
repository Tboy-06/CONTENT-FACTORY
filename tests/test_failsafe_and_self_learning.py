"""
TDD Suite for AC Power-Outage Fail-Safe Engine (`backend/engine/failsafe.py`)
and Continuous Self-Learning Memory (`backend/engine/reflexion.py`).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest


def test_atomic_json_and_power_cut_backup_recovery(tmp_path: Path):
    from backend.engine.failsafe import atomic_write_json, safe_load_json

    state_file = tmp_path / "harvest_state.json"
    v1 = {"total_records": 10718, "milestone_status": "HARVESTING"}
    v2 = {"total_records": 10725, "milestone_status": "HARVESTING"}

    atomic_write_json(str(state_file), v1)
    atomic_write_json(str(state_file), v2)
    assert safe_load_json(str(state_file))["total_records"] == 10725

    # Simulate sudden AC power loss leaving a half-written/corrupted primary JSON file
    state_file.write_bytes(b'{"total_records": 10726, "broken_power_cut": ')

    recovered = safe_load_json(str(state_file))
    assert recovered is not None
    assert recovered["total_records"] in (10718, 10725)
    # Primary file should also be self-healed back to valid JSON
    assert json.loads(state_file.read_text(encoding="utf-8"))["milestone_status"] == "HARVESTING"


def test_repair_jsonl_tail_after_power_cut(tmp_path: Path):
    from backend.engine.failsafe import atomic_append_jsonl, repair_jsonl_tail

    ds_file = tmp_path / "dataset.jsonl"
    for i in range(3):
        atomic_append_jsonl(str(ds_file), {"id": i, "house": "HOUSE_1_HOOK_PSYCHOLOGY"})

    # Simulate power cut halfway through writing record #3
    with open(ds_file, "ab") as f:
        f.write(b'{"id": 3, "house": "HOUSE_2_SCREEN')

    report = repair_jsonl_tail(str(ds_file))
    assert report["repaired"] is True
    assert report["valid_lines_checked"] >= 1

    # Appending next record after boot must produce clean JSONL on every line
    atomic_append_jsonl(str(ds_file), {"id": 4, "house": "HOUSE_3_VISUAL_DIRECTOR"})
    lines = [json.loads(line) for line in ds_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert [r["id"] for r in lines] == [0, 1, 2, 4]


def test_stale_render_lock_dead_pid_cleanup(tmp_path: Path):
    from backend.engine.failsafe import cleanup_stale_render_lock, write_render_lock

    lock_file = tmp_path / "active_render.lock"
    # Simulate lock written right before a sudden power cut by a PID that no longer exists
    lock_file.write_text(
        json.dumps({"job_id": "11", "stage": "FFMPEG", "pid": 99999991, "timestamp": time.time()}),
        encoding="utf-8",
    )
    cleaned = cleanup_stale_render_lock(str(lock_file))
    assert cleaned is True
    assert not lock_file.exists()

    # Live current process lock must NOT be cleared
    write_render_lock(str(lock_file), job_id=12, stage="AUDIO")
    assert lock_file.exists()
    assert cleanup_stale_render_lock(str(lock_file)) is False
    assert lock_file.exists()


def test_self_learning_from_user_corrections_and_enforcement(tmp_path: Path, monkeypatch):
    import backend.engine.reflexion as reflexion

    mistakes_dir = tmp_path / "mistakes"
    prefs_file = tmp_path / "user_preferences.json"
    ref_log = tmp_path / "reflexion_log.jsonl"
    ds_file = tmp_path / "dataset.jsonl"

    monkeypatch.setattr(reflexion, "VAULT_MISTAKES_DIR", str(mistakes_dir))
    monkeypatch.setattr(reflexion, "USER_PREFERENCES_FILE", str(prefs_file))
    monkeypatch.setattr(reflexion, "REFLEXION_LOG_FILE", str(ref_log))
    monkeypatch.setattr(reflexion, "DATASET_FILE", str(ds_file))

    learned = reflexion.learn_from_user_correction(
        source="copilot_chat",
        user_feedback="Redo this: keep headlines max 3 words, keep beats faster under 2.4s, and prefer teal_split color grade",
        context_topic="Formula 1 Racing",
        before_state={"headline": "THIS HEADLINE IS WAY TOO VERBOSE FOR SHORTS", "duration": 3.9, "grade": "hard_bw"},
        after_state={"headline": "SECRET F1 ENGINE", "duration": 2.0, "grade": "teal_split"},
    )
    assert learned["learned"] is True
    assert os.path.exists(mistakes_dir / learned["rule_file"])
    assert prefs_file.exists()

    # Now verify a brand-new job's beats automatically inherit the learned preferences
    raw_beats = [
        {
            "id": "beat_01",
            "type": "motion_card",
            "template": "stat_counter",
            "headline": "ANOTHER SUPER LONG SIX WORD HEADLINE HERE",
            "duration": 3.6,
            "grade": "hard_bw",
        },
        {
            "id": "beat_02",
            "type": "treated_image",
            "headline": "SHORT TITLE",
            "duration": 3.5,
        },
    ]
    adapted_beats = reflexion.apply_learned_preferences_to_beats(raw_beats, topic="Formula 1 Racing")
    assert len(adapted_beats[0]["headline"].split()) <= 3
    assert adapted_beats[0]["duration"] <= 2.4
    assert adapted_beats[1]["grade"] == "teal_split"

    # Verify rule deletion works cleanly
    deleted = reflexion.delete_learned_mistake(learned["rule_file"])
    assert deleted is True
    assert not (mistakes_dir / learned["rule_file"]).exists()
