"""
CONTENT-FACTORY Engine: Zero-Cost Visual Cortex Adapter (visual_cortex.py)
-------------------------------------------------------------------------
100% Free visual generation and retrieval engine ($0 API spend, 0 MB local GPU load):
- Tier 1: Free AI Photorealistic Plates via Pollinations.ai Flux (0 API keys, $0 cost).
- Tier 2: Free Moving B-Roll via Pexels API (20,000 free clips/mo) + fallback.
- Tier 3: Custom Hero Clip / Image Ingestion (supports custom Veo/Higgsfield/manual uploads).
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

from backend.engine.ev1_treat import apply_color_grade

logger = logging.getLogger("engine.visual_cortex")


def build_cinematic_visual_prompt(
    text: str,
    topic: str = "",
    style_preset: str = "Dark Documentary",
    lens: str = "35mm anamorphic",
    lighting: str = "volumetric chiaroscuro shadows",
    motion_cue: str = "slow dramatic push-in zoom"
) -> str:
    """
    Expands a simple narration beat into a Higgsfield/Veo style prompt
    with explicit camera, lens, lighting, texture, and movement cues.
    """
    clean_text = text.strip()[:140]
    topic_str = f" in context of {topic.strip()}" if topic else ""
    return (
        f"Cinematic {lens} film shot, {lighting}, {clean_text}{topic_str}, "
        f"35mm Kodak grain, photorealistic documentary archival still, {motion_cue}, 8k UHD"
    )


def fetch_wikimedia_commons_image(
    query: str,
    output_path: str,
    width: int = 1080,
    height: int = 1920,
    timeout: float = 8.0,
    pick: int = 0,
) -> bool:
    """
    Tier 0 Real Historical / Archival Photo Retrieval via Wikimedia Commons MediaWiki API ($0, 0 API keys).
    Searches public-domain / CC archival bitmap photographs before falling back to AI plates.
    `pick` selects which usable result to take (cycling), so shots sharing a subject and
    re-rolls get different photos.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    # Extract concrete nouns/subject terms and strip synthetic camera jargon
    stop_terms = {
        "cinematic", "35mm", "anamorphic", "film", "shot", "volumetric", "chiaroscuro",
        "shadows", "kodak", "grain", "photorealistic", "documentary", "archival", "still",
        "slow", "dramatic", "push-in", "zoom", "8k", "uhd", "lighting", "optical", "texture",
        "photojournalism", "high", "contrast", "dark", "moody", "plate", "scene", "beat"
    }
    tokens = [
        re.sub(r"[^a-zA-Z0-9_-]", "", w)
        for w in query.split()
        if len(w) > 2 and re.sub(r"[^a-zA-Z0-9_-]", "", w).lower() not in stop_terms
    ]
    clean_q = " ".join(tokens[:6]).strip()
    if len(clean_q) < 4:
        return False
    # Commons needs every word to match, so long phrases often find nothing: retry with
    # the first three, then the first two words.
    attempts = [clean_q]
    for k in (3, 2):
        shorter = " ".join(tokens[:k]).strip()
        if len(tokens) > k and len(shorter) >= 4 and shorter not in attempts:
            attempts.append(shorter)
    from backend.config import get_settings
    for attempt_q in attempts:
        if _fetch_wikimedia_once(attempt_q, output_path, width, timeout, pick, get_settings().public_app_url):
            return True
    return False


