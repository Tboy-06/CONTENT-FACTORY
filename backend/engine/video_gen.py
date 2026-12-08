"""
CONTENT-FACTORY Engine: Zero-Cost Generative Video Engine (video_gen.py)
------------------------------------------------------------------------
Brings Google Flow / Gemini / Hugging Face style Image-to-Video & Text-to-Video
(Prompt + optional Starting Reference Image -> Real Moving AI Video with Native Audio)
into CONTENT-FACTORY at $0 cost with strict zero-billing protection:

- Tier 1 ($0 Default — Hugging Face ZeroGPU via `gradio_client`):
  * Primary Space: `Lightricks/LTX-2.5` (Text-to-Video & Image-to-Video with synchronized native audio)
  * Fallback Space: `zerogpu-aoti/wan2-2-fp8da-aoti-faster` (Wan 2.2 14B Image-to-Video)
  * Fast Backup Space: `Lightricks/LTX-Video`
  * Passes user's free `HF_TOKEN` (5 min/day free ZeroGPU quota), inspects endpoints via `view_api()`,
    saves `.mp4` clips strictly to configured external `ai_clips` scratch storage, and trips a
    cooldown circuit-breaker immediately if daily ZeroGPU quota is exhausted.
- Tier 2 (Strict Opt-In Paid — `gemini-omni-1.2-flash`):
  * Hard-blocked by default (`enable_paid_gemini_video=False`) so $0 billing is guaranteed.
- Tier 3 (Graceful Google Flow Handoff & B-Roll Fallback):
  * Returns `status="quota_exhausted"` with a `flow_handoff` package (`prompt`, `image_path`, `flow_url`)
    so the user can 1-click copy into Google Flow (50 free daily credits) or fall back to real B-roll.
"""

from __future__ import annotations

import hashlib
import inspect
import logging
import os
import shutil
import time
from typing import Any, Dict, List, Optional, Tuple

import subprocess
from backend.config import get_settings

logger = logging.getLogger("engine.video_gen")

# Store generated AI video clips in configured external scratch directory
AI_CLIPS_DIR = get_settings().ai_clips_dir
os.makedirs(AI_CLIPS_DIR, exist_ok=True)

PRIMARY_LTX_SPACE = "Lightricks/LTX-2.5"
FALLBACK_WAN_SPACE = "zerogpu-aoti/wan2-2-fp8da-aoti-faster"
TERTIARY_LTX_SPACE = "Lightricks/LTX-Video"
GOOGLE_FLOW_URL = "https://labs.google/fx/tools/flow"

# Circuit Breaker State for Hugging Face ZeroGPU 5-min/day quota
_ZEROGPU_COOLDOWN_UNTIL: float = 0.0
_ZEROGPU_LAST_REASON: Optional[str] = None


def is_zerogpu_on_cooldown() -> bool:
    """Returns True if Hugging Face ZeroGPU daily quota circuit breaker is currently active."""
    return time.time() < _ZEROGPU_COOLDOWN_UNTIL


def trip_zerogpu_circuit_breaker(reason: str, cooldown_seconds: float = 900.0) -> None:
    """Trips the ZeroGPU circuit breaker so subsequent beats don't waste retries on exhausted quota."""
    global _ZEROGPU_COOLDOWN_UNTIL, _ZEROGPU_LAST_REASON
    _ZEROGPU_COOLDOWN_UNTIL = time.time() + cooldown_seconds
    _ZEROGPU_LAST_REASON = reason
    logger.warning(f"[video_gen] ZeroGPU circuit breaker tripped for {int(cooldown_seconds)}s: {reason}")


def reset_zerogpu_circuit_breaker() -> None:
    """Resets the ZeroGPU circuit breaker."""
    global _ZEROGPU_COOLDOWN_UNTIL, _ZEROGPU_LAST_REASON
    _ZEROGPU_COOLDOWN_UNTIL = 0.0
    _ZEROGPU_LAST_REASON = None


def _get_gradio_client_cls():
    """Lazy loader for gradio_client.Client (patchable in unit tests)."""
    from gradio_client import Client
    return Client


def _wrap_file_for_gradio(file_path: str) -> Any:
    """Wraps a local image path using gradio_client.handle_file if available."""
    try:
        from gradio_client import handle_file
        return handle_file(file_path)
    except Exception:
        return file_path


