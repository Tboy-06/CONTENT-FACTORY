"""
CONTENT-FACTORY Engine: Mode 3 Hybrid Antigravity Skill Bridge (skill_bridge.py)
--------------------------------------------------------------------------------
Connects Content Factory's web studio to installed
Antigravity plugins (`universal-video-director` & `content-factory`) with:
1. Live `SKILL.md` & reference playbook synchronization (`$0` cost, 0 quota overhead)
2. Direct loading of `qa_and_caption_gate.py` for semantic captions & MP4 freeze QA
3. Unified `U1`-`U8` Production Style & Pacing Catalog (backward-compatible with legacy genres)
4. Optional Mode 3 `google-antigravity` Python SDK agent execution when installed
"""

from __future__ import annotations

import importlib.util
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import get_settings

logger = logging.getLogger("engine.skill_bridge")


UNIFIED_DIRECTOR_STYLES: Dict[str, Dict[str, Any]] = {
    "auto": {
        "id": "auto",
        "code": "AUTO",
        "label": "Auto Director Match",
        "short_label": "Auto Match",
        "category": "Auto",
        "cpm": "Dynamic",
        "legacy_genre": "auto",
        "default_grade": "teal_split",
        "default_preset": "Dark Documentary",
        "desc": "Automatically matches U1-U8 visual language, cut cadence, and sound profile to your topic",
        "style_anchor": (
            "Cinematic 35mm documentary and editorial visual language adapted dynamically to subject matter, "
            "natural volumetric lighting, crisp foreground-background depth separation, authentic film texture"
        ),
    },
    "u1_documentary": {
        "id": "u1_documentary",
        "code": "U1",
        "label": "U1 · Archival Forensic Doc",
        "short_label": "Archival Doc",
        "category": "Documentary & Cinema",
        "cpm": "18-24 cpm",
        "legacy_genre": "crime_doc",
        "default_grade": "teal_split",
        "default_preset": "Dark Documentary",
        "desc": "Declassified dossiers, red-yarn evidence boards, archival photography & radio bandpass EQ",
        "style_anchor": (
            "Archival 35mm investigative documentary photography, Fincher chiaroscuro lighting, "
            "cold cobalt and tungsten contrast, tactile vellum memos, authentic 35mm film grain"
        ),
    },
    "u2_cinema": {
        "id": "u2_cinema",
        "code": "U2",
        "label": "U2 · Cinema & Neo-Noir",
        "short_label": "Cinema / Noir",
        "category": "Documentary & Cinema",
        "cpm": "12-18 cpm",
        "legacy_genre": "movie_cinema",
        "default_grade": "cinema_scope",
        "default_preset": "Vintage 35mm",
        "anamorphic_bars": True,
        "desc": "2.35:1 widescreen letterbox framing, Kodak 35mm halation & slow rack-focus depth moves",
        "style_anchor": (
            "2.35:1 anamorphic 35mm Kodak cinema frame, moody neo-noir chiaroscuro shadows, "
            "organic highlight halation, shallow depth-of-field lens bokeh, deliberate camera movement"
        ),
    },
    "u3_motion_ui": {
        "id": "u3_motion_ui",
        "code": "U3",
        "label": "U3 · Motion UI & Tech",
        "short_label": "Motion UI",
        "category": "Explainer & 2D",
        "cpm": "28-38 cpm",
        "legacy_genre": "viral_edu",
        "default_grade": "teal_split",
        "default_preset": "Minimalist Studio",
        "desc": "Crisp metric counters, multi-step HUD cards, product macro lighting & tactile UI Foley",
        "style_anchor": (
            "Clean high-contrast modern motion-graphics interface and studio macro product cinematography, "
            "crisp geometric typography hierarchy, soft diffused rim lighting, zero visual clutter"
        ),
    },
    "u4_explainer_2d": {
        "id": "u4_explainer_2d",
        "code": "U4",
        "label": "U4 · 2D / Stickman Metaphor",
        "short_label": "2D / Stickman",
        "category": "Explainer & 2D",
        "cpm": "24-34 cpm",
        "legacy_genre": "viral_edu",
        "default_grade": "skit_warm",
        "default_preset": "Minimalist Studio",
        "desc": "CPU-rendered 2D hand-drawn / stickman visual metaphors, causal diagrams & punchy zooms",
        "style_anchor": (
            "Clean 2D hand-drawn expressive vector and stickman visual metaphor on warm tactile studio canvas, "
            "bold dark ink linework, high-contrast color accents, clear single-idea staging"
        ),
    },
    "u5_stylized_anime": {
        "id": "u5_stylized_anime",
        "code": "U5",
        "label": "U5 · Painterly & Anime",
        "short_label": "Painterly / Anime",
        "category": "Stylized & Tech",
        "cpm": "20-28 cpm",
        "legacy_genre": "movie_cinema",
        "default_grade": "cinema_scope",
        "default_preset": "Cyberpunk Neo-Noir",
        "desc": "Atmospheric cel-shaded & painterly background art with volumetric light shafts & orbital depth",
        "style_anchor": (
            "Masterwork stylized cel-shaded anime and painterly editorial illustration, atmospheric volumetric "
            "god-rays, rich color harmony, expressive foreground silhouette staging"
        ),
    },
    "u6_retro_thriller": {
        "id": "u6_retro_thriller",
        "code": "U6",
        "label": "U6 · Retro CRT & Hype",
        "short_label": "Retro CRT / Hype",
        "category": "Stylized & Tech",
        "cpm": "38-52 cpm",
        "legacy_genre": "action_hype",
        "default_grade": "action_crush",
        "default_preset": "Cyberpunk Neo-Noir",
        "desc": "High-velocity impact cuts, analog CRT phosphor tension, kinetic slam cards & camera shake",
        "style_anchor": (
            "High-tension analog CRT phosphor thriller and bleach-bypass cinema aesthetic, crushed obsidian "
            "blacks, neon cyan and crimson rim contrast, kinetic handheld energy"
        ),
    },
    "u7_pixel_world": {
        "id": "u7_pixel_world",
        "code": "U7",
        "label": "U7 · Isometric & Pixel World",
        "short_label": "Pixel / Isometric",
        "category": "Stylized & Tech",
        "cpm": "22-30 cpm",
        "legacy_genre": "viral_edu",
        "default_grade": "skit_warm",
        "default_preset": "Cyberpunk Neo-Noir",
        "desc": "HD-2D 16-bit pixel art & isometric miniature dioramas with warm depth-of-field tilt-shift",
        "style_anchor": (
            "Crisp HD-2D 16-bit pixel art and isometric miniature diorama world, warm volumetric lighting "
            "across sharp pixel architecture, tilt-shift depth, clean readable silhouettes"
        ),
    },
    "u8_studio_presenter": {
        "id": "u8_studio_presenter",
        "code": "U8",
        "label": "U8 · Presenter & Skit",
        "short_label": "Presenter / Skit",
        "category": "Explainer & 2D",
        "cpm": "25-35 cpm",
        "legacy_genre": "comedy_skit",
        "default_grade": "skit_warm",
        "default_preset": "Minimalist Studio",
        "desc": "Conversational studio framing, 1.35x punch-in reactions & tight 0.3s comedic pause timing",
        "style_anchor": (
            "Direct-to-camera studio presenter and expressive character framing, 50mm f/1.8 soft key light "
            "with warm tungsten practicals, crisp conversational energy"
        ),
    },
}

