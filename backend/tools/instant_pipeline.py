import os
import re
import json
import shutil
import logging
import asyncio
import subprocess
from typing import Dict, Any, List, Optional
from PIL import Image, ImageDraw, ImageFont

from backend.vault import repository
from backend.vault.models import JobStatus
from backend.tools.nuzky_engine import build_opencut_timeline
from backend.engine.planner import generate_documentary_plan, save_manifest
from backend.engine.audio_subs import synthesize_documentary_audio_and_subs
from backend.engine.assembler import (
    render_beat_pass1,
    assemble_final_pass2,
    cleanup_job_temp_files,
    get_job_scratch_dir,
    set_active_render_lock,
    clear_active_render_lock,
    get_optimal_h264_encoder_args,
)
from backend.engine.brain import unload_local_brain
from backend.engine.thumbnail_engine import generate_job_thumbnails
from backend.engine.publishing_kit import generate_publishing_kit
from backend.engine.skill_bridge import normalize_unified_style
from backend.engine.video_gen import build_five_block_shot_prompt

from backend.config import get_settings

logger = logging.getLogger(__name__)

ARCHIVE_OUTPUTS_DIR = get_settings().archive_outputs_dir
os.makedirs(ARCHIVE_OUTPUTS_DIR, exist_ok=True)


def archive_older_job_outputs(
    output_dir: str = "output",
    max_kept: int = 8,
    archive_dir: str = ARCHIVE_OUTPUTS_DIR
) -> Dict[str, Any]:
    """
    Long-Term Workspace Disk Safeguard:
    Moves finished instant_<id>.mp4 files older than the most recent `max_kept` jobs
    to the configured archive_outputs directory to protect primary workspace free space.
    """
    os.makedirs(archive_dir, exist_ok=True)
    if not os.path.exists(output_dir):
        return {"archived_count": 0, "freed_mb": 0.0}

    pattern = re.compile(r"^(?:instant|video|audio|thumb|opencut)_(\d+)(?:[_.].*)?\.(?:mp4|mp3|jpg|png|json)$")
    job_buckets: Dict[int, List[str]] = {}
    for f in os.listdir(output_dir):
        m = pattern.match(f)
        if m:
            j_id = int(m.group(1))
            job_buckets.setdefault(j_id, []).append(f)

    sorted_job_ids = sorted(job_buckets.keys(), reverse=True)
    freed_bytes = 0
    archived_count = 0

    if len(sorted_job_ids) > max_kept:
        for j_id in sorted_job_ids[max_kept:]:
            for fname in job_buckets[j_id]:
                src_path = os.path.join(output_dir, fname)
                dest_path = os.path.join(archive_dir, fname)
                try:
                    sz = os.path.getsize(src_path)
                    shutil.move(src_path, dest_path)
                    freed_bytes += sz
                    archived_count += 1
                    logger.info(f"[archive] Moved older job artifact {fname} ({sz/(1024*1024):.1f} MB) -> {archive_dir}")
                except Exception as err:
                    logger.warning(f"[archive] Error archiving {fname}: {err}")

    return {
        "archived_count": archived_count,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2)
    }

def wrap_text(text: str, max_chars: int = 34) -> List[str]:
    """Wraps text into clean lines for vertical 9:16 layout."""
    words = text.split()
    lines = []
    current_line = []
    current_len = 0
    for w in words:
        if current_len + len(w) + 1 <= max_chars:
            current_line.append(w)
            current_len += len(w) + 1
        else:
            if current_line:
                lines.append(" ".join(current_line))
            current_line = [w]
            current_len = len(w)
    if current_line:
        lines.append(" ".join(current_line))
    return lines

STYLE_PRESETS = {
    "Dark Documentary": {
        "name": "Dark Documentary",
        "bg": (11, 15, 25),
        "card_bg": (15, 23, 42),
        "card_border": (51, 65, 85),
        "badge_bg": (30, 58, 138),
        "badge_text": (186, 230, 253),
        "text": (248, 250, 252),
        "accent": (217, 119, 6),
        "prompt_vibe": "cinematic dark documentary aesthetic, moody natural lighting, 85mm anamorphic lens, 35mm film grain, desaturated realism"
    },
    "Vintage 35mm": {
        "name": "Vintage 35mm",
        "bg": (24, 20, 18),
        "card_bg": (38, 30, 26),
        "card_border": (87, 65, 52),
        "badge_bg": (120, 53, 15),
        "badge_text": (254, 215, 170),
        "text": (254, 243, 199),
        "accent": (245, 158, 11),
        "prompt_vibe": "vintage 35mm photography, Kodak Portra 400 tones, warm cinematic bloom, subtle organic halation, editorial texture"
    },
    "Cyberpunk Neo-Noir": {
        "name": "Cyberpunk Neo-Noir",
        "bg": (6, 9, 20),
        "card_bg": (13, 20, 38),
        "card_border": (14, 116, 144),
        "badge_bg": (3, 105, 161),
        "badge_text": (56, 189, 248),
        "text": (224, 242, 254),
        "accent": (6, 182, 212),
        "prompt_vibe": "cyberpunk neo-noir, rain-slicked dark atmosphere, volumetric neon blue and cyan rim lighting, high-contrast reflections"
    },
    "Minimalist Studio": {
        "name": "Minimalist Studio",
        "bg": (18, 18, 18),
        "card_bg": (26, 26, 26),
        "card_border": (64, 64, 64),
        "badge_bg": (45, 45, 45),
        "badge_text": (229, 231, 235),
        "text": (255, 255, 255),
        "accent": (163, 163, 163),
        "prompt_vibe": "clean minimalist studio photography, neutral matte backdrop, soft diffused key lighting, architectural precision"
    }
}

