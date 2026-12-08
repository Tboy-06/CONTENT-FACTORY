import os
from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.vault import repository
from backend.vault.models import JobStatus


@pytest.fixture
def client():
    return TestClient(app)


def test_settings_pexels_key_and_test_connection(client, monkeypatch, tmp_path):
    fake_env = tmp_path / ".env"
    monkeypatch.setenv("PEXELS_API_KEY", "")
    with patch("backend.api.settings._resolve_env_file_path", return_value=str(fake_env)):
        res = client.post("/api/settings", json={"pexels_key": "px_live_secret_9876"})
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "success"
        assert body["settings"]["pexels_key"] == "****9876"
        assert "px_live_secret_9876" in fake_env.read_text(encoding="utf-8")

    probe = client.post("/api/settings/test-connection", json={"provider": "ollama"})
    assert probe.status_code == 200
    pbody = probe.json()
    assert pbody["provider"] == "ollama"
    assert pbody["status"] in ("ok", "missing", "error")
    assert "detail" in pbody


def test_local_engines_readiness_probe(client):
    res = client.get("/api/system/local-engines")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    ids = {e["id"] for e in data["engines"]}
    assert {"spark_gguf", "ffmpeg", "kokoro_onnx", "edge_tts", "whisper"}.issubset(ids)
    for eng in data["engines"]:
        assert eng["state"] in ("ready", "sleeping", "missing")
        assert isinstance(eng["detail"], str)


def test_update_learned_preferences_endpoint(client, tmp_path, monkeypatch):
    import backend.engine.reflexion as rx

    temp_prefs = tmp_path / "user_preferences.json"
    monkeypatch.setattr(rx, "USER_PREFERENCES_FILE", str(temp_prefs))

    put_res = client.put(
        "/api/copilot/preferences",
        json={
            "max_headline_words": 3,
            "max_beat_duration": 2.4,
            "preferred_grade": "teal_split",
            "preferred_voice": "en-US-AvaMultilingualNeural",
            "banned_templates": ["red_slam_word"],
        },
    )
    assert put_res.status_code == 200
    prefs = put_res.json()["preferences"]
    assert prefs["max_headline_words"] == 3
    assert prefs["max_beat_duration"] == 2.4
    assert prefs["preferred_grade"] == "teal_split"
    assert prefs["preferred_voice"] == "en-US-AvaMultilingualNeural"
    assert prefs["banned_templates"] == ["red_slam_word"]

    # Clearing fields back to None resets them cleanly
    clear_res = client.put(
        "/api/copilot/preferences",
        json={"max_headline_words": None, "preferred_grade": ""},
    )
    assert clear_res.status_code == 200
    cleared = clear_res.json()["preferences"]
    assert cleared.get("max_headline_words") is None
    assert not cleared.get("preferred_grade")


def test_voice_preview_endpoint(client):
    bad = client.get("/api/jobs/voice-preview", params={"voice": "invalid-voice-xyz"})
    assert bad.status_code == 400

    ok = client.get("/api/jobs/voice-preview", params={"voice": "am_michael"})
    assert ok.status_code == 200
    payload = ok.json()
    assert payload["status"] == "success"
    assert payload["audio_url"].startswith("/temp/voice_previews/")


def test_custom_script_manifest_builder():
    from backend.tools.instant_pipeline import build_manifest_from_custom_script

    script_text = (
        "In 1974, a secret ship sailed into the North Pacific.\n"
        "On paper, Howard Hughes was mining manganese nodules on the ocean floor.\n"
        "Below the hull sat a giant mechanical claw built to lift a sunken Soviet submarine."
    )
    manifest = build_manifest_from_custom_script(
        topic="Project Azorian",
        custom_script=script_text,
        job_id=999,
        aspect_ratio="9:16",
        duration_target=45.0,
        genre="u1_documentary",
    )
    assert len(manifest["sentences"]) == 3
    assert len(manifest["beats"]) >= 3
    assert manifest["unified_style"] == "u1_documentary"
    assert "1974" in manifest["sentences"][0]["text"]


@pytest.mark.asyncio
async def test_job_cancel_and_retry_from_checkpoint(client):
    job = await repository.create_job(
        niche="Test Cancel Retry Documentary",
        config={
            "format": "9:16",
            "duration": "45s",
            "voice": "en-US-AndrewMultilingualNeural",
            "style_preset": "Dark Documentary",
            "genre": "u1_documentary",
            "preview_sample": True,
            "engine_mode": "auto",
        },
        priority=1,
    )
    await repository.update_job_status(job.id, JobStatus.RUNNING, "PLATES")

    try:
        cancel_res = client.post(f"/api/jobs/{job.id}/cancel")
        assert cancel_res.status_code == 200
        updated = await repository.get_job(job.id)
        assert updated.status == JobStatus.FAILED
        assert "Cancelled" in (updated.config_json or {}).get("last_error", "")

        with patch("backend.api.jobs.run_instant_pipeline", new_callable=AsyncMock) as mock_run:
            retry_res = client.post(f"/api/jobs/{job.id}/retry")
            assert retry_res.status_code == 200
            rbody = retry_res.json()
            assert rbody["status"] == "RUNNING"
            assert rbody["resume_checkpoint"] is True
            reloaded = await repository.get_job(job.id)
            assert not (reloaded.config_json or {}).get("last_error")
    finally:
        await repository.delete_job(job.id)
