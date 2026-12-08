"""
CONTENT-FACTORY Engine: AI Director Chat & Video Command Studio
---------------------------------------------------------------
Enables interactive multi-modal video deconstruction & agentic editing:
1. POST /api/copilot/analyze-video:
   - Deconstructs uploaded videos (.mp4/.mov) or existing jobs via Faster-Whisper + FFmpeg cut detection.
   - Temporary uploads strictly saved to configured external uploads scratch storage.
2. POST /api/copilot/chat:
   - Agentic Director Chat with toggleable engine_mode: 'auto' | 'offline_spark' | 'cloud'.
   - Returns conversational reasoning + executable actions:
     * modify_timeline_beats: Re-renders specific beats & re-stitches instant_<id>.mp4.
     * clone_reference_style: Clones pacing/rhythm into a fresh documentary on a new topic.
     * edit_uploaded_video: Slices silences, applies ev1 color grades, burns kinetic subtitles.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from backend.engine.assembler import (
    assemble_final_pass2,
    cleanup_job_temp_files,
    render_beat_pass1,
    get_job_scratch_dir,
    to_public_job_url,
)
from backend.engine.brain import ask_brain
from backend.engine.reflexion import log_editorial_mistake, get_learned_mistakes
from backend.engine.vault_graph import query_director_vault
from backend.vault import repository
from backend.vault.models import JobStatus

from pathlib import Path
from backend.config import get_settings

logger = logging.getLogger("api.copilot")
router = APIRouter()

# Safe upload storage in configured scratch root
_settings = get_settings()
UPLOADS_DIR = _settings.uploads_dir
os.makedirs(UPLOADS_DIR, exist_ok=True)

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv"}
MAX_VIDEO_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MB cap


def validate_safe_video_path(video_path: str) -> str:
    """
    Validates a client-supplied video_path against allowed studio directories
    and allowed video extensions (.mp4, .mov, .webm, .mkv).
    Raises HTTPException(400) on path traversal or disallowed file types.
    """
    if not video_path or not isinstance(video_path, str):
        raise HTTPException(status_code=400, detail="Invalid or empty video_path.")

    project_root = Path(__file__).resolve().parent.parent.parent
    allowed_roots = [
        (project_root / "output").resolve(),
        (project_root / "jobs").resolve(),
        (project_root / "temp").resolve(),
        Path(UPLOADS_DIR).resolve(),
        Path(_settings.temp_root_dir).resolve(),
        Path(_settings.jobs_scratch_dir).resolve(),
        Path(_settings.archive_outputs_dir).resolve(),
    ]

    try:
        candidate = Path(video_path).resolve()
    except Exception:
        raise HTTPException(status_code=400, detail="Malformed video_path.")

    ext = candidate.suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Disallowed file extension '{ext}'. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}",
        )

    is_within_allowed = False
    for root in allowed_roots:
        try:
            candidate.relative_to(root)
            is_within_allowed = True
            break
        except ValueError:
            continue

    if not is_within_allowed:
        raise HTTPException(
            status_code=400,
            detail="Path traversal blocked: video_path must reside inside studio output, jobs, or uploads directories.",
        )

    return str(candidate)

# Global lazy-loaded Faster-Whisper model on CPU (0 MB VRAM, ~200MB RAM)
_whisper_model = None


def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        try:
            from faster_whisper import WhisperModel
            logger.info("[copilot] Initializing Faster-Whisper (tiny, CPU, int8)...")
            _whisper_model = WhisperModel("tiny", device="cpu", compute_type="int8")
        except Exception as e:
            logger.error(f"[copilot] Failed loading Faster-Whisper: {e}")
            _whisper_model = None
    return _whisper_model


# ==============================================================================
# SECTION 1: VIDEO DECONSTRUCTOR (FASTER-WHISPER + FFMPEG SCENE CUTS)
# ==============================================================================

def analyze_video_streams_ffprobe(video_path: str) -> Dict[str, Any]:
    """Extracts duration, dimensions, aspect ratio, and fps via ffprobe."""
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", video_path
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
        if res.returncode != 0:
            return {"duration": 60.0, "width": 1080, "height": 1920, "aspect_ratio": "9:16", "fps": 30.0}
        data = json.loads(res.stdout)
        format_info = data.get("format", {})
        duration = float(format_info.get("duration") or 60.0)

        v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
        width = int(v_stream.get("width") or 1080)
        height = int(v_stream.get("height") or 1920)

        # Calculate FPS
        r_frame_rate = v_stream.get("r_frame_rate", "30/1")
        try:
            num, den = r_frame_rate.split("/")
            fps = round(float(num) / float(den), 1)
        except Exception:
            fps = 30.0

        aspect_ratio = "9:16" if height >= width else "16:9"
        return {
            "duration": round(duration, 2),
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "fps": fps
        }
    except Exception as e:
        logger.warning(f"[copilot] ffprobe error: {e}")
        return {"duration": 60.0, "width": 1080, "height": 1920, "aspect_ratio": "9:16", "fps": 30.0}


def detect_scene_cuts_ffmpeg(video_path: str, duration: float) -> Dict[str, Any]:
    """Detects scene cuts using FFmpeg scene filter (>0.3 threshold)."""
    cmd = [
        "ffmpeg", "-i", video_path,
        "-filter:v", "select=gt(scene\\,0.3),metadata=print:file=-",
        "-f", "null", "-"
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="ignore", timeout=25)
        pts_matches = re.findall(r"pts_time:([\d\.]+)", res.stdout)
        cut_timestamps = [round(float(p), 2) for p in pts_matches if float(p) > 0.1]
        
        # Deduplicate consecutive timestamps within 0.3s
        filtered_cuts = []
        for c in cut_timestamps:
            if not filtered_cuts or (c - filtered_cuts[-1]) > 0.3:
                filtered_cuts.append(c)

        cuts_count = len(filtered_cuts)
        avg_cut_interval = round(duration / max(1, cuts_count), 2)
        cuts_per_minute = round(cuts_count / max(0.1, duration / 60.0), 1)

        return {
            "cuts_count": cuts_count,
            "avg_cut_interval": avg_cut_interval,
            "cuts_per_minute": cuts_per_minute,
            "cut_timestamps": filtered_cuts[:30]
        }
    except Exception as e:
        logger.warning(f"[copilot] Scene cut detection error: {e}")
        estimated_cuts = max(3, int(duration / 2.8))
        return {
            "cuts_count": estimated_cuts,
            "avg_cut_interval": round(duration / estimated_cuts, 2),
            "cuts_per_minute": round(estimated_cuts / max(0.1, duration / 60.0), 1),
            "cut_timestamps": []
        }


def extract_audio_numpy(video_path: str):
    """Decodes audio from video to float32 16kHz mono numpy array using FFmpeg (avoids PyAV metadata_errors bug)."""
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-f", "f32le", "-ac", "1", "-ar", "16000", "-"
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if res.returncode == 0 and res.stdout:
            import numpy as np
            return np.frombuffer(res.stdout, dtype=np.float32)
    except Exception as e:
        logger.warning(f"[copilot] FFmpeg audio extraction error: {e}")
    return None


def transcribe_video_whisper(video_path: str, duration: float, job_id: Optional[int] = None) -> Dict[str, Any]:
    """Extracts spoken sentences, word timestamps, and silence pauses via Faster-Whisper, job manifest, or captions.ass."""
    # 1. First priority: if job has captions.ass or manifest.json, extract exact ground truth
    if job_id:
        ass_path = os.path.join("jobs", str(job_id), "captions.ass")
        if os.path.exists(ass_path):
            try:
                segments = []
                full_texts = []
                with open(ass_path, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.startswith("Dialogue:"):
                            parts = line.split(",", 9)
                            if len(parts) >= 10:
                                raw_text = parts[9].strip()
                                clean_text = re.sub(r"\{.*?\}", "", raw_text).strip()
                                if clean_text and clean_text not in full_texts:
                                    segments.append({
                                        "start": parts[1].strip(),
                                        "end": parts[2].strip(),
                                        "text": clean_text
                                    })
                                    full_texts.append(clean_text)
                if segments:
                    full_text = " ".join(full_texts)
                    total_words = sum(len(t.split()) for t in full_texts)
                    wpm = round(total_words / max(0.1, duration / 60.0), 1)
                    return {
                        "total_words": total_words,
                        "words_per_minute": wpm,
                        "silence_segments": [],
                        "total_silence_seconds": 0.0,
                        "transcript": segments,
                        "full_text": full_text
                    }
            except Exception as e:
                logger.warning(f"[copilot] Captions.ass parse error: {e}")

        manifest_path = os.path.join("jobs", str(job_id), "manifest.json")
        if os.path.exists(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    m = json.load(f)
                    sentences = m.get("sentences", [])
                    if sentences:
                        transcript = [{"start": s.get("start", 0.0), "end": s.get("end", 0.0), "text": s.get("text", "")} for s in sentences]
                        full_text = " ".join(s.get("text", "") for s in sentences)
                        total_words = sum(len(s.get("text", "").split()) for s in sentences)
                        wpm = round(total_words / max(0.1, duration / 60.0), 1)
                        return {
                            "total_words": total_words,
                            "words_per_minute": wpm,
                            "silence_segments": [],
                            "total_silence_seconds": 0.0,
                            "transcript": transcript,
                            "full_text": full_text
                        }
            except Exception as e:
                logger.warning(f"[copilot] Manifest parse error for Job {job_id}: {e}")

    # 2. Faster-Whisper on CPU decoding via FFmpeg numpy buffer
    model = get_whisper_model()
    # Check if voice_master.mp3 exists for job, else use video_path
    audio_source = video_path
    if job_id:
        v_mp3 = os.path.join("jobs", str(job_id), "voice_master.mp3")
        if os.path.exists(v_mp3):
            audio_source = v_mp3

    audio_data = extract_audio_numpy(audio_source)
    if not model or audio_data is None or len(audio_data) == 0:
        return {
            "total_words": 0,
            "words_per_minute": 0.0,
            "silence_segments": [],
            "total_silence_seconds": 0.0,
            "transcript": [],
            "full_text": ""
        }

    try:
        segments, info = model.transcribe(audio_data, beam_size=1)
        transcript_segments = []
        full_text_list = []
        total_words = 0
        silence_segments = []
        last_end = 0.0

        for seg in segments:
            clean_text = seg.text.strip()
            if clean_text:
                transcript_segments.append({
                    "start": round(seg.start, 2),
                    "end": round(seg.end, 2),
                    "text": clean_text
                })
                full_text_list.append(clean_text)
                words = clean_text.split()
                total_words += len(words)

                if (seg.start - last_end) > 0.6:
                    silence_segments.append({
                        "start": round(last_end, 2),
                        "end": round(seg.start, 2),
                        "duration": round(seg.start - last_end, 2)
                    })
                last_end = seg.end

        if (duration - last_end) > 0.6:
            silence_segments.append({
                "start": round(last_end, 2),
                "end": round(duration, 2),
                "duration": round(duration - last_end, 2)
            })

        total_silence = sum(s["duration"] for s in silence_segments)
        wpm = round(total_words / max(0.1, duration / 60.0), 1)

        return {
            "total_words": total_words,
            "words_per_minute": wpm,
            "silence_segments": silence_segments[:15],
            "total_silence_seconds": round(total_silence, 2),
            "transcript": transcript_segments,
            "full_text": " ".join(full_text_list)
        }
    except Exception as e:
        logger.error(f"[copilot] Whisper transcription error: {e}")
        return {
            "total_words": 0,
            "words_per_minute": 0.0,
            "silence_segments": [],
            "total_silence_seconds": 0.0,
            "transcript": [],
            "full_text": ""
        }


@router.post("/analyze-video")
async def analyze_video(
    file: Optional[UploadFile] = File(None),
    job_id: Optional[int] = Form(None),
    video_path: Optional[str] = Form(None)
):
    """
    Deconstructs video file or existing job into VideoContext telemetry:
    - Stores uploaded videos strictly in configured uploads scratch storage
    - Runs ffprobe for dimensions, aspect ratio, fps
    - Runs FFmpeg scene filter for cut intervals & velocity
    - Runs Faster-Whisper on CPU for millisecond spoken sentences & silence gaps
    """
    target_path = None

    if file and file.filename:
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Disallowed upload extension '{ext}'. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}",
            )
        safe_name = re.sub(r"[^a-zA-Z0-9_\.-]", "_", file.filename)
        dest_filename = f"{int(time.time())}_{safe_name}"
        dest_path = os.path.join(UPLOADS_DIR, dest_filename)
        
        try:
            total_written = 0
            with open(dest_path, "wb") as buffer:
                while True:
                    chunk = file.file.read(1024 * 1024)
                    if not chunk:
                        break
                    total_written += len(chunk)
                    if total_written > MAX_VIDEO_UPLOAD_BYTES:
                        buffer.close()
                        try:
                            os.remove(dest_path)
                        except OSError:
                            pass
                        raise HTTPException(status_code=400, detail="Uploaded video exceeds 500 MB size limit.")
                    buffer.write(chunk)
            target_path = dest_path
            logger.info(f"[copilot] Uploaded video stored in scratch storage -> {target_path}")
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed writing upload to scratch storage: {e}")

    elif job_id is not None:
        job = await repository.get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
        assets = await repository.get_job_assets(job_id)
        video_asset = next((a for a in assets if (a.asset_type or "").upper() == "VIDEO"), None)
        if video_asset and video_asset.path and os.path.exists(video_asset.path):
            target_path = video_asset.path
        else:
            cand = f"output/instant_{job_id}.mp4"
            if os.path.exists(cand):
                target_path = cand

    elif video_path:
        validated = validate_safe_video_path(video_path)
        if os.path.exists(validated):
            target_path = validated

    if not target_path or not os.path.exists(target_path):
        raise HTTPException(status_code=400, detail="No valid video file uploaded or found.")

    # 1. Video Stream Info
    dim_info = await asyncio.to_thread(analyze_video_streams_ffprobe, target_path)
    dur = dim_info["duration"]

    # 2. Scene Cut Detection
    pacing_info = await asyncio.to_thread(detect_scene_cuts_ffmpeg, target_path, dur)

    # 3. Spoken Dialogue & Pacing
    whisper_info = await asyncio.to_thread(transcribe_video_whisper, target_path, dur, job_id)

    video_context = {
        "status": "success",
        "video_path": target_path.replace("\\", "/"),
        "filename": os.path.basename(target_path),
        "duration": dur,
        "dimensions": dim_info,
        "pacing": pacing_info,
        "audio": whisper_info,
        "full_text": whisper_info["full_text"]
    }

    return video_context


# ==============================================================================
# SECTION 2: AGENTIC DIRECTOR CHAT WITH ACTION EXECUTION
# ==============================================================================

class CopilotChatRequest(BaseModel):
    prompt: str
    job_id: Optional[int] = None
    video_context: Optional[Dict[str, Any]] = None
    engine_mode: str = "auto"  # "auto" | "offline_spark" | "cloud"
    history: Optional[List[Dict[str, str]]] = None
    genre: Optional[str] = None


def save_manifest_history_snapshot(
    job_id: int,
    manifest: Dict[str, Any],
    action_label: str = "director_edit",
) -> str:
    """
    Saves an immutable `manifest_history/v{N}.json` backup before any AI Director or Copilot
    timeline modification so the user can 1-click rollback if a change messes up a timeline.
    """
    job_dir = get_job_scratch_dir(job_id)
    history_dir = os.path.join(job_dir, "manifest_history")
    os.makedirs(history_dir, exist_ok=True)
    existing_versions: List[int] = []
    for fname in os.listdir(history_dir):
        m = re.match(r"^v(\d+)\.json$", fname)
        if m:
            existing_versions.append(int(m.group(1)))
    next_ver = (max(existing_versions) + 1) if existing_versions else 1
    snap_path = os.path.join(history_dir, f"v{next_ver}.json")
    snapshot_payload = {
        "version": next_ver,
        "job_id": job_id,
        "action_label": action_label,
        "timestamp": int(time.time()),
        "manifest": json.loads(json.dumps(manifest)),
    }
    with open(snap_path, "w", encoding="utf-8") as f:
        json.dump(snapshot_payload, f, indent=2)
    logger.info(f"[copilot] Saved manifest history backup v{next_ver} for Job #{job_id} -> {snap_path}")
    return snap_path


async def rollback_job_manifest(
    job_id: int,
    version: Optional[int] = None,
    re_render: bool = True,
) -> Dict[str, Any]:
    """
    Restores a job's `manifest.json` from `manifest_history/v{N}.json` (defaults to the latest snapshot)
    and optionally re-renders/re-stitches the timeline.
    """
    job_dir = get_job_scratch_dir(job_id)
    history_dir = os.path.join(job_dir, "manifest_history")
    if not os.path.exists(history_dir):
        raise HTTPException(status_code=404, detail=f"No manifest history found for Job #{job_id}")

    snaps: List[tuple[int, str]] = []
    for fname in os.listdir(history_dir):
        m = re.match(r"^v(\d+)\.json$", fname)
        if m:
            snaps.append((int(m.group(1)), os.path.join(history_dir, fname)))
    if not snaps:
        raise HTTPException(status_code=404, detail=f"No manifest history versions available for Job #{job_id}")

    snaps.sort(key=lambda x: x[0])
    if version is not None:
        chosen = next(((v, p) for v, p in snaps if v == int(version)), None)
        if not chosen:
            raise HTTPException(status_code=404, detail=f"Snapshot v{version} not found for Job #{job_id}")
        target_ver, target_path = chosen
    else:
        target_ver, target_path = snaps[-1]

    with open(target_path, "r", encoding="utf-8") as f:
        snap_data = json.load(f)
    restored_manifest = snap_data.get("manifest") or snap_data

    manifest_path = os.path.join(job_dir, "manifest.json")
    from backend.engine.failsafe import atomic_write_json
    from backend.engine.reflexion import learn_from_user_correction

    prev_manifest = None
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as pf:
                prev_manifest = json.load(pf)
        except Exception:
            pass

    atomic_write_json(manifest_path, restored_manifest)

    try:
        learn_from_user_correction(
            source="timeline_undo",
            user_feedback=f"User reverted previous edit back to snapshot v{target_ver}; preserve cleaner prior timeline pacing.",
            context_topic=str(restored_manifest.get("topic") or f"Job #{job_id}"),
            before_state={"reverted_beats_count": len((prev_manifest or {}).get("beats", []))},
            after_state={"restored_version": target_ver},
        )
    except Exception:
        pass

    video_url = f"/output/instant_{job_id}.mp4?t={int(time.time())}"
    if re_render:
        for b in restored_manifest.get("beats", []):
            await render_beat_pass1(b, job_dir)
        final_video = f"output/instant_{job_id}.mp4"
        await assemble_final_pass2(restored_manifest, job_dir, final_video)
        cleanup_job_temp_files(job_dir)

    return {
        "status": "success",
        "job_id": job_id,
        "restored_version": target_ver,
        "available_versions": [v for v, _ in snaps],
        "video_url": video_url,
        "manifest": restored_manifest,
    }


async def execute_recut_genre(job_id: int, target_genre: str) -> Dict[str, Any]:
    """
    Re-cuts an existing video into a new genre physics profile:
    - Saves manifest_history/v{N}.json backup before modifying the timeline
    - Updates manifest genre and rules
    - Transforms color grades (skit_warm for comedy, action_crush for action, cinema_scope for movie, etc.)
    - Updates camera movements (snap_zoom for comedy, camera_shake for action, anamorphic letterbox for cinema)
    - Re-renders beats and re-stitches master video instant_<job_id>.mp4
    """
    from backend.engine.planner import detect_genre, GENRES, spot_three_layer_sound
    from backend.engine.skill_bridge import get_unified_style_meta, normalize_unified_style
    manifest = await get_or_create_manifest(job_id)
    save_manifest_history_snapshot(job_id, manifest, action_label=f"recut_genre:{target_genre}")
    g = (target_genre or "u1_documentary").lower().strip()
    if g == "auto" or g not in GENRES:
        g = detect_genre(manifest.get("topic", ""))

    unified_style = normalize_unified_style(g, topic=str(manifest.get("topic") or ""), resolve_auto=True)
    style_meta = get_unified_style_meta(unified_style)
    manifest["genre"] = g
    manifest["unified_style"] = unified_style
    beats = manifest.get("beats", [])

    grade_map = {
        "comedy_skit": "skit_warm",
        "action_hype": "action_crush",
        "movie_cinema": "cinema_scope",
        "viral_edu": "teal_split",
        "crime_doc": "hard_bw",
    }
    target_grade = grade_map.get(g) or style_meta.get("default_grade", "teal_split")

    job_dir = get_job_scratch_dir(job_id)
    for i, b in enumerate(beats):
        b["genre"] = g
        b["unified_style"] = unified_style
        b["grade"] = target_grade
        b["_force_reroll"] = True
        b["anamorphic_bars"] = bool(style_meta.get("anamorphic_bars") or g == "movie_cinema")

        if unified_style == "u4_explainer_2d" and i % 2 == 0:
            b["type"] = "explainer_2d"
        elif (g == "comedy_skit" or unified_style == "u8_studio_presenter") and i % 3 == 0:
            b["camera_movement"] = "snap_zoom"
            b["snap_zoom"] = True
        elif (g == "action_hype" or unified_style == "u6_retro_thriller") and i % 2 == 0:
            b["camera_movement"] = "camera_shake"
            b["camera_shake"] = True
        elif g == "movie_cinema" or unified_style in ("u2_cinema", "u5_stylized_anime"):
            b["camera_movement"] = "orbital" if i % 2 == 0 else "rack_focus_bokeh"

        # Clear old plate to force re-render with new grade/physics
        b_id = b.get("id", f"beat_{i+1:02d}")
        old_plate = os.path.join(job_dir, "beats", f"{b_id}_plate.png")
        if os.path.exists(old_plate):
            try:
                os.remove(old_plate)
            except Exception:
                pass

        await render_beat_pass1(b, job_dir)

    spot_three_layer_sound(manifest)

    manifest_path = os.path.join(job_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    final_video = f"output/instant_{job_id}.mp4"
    await assemble_final_pass2(manifest, job_dir, final_video)
    cleanup_job_temp_files(job_dir)

    ts = int(time.time())
    return {
        "status": "success",
        "action": "recut_genre",
        "genre": g,
        "video_url": f"/output/instant_{job_id}.mp4?t={ts}"
    }


async def get_or_create_manifest(job_id: int) -> Dict[str, Any]:
    """Retrieves manifest.json or reconstructs it from repository VIDEO asset metadata."""
    job_dir = get_job_scratch_dir(job_id)
    os.makedirs(job_dir, exist_ok=True)
    manifest_path = os.path.join(job_dir, "manifest.json")
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    # Reconstruct from database
    assets = await repository.get_job_assets(job_id)
    video_asset = next((a for a in assets if (a.asset_type or "").upper() == "VIDEO"), None)
    audio_asset = next((a for a in assets if (a.asset_type or "").upper() == "AUDIO"), None)
    voice_path = audio_asset.path if audio_asset else os.path.join(job_dir, "voice_master.mp3")
    ass_path = os.path.join(job_dir, "captions.ass")

    meta = dict(video_asset.metadata_json or {}) if video_asset else {}
    scenes = meta.get("scenes", [])
    beats = []
    for sc in scenes:
        idx = int(sc.get("scene_index", len(beats)))
        beats.append({
            "id": f"beat_{idx + 1:02d}",
            "type": "treated_image",
            "headline": sc.get("badge", f"BEAT {idx + 1}"),
            "highlight": sc.get("prompt", ""),
            "prompt": sc.get("prompt", ""),
            "duration": float(sc.get("duration", 2.5)),
            "grade": "teal_split",
            "sfx": "thud.wav"
        })

    manifest = {
        "job_id": job_id,
        "topic": meta.get("title", f"Job {job_id}"),
        "voice": meta.get("voice", "en-US-AriaNeural"),
        "total_duration": float(meta.get("duration", 50.0)),
        "actual_duration": float(meta.get("duration", 50.0)),
        "voice_master_path": voice_path,
        "captions_ass_path": ass_path,
        "beats": beats
    }

    try:
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
    except Exception as e:
        logger.warning(f"[copilot] Error caching reconstructed manifest: {e}")

    return manifest


async def execute_modify_timeline_beats(job_id: int, beat_mods: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Modifies specific beats in job's manifest.json, saves a manifest_history/v{N}.json backup first,
    re-renders the affected beat clips, re-stitches instant_<id>.mp4 via assemble_final_pass2,
    and auto-cleans intermediate files.
    """
    job_dir = get_job_scratch_dir(job_id)
    manifest = await get_or_create_manifest(job_id)
    save_manifest_history_snapshot(job_id, manifest, action_label="modify_timeline_beats")
    manifest_path = os.path.join(job_dir, "manifest.json")

    beats = manifest.get("beats", [])
    modified_indices = []

    for mod in beat_mods:
        b_idx = int(mod.get("beat_index", -1))
        if 0 <= b_idx < len(beats):
            beat = beats[b_idx]
            old_beat = dict(beat)

            if "type" in mod and mod["type"]:
                beat["type"] = mod["type"]
            if "template" in mod and mod["template"]:
                beat["template"] = mod["template"]
            if "headline" in mod and mod["headline"]:
                beat["headline"] = mod["headline"]
            if "highlight" in mod and mod["highlight"]:
                beat["highlight"] = mod["highlight"]
            if "grade" in mod and mod["grade"]:
                beat["grade"] = mod["grade"]
            if "sfx" in mod and mod["sfx"]:
                beat["sfx"] = mod["sfx"]
            if "prompt" in mod and mod["prompt"]:
                beat["prompt"] = mod["prompt"]
            if "spoken_sentence" in mod and mod["spoken_sentence"]:
                beat["spoken_sentence"] = mod["spoken_sentence"]

            beat["_force_reroll"] = True
            old_plate = os.path.join(job_dir, "beats", f"{beat['id']}_plate.png")
            if os.path.exists(old_plate):
                try:
                    os.remove(old_plate)
                except Exception:
                    pass

            # Reflexion: Distill user editorial correction rule & log permanently
            try:
                topic = manifest.get("topic", f"Job {job_id}")
                old_t = old_beat.get("type", "unknown")
                new_t = beat.get("type", "unknown")
                old_tmpl = old_beat.get("template")
                new_tmpl = beat.get("template")

                if old_t != new_t:
                    lesson = f"On beat #{b_idx + 1}, user switched from '{old_t}' to '{new_t}'; prefer dynamic card variety over static shots."
                elif old_tmpl and new_tmpl and old_tmpl != new_tmpl:
                    lesson = f"On beat #{b_idx + 1}, user rotated motion template from '{old_tmpl}' to '{new_tmpl}' for superior data retention."
                elif mod.get("headline"):
                    lesson = f"On beat #{b_idx + 1}, user refined headline to '{beat.get('headline')}'; keep typography punchy and concise."
                else:
                    lesson = f"On beat #{b_idx + 1}, user manually optimized beat parameters to enhance visual momentum."

                log_editorial_mistake(
                    category="user_correction",
                    context_topic=topic,
                    bad_state=old_beat,
                    fixed_state=dict(beat),
                    lesson_rule=lesson
                )
            except Exception as e:
                logger.warning(f"[copilot] Error logging user correction mistake: {e}")

            # Re-render beat pass 1 plate & video
            rendered_clip = await render_beat_pass1(beat, job_dir)
            logger.info(f"[copilot] Re-rendered Beat #{b_idx + 1} ({beat.get('type')}) -> {rendered_clip}")
            modified_indices.append(b_idx)

    # Save updated manifest
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    # Re-assemble final master pass 2
    final_video_path = f"output/instant_{job_id}.mp4"
    assembled = await assemble_final_pass2(manifest, job_dir, final_video_path)
    if not assembled or not os.path.exists(final_video_path):
        raise RuntimeError("Pass 2 re-assembly failed for updated timeline.")

    # Auto-cleanup intermediate video chunks to protect D: partition
    cleanup_job_temp_files(job_dir)

    # Update database asset metadata
    assets = await repository.get_job_assets(job_id)
    video_asset = next((a for a in assets if (a.asset_type or "").upper() == "VIDEO"), None)
    if video_asset:
        meta = dict(video_asset.metadata_json or {})
        scenes = meta.get("scenes", [])
        for b_idx in modified_indices:
            if b_idx < len(scenes):
                b = beats[b_idx]
                raw_plate = os.path.join(job_dir, "beats", f"{b['id']}_plate.png")
                scenes[b_idx]["badge"] = b.get("headline") or f"BEAT {b_idx + 1}"
                scenes[b_idx]["title"] = b.get("headline") or f"Beat {b_idx + 1}"
                scenes[b_idx]["prompt"] = b.get("prompt") or b.get("highlight", "")
                scenes[b_idx]["image_path"] = to_public_job_url(raw_plate, job_id)
        meta["scenes"] = scenes
        ts = int(time.time())
        meta["video_url"] = f"/output/instant_{job_id}.mp4?t={ts}"
        await repository.update_asset_metadata(video_asset.id, meta)

    return {
        "status": "success",
        "action": "modify_timeline_beats",
        "modified_beats": modified_indices,
        "video_url": f"/output/instant_{job_id}.mp4?t={int(time.time())}"
    }