def render_scene_card(
    output_path: str,
    topic: str,
    badge: str,
    scene_index: int,
    total_scenes: int,
    text: str,
    style_preset: str = "Dark Documentary",
    image_prompt: Optional[str] = None
):
    """Renders a pixel-perfect, crisp 1080x1920 vertical scene plate."""
    preset = STYLE_PRESETS.get(style_preset, STYLE_PRESETS["Dark Documentary"])
    img = Image.new("RGB", (1080, 1920), color=preset["bg"])
    draw = ImageDraw.Draw(img)

    try:
        fonts_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts"))
        mont_path = os.path.join(fonts_dir, "Montserrat-Black.ttf")
        inter_path = os.path.join(fonts_dir, "Inter-Bold.ttf")
        font_large = ImageFont.truetype(mont_path, 62)
        font_medium = ImageFont.truetype(inter_path, 44)
        font_small = ImageFont.truetype(inter_path, 30)
        font_badge = ImageFont.truetype(mont_path, 26)
    except Exception:
        font_large = ImageFont.load_default()
        font_medium = font_large
        font_small = font_large
        font_badge = font_large

    # Border & frame
    draw.rectangle([40, 40, 1040, 1880], outline=preset["card_border"], width=3)
    draw.rectangle([50, 50, 1030, 1870], outline=preset["card_bg"], width=2)

    # Top Category / Topic Header
    draw.text((80, 100), topic.upper()[:40], fill=(148, 163, 184), font=font_small)

    # Scene Badge pill
    badge_text = f"SCENE {scene_index + 1} OF {total_scenes}: {badge.upper()}"
    draw.rounded_rectangle([80, 160, 80 + len(badge_text) * 18 + 40, 220], radius=8, fill=preset["badge_bg"])
    draw.text((100, 175), badge_text, fill=preset["badge_text"], font=font_badge)

    # Main text content box (centered vertically in middle screen)
    lines = wrap_text(text, max_chars=32)
    start_y = 650
    line_height = 80
    
    # Background accent card for readability
    card_h = len(lines) * line_height + 120
    draw.rounded_rectangle([70, start_y - 60, 1010, start_y - 60 + card_h], radius=16, fill=preset["card_bg"], outline=preset["card_border"], width=2)

    for i, line in enumerate(lines):
        draw.text((110, start_y + (i * line_height)), line, fill=preset["text"], font=font_large)

    # Bottom Branding with style preset
    draw.text((80, 1800), f"CONTENT-FACTORY  |  {preset['name'].upper()}", fill=(100, 116, 139), font=font_small)

    img.save(output_path, quality=95)


def get_audio_duration(file_path: str) -> float:
    """Probes the exact duration of the audio file in seconds via ffprobe."""
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            file_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        dur = float(result.stdout.strip())
        return max(dur, 2.0)
    except Exception as e:
        logger.warning(f"Could not probe audio duration: {e}. Defaulting to 15.0s")
        return 15.0


def trim_manifest_for_preview_sample(
    manifest: Dict[str, Any],
    max_seconds: float = 20.0,
) -> Dict[str, Any]:
    """
    Upgrade #3 (20-Second Opening Sample Preview Gate):
    Trims a planned manifest to the opening ~20s (max 4 sentences / 8 beats) while preserving
    `full_planned_sentences` on disk so the user can approve hook, voice, and grade in ~18s on CPU
    and promote to full `3m`/`5m` render with 1 click.
    """
    import copy

    out = dict(manifest)
    # Deep copies: the sample's cut-point flags below must not leak into the full plan.
    sentences = copy.deepcopy(list(out.get("sentences") or []))
    out["full_planned_sentences"] = copy.deepcopy(sentences)
    kept_sentences: List[Dict[str, Any]] = []
    kept_beats: List[Dict[str, Any]] = []
    acc_sec = 0.0

    for s in sentences:
        s_beats = list(s.get("beats") or [])
        s_est = float(s.get("duration") or sum(float(b.get("duration", 1.6)) for b in s_beats) or 4.5)
        if kept_sentences and (acc_sec + s_est > max_seconds + 2.5 or len(kept_sentences) >= 4 or len(kept_beats) + len(s_beats) > 8):
            break
        s_copy = dict(s)
        s_copy["beats"] = s_beats
        kept_sentences.append(s_copy)
        kept_beats.extend(s_beats)
        acc_sec += s_est

    if kept_beats:
        kept_beats[-1]["is_climax_entry"] = True
        kept_beats[-1]["audio_cut_before_sec"] = 0.40
        out["preview_cut_beat_id"] = kept_beats[-1].get("id")

    out["sentences"] = kept_sentences
    out["beats"] = kept_beats
    out["is_preview_sample"] = True
    out["preview_max_seconds"] = max_seconds
    return out


def stamp_beat_aspect_ratio(manifest: Dict[str, Any], aspect_ratio: str) -> None:
    """Sets every beat's aspect_ratio to the job's ratio (sentence beats and the flat list)."""
    for s in manifest.get("sentences") or []:
        for b in s.get("beats") or []:
            if isinstance(b, dict):
                b["aspect_ratio"] = aspect_ratio
    for b in manifest.get("beats") or []:
        if isinstance(b, dict):
            b["aspect_ratio"] = aspect_ratio


_CANCELLED_JOB_IDS: set[int] = set()


def request_job_cancel(job_id: int) -> None:
    _CANCELLED_JOB_IDS.add(int(job_id))


def clear_job_cancel(job_id: int) -> None:
    _CANCELLED_JOB_IDS.discard(int(job_id))


def is_job_cancelled(job_id: int) -> bool:
    return int(job_id) in _CANCELLED_JOB_IDS


