"""Approval lock, delivery check and native 16:9 / 9:16 rendering."""
import asyncio
import json
import os
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.engine import delivery_check, preview_approval
from backend.tools import instant_pipeline

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


# ---------------------------------------------------------------- approval lock

def _full_manifest():
    sentences = []
    for s_idx in range(1, 7):
        sentences.append({
            "id": s_idx,
            "text": f"Sentence number {s_idx} of the film.",
            "beats": [
                {"id": f"b{s_idx}a", "headline": f"H{s_idx}", "duration": 2.5, "sfx": "whoosh.wav"},
                {"id": f"b{s_idx}b", "headline": f"K{s_idx}", "duration": 2.5},
            ],
        })
    sentences[-1]["beats"][-1]["is_climax_entry"] = True
    return {"job_id": 7, "aspect_ratio": "9:16", "unified_style": "u1_documentary", "sentences": sentences}


@pytest.fixture
def sample_job(tmp_path, monkeypatch):
    """A finished 20s sample on disk for job 7."""
    job_dir = tmp_path / "jobs" / "7"
    out_dir = tmp_path / "output"
    job_dir.mkdir(parents=True)
    out_dir.mkdir()
    monkeypatch.setattr(preview_approval, "get_job_scratch_dir", lambda job_id: str(tmp_path / "jobs" / str(job_id)))
    monkeypatch.setattr(preview_approval, "OUTPUT_DIR", str(out_dir))

    sample = instant_pipeline.trim_manifest_for_preview_sample(_full_manifest(), max_seconds=10.0)
    sample["voice_master_path"] = str(job_dir / "voice_master.mp3")
    sample["actual_duration"] = 10.0
    sample["qa_report"] = {"ok": True}
    (job_dir / "manifest.json").write_text(json.dumps(sample), encoding="utf-8")
    (job_dir / "voice_master.mp3").write_bytes(b"voice-v1" * 100)
    (job_dir / "captions.ass").write_text("[Events]\n", encoding="utf-8")
    (out_dir / "instant_7.mp4").write_bytes(b"video-v1" * 100)
    return SimpleNamespace(job_dir=job_dir, out_dir=out_dir)


def test_trim_does_not_leak_sample_cut_into_full_plan():
    sample = instant_pipeline.trim_manifest_for_preview_sample(_full_manifest(), max_seconds=10.0)
    cut_id = sample["preview_cut_beat_id"]
    full_flags = [b["id"] for s in sample["full_planned_sentences"] for b in s["beats"] if b.get("is_climax_entry")]
    assert full_flags == ["b6b"]
    assert cut_id != "b6b"
    assert len(sample["full_planned_sentences"]) == 6 and len(sample["sentences"]) < 6


