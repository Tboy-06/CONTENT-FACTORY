"""
Delivery check: is everything the video promised actually in the encoded MP4?

An encode that "succeeds" can still ship without captions, music or sound effects
(for example when the master mix fails and the fallback merge keeps only picture and
narration). This module inspects the real output file plus the render report the
assembler records, and reports each component as pass / fail / not_checked.

Blocking ffprobe/ffmpeg calls: call check_delivery through asyncio.to_thread from async code.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any, Dict, List, Optional

_NO_WIN = 0x08000000 if os.name == "nt" else 0

MAX_AV_DRIFT_SEC = 0.5
MIN_CAPTION_COVERAGE = 0.90
CAPTION_END_SLACK_SEC = 2.0
SILENCE_DB = -60.0

_ASS_TAG = re.compile(r"\{[^}]*\}")
_WORD = re.compile(r"[a-z0-9']+")


def _item(status: str, detail: str) -> Dict[str, str]:
    return {"status": status, "detail": detail}


def probe_media(video_path: str) -> Dict[str, Any]:
    """Stream types, sizes and durations of a media file via ffprobe ({} on failure)."""
    try:
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration:stream=codec_type,width,height,duration",
                "-of", "json", video_path,
            ],
            capture_output=True, text=True, timeout=30, creationflags=_NO_WIN,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if res.returncode != 0:
        return {}
    try:
        info = json.loads(res.stdout or "{}")
    except ValueError:
        return {}
    streams = info.get("streams") or []
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)

    def _dur(st: Optional[Dict[str, Any]]) -> Optional[float]:
        try:
            return float(st["duration"]) if st and st.get("duration") not in (None, "N/A") else None
        except (TypeError, ValueError):
            return None

    try:
        fmt_dur = float((info.get("format") or {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        fmt_dur = 0.0
    return {
        "has_video": video is not None,
        "has_audio": audio is not None,
        "width": int(video.get("width") or 0) if video else 0,
        "height": int(video.get("height") or 0) if video else 0,
        "video_duration": _dur(video) or fmt_dur,
        "audio_duration": _dur(audio) or (fmt_dur if audio else None),
        "duration": fmt_dur,
    }


def max_volume_db(video_path: str) -> Optional[float]:
    """Peak level of the audio track in dB, or None if it can't be measured."""
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-nostats", "-i", video_path, "-vn", "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True, timeout=60, creationflags=_NO_WIN,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.findall(r"max_volume:\s*(-?[0-9.]+|-inf)\s*dB", res.stderr or "")
    if not m:
        return None
    return float("-inf") if m[-1] == "-inf" else float(m[-1])


def _ass_time(t: str) -> float:
    h, m, sec = t.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + float(sec)


def read_ass_cues(ass_path: str) -> List[Dict[str, Any]]:
    """Dialogue events of an .ass file as [{start, end, text}] with style tags removed."""
    cues: List[Dict[str, Any]] = []
    with open(ass_path, "r", encoding="utf-8-sig", errors="ignore") as f:
        for line in f:
            if not line.startswith("Dialogue:"):
                continue
            parts = line[len("Dialogue:"):].split(",", 9)
            if len(parts) < 10:
                continue
            try:
                start, end = _ass_time(parts[1]), _ass_time(parts[2])
            except ValueError:
                continue
            text = _ASS_TAG.sub("", parts[9]).replace("\\N", " ").replace("\\n", " ").strip()
            if text:
                cues.append({"start": start, "end": end, "text": text})
    return cues


def _words(text: str) -> List[str]:
    return _WORD.findall((text or "").lower().replace("’", "'"))


def narration_text(manifest: Dict[str, Any]) -> str:
    return " ".join(str(s.get("text", "")) for s in (manifest.get("sentences") or []) if isinstance(s, dict))


def check_picture(probe: Dict[str, Any], aspect_ratio: str) -> Dict[str, str]:
    if not probe.get("has_video"):
        return _item("fail", "No video stream in the file")
    w, h = probe.get("width") or 0, probe.get("height") or 0
    want_portrait = aspect_ratio != "16:9"
    if (h > w) != want_portrait:
        return _item("fail", f"Frame is {w}x{h}, but the job is {aspect_ratio}")
    return _item("pass", f"{w}x{h}, matches {aspect_ratio}")