# Jobs whose instant pipeline is currently executing in this server process.
_RUNNING_JOB_IDS: set[int] = set()


class JobCancelledError(RuntimeError):
    """Raised inside the pipeline when the user cancels a running job."""


def is_job_running(job_id: int) -> bool:
    return int(job_id) in _RUNNING_JOB_IDS


def any_job_running() -> bool:
    return bool(_RUNNING_JOB_IDS)


def _raise_if_cancelled(job_id: int) -> None:
    if is_job_cancelled(job_id):
        raise JobCancelledError("Cancelled by user")


def is_instant_job_config(cfg: Optional[Dict[str, Any]]) -> bool:
    """True for jobs owned by the instant pipeline (the scheduler must not touch these)."""
    cfg = cfg or {}
    return cfg.get("pipeline") == "instant" or "engine_mode" in cfg


def pipeline_kwargs_from_config(
    topic: Optional[str],
    cfg: Optional[Dict[str, Any]],
    **overrides: Any,
) -> Dict[str, Any]:
    """
    Rebuilds `run_instant_pipeline` arguments from a job's saved config, so retry,
    reject-and-redo, preview promotion and power-cut resume all render the job the
    same way it was created (including a user's custom script).
    """
    cfg = cfg or {}
    kwargs: Dict[str, Any] = {
        "topic": topic or "Documentary",
        "voice": str(cfg.get("voice") or "en-US-AndrewMultilingualNeural"),
        "style_preset": str(cfg.get("style_preset") or "Dark Documentary"),
        "aspect_ratio": str(cfg.get("format") or "9:16"),
        "duration": str(cfg.get("duration") or "45s"),
        "genre": str(cfg.get("genre") or cfg.get("unified_style") or "auto"),
        "preview_sample": bool(cfg.get("preview_sample", False)),
        "engine_mode": str(cfg.get("engine_mode") or "auto"),
        "custom_script": cfg.get("custom_script") or None,
    }
    kwargs.update(overrides)
    return kwargs


_STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "of", "to", "in", "on", "at", "for", "from", "with", "by",
    "it", "its", "they", "them", "their", "he", "she", "his", "her", "we", "you", "i", "this", "that",
    "these", "those", "was", "were", "is", "are", "be", "been", "had", "has", "have", "then", "first",
    "next", "finally", "one", "all", "into", "out", "up", "so", "as", "not", "no",
}
_QUOTE = re.compile(r'["\u201c]([^"\u201d]{3,})["\u201d]')
_SAID = re.compile(r"\b(said|says|told|wrote|asked|recalled)\b", re.IGNORECASE)
_FIGURE = re.compile(
    # Not a number inside a name (K-129, B-52, COVID-19).
    # "(?:\s*%)?" not "\s*%?": the latter ate the space before "million" and stopped at "800 ".
    r"(?<![A-Za-z0-9-])[$\u00a3\u20ac]?\d[\d,.]*(?:\s*%)?(?:\s+(?:percent|million|billion|thousand|hundred|"
    r"dollars|pounds|euros|people|men|women|years|days|hours|miles|kilometres|kilometers|feet|tons|times))*",
    re.IGNORECASE,
)
_STEP_WORDS = re.compile(r"\b(first|then|next|finally|after that|step)\b", re.IGNORECASE)
# A real series: "A, B and C" where every item is a few words ("Years later, the files were
# found and burned" is a clause and a verb, not a list).
_LIST = re.compile(
    r"(?:^|[,;:]\s*|\b(?:of|are|were|is|was|include|including|like)\s+)"
    r"((?:[\w'-]+\s+){0,2}[\w'-]+),\s*((?:[\w'-]+\s+){0,2}?[\w'-]+),?\s+(?:and|or)\s+"
    r"((?:the\s+|a\s+|an\s+)?[\w'-]+)",
    re.IGNORECASE,
)
_PLACE_WORDS = re.compile(
    r"\b(ocean|sea|city|country|island|coast|across|border|map|desert|mountain|river|continent|pacific|atlantic)\b",
    re.IGNORECASE,
)


def _content_words(text: str) -> List[str]:
    words = [re.sub(r"[^A-Za-z0-9'-]", "", w) for w in text.split()]
    return [w for w in words if len(w) > 2 and w.lower() not in _STOP_WORDS]


def _last_content_word(text: str) -> str:
    words = _content_words(text)
    return words[-1] if words else text.strip().split()[-1] if text.strip() else ""


def _first_content_word(text: str) -> str:
    words = _content_words(text)
    return words[0] if words else ""


_CURRENCY_WORDS = {"dollars": "$", "pounds": "\u00a3", "euros": "\u20ac"}


def _compact_figure(figure: str) -> str:
    """'800 million dollars' -> '$800 MILLION', '40 percent' -> '40%': short enough for the
    stat card's huge type."""
    words = figure.split()
    if len(words) > 1 and words[-1].lower() in _CURRENCY_WORDS and not figure[0] in "$\u00a3\u20ac":
        figure = _CURRENCY_WORDS[words[-1].lower()] + " ".join(words[:-1])
    figure = re.sub(r"\s*percent$", "%", figure, flags=re.IGNORECASE)
    return figure.upper()


def _cut_words(text: str, max_chars: int) -> str:
    out = ""
    for w in text.split():
        if len(out) + len(w) + 1 > max_chars:
            break
        out = f"{out} {w}".strip()
    return out or text[:max_chars]


def _quote_card(quote: str, attribution: str) -> Dict[str, str]:
    # motion_cards.py draws the headline inside quote marks and the highlight in the box below.
    quote = quote.strip(" ,.;:")
    attribution = attribution.strip(" ,.;:\"\u201c\u201d")
    return {"template": "quote_box", "headline": _cut_words(quote, 45).upper(),
            "highlight": (f"- {attribution}" if attribution else quote).upper(), "sfx": "whoosh.wav"}