def _fetch_wikimedia_once(clean_q: str, output_path: str, width: int, timeout: float, pick: int, app_url: str) -> bool:
    encoded_q = urllib.parse.quote(f"filetype:bitmap {clean_q}")
    api_url = (
        f"https://commons.wikimedia.org/w/api.php?action=query&generator=search"
        f"&gsrsearch={encoded_q}&gsrnamespace=6&gsrlimit=12&prop=imageinfo"
        f"&iiprop=url|dimensions&iiurlwidth={max(width, 1080)}&format=json"
    )
    req = urllib.request.Request(
        api_url,
        headers={"User-Agent": f"ContentFactoryDocumentaryStudio/2.0 ({app_url})"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            pages = (payload.get("query") or {}).get("pages") or {}
            usable = []
            # "index" is the search rank; the dict order is not.
            for page in sorted(pages.values(), key=lambda pg: pg.get("index", 0)):
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                img_w = int(info.get("width") or 0)
                img_h = int(info.get("height") or 0)
                img_url = info.get("thumburl") or info.get("url")
                if not img_url or img_w < 500 or img_h < 400:
                    continue
                if img_url.lower().endswith((".svg", ".gif", ".tif", ".tiff", ".pdf")):
                    continue
                usable.append(img_url)
            from backend.engine.image_search import pick_index
            if usable:
                start = pick_index(pick, len(usable))
                usable = usable[start:] + usable[:start]
            for img_url in usable:
                img_req = urllib.request.Request(
                    img_url,
                    headers={"User-Agent": "ContentFactoryDocumentaryStudio/2.0"}
                )
                with urllib.request.urlopen(img_req, timeout=timeout) as img_resp:
                    img_bytes = img_resp.read()
                    if len(img_bytes) > 8000:
                        with open(output_path, "wb") as f:
                            f.write(img_bytes)
                        logger.info(f"[visual_cortex] Fetched real Wikimedia Commons archival photo ({clean_q}) -> {output_path}")
                        return True
    except Exception as e:
        logger.debug(f"[visual_cortex] Wikimedia Commons lookup skipped ({e}) for query '{clean_q}'")
    return False


_POLLINATIONS_402_COOLDOWN_UNTIL: float = 0.0


def fetch_pollinations_flux(
    prompt: str,
    output_path: str,
    width: int = 1080,
    height: int = 1920,
    seed: Optional[int] = None,
    timeout: float = 12.0
) -> bool:
    """
    Tier 1: Fetches 1080x1920 photorealistic plate from Pollinations Flux API.
    Zero API keys required. Completely free (omits paid enhance=true flag).
    """
    global _POLLINATIONS_402_COOLDOWN_UNTIL
    import time
    if time.time() < _POLLINATIONS_402_COOLDOWN_UNTIL:
        return False

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    clean_base = prompt.strip()[:190]
    if "photojournalism" not in clean_base.lower() and "archival" not in clean_base.lower():
        clean_prompt = f"{clean_base}, authentic 35mm documentary photojournalism, natural optical lighting, realistic film texture, no CGI, no watermark"
    else:
        clean_prompt = f"{clean_base}, natural optical lighting, realistic 35mm film texture, no CGI"
    encoded_prompt = urllib.parse.quote(clean_prompt)
    computed_seed = seed if seed is not None else (abs(hash(clean_base)) % 900000 + 10000)
    seed_param = f"&seed={computed_seed}"
    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={width}&height={height}&model=flux&nologo=true{seed_param}"

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
            if len(data) > 5000:
                with open(output_path, "wb") as f:
                    f.write(data)
                logger.info(f"[visual_cortex] Fetched Pollinations Flux plate -> {output_path} ({len(data)} bytes)")
                return True
    except Exception as e:
        err_s = str(e)
        if "402" in err_s or "429" in err_s:
            _POLLINATIONS_402_COOLDOWN_UNTIL = time.time() + 180.0
        logger.warning(f"[visual_cortex] Pollinations Flux fetch failed ({e}) for prompt: {prompt[:60]}")
    return False


def choose_pexels_file(videos: List[Dict[str, Any]], pick: int, aspect_ratio: str, duration: float) -> Optional[str]:
    """The download link to use from a Pexels search result.

    Clips at least as long as the shot come first (a short clip would end early); `pick`
    rotates through them. Within the clip: a file in the frame's orientation, the smallest one
    that still fills the frame (full HD, not a 4K download), else the largest available.
    """
    from backend.engine.image_search import pick_index
    if not videos:
        return None
    long_enough = [v for v in videos if float(v.get("duration") or 0) >= float(duration or 0)]
    pool = long_enough or videos
    video = pool[pick_index(pick, len(pool))]
    files = [f for f in (video.get("video_files") or []) if f.get("link")]
    if not files:
        return None
    portrait = aspect_ratio == "9:16"

    def oriented(f: Dict[str, Any]) -> bool:
        w, h = int(f.get("width") or 0), int(f.get("height") or 0)
        return w < h if portrait else w >= h

    def short_side(f: Dict[str, Any]) -> int:
        return min(int(f.get("width") or 0), int(f.get("height") or 0))

    candidates = [f for f in files if oriented(f)] or files
    full = sorted((f for f in candidates if short_side(f) >= 1080), key=short_side)
    if full:
        return full[0]["link"]
    return max(candidates, key=short_side)["link"]


def fetch_pexels_broll(
    query: str,
    output_path: str,
    aspect_ratio: str = "9:16",
    duration: float = 4.0,
    api_key: Optional[str] = None,
    timeout: float = 20.0,
    pick: int = 0,
) -> bool:
    """
    Tier 2: Slices a free HD moving B-roll clip from Pexels API (20,000 free requests/month).
    Normalizes resolution to 1080x1920 or 1920x1080 and trims to target duration.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    cfg_key = ""
    try:
        from backend.config import get_settings
        cfg_key = getattr(get_settings(), "pexels_api_key", "") or ""
    except Exception:
        cfg_key = ""
    key = (api_key or os.environ.get("PEXELS_API_KEY", "") or cfg_key).strip()
    if not key:
        return False

    # Strip synthetic AI camera prompt fluff so Pexels Video Search matches real HD camera clips
    stop_words = {
        "cinematic", "35mm", "anamorphic", "film", "shot", "volumetric", "chiaroscuro",
        "shadows", "kodak", "grain", "photorealistic", "documentary", "archival", "still",
        "slow", "dramatic", "push", "in", "zoom", "8k", "uhd", "lighting", "optical", "texture",
        "photojournalism", "high", "contrast", "dark", "moody", "plate", "scene", "beat", "photograph"
    }
    raw_words = [
        re.sub(r"[^a-zA-Z0-9]", "", w)
        for w in query.split()
        if len(w) > 2 and re.sub(r"[^a-zA-Z0-9]", "", w).lower() not in stop_words
    ]
    effective_query = " ".join(raw_words[:4]).strip() or query.strip()[:50] or "cinematic city night"

    orientation = "portrait" if aspect_ratio == "9:16" else "landscape"
    clean_query = urllib.parse.quote(effective_query)
    search_url = f"https://api.pexels.com/videos/search?query={clean_query}&per_page=6&orientation={orientation}"

    browser_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    req = urllib.request.Request(
        search_url,
        headers={"Authorization": key, "User-Agent": browser_ua, "Accept": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            videos = data.get("videos", [])
            if not videos:
                return False

            target_file_url = choose_pexels_file(videos, pick, aspect_ratio, duration)

            if not target_file_url:
                return False

            raw_temp = output_path + ".raw.mp4"
            dl_req = urllib.request.Request(target_file_url, headers={"User-Agent": browser_ua})
            with urllib.request.urlopen(dl_req, timeout=timeout) as v_resp, open(raw_temp, "wb") as f:
                f.write(v_resp.read())

            target_w, target_h = (1080, 1920) if aspect_ratio == "9:16" else (1920, 1080)
            # Normalize with FFmpeg: scale, crop to target aspect, trim duration
            vf_filter = f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h}"
            cmd = [
                "ffmpeg", "-y",
                "-ss", "0",
                "-t", str(duration),
                "-i", raw_temp,
                "-vf", vf_filter,
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-threads", "4",
                "-pix_fmt", "yuv420p",
                "-an",
                output_path
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if os.path.exists(raw_temp):
                try:
                    os.remove(raw_temp)
                except OSError:
                    pass

            if res.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 10000:
                logger.info(f"[visual_cortex] Fetched and normalized Pexels B-roll -> {output_path}")
                return True

    except Exception as e:
        logger.warning(f"[visual_cortex] Pexels B-roll fetch failed ({e})")
    return False


def normalize_custom_media(
    input_file: str,
    output_path: str,
    aspect_ratio: str = "9:16",
    duration: float = 4.0
) -> Dict[str, Any]:
    """
    Tier 3: Ingests user-uploaded custom media (Veo/Higgsfield clip, phone video, or custom image).
    Converts and normalizes to the pipeline standard.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    ext = os.path.splitext(input_file)[1].lower()
    is_video = ext in (".mp4", ".mov", ".mkv", ".webm", ".avi")
    target_w, target_h = (1080, 1920) if aspect_ratio == "9:16" else (1920, 1080)

    if is_video:
        vf_filter = f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h}"
        cmd = [
            "ffmpeg", "-y",
            "-i", input_file,
            "-t", str(duration),
            "-vf", vf_filter,
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",
            "-an",
            output_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
        return {
            "type": "video",
            "path": output_path,
            "success": res.returncode == 0 and os.path.exists(output_path)
        }
    else:
        # Treat as still image
        apply_color_grade(
            image_path=input_file,
            output_path=output_path,
            grade="none",
            target_width=target_w,
            target_height=target_h
        )
        return {
            "type": "image",
            "path": output_path,
            "success": os.path.exists(output_path)
        }