def build_five_block_shot_prompt(
    beat: Dict[str, Any],
    style_id: str = "u1_documentary",
    aspect_ratio: str = "9:16",
    topic: str = "",
) -> str:
    """
    Upgrade #4 (`model-engine-prompt-contract`):
    Formats a self-contained 5-block standalone video generation prompt so every shot
    sent to ZeroGPU `LTX-2.5` / `Wan 2.2` or copied to Google Flow carries full style continuity:
      1. [STYLE ANCHOR]
      2. [FIRST FRAME]
      3. [TIMED ACTION]
      4. [SFX & AMBIENCE]
      5. [STRICTLY FORBIDDEN]
    """
    from backend.engine.skill_bridge import get_unified_style_meta

    meta = get_unified_style_meta(style_id, topic=topic)
    dur = round(max(1.5, float(beat.get("duration") or 4.0)), 1)
    mid = round(dur * 0.5, 1)
    cam = str(beat.get("camera_movement") or "slow_push_in").replace("_", " ")
    raw_visual = (
        str(beat.get("visual_prompt") or beat.get("prompt") or beat.get("headline") or topic or "Atmospheric documentary subject")
        .strip()
    )
    framing = "9:16 vertical portrait safe-zone framing (primary subject in upper-middle 65%)" if aspect_ratio == "9:16" else "16:9 widescreen cinema framing with foreground-background depth"
    sd = beat.get("sound_design") if isinstance(beat.get("sound_design"), dict) else {}
    sfx_cue = sd.get("foley_sfx") or beat.get("sfx") or "subtle room tone"
    amb_cue = sd.get("ambience") or "natural room ambience"

    return (
        f"[STYLE ANCHOR]: {meta['style_anchor']}; {framing}.\n"
        f"[FIRST FRAME]: Crisp opening keyframe showing {raw_visual}, grounded lighting and clear silhouette separation.\n"
        f"[TIMED ACTION]: [0.0s-{mid}s] Subject establishes physical motion in scene; [{mid}s-{dur}s] Camera executes {cam} revealing the focal detail.\n"
        f"[SFX & AMBIENCE]: Causal Foley ({sfx_cue}) layered over {amb_cue}.\n"
        f"[STRICTLY FORBIDDEN]: No garbled text overlays, no subtitles, no watermarks, no UI chrome, no deformed hands or morphing anatomy."
    )


def extract_last_frame_anchor(video_path: str, output_image_path: str) -> Optional[str]:
    """
    Upgrade #4 (Last-Frame Continuity Handoff):
    Extracts the final crisp frame of Beat `N`'s rendered video clip so continuous Beat `N+1`
    can use it as an Image-to-Video starting reference frame.
    """
    if not video_path or not os.path.exists(video_path):
        return None
    os.makedirs(os.path.dirname(os.path.abspath(output_image_path)), exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-sseof", "-0.12",
        "-i", video_path,
        "-frames:v", "1",
        "-q:v", "2",
        output_image_path,
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15)
        if res.returncode == 0 and os.path.exists(output_image_path) and os.path.getsize(output_image_path) > 500:
            return output_image_path
    except Exception as exc:
        logger.debug(f"[video_gen] Last-frame extraction skipped: {exc}")
    return None


def build_google_flow_handoff(
    prompt: str,
    image_path: Optional[str] = None,
    duration: float = 5.0
) -> Dict[str, Any]:
    """
    Constructs a 1-click Google Flow / Gemini Web handoff payload when daily
    Hugging Face ZeroGPU quota is exhausted or for manual hero-shot creation.
    """
    return {
        "prompt": prompt.strip(),
        "image_path": image_path,
        "duration": round(float(duration), 1),
        "flow_url": GOOGLE_FLOW_URL,
        "instructions": (
            "1. Open Google Flow (50 free credits/day). "
            "2. Paste the copied 5-block standalone prompt and attach the reference image. "
            "3. Download the generated .mp4 clip and drop it into this beat's Upload Clip slot."
        ),
    }


def _extract_video_path_from_result(result: Any) -> Optional[str]:
    """Extracts a local filesystem .mp4 path from diverse Gradio Space return signatures."""
    if not result:
        return None
    if isinstance(result, str) and os.path.exists(result):
        return result
    if isinstance(result, dict):
        for key in ("video", "path", "value", "output", "file"):
            val = result.get(key)
            if isinstance(val, str) and os.path.exists(val):
                return val
            if isinstance(val, dict):
                nested = _extract_video_path_from_result(val)
                if nested:
                    return nested
    if isinstance(result, (list, tuple)):
        for item in result:
            found = _extract_video_path_from_result(item)
            if found:
                return found
    return None