_INTRO_WORDS = {
    "however", "later", "meanwhile", "then", "still", "yet", "today", "now", "instead", "soon",
    "afterwards", "again", "ago", "next", "also", "so", "well", "yes", "no", "but", "and", "after",
    "before", "since", "until", "when", "while", "once", "though", "although", "because", "if",
}


def _is_intro_phrase(text: str) -> bool:
    words = [w.lower() for w in re.findall(r"[A-Za-z']+", text)]
    return bool(words) and (words[0] in _INTRO_WORDS or words[-1] in _INTRO_WORDS or words[-1].endswith("ly"))


def choose_card_for_line(line: str) -> Dict[str, str]:
    """The motion card a pasted sentence calls for, from what it says (no rotation).

    A quote gets a quote box, a figure a stat counter, a sequence a stepper, a list of
    three a 3-item list, anything else one slammed key word.
    """
    words = _content_words(line)
    headline = " ".join(words[:3]).upper() or line[:24].upper()

    quote = _QUOTE.search(line)
    if quote:
        return _quote_card(quote.group(1), line[:quote.start()] + " " + line[quote.end():])

    figures = [m.group(0).strip(" ,.") for m in _FIGURE.finditer(line)]
    if figures:
        # A bare year ("In 2019") only sets the scene; a percentage, amount or count is the stat.
        def weight(f: str) -> int:
            if re.fullmatch(r"(1[5-9]|20)\d\d", f):
                return 0
            return 2 if re.search(r"[%$\u00a3\u20ac]|[A-Za-z]", f) else 1
        best = max(figures, key=weight)  # max keeps the first of equal weight
        return {"template": "stat_counter", "headline": headline,
                "highlight": _compact_figure(best), "sfx": "click.wav"}

    said = _SAID.search(line)
    if said:  # reported speech without quote marks: "Officials later said the ship was lost."
        claim = line[said.end():]
        if len(_content_words(claim)) >= 2:
            return _quote_card(claim, line[:said.end()])

    if len(_STEP_WORDS.findall(line)) >= 2:
        clauses = [c for c in re.split(r"\b(?:first|then|next|finally|after that)\b|[,;]", line, flags=re.IGNORECASE)
                   if _content_words(c)]
        steps = [_last_content_word(c).upper() for c in clauses[:4]]
        return {"template": "workflow_stepper", "headline": headline,
                "highlight": " > ".join(steps), "sfx": "click.wav"}  # the renderer splits on ">"

    listed = _LIST.search(line)
    if listed and _is_intro_phrase(listed.group(1)):
        listed = None  # "However, the ship and the crew vanished": an opener, not a first item
    if listed:
        items = [_last_content_word(listed.group(1)), _last_content_word(listed.group(2)),
                 _last_content_word(listed.group(3))]
        if all(items):
            return {"template": "3_item_list", "headline": headline,
                    "highlight": " \u00b7 ".join(i.upper() for i in items), "sfx": "click.wav"}

    key = max(words, key=len) if words else (line.split() or [""])[0]
    return {"template": "red_slam_word", "headline": headline, "highlight": key.upper(), "sfx": "thud.wav"}


def photo_search_for_line(line: str, topic: str) -> str:
    """Real-photo search words for a pasted line: its names and years, else the topic.

    Without this the search fell back to the picture description, which for pasted scripts
    starts with the style's wording ("editorial language adapted dynamically subject"),
    and the shot got unrelated stock footage.
    """
    from backend.engine.image_search import _specific_terms, clean_search_query
    terms = _specific_terms(line)
    if terms:
        return " ".join(terms)
    return clean_search_query(topic) or str(topic or "").strip()


def choose_camera_for_line(line: str) -> str:
    """Camera move for a sentence's photo shot, from what it says (no rotation)."""
    if _QUOTE.search(line) or _SAID.search(line):
        return "rack_focus_bokeh"  # a person speaking: pull focus onto them
    if _PLACE_WORDS.search(line):
        return "orbital"  # a place: circle it
    return "push_in"


