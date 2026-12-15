"""Content Factory as an MCP server, so an assistant can make videos with the studio.

Antigravity, Claude Code, the Claude app, or any MCP client starts this program and gets
tools to write or take a script, make a 20-second sample, change shots and pictures,
rewrite lines, change the narrator, render the full video and export it. Each tool calls
the studio's own web API (the one its pages use), so the assistant edits exactly what a
person in the studio would.

Run:   .venv\\Scripts\\python.exe backend\\mcp_server.py   (or -m backend.mcp_server)
Setup: docs/mcp-server.md

Not offered on purpose: posting to social accounts and deleting videos. Those stay with
the user, in the studio.
"""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from mcp.server.fastmcp import FastMCP

# Started by file path (as assistants' configs do) from any folder: make `backend` importable.
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

STUDIO_URL = os.environ.get("CF_STUDIO_URL", "http://127.0.0.1:8000").rstrip("/")
STUDIO_PAGES_URL = os.environ.get("CF_STUDIO_PAGES_URL", "http://localhost:3000").rstrip("/")
PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Every studio route the tools call: (method, path as the backend declares it).
# tests/test_mcp_server.py checks each one exists, so a renamed route fails a test.
ROUTES: Dict[str, Tuple[str, str]] = {
    "status": ("GET", "/api/jobs/status"),
    "list": ("GET", "/api/jobs"),
    "create": ("POST", "/api/jobs/instant"),
    "get": ("GET", "/api/jobs/{job_id}"),
    "reroll": ("POST", "/api/jobs/{job_id}/reroll-visual"),
    "upload_media": ("POST", "/api/jobs/{job_id}/scenes/{scene_index}/upload-custom-media"),
    "revoice": ("POST", "/api/jobs/{job_id}/regenerate-audio"),
    "render_full": ("POST", "/api/jobs/{job_id}/render-full"),
    "export": ("POST", "/api/jobs/{job_id}/export"),
    "cancel": ("POST", "/api/jobs/{job_id}/cancel"),
}

# The choices the studio accepts (tests check these match the backend's own lists).
VOICES = {
    "en-US-AndrewMultilingualNeural": "warm male trailer voice (default)",
    "en-US-AvaMultilingualNeural": "clear female documentary voice",
    "en-US-BrianMultilingualNeural": "calm male editorial voice",
    "am_michael": "offline male voice (Kokoro), works without internet",
}
STYLES = {
    "auto": "the studio picks from the topic",
    "u1_documentary": "archival forensic documentary: scans, evidence boards, maps",
    "u2_cinema": "cinema and neo-noir: graded film frames",
    "u3_motion_ui": "motion UI and tech: cards, counters, interfaces",
    "u4_explainer_2d": "2D explainer: stickman metaphors",
    "u5_stylized_anime": "painterly and anime",
    "u6_retro_thriller": "retro CRT and hype",
    "u7_pixel_world": "isometric and pixel world",
    "u8_studio_presenter": "presenter and skit",
}
LOOKS = ["Dark Documentary", "Vintage 35mm", "Cyberpunk Neo-Noir"]
ASPECT_RATIOS = {"9:16": "vertical (Shorts, TikTok, Reels)", "16:9": "horizontal (YouTube)"}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
_EXT_FOR_TYPE = {
    "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/bmp": ".bmp",
    "video/mp4": ".mp4", "video/quicktime": ".mov", "video/webm": ".webm", "video/x-matroska": ".mkv",
}
MAX_MEDIA_BYTES = 150 * 1024 * 1024

# Starting the studio: how long to wait for it to answer, and how often to check.
STARTUP_TIMEOUT_SECONDS = 120.0
STARTUP_POLL_SECONDS = 2.0
# Re-rendering after a shot or voice change happens inside the request and takes minutes.
EDIT_TIMEOUT_SECONDS = 1200.0


class StudioError(Exception):
    """The studio refused or failed a request; the message is meant for the assistant."""


