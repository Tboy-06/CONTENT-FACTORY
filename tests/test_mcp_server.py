"""The MCP server lets an assistant (Antigravity, Claude) make videos with the studio.

Each tool must call the studio's own web API the way the studio's pages do, and give the
assistant results it can act on. The studio is faked with httpx.MockTransport; one test
checks that every route the server calls really exists in the backend.
"""
import json
import re

import httpx
import pytest

from backend import mcp_server as srv


class FakeStudio:
    """Answers like the studio's web API and records every request."""

    def __init__(self, routes=None):
        self.requests = []
        self.routes = routes or {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        key = f"{request.method} {request.url.path}"
        answer = self.routes.get(key)
        if answer is None:
            return httpx.Response(404, json={"detail": f"no fake route for {key}"})
        if callable(answer):
            return answer(request)
        status, body = answer if isinstance(answer, tuple) else (200, answer)
        return httpx.Response(status, json=body)

    def last_json(self):
        return json.loads(self.requests[-1].content)


@pytest.fixture
def studio(monkeypatch):
    fake = FakeStudio()
    monkeypatch.setattr(srv, "_studio", srv.Studio("http://studio.test", transport=httpx.MockTransport(fake.handler)))
    return fake


JOB_AT_REVIEW = {
    "id": 12,
    "niche": "Project Azorian",
    "status": "RUNNING",
    "current_stage": "QC1",
    "preview_fingerprint": "abc123",
    "config": {"preview_sample": True, "voice": "en-US-AvaMultilingualNeural", "format": "9:16"},
    "assets": [
        {"type": "AUDIO", "path": "C:/cf/jobs/12/voice_master.mp3", "metadata": {}},
        {
            "type": "VIDEO",
            "path": "D:/CONTENT-FACTORY/output/instant_12.mp4",
            "file_exists": True,
            "metadata": {
                "voice": "en-US-AvaMultilingualNeural",
                "duration": 19.6,
                "scenes": [
                    {"scene_index": 0, "visual_type": "hero_hook", "text": "In 1974 the CIA built a giant claw.",
                     "prompt": "night ocean, salvage ship", "search_query": "Glomar Explorer 1974",
                     "image_path": "jobs/12/beats/beat_01_plate.png", "duration": 2.4},
                    # Shaped like the studio's real scenes: a card's words are its title and prompt.
                    {"scene_index": 1, "beat_type": "motion_card", "text": "", "badge": "COST",
                     "title": "COST", "prompt": "800 MILLION", "search_query": "", "duration": 2.1},
                    {"scene_index": 2, "visual_type": "treated_image", "text": "It cost 800 million dollars.",
                     "prompt": "archival photo of the claw", "search_query": "Hughes Glomar claw",
                     "video_path": "C:/cf/temp/ai_clips/x.mp4", "duration": 2.6},
                ],
            },
        },
    ],
}


# ---------- creating a video ----------

@pytest.mark.asyncio
async def test_create_video_starts_a_sample_from_a_pasted_script(studio):
    studio.routes["POST /api/jobs/instant"] = {"id": 12, "status": "RUNNING", "current_stage": "SCRIPT"}
    out = await srv.create_video(
        topic="Project Azorian",
        script="In 1974 the CIA built a giant claw. It cost 800 million dollars.",
        aspect_ratio="16:9",
        length_seconds=60,
        voice="en-US-AvaMultilingualNeural",
        style="u2_cinema",
    )
    body = studio.last_json()
    assert body["topic"] == "Project Azorian"
    assert body["custom_script"].startswith("In 1974")
    assert body["aspect_ratio"] == "16:9"
    assert body["duration"] == "60s"
    assert body["genre"] == "u2_cinema"
    assert body["voice"] == "en-US-AvaMultilingualNeural"
    assert body["preview_sample"] is True  # a 20-second sample first, for the user to review
    assert out["video_id"] == 12


@pytest.mark.asyncio
async def test_create_video_refuses_unknown_choices_without_calling_the_studio(studio):
    with pytest.raises(ValueError, match="en-US-AndrewMultilingualNeural"):
        await srv.create_video(topic="x", voice="Morgan Freeman")
    with pytest.raises(ValueError, match="u1_documentary"):
        await srv.create_video(topic="x", style="wes anderson")
    with pytest.raises(ValueError, match="9:16"):
        await srv.create_video(topic="x", aspect_ratio="4:3")
    assert studio.requests == []


# ---------- reading a video ----------

@pytest.mark.asyncio
async def test_get_video_lists_lines_and_numbered_shots(studio):
    studio.routes["GET /api/jobs/12"] = JOB_AT_REVIEW
    out = await srv.get_video(12)
    assert out["ready_for_review"] is True
    assert out["is_sample"] is True
    assert out["sample_id"] == "abc123"
    assert out["video_file"] == "D:/CONTENT-FACTORY/output/instant_12.mp4"
    assert out["lines"] == ["1. In 1974 the CIA built a giant claw.", "2. It cost 800 million dollars."]
    shots = out["shots"]
    assert [s["shot"] for s in shots] == [1, 2, 3]
    assert [s["line"] for s in shots] == [1, 1, 2]
    assert shots[0]["photo_search"] == "Glomar Explorer 1974"
    assert shots[1]["type"] == "motion_card"
    assert shots[1]["card"] == "COST / 800 MILLION"
    assert "visual_prompt" not in shots[1] and "photo_search" not in shots[1]
    assert shots[2]["picture"].endswith("x.mp4")


@pytest.mark.asyncio
async def test_get_video_while_rendering_is_not_ready(studio):
    job = dict(JOB_AT_REVIEW, current_stage="AUDIO", preview_fingerprint=None, assets=[])
    studio.routes["GET /api/jobs/12"] = job
    out = await srv.get_video(12)
    assert out["ready_for_review"] is False
    assert out["stage"] == "AUDIO"
    assert "get_video again" in out["next"]


# ---------- changing shots ----------

@pytest.mark.asyncio
async def test_change_shot_searches_again_with_the_new_words(studio):
    studio.routes["POST /api/jobs/12/reroll-visual"] = {"status": "success", "scene": {}, "video_url": "/output/instant_12.mp4"}
    await srv.change_shot(12, shot=3, photo_search="Glomar Explorer claw diagram")
    body = studio.last_json()
    assert body["scene_index"] == 2  # shots are numbered from 1 for people
    assert body["search_query"] == "Glomar Explorer claw diagram"
    assert "custom_prompt" not in body


@pytest.mark.asyncio
async def test_change_shot_numbers_start_at_one(studio):
    with pytest.raises(ValueError, match="from 1"):
        await srv.change_shot(12, shot=0, photo_search="x")
    assert studio.requests == []


@pytest.mark.asyncio
async def test_use_media_for_shot_uploads_a_local_picture(studio, tmp_path):
    pic = tmp_path / "claw.jpg"
    pic.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    studio.routes["POST /api/jobs/12/scenes/1/upload-custom-media"] = {"status": "success", "media_type": "image", "video_url": "/output/instant_12.mp4"}
    out = await srv.use_media_for_shot(12, shot=2, source=str(pic))
    req = studio.requests[-1]
    assert b'filename="claw.jpg"' in req.content
    assert out["media_type"] == "image"


@pytest.mark.asyncio
async def test_use_media_for_shot_downloads_a_web_picture_first(studio):
    def web_picture(request):
        return httpx.Response(200, content=b"\x89PNG" + b"0" * 64, headers={"content-type": "image/png"})
    studio.routes["GET /photos/claw"] = web_picture
    studio.routes["POST /api/jobs/12/scenes/0/upload-custom-media"] = {"status": "success", "media_type": "image"}
    await srv.use_media_for_shot(12, shot=1, source="http://studio.test/photos/claw")
    upload = studio.requests[-1]
    assert upload.url.path.endswith("/scenes/0/upload-custom-media")
    assert re.search(rb'filename="claw\.png"', upload.content)


@pytest.mark.asyncio
async def test_use_media_for_shot_refuses_a_web_page(studio):
    studio.routes["GET /article"] = lambda r: httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})
    with pytest.raises(ValueError, match="not a picture or video"):
        await srv.use_media_for_shot(12, shot=1, source="http://studio.test/article")
    assert not any("upload-custom-media" in str(r.url) for r in studio.requests)