def check_sound_sync(probe: Dict[str, Any], narration_sec: Optional[float]) -> Dict[str, str]:
    if not probe.get("has_audio"):
        return _item("fail", "No audio stream in the file")
    v, a = probe.get("video_duration") or 0.0, probe.get("audio_duration") or 0.0
    if abs(v - a) > MAX_AV_DRIFT_SEC:
        return _item("fail", f"Picture is {v:.1f}s but sound is {a:.1f}s")
    if narration_sec and v < narration_sec - MAX_AV_DRIFT_SEC:
        return _item("fail", f"Video is {v:.1f}s but the narration is {narration_sec:.1f}s, so the ending is cut off")
    return _item("pass", f"Picture and sound both {v:.1f}s")


def check_captions(
    ass_path: Optional[str],
    narration: str,
    duration_sec: Optional[float],
    burned: Optional[bool],
) -> Dict[str, str]:
    if burned is False:
        return _item("fail", "Captions were not burned into the video")
    if not ass_path or not os.path.isfile(ass_path):
        return _item("fail", "Caption file is missing")
    cues = read_ass_cues(ass_path)
    if not cues:
        return _item("fail", "Caption file has no lines")
    spoken = _words(narration)
    if spoken:
        shown = set(_words(" ".join(c["text"] for c in cues)))
        coverage = sum(1 for w in spoken if w in shown) / len(spoken)
        if coverage < MIN_CAPTION_COVERAGE:
            return _item("fail", f"Captions show only {coverage:.0%} of the spoken words")
    last_end = max(c["end"] for c in cues)
    if duration_sec and last_end < duration_sec - CAPTION_END_SLACK_SEC:
        return _item("fail", f"Captions stop at {last_end:.1f}s but the narration runs to {duration_sec:.1f}s")
    if burned is None:
        return _item("not_checked", f"{len(cues)} caption lines found; not known whether they were burned in")
    return _item("pass", f"{len(cues)} caption lines, burned in")


def check_sfx(report: Optional[Dict[str, Any]]) -> Dict[str, str]:
    if not report:
        return _item("not_checked", "No render report for this video")
    planned, mixed = int(report.get("sfx_planned") or 0), int(report.get("sfx_mixed") or 0)
    missing = list(report.get("sfx_missing_files") or [])
    if planned == 0:
        return _item("pass", "No sound effects were planned")
    if mixed == 0:
        why = f" (missing files: {', '.join(missing)})" if missing else ""
        return _item("fail", f"{planned} sound effects were planned but none were mixed in{why}")
    if missing:
        return _item("fail", f"{mixed} of {planned} sound effects mixed; missing files: {', '.join(missing)}")
    return _item("pass", f"{mixed} sound effects mixed in")


def check_music(report: Optional[Dict[str, Any]], peak_db: Optional[float]) -> Dict[str, str]:
    if not report:
        return _item("not_checked", "No render report for this video")
    if report.get("renderer") != "pass2":
        return _item("fail", "The master mix failed, so the backup render shipped without music")
    music = report.get("music_path")
    if not music:
        return _item("fail", "No background music track was found in assets/bgm or assets/music")
    if peak_db is not None and peak_db <= SILENCE_DB:
        return _item("fail", "The audio track is silent")
    return _item("pass", f"Mixed with {os.path.basename(str(music))}")


def check_delivery(video_path: str, manifest: Dict[str, Any]) -> Dict[str, Any]:
    """
    Checks the encoded MP4 against what the job planned. Returns
    {"ok": bool, "items": {picture, sound_sync, captions, sfx, music}}, each item
    {"status": "pass"|"fail"|"not_checked", "detail": str}.
    """
    if not video_path or not os.path.isfile(video_path):
        items = {k: _item("fail", "Video file is missing") for k in ("picture", "sound_sync", "captions", "sfx", "music")}
        return {"ok": False, "file": video_path, "items": items}

    probe = probe_media(video_path)
    report = manifest.get("render_report") if isinstance(manifest.get("render_report"), dict) else None
    try:
        narration_sec = float(manifest.get("actual_duration")) if manifest.get("actual_duration") else None
    except (TypeError, ValueError):
        narration_sec = None

    items = {
        "picture": check_picture(probe, str(manifest.get("aspect_ratio") or "9:16")),
        "sound_sync": check_sound_sync(probe, narration_sec),
        "captions": check_captions(
            manifest.get("captions_ass_path"),
            narration_text(manifest),
            narration_sec,
            report.get("captions_burned") if report else None,
        ),
        "sfx": check_sfx(report),
        "music": check_music(report, max_volume_db(video_path) if probe.get("has_audio") else None),
    }
    return {
        "ok": all(i["status"] != "fail" for i in items.values()),
        "file": video_path,
        "items": items,
    }