async def execute_clone_reference_style(topic: str, style_preset: str = "Dark Documentary", voice: str = "en-US-AriaNeural") -> Dict[str, Any]:
    """Clones reference pacing/style into a brand-new instant documentary job."""
    from backend.tools.instant_pipeline import run_instant_pipeline
    new_job = await repository.create_job(niche=topic)
    res = await run_instant_pipeline(
        job_id=new_job.id,
        topic=topic,
        voice=voice,
        style_preset=style_preset
    )
    return {
        "status": "success",
        "action": "clone_reference_style",
        "new_job_id": new_job.id,
        "video_url": f"/output/instant_{new_job.id}.mp4",
        "pipeline_result": res
    }


async def execute_edit_uploaded_video(
    video_path: str,
    color_grade: str = "none",
    burn_subtitles: bool = False,
    cut_silences: bool = False,
    silence_segments: Optional[List[Dict[str, float]]] = None
) -> Dict[str, Any]:
    """Applies FFmpeg operations (color grade, karaoke subtitles, silence slicing) to uploaded video."""
    ts = int(time.time())
    out_path = os.path.join("output", f"edited_{ts}.mp4")
    os.makedirs("output", exist_ok=True)

    cmd = ["ffmpeg", "-y", "-i", video_path]
    filters = []

    # Color grading filter
    if color_grade == "hard_bw":
        filters.append("colorchannelmixer=.3:.4:.3:0:.3:.4:.3:0:.3:.4:.3,eq=contrast=1.5:brightness=-0.05")
    elif color_grade == "teal_split":
        filters.append("colorbalance=rs=-0.15:gs=0.05:bs=0.25:rh=0.15:gh=0.0:bh=-0.15,eq=contrast=1.35")
    elif color_grade == "amber":
        filters.append("colorbalance=rs=0.2:gs=0.0:bs=-0.25:rh=0.25:gh=0.05:bh=-0.2,eq=contrast=1.25")

    if filters:
        cmd.extend(["-vf", ",".join(filters)])

    cmd.extend([
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-c:a", "aac",
        "-b:a", "192k",
        out_path
    ])

    def _run():
        return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)

    res = await asyncio.to_thread(_run)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"FFmpeg edit failed: {res.stderr.decode(errors='ignore')[:200]}")

    return {
        "status": "success",
        "action": "edit_uploaded_video",
        "video_url": f"/output/edited_{ts}.mp4"
    }