@pytest.mark.asyncio
async def test_use_media_for_shot_refuses_other_kinds_of_address(studio):
    with pytest.raises(ValueError, match="file path or a web address"):
        await srv.use_media_for_shot(12, shot=1, source="file:///etc/passwd")


# ---------- narration ----------

@pytest.mark.asyncio
async def test_rewrite_line_revoices_with_the_new_words(studio):
    studio.routes["GET /api/jobs/12"] = JOB_AT_REVIEW
    studio.routes["POST /api/jobs/12/regenerate-audio"] = {"status": "success", "duration": 20.1}
    await srv.rewrite_line(12, line=2, text="The claw cost eight hundred million dollars.")
    body = studio.last_json()
    texts = [s["text"] for s in body["scenes"]]
    assert texts == ["In 1974 the CIA built a giant claw.", "", "The claw cost eight hundred million dollars."]
    assert body["voice"] == "en-US-AvaMultilingualNeural"  # keeps the job's narrator


@pytest.mark.asyncio
async def test_change_voice_revoices_the_whole_video(studio):
    studio.routes["POST /api/jobs/12/regenerate-audio"] = {"status": "success", "duration": 20.1}
    await srv.change_voice(12, voice="en-US-BrianMultilingualNeural")
    assert studio.last_json() == {"voice": "en-US-BrianMultilingualNeural"}