LEGACY_GENRE_TO_UNIFIED: Dict[str, str] = {
    "crime_doc": "u1_documentary",
    "movie_cinema": "u2_cinema",
    "viral_edu": "u3_motion_ui",
    "action_hype": "u6_retro_thriller",
    "comedy_skit": "u8_studio_presenter",
}


def normalize_unified_style(
    style_or_genre: Optional[str],
    topic: str = "",
    resolve_auto: bool = False,
) -> str:
    """
    Normalizes any legacy genre (`crime_doc`, `viral_edu`, ...) or universal style ID (`u1_documentary`..`u8_studio_presenter`)
    into a canonical key in `UNIFIED_DIRECTOR_STYLES`.
    """
    raw = (style_or_genre or "auto").strip().lower()
    if raw in LEGACY_GENRE_TO_UNIFIED:
        return LEGACY_GENRE_TO_UNIFIED[raw]
    if raw in UNIFIED_DIRECTOR_STYLES and raw != "auto":
        return raw

    # Short aliases like u1..u8
    for key, meta in UNIFIED_DIRECTOR_STYLES.items():
        if raw == meta["code"].lower():
            return key

    if not resolve_auto:
        return "auto"

    t = (topic or "").lower()
    if any(k in t for k in ("stickman", "whiteboard", "cartoon", "metaphor", "2d", "diagram")):
        return "u4_explainer_2d"
    if any(k in t for k in ("anime", "ghibli", "manga", "painterly", "illustrated")):
        return "u5_stylized_anime"
    if any(k in t for k in ("pixel", "8-bit", "16-bit", "arcade", "isometric", "retro game")):
        return "u7_pixel_world"
    if any(k in t for k in ("crt", "analog horror", "vhs", "cyber", "hacker", "glitch", "hype")):
        return "u6_retro_thriller"
    if any(k in t for k in ("skit", "funny", "comedy", "pov", "presenter", "podcast")):
        return "u8_studio_presenter"
    if any(k in t for k in ("film", "cinema", "noir", "director", "oscar", "movie")):
        return "u2_cinema"
    if any(k in t for k in ("how ", "why ", "explained", "science", "physics", "economy", "tech", "software")):
        return "u3_motion_ui"
    return "u1_documentary"