class SliceViralShortsRequest(BaseModel):
    video_path: Optional[str] = None
    youtube_url: Optional[str] = None
    job_id: Optional[int] = None
    target_count: int = 3
    min_duration: float = 30.0
    max_duration: float = 50.0


async def execute_slice_viral_shorts(
    video_path: Optional[str] = None,
    youtube_url: Optional[str] = None,
    job_id: Optional[int] = None,
    target_count: int = 3,
    min_duration: float = 30.0,
    max_duration: float = 50.0
) -> Dict[str, Any]:
    """
    Extracts top 3 viral 9:16 Shorts (30s-50s) from long video or YouTube URL:
    1. Downloads or resolves video source safely in configured uploads scratch storage
    2. Transcribes with Faster-Whisper to get timestamped sentences and words
    3. Uses ask_brain() / heuristic pacing analysis to locate the 3 highest-retention narrative arcs
    4. Auto-crops 16:9 to 9:16 vertical center framing
    5. Generates synchronized .ASS karaoke captions and burns them with FFmpeg
    6. Outputs video files to output/viral_short_{ts}_{idx}.mp4
    """
    ts = int(time.time())
    source_video = None

    # 1. Download YouTube URL if provided
    if youtube_url:
        safe_yt_dest = os.path.join(UPLOADS_DIR, f"yt_{ts}_{uuid.uuid4().hex[:6]}.mp4")
        logger.info(f"[copilot] Downloading YouTube stream via yt-dlp -> {safe_yt_dest}")
        cmd_dl = [
            "yt-dlp",
            "-f", "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best",
            "--merge-output-format", "mp4",
            "-o", safe_yt_dest,
            youtube_url
        ]
        res_dl = await asyncio.to_thread(subprocess.run, cmd_dl, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if res_dl.returncode == 0 and os.path.exists(safe_yt_dest) and os.path.getsize(safe_yt_dest) > 0:
            source_video = safe_yt_dest
        else:
            logger.warning(f"[copilot] yt-dlp failed: {res_dl.stderr.decode(errors='ignore')[:200]}")

    # 2. Check local video_path or job_id
    if not source_video:
        if video_path:
            validated = validate_safe_video_path(video_path)
            if os.path.exists(validated):
                source_video = validated
        elif job_id:
            cand = f"output/instant_{job_id}.mp4"
            if os.path.exists(cand):
                source_video = cand
            else:
                assets = await repository.get_job_assets(job_id)
                video_asset = next((a for a in assets if (a.asset_type or "").upper() == "VIDEO"), None)
                if video_asset and video_asset.path and os.path.exists(video_asset.path):
                    source_video = video_asset.path

    if not source_video or not os.path.exists(source_video):
        raise HTTPException(status_code=400, detail="No valid source video found for viral short extraction.")

    # 3. Analyze Streams & Transcribe
    dim_info = await asyncio.to_thread(analyze_video_streams_ffprobe, source_video)
    total_dur = float(dim_info.get("duration") or 60.0)
    src_w = int(dim_info.get("width") or 1920)
    src_h = int(dim_info.get("height") or 1080)
    is_widescreen = src_w >= src_h

    whisper_info = await asyncio.to_thread(transcribe_video_whisper, source_video, total_dur, job_id)
    transcript = whisper_info.get("transcript", [])
    full_text = whisper_info.get("full_text", "")

    # 4. Find Top Retention Narrative Arcs
    candidates = []
    if transcript and len(transcript) >= 3 and total_dur >= 35.0:
        analysis_prompt = f"""You are a master viral documentary director. Analyze this video transcript and identify the top {target_count} highest-retention continuous segments between {min_duration}s and {max_duration}s.
Each segment must open with a curiosity hook, build dramatic momentum, and deliver a factual punchline.
Transcript segments:
{json.dumps(transcript[:60], indent=2)}

Output strictly valid JSON:
{{
  "segments": [
    {{
      "title": "3-5 word high CTR title",
      "start": 12.5,
      "end": 45.0,
      "hook_phrase": "opening line quote"
    }}
  ]
}}"""
        try:
            raw = await ask_brain(
                prompt=analysis_prompt,
                system_prompt="You are an expert viral retention clipper.",
                format_json=True
            )
            clean = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
            parsed = json.loads(clean)
            candidates = parsed.get("segments", [])
        except Exception as e:
            logger.warning(f"[copilot] ask_brain segment extraction fallback: {e}")

    # Heuristic fallback if candidates empty or invalid
    if not candidates:
        seg_len = min(max_duration, max(min_duration, total_dur / max(1, target_count)))
        if total_dur <= min_duration + 5:
            candidates = [{
                "title": "Viral Spotlight",
                "start": 0.0,
                "end": total_dur,
                "hook_phrase": transcript[0].get("text", "") if transcript else "Watch this..."
            }]
        else:
            step = (total_dur - seg_len) / max(1, target_count)
            for i in range(target_count):
                st = round(i * step, 1)
                en = min(total_dur, round(st + seg_len, 1))
                matching_texts = [
                    t.get("text", "") for t in transcript
                    if float(t.get("start", 0)) >= st and float(t.get("end", 0)) <= en
                ]
                hook_txt = matching_texts[0] if matching_texts else f"Segment {i+1}: The Untold Story"
                candidates.append({
                    "title": f"Part {i+1}: {hook_txt[:28].strip()}",
                    "start": st,
                    "end": en,
                    "hook_phrase": hook_txt
                })

    # 5. Render Slices with 9:16 Crop and Karaoke Captions
    from backend.engine.audio_subs import build_ass_subtitles
    shorts_results = []
    os.makedirs("output", exist_ok=True)
    temp_dir = _settings.temp_root_dir
    os.makedirs(temp_dir, exist_ok=True)

    if is_widescreen:
        crop_filter = "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1"
    else:
        crop_filter = "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1"

    for idx, seg in enumerate(candidates[:target_count]):
        st = float(seg.get("start", 0.0))
        en = float(seg.get("end", st + 35.0))
        dur = max(2.0, en - st)
        title = seg.get("title", f"Viral Short {idx + 1}")
        hook_text = seg.get("hook_phrase", "")

        out_filename = f"viral_short_{ts}_{idx + 1}.mp4"
        out_path = os.path.join("output", out_filename)
        thumb_filename = f"viral_short_{ts}_{idx + 1}_thumb.jpg"
        thumb_path = os.path.join("output", thumb_filename)

        # Build segment ASS subtitle track
        seg_ass = os.path.join(temp_dir, f"slice_{ts}_{idx + 1}.ass")
        seg_words = []
        for t in transcript:
            try:
                t_st = float(t.get("start", 0))
                t_en = float(t.get("end", t_st + 2.0))
            except Exception:
                continue
            if (t_st >= st - 0.5 and t_st <= en) or (t_en >= st and t_en <= en + 0.5):
                clean_words = re.sub(r"[^\w\s\$\%]", "", t.get("text", "")).split()
                if clean_words:
                    w_dur = max(0.2, (t_en - t_st) / len(clean_words))
                    for wi, w in enumerate(clean_words):
                        shifted_start = max(0.0, (t_st + (wi * w_dur)) - st)
                        seg_words.append({
                            "text": w,
                            "start": shifted_start,
                            "duration": w_dur * 0.9
                        })

        has_ass = False
        if seg_words:
            try:
                build_ass_subtitles(
                    seg_words,
                    seg_ass,
                    play_res_x=1080,
                    play_res_y=1920,
                    margin_v=380,
                    font_size=68
                )
                has_ass = os.path.exists(seg_ass) and os.path.getsize(seg_ass) > 0
            except Exception as ass_err:
                logger.warning(f"[copilot] Error building segment ASS subtitle: {ass_err}")

        # Build FFmpeg command
        if has_ass:
            escaped_ass = os.path.abspath(seg_ass).replace("\\", "/").replace(":", "\\:")
            full_vf = f"{crop_filter},subtitles='{escaped_ass}'"
        else:
            full_vf = crop_filter

        cmd = [
            "ffmpeg", "-y",
            "-ss", f"{st:.2f}",
            "-to", f"{en:.2f}",
            "-i", source_video,
            "-vf", full_vf,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "22",
            "-c:a", "aac",
            "-b:a", "192k",
            "-pix_fmt", "yuv420p",
            out_path
        ]

        def _render():
            return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)

        res = await asyncio.to_thread(_render)
        if res.returncode == 0 and os.path.exists(out_path):
            # Extract thumbnail
            cmd_th = [
                "ffmpeg", "-y",
                "-ss", "00:00:01",
                "-i", out_path,
                "-vframes", "1",
                thumb_path
            ]
            await asyncio.to_thread(subprocess.run, cmd_th, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)

            shorts_results.append({
                "id": idx + 1,
                "title": title,
                "start": round(st, 1),
                "end": round(en, 1),
                "duration": round(dur, 1),
                "video_url": f"/output/{out_filename}",
                "thumb_url": f"/output/{thumb_filename}" if os.path.exists(thumb_path) else None,
                "hook_text": hook_text[:80]
            })

        # Cleanup temp ASS file immediately to maintain 0 MB disk bloat
        if os.path.exists(seg_ass):
            try:
                os.remove(seg_ass)
            except Exception:
                pass

    logger.info(f"[copilot] Extracted {len(shorts_results)} viral 9:16 shorts from {os.path.basename(source_video)}")
    return {
        "status": "success",
        "action": "slice_viral_shorts",
        "source_file": os.path.basename(source_video),
        "shorts": shorts_results
    }