def test_fingerprint_is_stable_and_tracks_changes(sample_job):
    first = preview_approval.compute_preview_fingerprint(7)
    assert first and first == preview_approval.compute_preview_fingerprint(7)

    # Unrelated manifest fields (thumbnails, publishing kit) don't invalidate approval.
    m = json.loads((sample_job.job_dir / "manifest.json").read_text(encoding="utf-8"))
    m["publishing_kit"] = {"titles": ["x"]}
    (sample_job.job_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    assert preview_approval.compute_preview_fingerprint(7) == first

    (sample_job.out_dir / "instant_7.mp4").write_bytes(b"video-v2" * 100)
    after_video = preview_approval.compute_preview_fingerprint(7)
    assert after_video != first

    (sample_job.job_dir / "voice_master.mp3").write_bytes(b"voice-v2" * 100)
    after_voice = preview_approval.compute_preview_fingerprint(7)
    assert after_voice != after_video

    m["sentences"][0]["beats"][0]["headline"] = "CHANGED"
    (sample_job.job_dir / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    assert preview_approval.compute_preview_fingerprint(7) != after_voice


def test_no_fingerprint_without_finished_sample(sample_job):
    os.remove(sample_job.out_dir / "instant_7.mp4")
    assert preview_approval.compute_preview_fingerprint(7) is None


def test_full_plan_restores_script_and_drops_sample_outputs(sample_job):
    sample = preview_approval.load_job_manifest(7)
    plan = preview_approval.build_approved_full_plan(sample)
    assert [s["text"] for s in plan["sentences"]] == [f"Sentence number {i} of the film." for i in range(1, 7)]
    assert len(plan["beats"]) == 12
    for key in ("is_preview_sample", "voice_master_path", "actual_duration", "qa_report", "full_planned_sentences"):
        assert key not in plan
    assert [b["id"] for b in plan["beats"] if b.get("is_climax_entry")] == ["b6b"]


def test_full_plan_removes_leaked_cut_climax_from_old_samples():
    # Older samples shared beat dicts, so the cut point was flagged in the full plan too.
    full = _full_manifest()
    full["sentences"][1]["beats"][1]["is_climax_entry"] = True
    old_sample = dict(full)
    old_sample["full_planned_sentences"] = full["sentences"]
    old_sample["sentences"] = full["sentences"][:2]
    old_sample["is_preview_sample"] = True
    plan = preview_approval.build_approved_full_plan(old_sample)
    assert [b["id"] for b in plan["beats"] if b.get("is_climax_entry")] == ["b6b"]


def _call_render_full(monkeypatch, *, cfg, stage="QC1", fingerprint=None, current="fp-now", running=False):
    from backend.api import jobs as jobs_api

    job = SimpleNamespace(id=7, niche="topic", config_json=cfg, current_stage=stage)

    async def get_job(_):
        return job

    started = []
    monkeypatch.setattr(jobs_api.repository, "get_job", get_job)
    monkeypatch.setattr(instant_pipeline, "is_job_running", lambda _: running)
    monkeypatch.setattr(preview_approval, "compute_preview_fingerprint", lambda _: current)
    monkeypatch.setattr(jobs_api, "spawn", lambda coro, name=None: (started.append(name), coro.close()))
    req = jobs_api.RenderFullRequest(preview_fingerprint=fingerprint)
    result = asyncio.run(jobs_api.promote_preview_sample_to_full_render(7, req))
    return result, started


SAMPLE_CFG = {"pipeline": "instant", "preview_sample": True, "duration": "60s"}


@pytest.mark.parametrize(
    "kwargs, status",
    [
        ({"cfg": SAMPLE_CFG, "fingerprint": None}, 400),
        ({"cfg": SAMPLE_CFG, "fingerprint": "fp-old"}, 409),
        ({"cfg": SAMPLE_CFG, "fingerprint": "fp-now", "current": None}, 409),
        ({"cfg": SAMPLE_CFG, "fingerprint": "fp-now", "stage": "FFMPEG"}, 409),
        ({"cfg": {"pipeline": "instant", "preview_sample": False}, "fingerprint": "fp-now"}, 409),
        ({"cfg": SAMPLE_CFG, "fingerprint": "fp-now", "running": True}, 409),
    ],
)
def test_render_full_refuses_unreviewed_or_changed_samples(monkeypatch, kwargs, status):
    with pytest.raises(HTTPException) as err:
        _call_render_full(monkeypatch, **kwargs)
    assert err.value.status_code == status


def test_render_full_uses_the_approved_plan(sample_job, monkeypatch):
    from backend.api import jobs as jobs_api

    saved = {}

    async def noop(*a, **k):
        return None

    async def no_pending():
        return []

    monkeypatch.setattr(jobs_api.repository, "update_job_config", lambda job_id, cfg: noop(saved.setdefault("cfg", cfg)))
    monkeypatch.setattr(jobs_api.repository, "update_job_status", noop)
    monkeypatch.setattr(jobs_api.repository, "get_pending_approvals", no_pending)
    monkeypatch.setattr("backend.engine.assembler.get_job_scratch_dir", lambda job_id: str(sample_job.job_dir))

    result, started = _call_render_full(monkeypatch, cfg=dict(SAMPLE_CFG), fingerprint="fp-now")
    assert result["status"] == "RUNNING" and started == ["promote-job-7"]
    assert saved["cfg"]["preview_sample"] is False
    assert saved["cfg"]["approved_preview"]["fingerprint"] == "fp-now"
    # The sample's 20s audio is gone, and manifest.json now holds the whole approved film.
    assert not (sample_job.job_dir / "voice_master.mp3").exists()
    on_disk = json.loads((sample_job.job_dir / "manifest.json").read_text(encoding="utf-8"))
    assert len(on_disk["sentences"]) == 6 and on_disk["built_from_approved_preview"] is True


# ------------------------------------------------------------ native ratios

def test_custom_script_beats_carry_the_job_ratio():
    manifest = instant_pipeline.build_manifest_from_custom_script(
        topic="t", custom_script="First line here. Second line here. Third line here.",
        job_id=1, aspect_ratio="16:9", duration_target=30.0, genre="auto",
    )
    beats = [b for s in manifest["sentences"] for b in s["beats"]]
    assert beats and all(b["aspect_ratio"] == "16:9" for b in beats)


def test_stamp_beat_aspect_ratio_overrides_old_beats():
    m = {"sentences": [{"beats": [{"id": "a"}, {"id": "b", "aspect_ratio": "9:16"}]}], "beats": [{"id": "c"}]}
    instant_pipeline.stamp_beat_aspect_ratio(m, "16:9")
    assert [b["aspect_ratio"] for b in m["sentences"][0]["beats"]] == ["16:9", "16:9"]
    assert m["beats"][0]["aspect_ratio"] == "16:9"


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_fit_filter_keeps_whole_picture(tmp_path):
    src = tmp_path / "wide.png"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "color=red:s=1920x1080", "-frames:v", "1", str(src)],
                   capture_output=True, check=True)
    out = tmp_path / "fit.png"
    fc = instant_pipeline.fit_frame_filter("0:v", "v0", 1080, 1920).rstrip(";")
    subprocess.run(["ffmpeg", "-y", "-i", str(src), "-filter_complex", fc, "-map", "[v0]", "-frames:v", "1", str(out)],
                   capture_output=True, check=True)
    from PIL import Image
    img = Image.open(out).convert("RGB")
    assert img.size == (1080, 1920)
    # Centre is the full red picture; the top band is the darkened blurred fill, not red.
    assert img.getpixel((540, 960))[0] > 200
    assert img.getpixel((540, 100))[0] < img.getpixel((540, 960))[0]