class StudioNotRunning(StudioError):
    pass


class Studio:
    """A small client for the studio's web API."""

    def __init__(self, base_url: str = STUDIO_URL, transport: Optional[httpx.AsyncBaseTransport] = None):
        self.base_url = base_url.rstrip("/")
        self.transport = transport

    def _client(self, timeout: float) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport, timeout=timeout, follow_redirects=True)

    async def call(
        self,
        route: str,
        *,
        json: Any = None,
        files: Any = None,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 60.0,
        **path: Any,
    ) -> Any:
        method, template = ROUTES[route]
        url = self.base_url + template.format(**path)
        try:
            async with self._client(timeout) as client:
                resp = await client.request(method, url, json=json, files=files, params=params)
        except httpx.ConnectError:
            raise StudioNotRunning(
                f"The Content Factory studio is not running at {self.base_url}. "
                "Call start_studio, then try again."
            ) from None
        except httpx.TimeoutException:
            raise StudioError(
                "The studio did not answer in time. It may still be working: "
                "call get_video to see where it is."
            ) from None
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail")
            except Exception:
                detail = None
            raise StudioError(f"The studio refused ({resp.status_code}): {detail or resp.text[:300]}")
        return resp.json()

    async def download(self, url: str) -> Tuple[bytes, str]:
        """Fetches a picture or clip from the web, refusing pages and anything too big."""
        try:
            async with self._client(120.0) as client:
                async with client.stream("GET", url, headers={"User-Agent": "ContentFactoryStudio/1.0"}) as resp:
                    if resp.status_code >= 400:
                        raise ValueError(f"Could not download {url}: HTTP {resp.status_code}")
                    ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
                    ext = os.path.splitext(urlparse(url).path)[1].lower()
                    is_media = ctype.startswith(("image/", "video/")) or (
                        ctype in ("", "application/octet-stream", "binary/octet-stream")
                        and ext in IMAGE_EXTS | VIDEO_EXTS
                    )
                    if not is_media:
                        raise ValueError(
                            f"{url} is not a picture or video (it is {ctype or 'unknown'}). "
                            "Give the address of the image or clip file itself, not of the page showing it."
                        )
                    chunks: List[bytes] = []
                    size = 0
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_MEDIA_BYTES:
                            raise ValueError(f"{url} is over {MAX_MEDIA_BYTES // (1024 * 1024)} MB")
                        chunks.append(chunk)
                    return b"".join(chunks), ctype
        except httpx.HTTPError as e:
            raise ValueError(f"Could not download {url}: {e}") from None


_studio = Studio()

INSTRUCTIONS = """\
Content Factory is the user's own video studio, running on their computer. Use these tools
to make short documentary-style videos with it.

How a video is made:
1. If a tool says the studio is not running, call start_studio.
2. create_video with a topic, and the user's script if they gave one (each sentence becomes
   a line of narration with its own shots). Without a script the studio writes one.
   It makes a 20-second sample first.
3. Call get_video every minute or so until ready_for_review is true (a sample takes a few
   minutes). Then tell the user where the sample is (video_file) and list its lines and shots.
4. Fix what the user wants changed:
   - change_shot: new photo search words or a new picture description for one shot;
   - use_media_for_shot: a picture or clip you found (a web address of the image file
     itself, or a file on this computer) for one shot;
   - rewrite_line: new words for one line of narration; change_voice: a different narrator.
   Each change re-renders the sample, which takes a minute or two.
5. Only when the user has seen the sample and says to go ahead, call render_full_video with
   the sample_id that get_video gave for the sample they reviewed. Then get_video until done.
6. export_video makes a folder with the video, title, description and thumbnails.

Shots and lines are numbered from 1, as get_video lists them. Never post or upload the video
anywhere: the user does that from the studio.
"""

mcp = FastMCP("content-factory", instructions=INSTRUCTIONS)


