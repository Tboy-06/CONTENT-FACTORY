"""A new voiceover keeps every shot's picture.

The voiceover route used to mark every shot as changed, and a changed shot is re-rolled:
text cards became photos, every photo moved to the next search result, and pictures the
user uploaded were dropped. Re-voicing must only re-cut each shot to its new length.
"""
import os

import pytest

from backend.api import jobs


def _manifest():
    return {
        "job_id": 99901,
        "sentences": [
            {"id": 1, "text": "In 1974 the CIA built a giant claw.", "beats": [
                {"id": "beat_01", "type": "hero_hook", "search_query": "1974 CIA", "search_variant": 0, "duration": 2.0},
                {"id": "beat_02", "type": "treated_image", "search_query": "1974 CIA", "search_variant": 1,
                 "custom_media": "UPLOADED", "duration": 2.0},
            ]},
            {"id": 2, "text": "It cost 800 million dollars.", "beats": [
                {"id": "beat_03", "type": "motion_card", "template": "stat_counter", "headline": "COST",
                 "highlight": "800 MILLION", "duration": 1.5},
                {"id": "beat_04", "type": "treated_image", "search_query": "Project Azorian", "search_variant": 0,
                 "duration": 1.5},
            ]},
        ],
    }


@pytest.fixture
def rebuild_env(monkeypatch, tmp_path):
    """Runs _rebuild_job_via_pass2 with the slow parts (voice, ffmpeg) replaced."""
    import backend.api.copilot as copilot
    import backend.engine.assembler as assembler
    import backend.engine.audio_subs as audio_subs

    uploaded = tmp_path / "uploaded.jpg"
    uploaded.write_bytes(b"jpg")
    manifest = _manifest()
    manifest["sentences"][0]["beats"][1]["custom_media"] = str(uploaded)
    state = {"manifest": manifest, "rendered": []}

    async def get_manifest(job_id):
        return state["manifest"]

    async def synthesize(m, job_dir, voice=None):
        for s in m["sentences"]:  # the new narration is a little longer
            for b in s["beats"]:
                b["duration"] = round(b["duration"] + 0.5, 2)
        return m

    async def render(beat, job_dir):
        state["rendered"].append((beat["id"], bool(beat.get("_force_reroll")), beat["duration"]))
        return os.path.join(job_dir, "beats", f"{beat['id']}.mp4")

    async def assemble(m, job_dir, out_path):
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        open(out_path, "wb").close()
        return True

    (tmp_path / "job" / "beats").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)  # the final video is written to ./output
    monkeypatch.setattr(copilot, "get_or_create_manifest", get_manifest)
    monkeypatch.setattr(copilot, "save_manifest_history_snapshot", lambda *a, **k: None)
    monkeypatch.setattr(audio_subs, "synthesize_documentary_audio_and_subs", synthesize)
    monkeypatch.setattr(assembler, "render_beat_pass1", render)
    monkeypatch.setattr(assembler, "assemble_final_pass2", assemble)
    monkeypatch.setattr(assembler, "get_job_scratch_dir", lambda job_id: str(tmp_path / "job"))
    return state


def _scenes(manifest):
    return [{"scene_index": i, "text": s["text"] if j == 0 else "", "duration": b["duration"]}
            for i, (s, j, b) in enumerate((s, j, b) for s in manifest["sentences"] for j, b in enumerate(s["beats"]))]


@pytest.mark.asyncio
async def test_revoice_keeps_every_picture_card_and_upload(rebuild_env):
    before = [dict(b) for s in _manifest()["sentences"] for b in s["beats"]]
    await jobs._rebuild_job_via_pass2(
        job_id=99901, scenes=_scenes(rebuild_env["manifest"]), action_label="regenerate_audio_and_pacing",
        modified_indices=[], regenerate_voice="en-US-AvaMultilingualNeural",
    )
    after = [b for s in rebuild_env["manifest"]["sentences"] for b in s["beats"]]
    assert [b["type"] for b in after] == [b["type"] for b in before]  # the card stays a card
    assert [b.get("search_variant") for b in after] == [b.get("search_variant") for b in before]
    assert after[1]["custom_media"].endswith("uploaded.jpg")  # the upload stays


@pytest.mark.asyncio
async def test_revoice_recuts_every_shot_to_its_new_length(rebuild_env):
    await jobs._rebuild_job_via_pass2(
        job_id=99901, scenes=_scenes(rebuild_env["manifest"]), action_label="regenerate_audio_and_pacing",
        modified_indices=[], regenerate_voice="en-US-AvaMultilingualNeural",
    )
    rendered = rebuild_env["rendered"]
    assert [r[0] for r in rendered] == ["beat_01", "beat_02", "beat_03", "beat_04"]
    assert not any(forced for _, forced, _ in rendered)  # re-cut, not re-rolled
    assert [d for _, _, d in rendered] == [2.5, 2.5, 2.0, 2.0]


@pytest.mark.asyncio
async def test_voiceover_route_rerolls_no_shot(monkeypatch):
    class Asset:
        id, asset_type = 1, "VIDEO"
        metadata_json = {"scenes": [{"text": "a"}, {"text": ""}, {"text": "b"}], "voice": "en-US-AvaMultilingualNeural"}

    class Job:
        id = 99901

    async def get_job(job_id):
        return Job()

    async def get_assets(job_id):
        return [Asset()]

    async def update_meta(asset_id, meta):
        return None

    seen = {}

    async def rebuild(**kwargs):
        seen.update(kwargs)
        return "/output/instant_99901.mp4", kwargs["scenes"], 12.0

    monkeypatch.setattr(jobs.repository, "get_job", get_job)
    monkeypatch.setattr(jobs.repository, "get_job_assets", get_assets)
    monkeypatch.setattr(jobs.repository, "update_asset_metadata", update_meta)
    monkeypatch.setattr(jobs, "_rebuild_job_via_pass2", rebuild)
    monkeypatch.setattr("backend.engine.reflexion.update_user_preferences", lambda prefs: None)
    await jobs.regenerate_audio(99901, jobs.RegenerateAudioRequest(voice="en-US-AvaMultilingualNeural"))
    assert seen["regenerate_voice"] == "en-US-AvaMultilingualNeural"
    assert not seen["modified_indices"]


@pytest.mark.asyncio
async def test_revoice_lengths_reach_the_saved_shot_list(rebuild_env):
    # manifest.json keeps a flat "beats" list next to the lines' own beats, as separate copies
    # (the copilot edits the flat list). The new voice times the lines' beats; the video is
    # cut from the flat list, so the new lengths must reach it.
    import copy
    m = rebuild_env["manifest"]
    m["beats"] = copy.deepcopy([b for s in m["sentences"] for b in s["beats"]])
    await jobs._rebuild_job_via_pass2(
        job_id=99901, scenes=_scenes(m), action_label="regenerate_audio_and_pacing",
        modified_indices=[], regenerate_voice="en-US-AvaMultilingualNeural",
    )
    assert [b["duration"] for b in m["beats"]] == [2.5, 2.5, 2.0, 2.0]
    assert [d for _, _, d in rebuild_env["rendered"]] == [2.5, 2.5, 2.0, 2.0]