def build_manifest_from_custom_script(
    topic: str,
    custom_script: str,
    job_id: int,
    aspect_ratio: str = "9:16",
    duration_target: float = 45.0,
    genre: str = "auto",
) -> Dict[str, Any]:
    """
    Converts a creator's pasted narration script or beat outline into a full
    documentary manifest with rapid visual beats and U1-U8 style physics.
    """
    from backend.engine.skill_bridge import get_unified_style_meta
    from backend.engine.reflexion import apply_learned_preferences_to_beats

    unified_style = normalize_unified_style(genre, topic=topic, resolve_auto=True)
    style_meta = get_unified_style_meta(unified_style)
    default_grade = style_meta.get("default_grade", "hard_bw")
    style_anchor = style_meta.get("style_anchor", "Cinematic 35mm documentary photography")

    raw_lines = [
        ln.strip()
        for ln in re.split(r"[\r\n]+|(?<=[.!?])\s+", (custom_script or "").strip())
        if ln and ln.strip()
    ]
    if not raw_lines:
        raw_lines = [f"Inside the documented history of {topic}."]

    sentences: List[Dict[str, Any]] = []
    flat_beats: List[Dict[str, Any]] = []
    beat_counter = 1

    for s_idx, line in enumerate(raw_lines, start=1):
        words = line.split()
        est_dur = max(2.2, min(6.5, len(words) / 2.6))
        half_dur = round(max(1.1, est_dur / 2.0), 2)

        b1_id = f"beat_{beat_counter:02d}"
        beat_counter += 1
        b2_id = f"beat_{beat_counter:02d}"
        beat_counter += 1

        if s_idx == 1:
            b1: Dict[str, Any] = {
                "id": b1_id,
                "type": "hero_hook",
                "visual_prompt": f"{style_anchor}; opening keyframe for {topic}: {line}",
                "prompt": f"{topic} — {line}",
                "grade": default_grade,
                "camera_movement": "dolly_vertigo",
                "search_query": photo_search_for_line(line, topic),
                "duration": half_dur,
                "sfx": "thud.wav",
                "aspect_ratio": aspect_ratio,
            }
        else:
            card = choose_card_for_line(line)
            b1 = {
                "id": b1_id,
                "type": "motion_card",
                "template": card["template"],
                "headline": card["headline"],
                "highlight": card["highlight"],
                "duration": half_dur,
                "sfx": card["sfx"],
                "aspect_ratio": aspect_ratio,
            }

        b2: Dict[str, Any] = {
            "id": b2_id,
            "type": "treated_image",
            "visual_prompt": f"{style_anchor}; documentary frame illustrating: {line}",
            "prompt": f"{topic}: {line}",
            "grade": default_grade,
            "camera_movement": choose_camera_for_line(line),
            "search_query": photo_search_for_line(line, topic),
            "duration": half_dur,
            "sfx": "whoosh.wav",
            "aspect_ratio": aspect_ratio,
        }

        healed = apply_learned_preferences_to_beats([b1, b2], topic=topic)
        sentences.append({"id": s_idx, "text": line, "beats": healed})
        flat_beats.extend(healed)

    if flat_beats:
        flat_beats[-1]["is_climax_entry"] = True
        flat_beats[-1]["audio_cut_before_sec"] = 0.40

    return {
        "job_id": job_id,
        "topic": topic,
        "style": "editor-v1",
        "genre": style_meta.get("legacy_genre", "crime_doc"),
        "unified_style": unified_style,
        "aspect_ratio": aspect_ratio,
        "duration_target": duration_target,
        "custom_script_used": True,
        "sentences": sentences,
        "beats": flat_beats,
    }


def fit_frame_filter(in_label: str, out_label: str, width: int, height: int) -> str:
    """
    FFmpeg filter that fits any media into width x height without cropping it: the
    whole picture is scaled to fit, over a blurred, zoomed copy filling the frame.
    """
    return (
        f"[{in_label}]setpts=PTS-STARTPTS,split=2[{out_label}bg][{out_label}fg];"
        f"[{out_label}bg]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},boxblur=20:2,eq=brightness=-0.08[{out_label}bgb];"
        f"[{out_label}fg]scale={width}:{height}:force_original_aspect_ratio=decrease[{out_label}fgs];"
        f"[{out_label}bgb][{out_label}fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[{out_label}];"
    )


def frame_size_for_ratio(aspect_ratio: str) -> tuple[int, int]:
    return (1920, 1080) if aspect_ratio == "16:9" else (1080, 1920)