# ------------------------------------------------------------ delivery check

def _make_mp4(path, w, h, seconds=3.0, audio=True):
    cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc=s={w}x{h}:d={seconds}:r=10"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if audio:
        cmd += ["-c:a", "aac", "-shortest"]
    cmd.append(str(path))
    subprocess.run(cmd, capture_output=True, check=True)


def _ass(path, cues):
    lines = ["[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for start, end, text in cues:
        lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{{\\b1}}{text}")
    path.write_text("\n".join(lines), encoding="utf-8")


GOOD_REPORT = {"renderer": "pass2", "captions_burned": True, "music_path": "assets/bgm/loop.wav",
               "sfx_planned": 2, "sfx_mixed": 2, "sfx_missing_files": []}


def _manifest(tmp_path, ratio="9:16", report=GOOD_REPORT, cues=None):
    ass = tmp_path / "captions.ass"
    _ass(ass, cues if cues is not None else [("0:00:00.00", "0:00:01.50", "Hello there"),
                                             ("0:00:01.50", "0:00:02.90", "general archive")])
    return {"aspect_ratio": ratio, "actual_duration": 3.0, "captions_ass_path": str(ass),
            "render_report": report, "sentences": [{"text": "Hello there, general archive."}]}


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_delivery_check_passes_complete_video(tmp_path):
    mp4 = tmp_path / "ok.mp4"
    _make_mp4(mp4, 360, 640)
    result = delivery_check.check_delivery(str(mp4), _manifest(tmp_path))
    assert result["ok"], result
    assert {k: v["status"] for k, v in result["items"].items()} == dict.fromkeys(
        ["picture", "sound_sync", "captions", "sfx", "music"], "pass")


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_delivery_check_catches_wrong_ratio_and_missing_audio(tmp_path):
    mp4 = tmp_path / "wide_silent.mp4"
    _make_mp4(mp4, 640, 360, audio=False)
    items = delivery_check.check_delivery(str(mp4), _manifest(tmp_path, ratio="9:16"))["items"]
    assert items["picture"]["status"] == "fail"
    assert items["sound_sync"]["status"] == "fail"


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_delivery_check_flags_fallback_mix(tmp_path):
    mp4 = tmp_path / "fb.mp4"
    _make_mp4(mp4, 360, 640)
    report = dict(GOOD_REPORT, renderer="fallback_merge", captions_burned=False, music_path=None, sfx_mixed=0)
    result = delivery_check.check_delivery(str(mp4), _manifest(tmp_path, report=report))
    assert not result["ok"]
    for key in ("captions", "sfx", "music"):
        assert result["items"][key]["status"] == "fail"


def test_caption_check_needs_coverage_and_full_length(tmp_path):
    ass = tmp_path / "c.ass"
    _ass(ass, [("0:00:00.00", "0:00:01.00", "Hello")])
    narration = "Hello there general archive keeper of secrets"
    assert delivery_check.check_captions(str(ass), narration, 1.0, True)["status"] == "fail"
    _ass(ass, [("0:00:00.00", "0:00:02.00", narration)])
    assert delivery_check.check_captions(str(ass), narration, 10.0, True)["status"] == "fail"
    assert delivery_check.check_captions(str(ass), narration, 3.0, True)["status"] == "pass"
    assert delivery_check.check_captions(str(tmp_path / "none.ass"), narration, 3.0, True)["status"] == "fail"


def test_sfx_check_reports_missing_files():
    report = dict(GOOD_REPORT, sfx_planned=3, sfx_mixed=2, sfx_missing_files=["thud.wav"])
    item = delivery_check.check_sfx(report)
    assert item["status"] == "fail" and "thud.wav" in item["detail"]
    assert delivery_check.check_sfx(None)["status"] == "not_checked"