def get_unified_style_meta(style_or_genre: Optional[str], topic: str = "") -> Dict[str, Any]:
    resolved = normalize_unified_style(style_or_genre, topic=topic, resolve_auto=True)
    return UNIFIED_DIRECTOR_STYLES.get(resolved, UNIFIED_DIRECTOR_STYLES["u1_documentary"])


def _parse_frontmatter(md_text: str) -> Dict[str, str]:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", md_text, re.DOTALL)
    if not m:
        return {}
    out: Dict[str, str] = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _portable_path_label(p: Path) -> str:
    try:
        rel = p.resolve().relative_to(Path.home().resolve())
        return f"~/{rel.as_posix()}"
    except Exception:
        return p.name


def _resolve_plugins_root(plugins_dir: Optional[str] = None) -> Path:
    if plugins_dir:
        return Path(plugins_dir)
    return Path(get_settings().antigravity_plugins_dir)


def load_qa_gate_module(plugins_dir: Optional[str] = None) -> Optional[Any]:
    """
    Dynamically loads `qa_and_caption_gate.py` from the installed `universal-video-director`
    Antigravity plugin if present on disk.
    """
    root = _resolve_plugins_root(plugins_dir)
    script_path = root / "universal-video-director" / "skills" / "directing-videos" / "scripts" / "qa_and_caption_gate.py"
    if not script_path.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("uvd_qa_and_caption_gate", str(script_path))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    except Exception as exc:
        logger.debug(f"[skill_bridge] Could not load qa_and_caption_gate.py dynamically: {exc}")
    return None


def discover_antigravity_skills(plugins_dir: Optional[str] = None) -> Dict[str, Any]:
    """
    Discovers installed Antigravity video plugins & skills (`universal-video-director`, `content-factory`)
    plus any local workspace skills, returning Mode 3 Hybrid telemetry with zero hardcoded paths.
    """
    root = _resolve_plugins_root(plugins_dir)
    synced_skills: List[Dict[str, Any]] = []
    plugins_found: List[str] = []

    target_plugin_names = ("universal-video-director", "content-factory")
    if root.exists():
        for p_name in target_plugin_names:
            p_dir = root / p_name
            if not p_dir.exists():
                continue
            plugins_found.append(p_name)
            skills_sub = p_dir / "skills"
            if skills_sub.exists():
                for sk_dir in sorted(skills_sub.iterdir()):
                    sk_md = sk_dir / "SKILL.md"
                    if sk_md.is_file():
                        try:
                            raw = sk_md.read_text(encoding="utf-8", errors="ignore")
                            fm = _parse_frontmatter(raw)
                            refs = [r.name for r in (sk_dir / "references").glob("*.md")] if (sk_dir / "references").exists() else []
                            scripts = [s.name for s in (sk_dir / "scripts").glob("*.py")] if (sk_dir / "scripts").exists() else []
                            synced_skills.append({
                                "name": fm.get("name") or sk_dir.name,
                                "plugin": p_name,
                                "description": fm.get("description") or "Synced Antigravity production skill",
                                "references": refs,
                                "scripts": scripts,
                                "portable_path": _portable_path_label(sk_md),
                            })
                        except Exception as exc:
                            logger.debug(f"[skill_bridge] Skill parse warning on {sk_md}: {exc}")

    # Also check workspace skills_dir if any local custom skills were dropped there
    local_skills_dir = get_settings().skills_dir
    if local_skills_dir.exists():
        for sk_md in sorted(local_skills_dir.glob("*/SKILL.md")):
            try:
                raw = sk_md.read_text(encoding="utf-8", errors="ignore")
                fm = _parse_frontmatter(raw)
                synced_skills.append({
                    "name": fm.get("name") or sk_md.parent.name,
                    "plugin": "workspace-local",
                    "description": fm.get("description") or "Workspace custom skill",
                    "references": [],
                    "scripts": [],
                    "portable_path": f"skills/{sk_md.parent.name}/SKILL.md",
                })
            except Exception:
                logger.debug("Ignored non-fatal error", exc_info=True)

    sdk_installed = importlib.util.find_spec("google.antigravity") is not None
    ls_reachable = bool(os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip())
    qa_mod = load_qa_gate_module(plugins_dir=plugins_dir)

    styles_list = [
        {
            "id": k,
            "code": v["code"],
            "label": v["label"],
            "short_label": v["short_label"],
            "category": v["category"],
            "cpm": v["cpm"],
            "legacy_genre": v["legacy_genre"],
            "default_grade": v["default_grade"],
            "default_preset": v["default_preset"],
            "desc": v["desc"],
        }
        for k, v in UNIFIED_DIRECTOR_STYLES.items()
    ]

    return {
        "status": "active" if synced_skills else "builtin_fallback",
        "mode": "hybrid_mode_3",
        "plugins_root_label": _portable_path_label(root),
        "plugins_found": plugins_found,
        "synced_skills_count": len(synced_skills),
        "synced_skills": synced_skills,
        "qa_script_available": qa_mod is not None,
        "sdk_installed": sdk_installed,
        "ls_reachable": ls_reachable,
        "agent_execution_backend": (
            "google_antigravity_sdk"
            if sdk_installed
            else ("antigravity_ls_bridge" if ls_reachable else "skill_synced_zero_cost_router")
        ),
        "unified_styles": styles_list,
    }