def _shot_index(shot: int) -> int:
    if not isinstance(shot, int) or shot < 1:
        raise ValueError("Shots are numbered from 1, as get_video lists them.")
    return shot - 1


def _video_asset(job: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    return next((a for a in job.get("assets") or [] if (a.get("type") or "").upper() == "VIDEO"), None)


def _summarise(job: Dict[str, Any]) -> Dict[str, Any]:
    job_id = job.get("id")
    status = str(job.get("status") or "").upper()
    stage = str(job.get("current_stage") or "").upper()
    cfg = job.get("config") or {}
    asset = _video_asset(job)
    meta = (asset or {}).get("metadata") or {}
    video_file = asset.get("path") if asset and asset.get("file_exists") is not False else None

    lines: List[str] = []
    shots: List[Dict[str, Any]] = []
    line_no = 0
    for i, sc in enumerate(meta.get("scenes") or []):
        text = str(sc.get("text") or "").strip()
        if text:
            line_no += 1
            lines.append(f"{line_no}. {text}")
        shot: Dict[str, Any] = {
            "shot": i + 1,
            "line": max(line_no, 1),
            "seconds": round(float(sc.get("duration") or 0), 1),
        }
        kind = sc.get("beat_type") or sc.get("visual_type") or sc.get("type")
        if kind:
            shot["type"] = kind
        if kind == "motion_card":
            # A text card: the studio keeps its big words in title and its second line in prompt.
            shot["card"] = f"{sc.get('headline') or sc.get('title') or ''} / {sc.get('highlight') or sc.get('prompt') or ''}"
        else:
            if sc.get("search_query"):
                shot["photo_search"] = sc["search_query"]
            if sc.get("prompt"):
                shot["visual_prompt"] = str(sc["prompt"])[:200]
        picture = sc.get("video_path") or sc.get("image_path")
        if picture:
            shot["picture"] = picture
        shots.append(shot)

    failed = status in ("FAILED", "CANCELLED")
    ready = stage == "QC1" and not failed and bool(video_file)
    is_sample = bool(cfg.get("preview_sample"))
    if failed:
        nxt = f"This video stopped ({status.lower()} at {stage or 'the start'}). Start a new one with create_video."
    elif not ready:
        nxt = f"Still being made (step: {stage or 'starting'}). Call get_video again in a minute."
    elif is_sample:
        nxt = ("The 20-second sample is ready. Show the user video_file with its lines and shots, make the "
               "changes they ask for, and only when they say go ahead call render_full_video with this sample_id.")
    else:
        nxt = "The full video is ready at video_file. export_video makes a folder with title, description and thumbnails."

    out: Dict[str, Any] = {
        "video_id": job_id,
        "topic": job.get("niche"),
        "status": status,
        "stage": stage,
        "ready_for_review": ready,
        "is_sample": is_sample,
        "video_file": video_file,
        "review_page": f"{STUDIO_PAGES_URL}/review/{job_id}",
        "voice": meta.get("voice") or cfg.get("voice"),
        "aspect_ratio": meta.get("aspect_ratio") or cfg.get("format"),
        "seconds": meta.get("duration"),
        "lines": lines,
        "shots": shots,
        "next": nxt,
    }
    if is_sample and job.get("preview_fingerprint"):
        out["sample_id"] = job["preview_fingerprint"]
    return out


# ---------------------------------------------------------------- tools


@mcp.tool()
async def start_studio() -> Dict[str, Any]:
    """Start the Content Factory studio on this computer if it is not running yet.

    Call this when another tool says the studio is not running. It waits until the
    studio answers (up to two minutes).
    """
    try:
        await _studio.call("status", timeout=5.0)
        return {"message": f"The studio is already running at {_studio.base_url}."}
    except StudioNotRunning:
        pass
    _launch_studio_process()
    waited = 0.0
    while waited < STARTUP_TIMEOUT_SECONDS:
        await asyncio.sleep(STARTUP_POLL_SECONDS)
        waited += STARTUP_POLL_SECONDS
        try:
            await _studio.call("status", timeout=5.0)
            return {"message": f"The studio is running at {_studio.base_url}."}
        except StudioNotRunning:
            continue
    raise StudioError(f"The studio did not start within {int(STARTUP_TIMEOUT_SECONDS)} seconds. See {_studio_log_path()}.")


def _studio_log_path() -> str:
    try:
        from backend.config import get_settings
        folder = str(get_settings().temp_root_dir)
    except Exception:
        folder = str(PROJECT_ROOT / "temp")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "studio_server.log")