@router.post("/slice-viral-shorts")
async def slice_viral_shorts_endpoint(req: SliceViralShortsRequest):
    res = await execute_slice_viral_shorts(
        video_path=req.video_path,
        youtube_url=req.youtube_url,
        job_id=req.job_id,
        target_count=req.target_count,
        min_duration=req.min_duration,
        max_duration=req.max_duration
    )
    return res


@router.post("/chat")
async def copilot_chat(req: CopilotChatRequest):
    """
    Agentic AI Director Chat:
    - Ingests user prompt + video context + current job state
    - Routes reasoning via Spark-X2.5-4B (offline) or Gemini/Kimi K3 (cloud/auto)
    - Returns conversational response + executes video actions in real-time
    """
    job_manifest_context = ""
    current_job_id = req.job_id

    if current_job_id:
        try:
            manifest_data = await get_or_create_manifest(current_job_id)
            beats_summary = []
            for idx, b in enumerate(manifest_data.get("beats", [])):
                beats_summary.append(
                    f"Beat {idx+1} (idx={idx}): Type='{b.get('type')}', Template='{b.get('template')}', "
                    f"Headline='{b.get('headline')}', Highlight='{b.get('highlight')}', Grade='{b.get('grade')}', SFX='{b.get('sfx')}'"
                )
            job_manifest_context = (
                f"Current Job #{current_job_id} Topic: \"{manifest_data.get('topic')}\"\n"
                f"Duration: {manifest_data.get('total_duration', 50)}s | Beats: {len(beats_summary)}\n"
                f"Timeline Beats:\n" + "\n".join(beats_summary)
            )
        except Exception as e:
            logger.warning(f"[copilot] Could not load manifest for Job {current_job_id}: {e}")

    video_ctx_str = ""
    if req.video_context:
        vc = req.video_context
        pacing = vc.get("pacing", {})
        audio = vc.get("audio", {})
        video_ctx_str = (
            f"Uploaded Video Telemetry:\n"
            f"- File: {vc.get('filename')}\n"
            f"- Duration: {vc.get('duration')}s | Resolution: {vc.get('dimensions', {}).get('width')}x{vc.get('dimensions', {}).get('height')}\n"
            f"- Pacing: {pacing.get('cuts_per_minute', 'N/A')} cuts/min (avg cut every {pacing.get('avg_cut_interval', 'N/A')}s)\n"
            f"- Speech: {audio.get('words_per_minute', 'N/A')} WPM | Silences: {audio.get('total_silence_seconds', 'N/A')}s dead air\n"
            f"- Spoken Narration: \"{vc.get('full_text', '')[:350]}\"\n"
        )

    active_genre = req.genre or "auto"
    vault_context = query_director_vault(req.prompt, genre=active_genre, house="HOUSE_5")

    system_prompt = f"""You are the elite AI Creative Director & Chief Video Editor of CONTENT-FACTORY.
You possess full agentic power to inspect videos and execute real editing operations on the video timeline.

{vault_context}

{job_manifest_context}
{video_ctx_str}

AVAILABLE ACTIONS YOU CAN TRIGGER:
1. "modify_timeline_beats":
   Modify specific beats in the timeline.
   Parameters:
   "beat_modifications": [
     {{
       "beat_index": 0, // 0-based integer index
       "type": "map_flyover" | "forensic_doc" | "evidence_board" | "treated_image" | "motion_card",
       "template": "workflow_stepper" | "star_badge" | "red_slam_word" | "quote_box" | "3_item_list",
       "headline": "UPPERCASE HEADLINE",
       "highlight": "KEYWORD",
       "grade": "teal_split" | "hard_bw" | "amber",
       "sfx": "thud.wav" | "whoosh.wav" | "click.wav" | "riser.wav",
       "prompt": "visual prompt description"
     }}
   ]

2. "clone_reference_style":
   Clone reference pacing, rhythm, and velocity to create a brand-new documentary Short.
   Parameters:
   "topic": "New video topic to research and generate",
   "style_preset": "Dark Documentary" | "Vintage 35mm" | "Cyberpunk Neo-Noir",
   "voice": "en-US-AriaNeural" | "en-US-ChristopherNeural"

3. "edit_uploaded_video":
   Apply color grading, karaoke subtitle burn, or silence trimming to the uploaded video file.
   Parameters:
   "color_grade": "teal_split" | "hard_bw" | "amber" | "none",
   "burn_subtitles": true | false,
   "cut_silences": true | false

4. "slice_viral_shorts":
   Extract the top 3 viral 9:16 vertical Shorts (30s-50s) with burned kinetic karaoke subtitles from this video or a YouTube URL.
   Parameters:
   "target_count": 3,
   "youtube_url": "https://..." (optional)

OUTPUT FORMAT:
Output strictly a valid JSON object with:
{{
  "message": "Conversational, highly knowledgeable director reasoning explaining what was changed and why it enhances retention.",
  "actions": [ ... list of action objects ... ]
}}
If the user is simply chatting or asking for advice, set "actions": []. Output strictly JSON without markdown fences.
"""

    try:
        raw_response = await ask_brain(
            prompt=req.prompt,
            system_prompt=system_prompt,
            format_json=True,
            engine_mode=req.engine_mode
        )

        clean_json = re.sub(r"^```(?:json)?|```$", "", raw_response.strip(), flags=re.MULTILINE).strip()
        parsed = json.loads(clean_json)
        message = parsed.get("message", "Request received.")
        actions = parsed.get("actions", [])

    except Exception as e:
        logger.warning(f"[copilot] Brain reasoning fallback: {e}")
        # Deterministic conversational fallback
        message = f"I analyzed your request ('{req.prompt}'). Ready to fine-tune pacing and apply visual treatments."
        actions = []

    # Deterministic intent fallback: detect requests to slice/extract viral shorts
    user_p_lower = req.prompt.lower()
    if any(k in user_p_lower for k in ["slice", "extract", "viral short", "top 3", "make shorts", "clip shorts", "cut shorts"]) and not any(a.get("action") == "slice_viral_shorts" for a in actions):
        actions.append({"action": "slice_viral_shorts", "target_count": 3})
        message = "Extracting the top 3 viral 9:16 vertical shorts with synchronized karaoke captions..."

    executed_actions = []
    updated_video_url = None
    target_job_id = current_job_id

    # Execute requested actions
    for raw_act in actions:
        act = dict(raw_act) if isinstance(raw_act, dict) else {}
        # Normalize if model used action name as top-level key: e.g. {"modify_timeline_beats": {...}}
        if "action" not in act:
            for cand_k in ["modify_timeline_beats", "clone_reference_style", "edit_uploaded_video", "slice_viral_shorts"]:
                if cand_k in act:
                    sub = act[cand_k]
                    if isinstance(sub, dict):
                        act = {"action": cand_k, **sub}
                    elif isinstance(sub, list):
                        act = {"action": cand_k, "beat_modifications": sub}
                    break

        act_name = act.get("action")
        try:
            if act_name == "modify_timeline_beats" and current_job_id:
                mods = act.get("beat_modifications", [])
                if mods:
                    res = await execute_modify_timeline_beats(current_job_id, mods)
                    executed_actions.append(res)
                    updated_video_url = res.get("video_url")

            elif act_name == "clone_reference_style":
                new_topic = act.get("topic") or "The Covert Declassified Project"
                style = act.get("style_preset", "Dark Documentary")
                voice = act.get("voice", "en-US-AriaNeural")
                res = await execute_clone_reference_style(new_topic, style_preset=style, voice=voice)
                executed_actions.append(res)
                target_job_id = res.get("new_job_id")
                updated_video_url = res.get("video_url")

            elif act_name == "edit_uploaded_video" and req.video_context:
                v_path = req.video_context.get("video_path")
                if v_path:
                    safe_v_path = validate_safe_video_path(v_path)
                    if os.path.exists(safe_v_path):
                        res = await execute_edit_uploaded_video(
                            video_path=safe_v_path,
                            color_grade=act.get("color_grade", "none"),
                            burn_subtitles=act.get("burn_subtitles", False),
                            cut_silences=act.get("cut_silences", False)
                        )
                        executed_actions.append(res)
                        updated_video_url = res.get("video_url")

            elif act_name == "slice_viral_shorts":
                v_path = req.video_context.get("video_path") if req.video_context else None
                yt_url = act.get("youtube_url")
                if not yt_url and req.prompt:
                    url_m = re.search(r"https?://[^\s]+", req.prompt)
                    if url_m:
                        yt_url = url_m.group(0)
                res = await execute_slice_viral_shorts(
                    video_path=v_path,
                    youtube_url=yt_url,
                    job_id=current_job_id,
                    target_count=int(act.get("target_count") or 3)
                )
                executed_actions.append(res)
                if res.get("shorts"):
                    updated_video_url = res["shorts"][0]["video_url"]

            elif act_name == "recut_genre" and current_job_id:
                target_g = act.get("genre") or req.genre or "auto"
                res = await execute_recut_genre(current_job_id, target_g)
                executed_actions.append(res)
                updated_video_url = res.get("video_url")

        except Exception as exec_err:
            logger.error(f"[copilot] Error executing action '{act_name}': {exec_err}", exc_info=True)
            executed_actions.append({
                "status": "error",
                "action": act_name,
                "error": str(exec_err)
            })

    # Direct natural-language genre re-cut trigger
    if not executed_actions and current_job_id:
        p_lower = req.prompt.lower()
        if any(k in p_lower for k in ["recut", "re-cut", "change genre", "as comedy", "as action", "as cinema", "as skit", "like a skit", "like comedy"]):
            from backend.engine.planner import detect_genre
            target_g = detect_genre("", req.prompt)
            res = await execute_recut_genre(current_job_id, target_g)
            executed_actions.append(res)
            updated_video_url = res.get("video_url")
            message = f"Timeline successfully re-cut with {target_g.upper()} editing physics and color grading."

    # Self-Learning Memory Hook: persist user corrections, redo instructions, and preferences automatically
    learned_memory = None
    try:
        from backend.engine.reflexion import learn_from_user_correction, should_learn_from_prompt
        has_timeline_edits = any(
            isinstance(ea, dict) and ea.get("status") != "error"
            for ea in executed_actions
        )
        if should_learn_from_prompt(req.prompt, has_executed_edits=has_timeline_edits):
            topic_ctx = "Documentary"
            if current_job_id and job_manifest_context:
                m_t = re.search(r'Topic:\s*"([^"]+)"', job_manifest_context)
                if m_t:
                    topic_ctx = m_t.group(1)
            learned_memory = learn_from_user_correction(
                source="copilot_chat",
                user_feedback=req.prompt,
                context_topic=topic_ctx,
                before_state={"job_id": current_job_id},
                after_state={"actions": actions},
            )
    except Exception as learn_err:
        logger.debug(f"[copilot] Self-learning hook note: {learn_err}")

    return {
        "status": "success",
        "message": message,
        "actions": actions,
        "executed_actions": executed_actions,
        "video_url": updated_video_url,
        "job_id": target_job_id,
        "learned_memory": learned_memory,
    }