# ---------- the full video ----------

@pytest.mark.asyncio
async def test_render_full_video_is_tied_to_the_reviewed_sample(studio):
    studio.routes["POST /api/jobs/12/render-full"] = {"status": "RUNNING", "job_id": 12, "full_duration": "60s"}
    await srv.render_full_video(12, sample_id="abc123")
    assert studio.last_json() == {"preview_fingerprint": "abc123"}


@pytest.mark.asyncio
async def test_studio_refusals_reach_the_assistant_in_its_own_words(studio):
    studio.routes["POST /api/jobs/12/render-full"] = (409, {"detail": "The sample changed after you opened it."})
    with pytest.raises(srv.StudioError, match="sample changed"):
        await srv.render_full_video(12, sample_id="old")


# ---------- the studio itself ----------

@pytest.mark.asyncio
async def test_a_closed_studio_says_how_to_open_it(monkeypatch):
    def refuse(request):
        raise httpx.ConnectError("connection refused", request=request)
    monkeypatch.setattr(srv, "_studio", srv.Studio("http://studio.test", transport=httpx.MockTransport(refuse)))
    with pytest.raises(srv.StudioNotRunning, match="start_studio"):
        await srv.list_videos()


@pytest.mark.asyncio
async def test_start_studio_does_nothing_when_it_is_already_open(studio, monkeypatch):
    studio.routes["GET /api/jobs/status"] = {"status": "success", "jobs": {}}
    launched = []
    monkeypatch.setattr(srv, "_launch_studio_process", lambda: launched.append(1))
    out = await srv.start_studio()
    assert launched == [] and "already" in out["message"]


@pytest.mark.asyncio
async def test_start_studio_launches_it_and_waits_until_it_answers(monkeypatch):
    calls = {"n": 0}

    def answer(request):
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ConnectError("not yet", request=request)
        return httpx.Response(200, json={"status": "success", "jobs": {}})
    monkeypatch.setattr(srv, "_studio", srv.Studio("http://studio.test", transport=httpx.MockTransport(answer)))
    launched = []
    monkeypatch.setattr(srv, "_launch_studio_process", lambda: launched.append(1))
    monkeypatch.setattr(srv, "STARTUP_POLL_SECONDS", 0.01)
    out = await srv.start_studio()
    assert launched == [1] and "running" in out["message"]


# ---------- what the assistant can and cannot do ----------

def test_every_route_the_server_calls_exists_in_the_studio():
    from backend.main import app
    real = set()
    for r in app.routes:
        for m in getattr(r, "methods", None) or ():
            real.add((m, r.path))
    missing = [(m, p) for m, p in srv.ROUTES.values() if (m, p) not in real]
    assert missing == []


@pytest.mark.asyncio
async def test_tools_offered_to_the_assistant():
    names = {t.name for t in await srv.mcp.list_tools()}
    assert {"start_studio", "list_videos", "create_video", "get_video", "change_shot",
            "use_media_for_shot", "rewrite_line", "change_voice", "render_full_video",
            "export_video", "list_choices"} <= names
    # Posting to social accounts and deleting stay with the user, in the studio.
    assert not any(w in n for n in names for w in ("publish", "delete", "upload_to"))


def test_choices_match_what_the_studio_accepts():
    from backend.api.jobs import ALLOWED_STUDIO_VOICES
    from backend.engine.skill_bridge import UNIFIED_DIRECTOR_STYLES
    assert set(srv.VOICES) == set(ALLOWED_STUDIO_VOICES)
    assert set(srv.STYLES) == set(UNIFIED_DIRECTOR_STYLES)