def _instantiate_gradio_client(client_cls: Any, space_id: str, token: Optional[str]) -> Any:
    """Instantiates gradio_client.Client across v1.x and v2.x signatures (`token` vs `hf_token`)."""
    if not token:
        return client_cls(space_id)
    try:
        sig = inspect.signature(client_cls.__init__)
        if "token" in sig.parameters:
            return client_cls(space_id, token=token)
        if "hf_token" in sig.parameters:
            return client_cls(space_id, hf_token=token)
    except Exception:
        logger.debug("Ignored non-fatal error", exc_info=True)
    try:
        return client_cls(space_id, token=token)
    except TypeError:
        return client_cls(space_id, hf_token=token)


def _ensure_starting_image(prompt: str, image_path: Optional[str]) -> str:
    """
    Ensures a valid starting keyframe image exists on disk for Image-to-Video Spaces
    (`Lightricks/LTX-2.5` `/run` and `Wan 2.2` `/generate_video` both require a starting image).
    If `image_path` is not provided, generates or creates a cinematic 832x1472 starting plate in `AI_CLIPS_DIR`.
    """
    if image_path and os.path.exists(image_path):
        return image_path

    os.makedirs(AI_CLIPS_DIR, exist_ok=True)
    p_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:10]
    fallback_img = os.path.join(AI_CLIPS_DIR, f"start_frame_{p_hash}.jpg")
    if os.path.exists(fallback_img) and os.path.getsize(fallback_img) > 1000:
        return fallback_img

    # Create a clean dark cinema keyframe canvas via Pillow (fast, 0 network failure risk)
    try:
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (832, 1472), color=(12, 16, 26))
        draw = ImageDraw.Draw(img)
        draw.rectangle([36, 36, 832 - 36, 1472 - 36], outline=(45, 58, 82), width=2)
        img.save(fallback_img, quality=92)
    except Exception:
        with open(fallback_img, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9")
    return fallback_img


def _predict_on_space(
    client: Any,
    space_id: str,
    prompt: str,
    image_path: Optional[str],
    duration: float
) -> Optional[str]:
    """
    Inspects the Gradio Space's endpoints via `view_api()` and calls `predict()`
    using resilient parameter mapping on a single connection.
    Supports exact live signatures of `Lightricks/LTX-2.5` (`/run` with `prompt`, `image_path`, `duration_s`)
    and `zerogpu-aoti/wan2-2-fp8da-aoti-faster` (`/generate_video` with `input_image`, `prompt`, `duration_seconds`).
    """
    effective_img = _ensure_starting_image(prompt, image_path)
    has_image = bool(effective_img and os.path.exists(effective_img))
    api_info = None
    try:
        api_info = client.view_api(return_format="dict")
    except Exception:
        api_info = None

    chosen_api_name = None
    param_names: List[str] = []

    if isinstance(api_info, dict):
        named = api_info.get("named_endpoints") or {}
        # Prefer endpoints matching /run, /generate_video, /generate, /i2v, /t2v
        preferred_order = sorted(
            named.keys(),
            key=lambda k: (
                0 if k.lower() in ("/run", "/generate_video", "/generate")
                else (1 if any(w in k.lower() for w in ("generate", "video", "run", "i2v", "t2v", "infer", "predict")) else 2)
            ),
        )
        if preferred_order:
            chosen_api_name = preferred_order[0]
            ep_meta = named.get(chosen_api_name) or {}
            param_names = [
                str(p.get("parameter_name") or p.get("label") or "").lower()
                for p in (ep_meta.get("parameters") or [])
            ]

    kwargs: Dict[str, Any] = {}
    if param_names:
        for p in param_names:
            if p in ("prompt", "text", "text_prompt", "positive_prompt"):
                kwargs[p] = prompt
                break
        if has_image and effective_img:
            for p in param_names:
                if p in ("image_path", "input_image", "image", "init_image", "first_frame", "cond_image", "reference_image", "path"):
                    kwargs[p] = _wrap_file_for_gradio(effective_img)
                    break
        for p in param_names:
            if p in ("duration_s", "duration_seconds", "duration", "video_length", "seconds", "length"):
                kwargs[p] = min(5.0, max(2.0, float(duration)))
                break

    if not kwargs:
        kwargs["prompt"] = prompt
        if has_image and effective_img:
            if "ltx-2.5" in space_id.lower():
                kwargs["image_path"] = _wrap_file_for_gradio(effective_img)
            elif "wan" in space_id.lower():
                kwargs["input_image"] = _wrap_file_for_gradio(effective_img)

    # Attempt prediction with discovered api_name, then fallback to known endpoint names
    attempts = []
    if chosen_api_name:
        attempts.append((chosen_api_name, kwargs))
    for default_ep in ("/run", "/generate_video", "/generate", "/predict", "/infer"):
        if default_ep != chosen_api_name:
            attempts.append((default_ep, kwargs))

    last_err = None
    for ep_name, ep_kwargs in attempts:
        try:
            res = client.predict(api_name=ep_name, **ep_kwargs)
            vid = _extract_video_path_from_result(res)
            if vid:
                return vid
        except Exception as e:
            last_err = e
            err_lower = str(e).lower()
            if any(q in err_lower for q in ("quota", "zerogpu", "exceeded", "daily limit", "429")):
                raise

    if last_err:
        raise last_err
    return None


def generate_ai_video_clip(
    prompt: str,
    image_path: Optional[str] = None,
    duration: float = 5.0,
    mode: str = "free_hf",
    engine: str = "auto",
    hf_token: Optional[str] = None,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generates a real moving AI video clip from `{prompt + optional reference image}`:
    - Tier 1 (`mode="free_hf"`): Hugging Face ZeroGPU (`Lightricks/LTX-2.5` -> `Wan 2.2 14B I2V`) at $0.
    - Tier 2 (`mode="paid_gemini_omni"`): Strictly blocked unless `settings.enable_paid_gemini_video=True`.
    - Tier 3: Returns `status="quota_exhausted"` + `flow_handoff` when ZeroGPU quota is full.
    """
    os.makedirs(AI_CLIPS_DIR, exist_ok=True)
    clean_prompt = (prompt or "Cinematic 35mm documentary shot, volumetric lighting").strip()[:950]
    cfg = get_settings()
    handoff = build_google_flow_handoff(clean_prompt, image_path=image_path, duration=duration)

    # ------------------------------------------------------------------
    # TIER 2: Strict $0 Billing Lock on Paid Gemini Omni 1.2 Flash
    # ------------------------------------------------------------------
    if mode == "paid_gemini_omni" or engine == "gemini_omni":
        if not getattr(cfg, "enable_paid_gemini_video", False):
            logger.info("[video_gen] Blocked paid_gemini_omni request (enable_paid_gemini_video=False).")
            return {
                "status": "blocked_zero_cost_guard",
                "cost_usd": 0.0,
                "video_path": None,
                "engine_used": None,
                "has_native_audio": False,
                "message": (
                    "Paid Gemini Omni 1.2 Flash video API is locked OFF by the $0 Zero-Cost Rule "
                    "(enable_paid_gemini_video=False). Use free Hugging Face ZeroGPU or Google Flow handoff."
                ),
                "flow_handoff": handoff,
            }

    # ------------------------------------------------------------------
    # TIER 1: Free Hugging Face ZeroGPU (`Lightricks/LTX-2.5` & `Wan 2.2 I2V`)
    # ------------------------------------------------------------------
    if is_zerogpu_on_cooldown():
        rem = max(0, int(_ZEROGPU_COOLDOWN_UNTIL - time.time()))
        return {
            "status": "quota_exhausted",
            "cost_usd": 0.0,
            "video_path": None,
            "engine_used": None,
            "has_native_audio": False,
            "reason": f"ZeroGPU cooldown active ({rem}s remaining): {_ZEROGPU_LAST_REASON}",
            "flow_handoff": handoff,
        }

    resolved_token = (
        hf_token
        or os.environ.get("HF_TOKEN", "").strip()
        or getattr(cfg, "hf_token", "").strip()
        or None
    )

    try:
        client_cls = _get_gradio_client_cls()
    except Exception as imp_err:
        return {
            "status": "quota_exhausted",
            "cost_usd": 0.0,
            "video_path": None,
            "engine_used": None,
            "has_native_audio": False,
            "reason": f"gradio_client unavailable: {imp_err}",
            "flow_handoff": handoff,
        }

    # Candidate ZeroGPU Spaces in priority order
    candidates: List[Tuple[str, bool]] = []
    if engine == "hf_wan22":
        candidates = [
            (FALLBACK_WAN_SPACE, False),
            (PRIMARY_LTX_SPACE, True),
        ]
    elif engine == "hf_ltx25":
        candidates = [
            (PRIMARY_LTX_SPACE, True),
            (FALLBACK_WAN_SPACE, False),
        ]
    else:
        candidates = [
            (PRIMARY_LTX_SPACE, True),
            (FALLBACK_WAN_SPACE, False),
            (TERTIARY_LTX_SPACE, False),
        ]

    last_error = "No ZeroGPU Space responded"
    for space_id, has_native_audio in candidates:
        try:
            logger.info(
                f"[video_gen] Calling Hugging Face ZeroGPU Space '{space_id}' "
                f"(auth={'HF_TOKEN' if resolved_token else 'anonymous'}, image={bool(image_path)})..."
            )
            client = _instantiate_gradio_client(client_cls, space_id, resolved_token)
            raw_clip_path = _predict_on_space(
                client=client,
                space_id=space_id,
                prompt=clean_prompt,
                image_path=image_path,
                duration=duration,
            )
            if raw_clip_path and os.path.exists(raw_clip_path):
                clip_hash = hashlib.sha256(
                    f"{space_id}:{clean_prompt}:{image_path}:{duration}".encode("utf-8")
                ).hexdigest()[:12]
                c_dest = os.path.join(AI_CLIPS_DIR, f"ai_clip_{clip_hash}.mp4")
                shutil.copy2(raw_clip_path, c_dest)
                if output_path and os.path.abspath(output_path) != os.path.abspath(c_dest):
                    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                    shutil.copy2(c_dest, output_path)
                logger.info(f"[video_gen] Generated ZeroGPU AI clip via {space_id} -> {c_dest}")
                return {
                    "status": "success",
                    "cost_usd": 0.0,
                    "video_path": c_dest,
                    "output_path": output_path or c_dest,
                    "engine_used": space_id,
                    "has_native_audio": has_native_audio,
                    "flow_handoff": handoff,
                }
        except Exception as e:
            last_error = str(e)
            err_lower = last_error.lower()
            if any(q in err_lower for q in ("quota", "zerogpu", "exceeded", "daily limit", "429")):
                trip_zerogpu_circuit_breaker(last_error)
                return {
                    "status": "quota_exhausted",
                    "cost_usd": 0.0,
                    "video_path": None,
                    "engine_used": space_id,
                    "has_native_audio": False,
                    "reason": last_error,
                    "flow_handoff": handoff,
                }
            logger.info(f"[video_gen] Space {space_id} unavailable ({last_error[:100]}), trying fallback...")

    return {
        "status": "quota_exhausted",
        "cost_usd": 0.0,
        "video_path": None,
        "engine_used": None,
        "has_native_audio": False,
        "reason": last_error,
        "flow_handoff": handoff,
    }


def get_video_gen_status() -> Dict[str, Any]:
    """Returns current ZeroGPU video generator status for Studio UI telemetry."""
    cfg = get_settings()
    token_present = bool(os.environ.get("HF_TOKEN", "").strip() or getattr(cfg, "hf_token", "").strip())
    on_cd = is_zerogpu_on_cooldown()
    return {
        "hf_token_configured": token_present,
        "daily_quota_tier": "5 min/day ZeroGPU (Free Account)" if token_present else "Anonymous (Add HF_TOKEN in Settings for 5 min/day)",
        "primary_space": PRIMARY_LTX_SPACE,
        "fallback_space": FALLBACK_WAN_SPACE,
        "paid_gemini_video_enabled": bool(getattr(cfg, "enable_paid_gemini_video", False)),
        "circuit_breaker": {
            "on_cooldown": on_cd,
            "remaining_seconds": max(0.0, round(_ZEROGPU_COOLDOWN_UNTIL - time.time(), 1)) if on_cd else 0.0,
            "last_reason": _ZEROGPU_LAST_REASON,
        },
        "storage_dir": AI_CLIPS_DIR,
    }