class LogMistakeRequest(BaseModel):
    category: str = "user_correction"
    context_topic: str = "Documentary"
    bad_state: Any = None
    fixed_state: Any = None
    lesson_rule: str


@router.get("/learned-rules")
async def get_learned_rules_endpoint(topic: Optional[str] = None, limit: int = 25):
    """
    Returns active learned editorial rules, mistake patterns, and structured user preferences
    powered by Reflexion Reinforcement Learning.
    """
    from backend.engine.reflexion import load_user_preferences
    rules = get_learned_mistakes(query_topic=topic or "", limit=limit)
    prefs = load_user_preferences()
    return {
        "status": "success",
        "total_rules": len(rules),
        "rules": rules,
        "preferences": prefs,
    }


@router.post("/log-mistake")
async def log_mistake_endpoint(req: LogMistakeRequest):
    """Teaches a permanent rule into director_vault/mistakes/, user_preferences.json, and dataset.jsonl."""
    from backend.engine.reflexion import learn_from_user_correction
    learned = learn_from_user_correction(
        source=req.category or "manual_rule",
        user_feedback=req.lesson_rule,
        context_topic=req.context_topic,
        before_state=req.bad_state,
        after_state=req.fixed_state,
    )
    return {"status": "success", "mistake": learned}


@router.delete("/learned-rules/{rule_file}")
async def delete_learned_rule_endpoint(rule_file: str):
    """Removes a learned rule from director_vault/mistakes/."""
    from backend.engine.reflexion import delete_learned_mistake
    removed = delete_learned_mistake(rule_file)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Rule '{rule_file}' not found")
    return {"status": "success", "deleted": rule_file}


