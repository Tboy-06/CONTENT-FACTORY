"""
Preview approval lock.

A 20-second sample is the thing the user actually watches and approves. The full
render must be built from exactly that approved plan (same script, beats, style and
ratio), and it must refuse to start if the sample changed after the user looked at it
(re-rolled visuals, regenerated audio, a new upload, a re-render in another tab).

The fingerprint covers the planned script/beats plus the bytes of the sample MP4 and
its narration, so any change to what is on screen or what is heard invalidates it.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
from typing import Any, Dict, List, Optional

from backend.engine.assembler import get_job_scratch_dir

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUTPUT_DIR = os.path.join(REPO_ROOT, "output")

# Beat fields that change what the viewer sees or hears. Bookkeeping fields written
# during rendering (render_hash, cache paths) are left out on purpose.
_BEAT_KEYS = (
    "id", "type", "template", "headline", "highlight", "text", "prompt", "visual_prompt",
    "broll_query", "grade", "camera_movement", "duration", "sfx", "custom_media",
    "custom_media_path", "aspect_ratio", "is_climax_entry", "audio_cut_before_sec",
)
_PLAN_KEYS = ("unified_style", "genre", "aspect_ratio")
# Keys produced by rendering the sample; a new full render must produce its own.
_RENDER_OUTPUT_KEYS = (
    "is_preview_sample", "preview_max_seconds", "preview_cut_beat_id", "voice_master_path",
    "captions_ass_path", "actual_duration", "qa_report", "delivery_check", "render_report",
    "_qa_self_heal_attempted", "publishing_kit", "words", "word_timings",
)


def _file_sha256(path: str) -> Optional[str]:
    if not path or not os.path.isfile(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _beat_view(beat: Dict[str, Any]) -> Dict[str, Any]:
    return {k: beat.get(k) for k in _BEAT_KEYS if k in beat}


def _sentences_view(sentences: Any) -> List[Dict[str, Any]]:
    out = []
    for s in sentences or []:
        if not isinstance(s, dict):
            continue
        out.append({
            "text": s.get("text", ""),
            "beats": [_beat_view(b) for b in (s.get("beats") or []) if isinstance(b, dict)],
        })
    return out


def preview_video_path(job_id: int) -> str:
    return os.path.join(OUTPUT_DIR, f"instant_{job_id}.mp4")


def load_job_manifest(job_id: int) -> Optional[Dict[str, Any]]:
    path = os.path.join(get_job_scratch_dir(job_id), "manifest.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def compute_preview_fingerprint(job_id: int) -> Optional[str]:
    """
    Fingerprint of the sample as it exists on disk right now, or None when there is
    no finished sample to approve (no manifest, not a sample, or the MP4 is missing).
    """
    manifest = load_job_manifest(job_id)
    if not manifest or not manifest.get("is_preview_sample"):
        return None
    video_sha = _file_sha256(preview_video_path(job_id))
    if not video_sha:
        return None
    voice_path = manifest.get("voice_master_path") or os.path.join(get_job_scratch_dir(job_id), "voice_master.mp3")
    payload = {
        "plan": {k: manifest.get(k) for k in _PLAN_KEYS},
        "sample_sentences": _sentences_view(manifest.get("sentences")),
        "full_sentences": _sentences_view(manifest.get("full_planned_sentences") or manifest.get("sentences")),
        "video_sha256": video_sha,
        "voice_sha256": _file_sha256(voice_path),
    }
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def build_approved_full_plan(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """
    Turn an approved sample manifest back into the complete planned film: the same
    script and beats the user approved, without the sample's rendered outputs.
    """
    full = copy.deepcopy(manifest)
    sentences = copy.deepcopy(manifest.get("full_planned_sentences") or manifest.get("sentences") or [])

    # Older samples shared beat objects between the trimmed and full plans, so the
    # sample's cut point was also flagged as a climax inside the full plan. Drop that
    # flag when another climax exists later in the film.
    cut_id = manifest.get("preview_cut_beat_id")
    if not cut_id:
        trimmed = manifest.get("sentences") or []
        last_beats = (trimmed[-1].get("beats") or []) if trimmed else []
        cut_id = last_beats[-1].get("id") if last_beats else None
    flat = [b for s in sentences for b in (s.get("beats") or [])]
    climaxes = [b for b in flat if b.get("is_climax_entry")]
    if cut_id and len(climaxes) > 1:
        for b in flat:
            if b.get("id") == cut_id:
                b.pop("is_climax_entry", None)
                b.pop("audio_cut_before_sec", None)

    for key in _RENDER_OUTPUT_KEYS:
        full.pop(key, None)
    full.pop("full_planned_sentences", None)
    full["sentences"] = sentences
    full["beats"] = [b for s in sentences for b in (s.get("beats") or [])]
    full["built_from_approved_preview"] = True
    return full


def discard_sample_audio(job_id: int) -> None:
    """
    Remove the sample's 20-second narration and captions so a power-cut resume of the
    full render cannot mistake them for the full film's finished audio.
    """
    job_dir = get_job_scratch_dir(job_id)
    for name in ("voice_master.mp3", "captions.ass"):
        path = os.path.join(job_dir, name)
        if os.path.isfile(path):
            os.remove(path)