async def render_video_from_scenes(
    job_id: int,
    scenes: List[Dict[str, Any]],
    audio_path: str,
    final_video_path: str,
    aspect_ratio: str = "9:16",
) -> bool:
    """Backup renderer: joins scene images/clips with narration at the job's own frame size."""
    cmd = ["ffmpeg", "-y", "-i", audio_path]
    for sc in scenes:
        path = sc.get("video_path") or sc.get("image_path")
        dur = float(sc.get("duration", 4.0))
        is_video = sc.get("is_video") or (path and path.lower().endswith(('.mp4', '.mov', '.webm', '.mkv')))
        if is_video:
            cmd.extend(["-t", str(dur), "-i", path])
        else:
            cmd.extend(["-loop", "1", "-t", str(dur), "-i", path])

    out_w, out_h = frame_size_for_ratio(aspect_ratio)
    filter_inputs = "".join(
        fit_frame_filter(f"{i+1}:v", f"v{i}", out_w, out_h)
        for i in range(len(scenes))
    )
    concat_inputs = "".join(f"[v{i}]" for i in range(len(scenes)))
    filter_complex = f"{filter_inputs}{concat_inputs}concat=n={len(scenes)}:v=1:a=0[outv]"

    enc_args = get_optimal_h264_encoder_args()
    cmd.extend([
        "-filter_complex", filter_complex,
        "-map", "[outv]",
        "-map", "0:a",
        *enc_args,
        "-c:a", "aac",
        "-b:a", "192k",
        "-pix_fmt", "yuv420p",
        "-shortest",
        final_video_path
    ])

    res = await asyncio.to_thread(subprocess.run, cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if res.returncode != 0:
        logger.error(f"[Instant Pipeline] FFmpeg render error: {res.stderr.decode(errors='ignore')}")
        return False
    logger.info(f"[Instant Pipeline] Video assembled successfully: {final_video_path}")
    return True


async def run_instant_pipeline(
    job_id: int,
    topic: str,
    voice: str = "en-US-AriaNeural",
    style_preset: str = "Dark Documentary",
    aspect_ratio: str = "9:16",
    duration: str = "45s",
    genre: str = "auto",
    preview_sample: bool = False,
    approved_plan: Optional[Dict[str, Any]] = None,
    engine_mode: str = "auto",
    resume_checkpoint: bool = False,
    custom_script: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Unified Documentary Engine Pipeline:
    1. Plan documentary beat sheet with rapid visual cuts (planner.py, supports 9:16 Shorts & 16:9 Long-Form, 5 Genres)
    2. Edge-TTS narration + word-level timestamps + karaoke .ASS subtitle generation (audio_subs.py)
    3. Render rapid beats with Ken Burns zoom, archival treatments, and transition SFX (assembler.py)
    4. 2-Pass FFmpeg master assembly with ducked BGM, SFX audio mixing, and subtitle burn
    5. Save OpenCut timeline & register SQLite Vault assets -> Route to QC1
    """
    job_id = int(job_id)
    if job_id in _RUNNING_JOB_IDS:
        logger.warning(f"[Instant Pipeline] Job {job_id} is already rendering; ignoring duplicate start request.")
        return {"success": False, "job_id": job_id, "error": "Job is already rendering", "stage": "RUNNING"}
    _RUNNING_JOB_IDS.add(job_id)
    try:
        return await _run_instant_pipeline_locked(
            job_id=job_id,
            topic=topic,
            voice=voice,
            style_preset=style_preset,
            aspect_ratio=aspect_ratio,
            duration=duration,
            genre=genre,
            preview_sample=preview_sample,
            engine_mode=engine_mode,
            resume_checkpoint=resume_checkpoint,
            custom_script=custom_script,
            approved_plan=approved_plan,
        )
    finally:
        _RUNNING_JOB_IDS.discard(job_id)
        clear_job_cancel(job_id)
        # Only lift the harvester pause when no other render is still going.
        if not _RUNNING_JOB_IDS:
            clear_active_render_lock()


async def _mark_job_as_instant(job_id: int) -> None:
    """Tags the job so the background scheduler never runs its legacy agents on it."""
    try:
        db_job = await repository.get_job(job_id)
        if db_job is not None:
            cfg = dict(db_job.config_json or {})
            if cfg.get("pipeline") != "instant":
                cfg["pipeline"] = "instant"
                await repository.update_job_config(job_id, cfg)
    except Exception as tag_err:
        logger.warning(f"[Instant Pipeline] Could not tag Job {job_id} as instant: {tag_err}")


async def _run_instant_pipeline_locked(
    job_id: int,
    topic: str,
    voice: str,
    style_preset: str,
    aspect_ratio: str,
    duration: str,
    genre: str,
    preview_sample: bool,
    engine_mode: str,
    resume_checkpoint: bool,
    custom_script: Optional[str],
    approved_plan: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    logger.info(f"[Instant Pipeline] Starting high-retention documentary generation for Job {job_id}: '{topic}' ({aspect_ratio}, {duration}, genre={genre})")
    await _mark_job_as_instant(job_id)
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    output_dir = os.path.join(repo_root, "output")
    job_dir = get_job_scratch_dir(job_id)
    temp_dir = os.path.join(repo_root, "temp")
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)
    os.makedirs(job_dir, exist_ok=True)

    # Parse target duration float
    try:
        dur_clean = re.sub(r"[^0-9.]", "", duration)
        duration_target = float(dur_clean) if dur_clean else 45.0
        if "m" in duration.lower():
            duration_target *= 60.0
    except Exception:
        duration_target = 45.0

    set_active_render_lock(job_id, stage="SCRIPT")
    try:
        from backend.engine.failsafe import is_valid_media_file, safe_load_json

        # -------------------------------------------------------------
        # STEP 1: DOCUMENTARY SCRIPT & BEAT PLANNING (WITH POWER-CUT CHECKPOINT RESUME)
        # -------------------------------------------------------------
        manifest_file = os.path.join(job_dir, "manifest.json")
        cached_manifest = safe_load_json(manifest_file, default=None) if resume_checkpoint else None

        _raise_if_cancelled(job_id)

        if approved_plan and approved_plan.get("sentences"):
            # Full render of an approved sample: reuse exactly the script and beats the
            # user approved instead of planning a new film.
            await repository.create_stage(job_id, "SCRIPT")
            await repository.update_job_status(job_id, JobStatus.RUNNING, "SCRIPT")
            manifest = dict(approved_plan)
            manifest["job_id"] = job_id
            manifest["aspect_ratio"] = aspect_ratio
            manifest["full_target_duration"] = duration
            unified_style = manifest.get("unified_style") or normalize_unified_style(genre, topic=topic, resolve_auto=True)
            manifest["unified_style"] = unified_style
            save_manifest(manifest, job_dir)
        elif cached_manifest and isinstance(cached_manifest, dict) and cached_manifest.get("sentences"):
            logger.info(f"[Instant Pipeline] Fail-Safe Resume: Reusing saved SCRIPT manifest checkpoint for Job #{job_id}")
            manifest = cached_manifest
            unified_style = manifest.get("unified_style") or normalize_unified_style(genre, topic=topic, resolve_auto=True)
        elif custom_script and custom_script.strip():
            await repository.create_stage(job_id, "SCRIPT")
            await repository.update_job_status(job_id, JobStatus.RUNNING, "SCRIPT")
            manifest = build_manifest_from_custom_script(
                topic=topic,
                custom_script=custom_script,
                job_id=job_id,
                aspect_ratio=aspect_ratio,
                duration_target=duration_target,
                genre=genre,
            )
            unified_style = manifest["unified_style"]
            manifest["full_target_duration"] = duration
            if preview_sample:
                manifest = trim_manifest_for_preview_sample(manifest, max_seconds=20.0)
            save_manifest(manifest, job_dir)
        else:
            await repository.create_stage(job_id, "SCRIPT")
            await repository.update_job_status(job_id, JobStatus.RUNNING, "SCRIPT")
            manifest = await generate_documentary_plan(
                topic=topic,
                job_id=job_id,
                aspect_ratio=aspect_ratio,
                duration_target=duration_target,
                genre=genre,
                engine_mode=engine_mode,
            )
            unified_style = normalize_unified_style(genre, topic=topic, resolve_auto=True)
            manifest["unified_style"] = manifest.get("unified_style") or unified_style
            manifest["full_target_duration"] = duration
            if preview_sample:
                manifest = trim_manifest_for_preview_sample(manifest, max_seconds=20.0)
            save_manifest(manifest, job_dir)
            # Keep the model's own plan so later Review edits can be learned from.
            from backend.engine.feedback_log import snapshot_original_plan
            snapshot_original_plan(job_id, manifest)
            unload_local_brain()

        # Every beat renders at the job's own frame size (custom scripts and older
        # manifests had no per-beat ratio and silently fell back to 9:16).
        manifest["aspect_ratio"] = aspect_ratio
        stamp_beat_aspect_ratio(manifest, aspect_ratio)
        # Short real-photo search queries, separate from the image-generation prompts.
        from backend.engine.image_search import stamp_search_queries
        stamp_search_queries(manifest)

        _raise_if_cancelled(job_id)

        # -------------------------------------------------------------
        # STEP 2: AUDIO SYNTHESIS & KARAOKE SUBTITLES (WITH POWER-CUT CHECKPOINT RESUME)
        # -------------------------------------------------------------
        set_active_render_lock(job_id, stage="AUDIO")
        existing_voice = manifest.get("voice_master_path") or os.path.join(job_dir, "voice_master.mp3")
        existing_ass = manifest.get("captions_ass_path") or os.path.join(job_dir, "captions.ass")

        if (
            resume_checkpoint
            and is_valid_media_file(existing_voice, min_bytes=4096)
            and os.path.exists(existing_ass)
            and os.path.getsize(existing_ass) > 64
        ):
            logger.info(f"[Instant Pipeline] Fail-Safe Resume: Reusing verified AUDIO & ASS checkpoint for Job #{job_id}")
            voice_path = existing_voice
            total_audio_duration = float(manifest.get("actual_duration") or duration_target)
        else:
            await repository.create_stage(job_id, "AUDIO")
            await repository.update_job_status(job_id, JobStatus.RUNNING, "AUDIO")
            manifest = await synthesize_documentary_audio_and_subs(manifest, job_dir, voice=voice)
            save_manifest(manifest, job_dir)
            voice_path = manifest.get("voice_master_path", f"{job_dir}/voice_master.mp3")
            total_audio_duration = float(manifest.get("actual_duration") or 45.0)
            await repository.add_asset(job_id, "AUDIO", voice_path, {
                "voice": voice,
                "duration": total_audio_duration,
                "captions_ass": manifest.get("captions_ass_path"),
            })

        _raise_if_cancelled(job_id)

        # -------------------------------------------------------------
        # STEP 3: RENDER 16 RAPID VISUAL BEATS (PASS 1)
        # -------------------------------------------------------------
        set_active_render_lock(job_id, stage="PLATES")
        await repository.create_stage(job_id, "PLATES")
        await repository.update_job_status(job_id, JobStatus.RUNNING, "PLATES")
        scenes = []
        for s_idx, s in enumerate(manifest.get("sentences", [])):
            s_text = s.get("text", "")
            for b_idx, b in enumerate(s.get("beats", [])):
                _raise_if_cancelled(job_id)
                rendered_path = await render_beat_pass1(b, job_dir)
                plate_png = os.path.join(job_dir, "beats", f"{b['id']}_plate.png")
                preview_url = f"jobs/{job_id}/beats/{b['id']}_plate.png" if os.path.exists(plate_png) else rendered_path.replace("\\", "/")
                five_block_prompt = build_five_block_shot_prompt(
                    beat=b,
                    style_id=manifest.get("unified_style", "u1_documentary"),
                    aspect_ratio=aspect_ratio,
                    topic=topic,
                )
                scenes.append({
                    "scene_index": len(scenes),
                    "badge": b.get("headline") or f"BEAT {len(scenes) + 1}",
                    "title": b.get("headline") or f"Beat {len(scenes) + 1}",
                    "text": s_text if b_idx == 0 else "",
                    "prompt": b.get("visual_prompt") or b.get("prompt") or b.get("highlight", ""),
                    "search_query": b.get("search_query", ""),
                    "beat_type": b.get("type", ""),
                    "five_block_prompt": five_block_prompt,
                    "sound_design": b.get("sound_design"),
                    "is_climax_entry": bool(b.get("is_climax_entry")),
                    "image_path": preview_url,
                    "duration": float(b.get("duration", 1.5))
                })

        _raise_if_cancelled(job_id)

        # -------------------------------------------------------------
        # STEP 4: TIMELINES & 2-PASS MASTER ASSEMBLY (FFMPEG)
        # -------------------------------------------------------------
        set_active_render_lock(job_id, stage="FFMPEG")
        await repository.create_stage(job_id, "FFMPEG")
        await repository.update_job_status(job_id, JobStatus.RUNNING, "FFMPEG")

        final_video_path = f"{output_dir}/instant_{job_id}.mp4"
        assembled = await assemble_final_pass2(manifest, job_dir, final_video_path)
        if not assembled or not os.path.exists(final_video_path):
            logger.warning(f"[Instant Pipeline] Fallback render engaging for Job {job_id}")
            await render_video_from_scenes(job_id, scenes, voice_path, final_video_path, aspect_ratio=aspect_ratio)
            # The scene fallback has narration only: no captions, music or sound effects.
            manifest["render_report"] = {
                "renderer": "fallback_scenes",
                "captions_burned": False,
                "music_path": None,
                "sfx_planned": sum(
                    1 for s in manifest.get("sentences", []) for b in s.get("beats", [])
                    if str(b.get("sfx") or "").strip().lower() not in ("", "none")
                ),
                "sfx_mixed": 0,
                "sfx_missing_files": [],
            }

        # Check the real file for captions, sound effects, music and sync before review.
        from backend.engine.delivery_check import check_delivery
        try:
            delivery_check = await asyncio.to_thread(check_delivery, final_video_path, manifest)
        except Exception as dc_err:
            logger.warning(f"[Instant Pipeline] Delivery check could not run for Job {job_id}: {dc_err}")
            delivery_check = None
        manifest["delivery_check"] = delivery_check
        if delivery_check and not delivery_check.get("ok"):
            failed = [k for k, v in delivery_check["items"].items() if v.get("status") == "fail"]
            logger.warning(f"[Instant Pipeline] Job {job_id} delivery check failed: {', '.join(failed)}")
        save_manifest(manifest, job_dir)

        # Verify master MP4 and ensure intermediate build files are purged to protect D: drive
        if os.path.exists(final_video_path) and os.path.getsize(final_video_path) > 0:
            freed = cleanup_job_temp_files(job_dir)
            logger.info(f"[Instant Pipeline] Master verified ({final_video_path}). Cleaned intermediate chunks ({freed/(1024*1024):.1f} MB freed).")

        # -------------------------------------------------------------
        # STEP 5: AUTOMATED HIGH-CTR THUMBNAIL PACKAGER (16:9 + 9:16)
        # -------------------------------------------------------------
        thumbnails_data = None
        try:
            thumbnails_data = await generate_job_thumbnails(
                job_id=job_id,
                manifest=manifest,
                job_dir=job_dir,
                output_dir=output_dir
            )
            logger.info(f"[Instant Pipeline] Generated 3 thumbnail variants (16:9 + 9:16) for Job {job_id}")
        except Exception as th_err:
            logger.warning(f"[Instant Pipeline] Automated thumbnail packager error: {th_err}")

        # Long-Term D: Partition Guard: Archive jobs older than last 8
        arch_res = archive_older_job_outputs(output_dir=output_dir, max_kept=8)
        if arch_res.get("archived_count", 0) > 0:
            logger.info(f"[Instant Pipeline] D: drive safeguard: Archived {arch_res['archived_count']} videos ({arch_res['freed_mb']} MB freed).")

        # Build OpenCut timeline for web editor scrubbing
        opencut_timeline = build_opencut_timeline(
            job_id=job_id,
            shot_list=scenes,
            audio_path=voice_path,
        )
        opencut_path = f"{output_dir}/opencut_{job_id}.json"
        with open(opencut_path, "w", encoding="utf-8") as f:
            json.dump(opencut_timeline, f, indent=2)
        await repository.add_asset(job_id, "opencut_timeline", opencut_path, opencut_timeline)

        # Generate 5-Part Publishing Kit (`video-publishing-kit` skill)
        publishing_kit = generate_publishing_kit(manifest, thumbnails_data=thumbnails_data)
        manifest["publishing_kit"] = publishing_kit
        save_manifest(manifest, job_dir)

        # Save master video asset with rich QC1 metadata
        hook_sentence = manifest["sentences"][0]["text"] if manifest.get("sentences") else f"The truth about {topic}"
        full_narration = " ".join(s.get("text", "") for s in manifest.get("sentences", []))

        await repository.add_asset(job_id, "VIDEO", final_video_path, {
            "aspect_ratio": aspect_ratio,
            "genre": manifest.get("genre", genre),
            "unified_style": manifest.get("unified_style", unified_style),
            "is_preview_sample": bool(preview_sample),
            "full_target_duration": duration,
            "title": topic,
            "duration": total_audio_duration,
            "video_url": f"/output/instant_{job_id}.mp4",
            "scenes": scenes,
            "style_preset": style_preset,
            "script": {
                "hook": hook_sentence,
                "body": full_narration,
                "cta": "Follow for more declassified files."
            },
            "voice": voice,
            "fact_dossier": manifest.get("fact_dossier"),
            "thumbnails": thumbnails_data,
            "publishing_kit": publishing_kit,
            "qa_report": manifest.get("qa_report"),
            "delivery_check": manifest.get("delivery_check"),
            "render_report": manifest.get("render_report"),
            "sound_architecture": manifest.get("sound_architecture"),
            "opencut_timeline": opencut_path,
            "manifest_path": os.path.join(job_dir, "manifest.json"),
        })

        _raise_if_cancelled(job_id)

        # Advance stage to QC1 with pending approval
        await repository.create_stage(job_id, "QC1")
        await repository.update_job_status(job_id, JobStatus.RUNNING, "QC1")
        await repository.create_approval(job_id, "QC1")

        logger.info(f"[Instant Pipeline] Completed successfully for Job {job_id}. Ready at QC1.")
        return {
            "success": True,
            "job_id": job_id,
            "title": topic,
            "duration": total_audio_duration,
            "video_path": final_video_path,
            "stage": "QC1"
        }
    except Exception as e:
        cancelled = isinstance(e, JobCancelledError) or is_job_cancelled(job_id)
        if cancelled:
            logger.info(f"[Instant Pipeline] Job {job_id} cancelled by user.")
        else:
            logger.error(f"[Instant Pipeline] CRASHED on Job {job_id}: {e}", exc_info=True)
        stage_label = "CANCELLED" if cancelled else "ERROR"
        await repository.update_job_status(job_id, JobStatus.FAILED, stage_label)
        try:
            db_job = await repository.get_job(job_id)
            if db_job:
                cfg = dict(db_job.config_json or {})
                cfg["last_error"] = str(e)[:260]
                await repository.update_job_config(job_id, cfg)
            await repository.log_event(job_id, "ERROR", f"Instant pipeline error: {str(e)[:200]}")
        except Exception:
            logger.debug("Ignored non-fatal error", exc_info=True)
        return {
            "success": False,
            "job_id": job_id,
            "error": str(e),
            "stage": "CANCELLED" if cancelled else "FAILED"
        }