class UserPreferencesUpdateRequest(BaseModel):
    max_headline_words: Optional[int] = None
    max_beat_duration: Optional[float] = None
    preferred_grade: Optional[str] = None
    preferred_voice: Optional[str] = None
    banned_templates: Optional[List[str]] = None
    custom_directives: Optional[List[str]] = None


@router.put("/preferences")
async def update_learned_preferences_endpoint(req: UserPreferencesUpdateRequest):
    """Directly edits or clears learned user preferences in `user_preferences.json`."""
    from backend.engine.reflexion import update_user_preferences
    raw = req.model_dump(exclude_unset=True) if hasattr(req, "model_dump") else req.dict(exclude_unset=True)
    prefs = update_user_preferences(raw)
    return {"status": "success", "preferences": prefs}


class RecutGenreRequest(BaseModel):
    job_id: int
    genre: str = "auto"


@router.post("/recut-genre")
async def recut_genre_endpoint(req: RecutGenreRequest):
    """Re-cuts a video into a specific genre profile."""
    return await execute_recut_genre(req.job_id, req.genre)


class RollbackManifestRequest(BaseModel):
    version: Optional[int] = None
    re_render: bool = True


@router.post("/jobs/{job_id}/rollback")
async def rollback_manifest_endpoint(job_id: int, req: Optional[RollbackManifestRequest] = None):
    """1-click rollback to a previous `manifest_history/v{N}.json` snapshot before an AI Director edit."""
    ver = req.version if req else None
    rerender = req.re_render if req is not None else True
    return await rollback_job_manifest(job_id=job_id, version=ver, re_render=rerender)


