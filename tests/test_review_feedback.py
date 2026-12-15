"""Review approvals and rejections become training examples and preference pairs."""
import copy
import json
import sys
from pathlib import Path

from backend.engine import feedback_log as fl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import prepare_training_set as pts  # noqa: E402


def _manifest(topic="Project Azorian", prompt="Night ocean, salvage ship"):
    beat = {
        "id": "beat_01", "type": "hero_hook", "visual_prompt": prompt, "duration": 2.0,
        "headline": "THE CLAW", "sound_design": {"ambience": "sea"},
        "rendered_path": "C:/x/beat.mp4", "render_hash": "abc",
    }
    return {
        "topic": topic, "genre": "crime_doc", "aspect_ratio": "9:16", "duration_target": 45,
        "fact_dossier": {"secret": 1}, "voice_master_path": "C:/x/voice.mp3",
        "sentences": [{"id": "1", "text": "In 1974 the CIA built a claw.", "audio_path": "C:/x/a.mp3",
                       "beats": [beat]}],
        "beats": [beat],
    }


def _records():
    with open(fl._feedback_path(), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def test_plan_keeps_planner_fields_only():
    plan = fl.extract_plan(_manifest())
    text = json.dumps(plan)
    for leaked in ("rendered_path", "render_hash", "audio_path", "voice_master_path", "fact_dossier", "sound_design"):
        assert leaked not in text
    assert "beats" not in plan  # flattened copy is dropped; beats live under sentences
    assert plan["sentences"][0]["beats"][0]["visual_prompt"] == "Night ocean, salvage ship"


def test_edited_approval_and_rejected_redo_become_pairs(monkeypatch):
    clock = iter(range(1000, 2000))
    monkeypatch.setattr(fl.time, "time", lambda: next(clock))

    # Job 1: approved after a Review edit.
    fl.snapshot_original_plan(1, _manifest())
    assert fl.record_approval(1, _manifest(prompt="Grainy 1974 archival photo of the Glomar Explorer"))
    # Job 2: rejected, re-planned, then approved unchanged.
    fl.snapshot_original_plan(2, _manifest(topic="Tunguska"))
    assert fl.record_rejection(2, _manifest(topic="Tunguska"), "too generic")
    redo = _manifest(topic="Tunguska", prompt="Flattened taiga forest, 1927 expedition photo")
    fl.snapshot_original_plan(2, redo)
    assert fl.record_approval(2, redo)
    # Job 3: rejected and never approved.
    assert fl.record_rejection(3, _manifest(topic="Dyatlov"), "wrong tone")

    recs = _records()
    assert [r["edited"] for r in recs if r["type"] == "approved"] == [True, False]

    examples, pairs, stats = pts.load_feedback(fl._feedback_path())
    assert stats["feedback_approved_jobs"] == 2
    assert len(examples) == 2 * pts.FEEDBACK_REPEAT
    by_job = {p["job_id"]: p for p in pairs}
    assert set(by_job) == {1, 2}
    assert by_job[1]["why"] == "edited" and "Glomar" in by_job[1]["chosen"] and "salvage ship" in by_job[1]["rejected"]
    assert by_job[2]["why"] == "rejected" and "taiga" in by_job[2]["chosen"]
    for p in pairs:
        assert isinstance(json.loads(p["chosen"]), dict) and isinstance(json.loads(p["rejected"]), dict)


def test_bad_input_never_raises():
    assert fl.record_approval(9, None) is False
    assert fl.record_rejection(9, {"nothing": True}) is False
    fl.snapshot_original_plan(9, {"nothing": True})
