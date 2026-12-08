"""Regression tests for the bugs fixed after the December code review."""

import asyncio
from pathlib import Path

import pytest

from backend.engine import reflexion
from backend.tools import instant_pipeline


# --- Self-learning only saves real, stated preferences -----------------------

@pytest.mark.parametrize(
    "prompt, expected",
    [
        ("make it dark", False),
        ("change the voice", False),
        ("fix the hook on beat 3", False),
        ("from now on never use red_slam_word", True),
        ("the cuts are too slow", True),
        ("always use the amber grade", True),
    ],
)
def test_should_learn_only_from_stated_preferences(prompt, expected):
    assert reflexion.should_learn_from_prompt(prompt) is expected
    # Doing an edit once no longer turns it into a permanent rule
    assert reflexion.should_learn_from_prompt(prompt, has_executed_edits=True) is expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("make the whole video under 60 seconds", None),
        ("keep it under 30 sec please", None),
        ("keep every cut under 2.5 seconds", 2.5),
        ("max 2s per beat", 2.0),
        ("scenes should be shorter than 9 seconds", 5.0),
    ],
)
def test_beat_duration_cap_ignores_total_video_length(text, expected):
    assert reflexion._extract_beat_duration_cap(text) == expected


@pytest.mark.parametrize(
    "text, expected",
    [
        ("keep the script under 60 words", None),
        ("keep headlines under 4 words", 4),
        ("max 3 words on the title cards", 3),
    ],
)
def test_headline_word_limit_needs_headline_context(text, expected):
    assert reflexion._extract_headline_word_limit(text) == expected


def test_total_length_request_does_not_cap_beats(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(reflexion, "VAULT_MISTAKES_DIR", str(tmp_path / "mistakes"))
    monkeypatch.setattr(reflexion, "USER_PREFERENCES_FILE", str(tmp_path / "prefs.json"))
    monkeypatch.setattr(reflexion, "REFLEXION_LOG_FILE", str(tmp_path / "log.jsonl"))
    monkeypatch.setattr(reflexion, "DATASET_FILE", str(tmp_path / "dataset.jsonl"))

    learned = reflexion.learn_from_user_correction(
        source="qc1_reject", user_feedback="Too long, keep the video under 60 seconds"
    )
    assert learned["active_preferences"]["max_beat_duration"] is None


# --- Pipeline job settings are rebuilt the same way everywhere ---------------

def test_pipeline_kwargs_keep_custom_script_and_genre():
    cfg = {
        "voice": "am_michael",
        "format": "16:9",
        "duration": "60s",
        "genre": "u3_motion",
        "unified_style": "u1_documentary",
        "custom_script": "Line one. Line two.",
        "engine_mode": "code",
    }
    kwargs = instant_pipeline.pipeline_kwargs_from_config("Topic", cfg, duration="3m")
    assert kwargs["custom_script"] == "Line one. Line two."
    assert kwargs["genre"] == "u3_motion"
    assert kwargs["aspect_ratio"] == "16:9"
    assert kwargs["duration"] == "3m"
    assert kwargs["voice"] == "am_michael"


def test_instant_job_detection():
    assert instant_pipeline.is_instant_job_config({"pipeline": "instant"})
    assert instant_pipeline.is_instant_job_config({"engine_mode": "auto"})  # older jobs
    assert not instant_pipeline.is_instant_job_config({"niche": "x", "platforms": []})
    assert not instant_pipeline.is_instant_job_config(None)


def test_duplicate_pipeline_start_is_ignored(monkeypatch):
    calls = []

    async def fake_locked(**kwargs):
        calls.append(kwargs["job_id"])
        await asyncio.sleep(0.05)
        return {"success": True}

    monkeypatch.setattr(instant_pipeline, "_run_instant_pipeline_locked", fake_locked)
    monkeypatch.setattr(instant_pipeline, "clear_active_render_lock", lambda: None)

    async def scenario():
        first = asyncio.create_task(instant_pipeline.run_instant_pipeline(job_id=991, topic="t"))
        await asyncio.sleep(0)
        assert instant_pipeline.is_job_running(991)
        second = await instant_pipeline.run_instant_pipeline(job_id=991, topic="t")
        assert second["success"] is False and second["stage"] == "RUNNING"
        assert (await first)["success"] is True

    asyncio.run(scenario())
    assert calls == [991]
    assert not instant_pipeline.is_job_running(991)


def test_cancel_flag_raises_at_checkpoint():
    instant_pipeline.request_job_cancel(992)
    try:
        with pytest.raises(instant_pipeline.JobCancelledError):
            instant_pipeline._raise_if_cancelled(992)
    finally:
        instant_pipeline.clear_job_cancel(992)
    instant_pipeline._raise_if_cancelled(992)  # no longer cancelled