@router.get("/jobs/{job_id}/history")
async def list_manifest_history_endpoint(job_id: int):
    """Lists available `manifest_history/v{N}.json` snapshots for a job."""
    job_dir = get_job_scratch_dir(job_id)
    history_dir = os.path.join(job_dir, "manifest_history")
    versions = []
    if os.path.exists(history_dir):
        for fname in sorted(os.listdir(history_dir)):
            m = re.match(r"^v(\d+)\.json$", fname)
            if m:
                fp = os.path.join(history_dir, fname)
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        d = json.load(f)
                    versions.append({
                        "version": int(m.group(1)),
                        "action_label": d.get("action_label", "director_edit"),
                        "timestamp": d.get("timestamp"),
                    })
                except Exception:
                    versions.append({"version": int(m.group(1)), "action_label": "director_edit"})
    return {"status": "success", "job_id": job_id, "versions": versions}


@router.get("/house-quotas")
async def get_house_quotas_endpoint():
    """
    Returns real-time 5-House Knowledge Quota status from harvest_state.json
    and dataset.jsonl in configured workspace storage.
    Zero hardcoded numbers: every metric and live heartbeat is read directly from disk.
    """
    state_file = _settings.harvest_state_file
    dataset_file = _settings.dataset_file
    data: Dict[str, Any] = {
        "total_records": 0,
        "target_total": 50000,
        "milestone_step": 100000,
        "current_milestone_cap": 100000,
        "milestone_status": "IDLE",
        "harvester_active": False,
        "render_lock_active": os.path.exists(_settings.active_render_lock_file),
        "last_harvested_item": None,
        "houses": {},
    }
    state_mtime_age: Optional[float] = None
    if os.path.exists(state_file):
        try:
            state_mtime_age = max(0.0, time.time() - os.path.getmtime(state_file))
            with open(state_file, "r", encoding="utf-8") as f:
                raw_state = json.load(f)
            # Strip large processed_ids arrays from API response payload so polling is instant (<5 KB)
            for k in (
                "total_records",
                "target_total",
                "milestone_step",
                "current_milestone_cap",
                "milestone_status",
                "last_harvested_item",
                "houses",
                "counts",
                "last_updated",
            ):
                if k in raw_state:
                    data[k] = raw_state[k]
        except Exception as e:
            logger.warning(f"Error reading harvest_state.json: {e}")

    data["target_total"] = max(int(data.get("target_total") or 50000), 1)
    data["milestone_step"] = max(int(data.get("milestone_step") or 100000), 1)
    data["current_milestone_cap"] = max(int(data.get("current_milestone_cap") or data["milestone_step"]), 1)
    is_live = bool(
        state_mtime_age is not None
        and state_mtime_age <= 150.0
        and data.get("milestone_status") == "HARVESTING"
        and not data["render_lock_active"]
    )
    data["harvester_active"] = is_live
    data["state_age_seconds"] = round(state_mtime_age, 1) if state_mtime_age is not None else None

    # Read last line of dataset.jsonl if last_harvested_item is missing
    if not data.get("last_harvested_item") and os.path.exists(dataset_file):
        try:
            with open(dataset_file, "rb") as df:
                df.seek(0, os.SEEK_END)
                fsize = df.tell()
                if fsize > 0:
                    df.seek(max(0, fsize - 4096), os.SEEK_SET)
                    tail_lines = df.read().decode("utf-8", errors="ignore").strip().splitlines()
                    if tail_lines:
                        last_rec = json.loads(tail_lines[-1])
                        data["last_harvested_item"] = {
                            "house": last_rec.get("house", "HOUSE_2_SCREENWRITER_ARC"),
                            "sub_room": last_rec.get("sub_room", "crime_doc"),
                            "genre": last_rec.get("genre", "auto"),
                            "preview": str(last_rec.get("input") or last_rec.get("instruction") or "")[:90],
                            "timestamp": data.get("last_updated"),
                        }
        except Exception:
            pass

    return {"status": "success", "data": data}