def get_skill_prompt_directive(
    style_id: str,
    aspect_ratio: str = "9:16",
    plugins_dir: Optional[str] = None,
) -> str:
    """
    Builds a high-signal director system directive combining the selected `U1`-`U8` style anchor,
    native portrait/landscape framing rules, 3-layer causal sound rules, and live `SKILL.md` excerpts
    from `universal-video-director`.
    """
    meta = get_unified_style_meta(style_id)
    root = _resolve_plugins_root(plugins_dir)
    live_excerpt = ""
    sk_file = root / "universal-video-director" / "skills" / "directing-videos" / "SKILL.md"
    if sk_file.exists():
        try:
            raw = sk_file.read_text(encoding="utf-8", errors="ignore")
            body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", raw, flags=re.DOTALL).strip()
            live_excerpt = body[:700]
        except Exception:
            live_excerpt = ""

    framing_rule = (
        "NATIVE 9:16 VERTICAL SAFE-ZONE: Compose single primary focal subject in upper-middle 65% of frame; "
        "reserve bottom 25% clean for single-line karaoke captions; never crowd 3+ side-by-side columns."
        if aspect_ratio == "9:16"
        else "NATIVE 16:9 CINEMA WIDESCREEN: Compose with rule-of-thirds depth planes, foreground silhouette separation, and clean lower-third margin."
    )

    directive = (
        f"[UNIVERSAL VIDEO DIRECTOR SKILL — {meta['code']} ({meta['label']})]:\n"
        f"- Style Anchor: {meta['style_anchor']}\n"
        f"- Target Cut Cadence: {meta['cpm']} | Aspect Ratio: {aspect_ratio}\n"
        f"- Framing Contract: {framing_rule}\n"
        f"- Sound Spotting: 3-Layer Causal Audio (Room Tone + Material Foley on visual verbs + 0.40s pre-climax AUDIO CUT silence drop).\n"
        f"- Forbidden Visuals: Never ask image/video plates for dense readable paragraphs or watermark text; use clean motion cards for numbers/labels."
    )
    if live_excerpt:
        directive += f"\n[SYNCED ANTIGRAVITY SKILL PLAYBOOK EXCERPT]:\n{live_excerpt}"
    return directive


async def run_antigravity_hybrid_agent(
    prompt: str,
    system_prompt: Optional[str] = None,
    format_json: bool = False,
) -> Optional[str]:
    """
    Mode 3 Optional SDK Execution:
    When `google-antigravity` SDK is installed in `.venv`, runs the prompt through `google.antigravity.Agent`.
    Otherwise returns `None` so `brain.py` routes seamlessly through the Skill-Synced `$0` waterfall.
    """
    if importlib.util.find_spec("google.antigravity") is None:
        return None
    try:
        from google.antigravity import Agent, LocalAgentConfig  # type: ignore

        sys_inst = system_prompt or get_skill_prompt_directive("auto")
        if format_json and "JSON" not in sys_inst.upper():
            sys_inst += "\nReturn strictly valid JSON without markdown code fences."
        cfg = LocalAgentConfig(system_instructions=sys_inst)
        chunks: List[str] = []
        async with Agent(cfg) as agent:
            resp = await agent.chat(prompt)
            async for tok in resp:
                chunks.append(str(tok))
        joined = "".join(chunks).strip()
        return joined or None
    except Exception as exc:
        logger.warning(f"[skill_bridge] Antigravity SDK fallback to skill-synced $0 router: {exc}")
        return None