def _launch_studio_process() -> None:
    parsed = urlparse(STUDIO_URL)
    host, port = parsed.hostname or "127.0.0.1", str(parsed.port or 8000)
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise StudioError(f"The studio address {STUDIO_URL} is not on this computer, so it cannot be started from here.")
    log = open(_studio_log_path(), "w", encoding="utf-8")  # one log, replaced at each start
    cmd = [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", host, "--port", port]
    kwargs: Dict[str, Any] = dict(cwd=str(PROJECT_ROOT), stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    if os.name == "nt":
        flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        try:
            # Keep running after the assistant closes this server.
            subprocess.Popen(cmd, creationflags=flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, **kwargs)
            return
        except OSError:
            subprocess.Popen(cmd, creationflags=flags, **kwargs)
            return
    subprocess.Popen(cmd, start_new_session=True, **kwargs)


@mcp.tool()
async def list_choices() -> Dict[str, Any]:
    """The voices, styles, looks and frame shapes create_video accepts."""
    return {"voices": VOICES, "styles": STYLES, "looks": LOOKS, "aspect_ratios": ASPECT_RATIOS,
            "length_seconds": "15 to 600; a sample is always about 20 seconds"}


@mcp.tool()
async def list_videos(limit: int = 10) -> List[Dict[str, Any]]:
    """The studio's most recent videos, newest first: id, topic, status and step."""
    jobs = await _studio.call("list")
    out = []
    for j in (jobs or [])[: max(1, min(int(limit), 50))]:
        cfg = j.get("config") or {}
        out.append({
            "video_id": j.get("id"),
            "topic": j.get("niche"),
            "status": str(j.get("status") or "").upper(),
            "stage": str(j.get("current_stage") or "").upper(),
            "is_sample": bool(cfg.get("preview_sample")),
            "created": j.get("created_at"),
        })
    return out


@mcp.tool()
async def create_video(
    topic: str,
    script: Optional[str] = None,
    aspect_ratio: str = "9:16",
    length_seconds: int = 45,
    voice: str = "en-US-AndrewMultilingualNeural",
    style: str = "auto",
    look: str = "Dark Documentary",
    sample_first: bool = True,
) -> Dict[str, Any]:
    """Start a new video. Returns its video_id; follow it with get_video.

    Args:
        topic: what the video is about, e.g. "Project Azorian".
        script: the narration, one sentence per line of the video. Leave out to let the
            studio research and write it.
        aspect_ratio: "9:16" vertical or "16:9" horizontal.
        length_seconds: length of the full video.
        voice: narrator, see list_choices.
        style: editing style, see list_choices ("auto" lets the studio pick).
        look: colour treatment, see list_choices.
        sample_first: make a 20-second sample for the user to review before the full video.
            Keep this on unless the user asks for the full video straight away.
    """
    if not str(topic or "").strip():
        raise ValueError("Give a topic.")
    if voice not in VOICES:
        raise ValueError(f"Unknown voice '{voice}'. Choose one of: {', '.join(VOICES)}")
    if style not in STYLES:
        raise ValueError(f"Unknown style '{style}'. Choose one of: {', '.join(STYLES)}")
    if look not in LOOKS:
        raise ValueError(f"Unknown look '{look}'. Choose one of: {', '.join(LOOKS)}")
    if aspect_ratio not in ASPECT_RATIOS:
        raise ValueError(f"Unknown aspect ratio '{aspect_ratio}'. Choose 9:16 or 16:9.")
    seconds = int(length_seconds)
    if not 15 <= seconds <= 600:
        raise ValueError("length_seconds must be between 15 and 600.")
    body = {
        "topic": topic.strip(),
        "custom_script": (script or "").strip() or None,
        "aspect_ratio": aspect_ratio,
        "duration": f"{seconds}s",
        "voice": voice,
        "genre": style,
        "style_preset": look,
        "preview_sample": bool(sample_first),
        "engine_mode": "auto",
    }
    res = await _studio.call("create", json=body)
    what = "a 20-second sample" if sample_first else f"the full {seconds}-second video"
    return {
        "video_id": res.get("id"),
        "message": f"Started {what} about {topic.strip()}.",
        "next": "Call get_video with this video_id in a minute or two; a sample takes a few minutes.",
    }


@mcp.tool()
async def get_video(video_id: int) -> Dict[str, Any]:
    """Where a video is: its step, the file once ready, its numbered lines and shots, and
    what to do next. For a ready sample it also gives the sample_id that
    render_full_video needs."""
    job = await _studio.call("get", job_id=int(video_id))
    return _summarise(job)


@mcp.tool()
async def change_shot(
    video_id: int,
    shot: int,
    photo_search: Optional[str] = None,
    visual_prompt: Optional[str] = None,
) -> Dict[str, Any]:
    """Find a new picture for one shot and re-render the video (a minute or two).

    Args:
        video_id: the video.
        shot: the shot number from get_video (from 1).
        photo_search: a few words to search real photos and footage for, e.g.
            "Glomar Explorer 1974". Names, places and years find the best pictures.
        visual_prompt: a description used if a picture has to be generated instead.
        With neither, the shot moves to the next search result.
    """
    body: Dict[str, Any] = {"scene_index": _shot_index(shot)}
    if photo_search is not None:
        body["search_query"] = photo_search
    if visual_prompt:
        body["custom_prompt"] = visual_prompt
    res = await _studio.call("reroll", json=body, job_id=int(video_id), timeout=EDIT_TIMEOUT_SECONDS)
    return {"message": f"Shot {shot} changed and the video re-rendered.", "video_url": res.get("video_url"),
            "next": "Call get_video to see the updated shots."}


@mcp.tool()
async def use_media_for_shot(video_id: int, shot: int, source: str) -> Dict[str, Any]:
    """Put a specific picture or video clip into one shot and re-render (a minute or two).

    Args:
        video_id: the video.
        shot: the shot number from get_video (from 1).
        source: a web address of the image or clip file itself (https://.../photo.jpg),
            or a file path on this computer. Pictures get the shot's camera move and grade.
    """
    index = _shot_index(shot)
    src = str(source or "").strip()
    if src.lower().startswith(("http://", "https://")):
        data, ctype = await _studio.download(src)
        stem = Path(urlparse(src).path).stem or f"shot_{shot}"
        ext = os.path.splitext(urlparse(src).path)[1].lower()
        if ext not in IMAGE_EXTS | VIDEO_EXTS:
            ext = _EXT_FOR_TYPE.get(ctype, ".jpg" if ctype.startswith("image/") else ".mp4")
        name = f"{stem}{ext}"
    elif os.path.isfile(src):
        ext = os.path.splitext(src)[1].lower()
        if ext not in IMAGE_EXTS | VIDEO_EXTS:
            raise ValueError(f"{src} is not a picture or video the studio can use ({', '.join(sorted(IMAGE_EXTS | VIDEO_EXTS))}).")
        if os.path.getsize(src) > MAX_MEDIA_BYTES:
            raise ValueError(f"{src} is over {MAX_MEDIA_BYTES // (1024 * 1024)} MB")
        with open(src, "rb") as f:
            data = f.read()
        name, ctype = os.path.basename(src), ""
    else:
        raise ValueError("Give a file path or a web address (http or https) of the picture or clip on this computer or online.")
    files = {"file": (name, data, ctype or "application/octet-stream")}
    res = await _studio.call("upload_media", files=files, job_id=int(video_id), scene_index=index,
                             timeout=EDIT_TIMEOUT_SECONDS)
    return {"message": f"Shot {shot} now uses {name} and the video re-rendered.",
            "media_type": res.get("media_type"), "video_url": res.get("video_url")}


@mcp.tool()
async def rewrite_line(video_id: int, line: int, text: str) -> Dict[str, Any]:
    """Give one line of narration new words, re-record the voiceover and re-render.

    Args:
        video_id: the video.
        line: the line number from get_video (from 1).
        text: the new words for that line.
    """
    new_text = str(text or "").strip()
    if not new_text:
        raise ValueError("Give the new words for the line.")
    job = await _studio.call("get", job_id=int(video_id))
    asset = _video_asset(job)
    scenes = [dict(s) for s in ((asset or {}).get("metadata") or {}).get("scenes") or []]
    spoken = [i for i, s in enumerate(scenes) if str(s.get("text") or "").strip()]
    if not spoken:
        raise StudioError("This video has no narration yet. Wait until get_video shows its lines.")
    if not isinstance(line, int) or not 1 <= line <= len(spoken):
        raise ValueError(f"Lines are numbered 1 to {len(spoken)}, as get_video lists them.")
    scenes[spoken[line - 1]]["text"] = new_text
    voice = ((asset or {}).get("metadata") or {}).get("voice") or (job.get("config") or {}).get("voice") \
        or "en-US-AndrewMultilingualNeural"
    res = await _studio.call("revoice", json={"voice": voice, "scenes": scenes}, job_id=int(video_id),
                             timeout=EDIT_TIMEOUT_SECONDS)
    return {"message": f"Line {line} rewritten and re-voiced.", "seconds": res.get("duration"),
            "next": "Call get_video to check the new lines."}


@mcp.tool()
async def change_voice(video_id: int, voice: str) -> Dict[str, Any]:
    """Re-record the whole narration with another narrator (see list_choices) and re-render."""
    if voice not in VOICES:
        raise ValueError(f"Unknown voice '{voice}'. Choose one of: {', '.join(VOICES)}")
    res = await _studio.call("revoice", json={"voice": voice}, job_id=int(video_id), timeout=EDIT_TIMEOUT_SECONDS)
    return {"message": f"Re-voiced with {voice}.", "seconds": res.get("duration")}


@mcp.tool()
async def render_full_video(video_id: int, sample_id: str) -> Dict[str, Any]:
    """Make the full video from a reviewed 20-second sample, keeping its script and shots.

    Only call this after the user has seen the sample and said to go ahead. sample_id is
    the one get_video gave for the sample they reviewed; the studio refuses if the sample
    changed since.
    """
    res = await _studio.call("render_full", json={"preview_fingerprint": sample_id}, job_id=int(video_id))
    return {"message": res.get("message") or f"Full render started for video {video_id}.",
            "next": "Call get_video every few minutes until ready_for_review is true."}


@mcp.tool()
async def export_video(video_id: int) -> Dict[str, Any]:
    """Bundle a finished video with its title, description, tags and thumbnails into one zip."""
    res = await _studio.call("export", job_id=int(video_id), timeout=300.0)
    return {"zip_file": res.get("export_zip_path"), "message": res.get("message")}


@mcp.tool()
async def cancel_video(video_id: int) -> Dict[str, Any]:
    """Stop a video that is still being made."""
    res = await _studio.call("cancel", job_id=int(video_id))
    return {"message": res.get("message") or f"Video {video_id} stopped."}


def main() -> None:
    mcp.run()  # stdio: the assistant starts this program and talks over its input and output


if __name__ == "__main__":
    main()