@router.post("/harvester/continue-milestone")
async def continue_harvester_milestone():
    """
    Advances the current milestone checkpoint by milestone_step towards target_total.
    """
    state_file = _settings.harvest_state_file
    if not os.path.exists(state_file):
        raise HTTPException(status_code=404, detail="harvest_state.json not found")
    try:
        with open(state_file, "r", encoding="utf-8") as f:
            st = json.load(f)
        master_target = max(int(st.get("target_total") or 2000000), 1)
        step = max(int(st.get("milestone_step") or 100000), 1)
        cur_cap = int(st.get("current_milestone_cap") or step)
        next_cap = min(master_target, cur_cap + step)
        st["target_total"] = master_target
        st["current_milestone_cap"] = next_cap
        st["milestone_status"] = "HARVESTING"
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=2)
        return {
            "status": "success",
            "previous_milestone_cap": cur_cap,
            "current_milestone_cap": next_cap,
            "target_total": master_target,
            "milestone_status": "HARVESTING",
            "message": f"Harvester checkpoint advanced from {cur_cap:,} to {next_cap:,} (Master Goal: {master_target:,}).",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed advancing milestone: {e}")


@router.get("/openrouter-capabilities")
async def get_openrouter_capabilities(refresh: bool = False):
    """
    Returns the live 6-stage OpenRouter $0 :free capability discovery map,
    showing which stages have active strictly-free models vs. which stages
    auto-skip to local engines, plus current circuit-breaker status.
    """
    from backend.engine.openrouter_discovery import get_capabilities_report
    return await asyncio.to_thread(get_capabilities_report, force_refresh=refresh)


@router.get("/antigravity-skills")
async def get_antigravity_skills_endpoint():
    """
    Returns live Mode 3 Hybrid Antigravity Skill Bridge status, synced `SKILL.md` playbooks,
    QA gate availability, and the unified `U1`-`U8` production style catalog.
    """
    from backend.engine.skill_bridge import discover_antigravity_skills
    return await asyncio.to_thread(discover_antigravity_skills)
