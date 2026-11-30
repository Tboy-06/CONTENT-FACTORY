"""
TDD Suite for Mode 3 Antigravity Skill Bridge, Unified U1-U8 Styles,
and the 6 Universal Video Director Engine & API Upgrades.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict, List

import pytest


# ==============================================================================
# T-01: Mode 3 Antigravity Skill Bridge & Unified U1-U8 Style Selector
# ==============================================================================
def test_skill_bridge_discovers_skills_and_unifies_styles(tmp_path: Path):
    from backend.engine.skill_bridge import (
        UNIFIED_DIRECTOR_STYLES,
        discover_antigravity_skills,
        get_skill_prompt_directive,
        normalize_unified_style,
    )

    # Create a mock Antigravity plugin directory with zero hardcoded host paths
    plugin_dir = tmp_path / "universal-video-director"
    skill_dir = plugin_dir / "skills" / "directing-videos"
    skill_dir.mkdir(parents=True)
    (plugin_dir / "plugin.json").write_text(
        json.dumps({"name": "universal-video-director", "displayName": "Universal Video Director"}),
        encoding="utf-8",
    )
    (skill_dir / "SKILL.md").write_text(
        "---\nname: directing-videos\ndescription: Universal video direction.\n---\n# Directing Videos\nAlways enforce single-line captions.",
        encoding="utf-8",
    )

    report = discover_antigravity_skills(plugins_dir=str(tmp_path))
    assert report["status"] == "active"
    assert report["mode"] == "hybrid_mode_3"
    assert any(s["name"] == "directing-videos" for s in report["synced_skills"])

    # Verify all U1..U8 styles exist and legacy genres map cleanly
    expected_u_ids = {
        "auto",
        "u1_documentary",
        "u2_cinema",
        "u3_motion_ui",
        "u4_explainer_2d",
        "u5_stylized_anime",
        "u6_retro_thriller",
        "u7_pixel_world",
        "u8_studio_presenter",
    }
    assert expected_u_ids.issubset(set(UNIFIED_DIRECTOR_STYLES.keys()))
    assert normalize_unified_style("crime_doc") == "u1_documentary"
    assert normalize_unified_style("movie_cinema") == "u2_cinema"
    assert normalize_unified_style("viral_edu") == "u3_motion_ui"
    assert normalize_unified_style("u4_explainer_2d") == "u4_explainer_2d"

    directive = get_skill_prompt_directive("u4_explainer_2d", aspect_ratio="9:16", plugins_dir=str(tmp_path))
    assert "U4" in directive or "2D" in directive
    assert "9:16" in directive


# ==============================================================================
# T-02 (Upgrade #1): Semantic Single-Line Karaoke Caption Regrouping
# ==============================================================================
def test_semantic_single_line_karaoke_grouping_prevents_weak_endings_and_orphans(tmp_path: Path):
    from backend.engine.audio_subs import build_ass_subtitles, group_words_semantically

    sample_words = [
        {"text": "The", "start": 0.00, "duration": 0.14},
        {"text": "secret", "start": 0.15, "duration": 0.30},
        {"text": "inside", "start": 0.46, "duration": 0.32},
        {"text": "the", "start": 0.80, "duration": 0.12},
        {"text": "classified", "start": 0.95, "duration": 0.48},
        {"text": "vault.", "start": 1.45, "duration": 0.40},
    ]

    cues = group_words_semantically(sample_words, aspect_ratio="9:16")
    assert len(cues) >= 2
    for cue in cues:
        words_in_cue = [w["text"].lower().strip(".,!?") for w in cue["words"]]
        # Never strand "the" or "of" at the end of a cue
        assert words_in_cue[-1] not in {"the", "of", "in", "to", "a", "an"}
    # No 1-word trailing orphan when speech is continuous
    assert len(cues[-1]["words"]) >= 2

    ass_out = tmp_path / "captions.ass"
    build_ass_subtitles(sample_words, str(ass_out), play_res_x=1080, play_res_y=1920)
    ass_text = ass_out.read_text(encoding="utf-8")
    assert "WrapStyle: 2" in ass_text
    assert "Dialogue:" in ass_text


# ==============================================================================
# T-03 (Upgrade #5 & U4): 3-Layer Sound Spotting, 0.4s AUDIO CUT & 2D Explainer Plate
# ==============================================================================
def test_three_layer_sound_spotting_and_climax_audio_cut(tmp_path: Path):
    from backend.engine.assembler import build_pass2_audio_filter_complex
    from backend.engine.forensic_canvas import render_2d_explainer_metaphor
    from backend.engine.planner import spot_three_layer_sound

    manifest: Dict[str, Any] = {
        "topic": "How Submarine Cables Work",
        "genre": "u4_explainer_2d",
        "beats": [
            {"id": "beat_01", "type": "explainer_2d", "headline": "99% OF DATA", "duration": 2.0, "act": 1},
            {"id": "beat_02", "type": "declassified_scan", "headline": "SHARK BITES", "duration": 1.6, "act": 2},
            {"id": "beat_03", "type": "map_flyover", "headline": "DEEP TRENCH", "duration": 1.5, "act": 2},
            {
                "id": "beat_04",
                "type": "motion_card",
                "headline": "THE TWIST",
                "duration": 1.2,
                "act": 3,
                "is_climax_entry": True,
            },
        ],
    }

    spotted = spot_three_layer_sound(manifest)
    climax_beat = spotted["beats"][3]
    assert "sound_design" in climax_beat
    assert climax_beat["sound_design"]["ambience"]
    assert climax_beat["sound_design"]["foley_sfx"]
    assert float(climax_beat.get("audio_cut_before_sec", 0.0)) >= 0.35

    # Verify Pass 2 audio filter complex applies the pre-climax silence cut to BGM & SFX bus
    fc, _ = build_pass2_audio_filter_complex(
        all_beats=spotted["beats"],
        has_voice=True,
        has_bgm=True,
        base_input_count=3,
    )
    assert "between(t," in fc
    assert "sidechaincompress" in fc

    # Verify U4 2D Explainer Metaphor renders a valid PNG on CPU (0 MB VRAM)
    plate_out = tmp_path / "u4_plate.png"
    rendered = render_2d_explainer_metaphor(
        headline="99% UNDERSEA FIBER",
        caption="Global internet traffic crosses ocean-floor glass threads",
        output_path=str(plate_out),
        width=1080,
        height=1920,
    )
    assert os.path.exists(rendered)
    assert os.path.getsize(rendered) > 2000


# ==============================================================================
# T-04 (Upgrade #4): 5-Block Standalone Shot Prompt Contract
# ==============================================================================
def test_five_block_standalone_shot_prompt_contract():
    from backend.engine.video_gen import build_five_block_shot_prompt, build_google_flow_handoff

    beat = {
        "id": "beat_01",
        "visual_prompt": "Submersible searchlight sweeping across a sunken Soviet hull",
        "camera_movement": "dolly_vertigo",
        "duration": 4.0,
        "sfx": "riser.wav",
    }
    prompt_5b = build_five_block_shot_prompt(
        beat=beat,
        style_id="u1_documentary",
        aspect_ratio="9:16",
        topic="CIA Project Azorian",
    )
    for required_block in (
        "[STYLE ANCHOR]",
        "[FIRST FRAME]",
        "[TIMED ACTION]",
        "[SFX & AMBIENCE]",
        "[STRICTLY FORBIDDEN]",
    ):
        assert required_block in prompt_5b
    assert "no garbled text" in prompt_5b.lower()

    handoff = build_google_flow_handoff(prompt=prompt_5b, duration=4.0)
    assert "[STYLE ANCHOR]" in handoff["prompt"]


# ==============================================================================
# T-05 (Upgrade #2): Post-Render MP4 Freeze QA & Beat Mapping
# ==============================================================================
def test_map_freeze_intervals_to_offending_beats():
    from backend.engine.assembler import map_freezes_to_beat_indices

    beats = [
        {"id": "beat_01", "duration": 2.0},  # 0.0 - 2.0
        {"id": "beat_02", "duration": 3.0},  # 2.0 - 5.0
        {"id": "beat_03", "duration": 2.0},  # 5.0 - 7.0
    ]
    freezes = [{"start": 2.1, "end": 4.9, "duration": 2.8}]
    offending = map_freezes_to_beat_indices(beats, freezes)
    assert offending == [1]


# ==============================================================================
# T-06 (Upgrades #3 & #6): 20s Sample Preview Cap & 5-Part Publishing Kit
# ==============================================================================
def test_preview_sample_trimming_and_five_part_publishing_kit():
    from backend.engine.publishing_kit import generate_publishing_kit
    from backend.tools.instant_pipeline import trim_manifest_for_preview_sample

    manifest = {
        "job_id": 99,
        "topic": "Operation Mincemeat Declassified",
        "genre": "u1_documentary",
        "aspect_ratio": "9:16",
        "duration_target": 180.0,
        "fact_dossier": {
            "key_dates": ["1943"],
            "key_entities": ["Major William Martin", "British Naval Intelligence"],
            "key_metrics": ["43,000 lives"],
        },
        "sentences": [
            {"id": i, "text": f"Sentence {i} narration text.", "start_time": (i - 1) * 5.5, "duration": 5.5,
             "beats": [
                 {"id": f"beat_{i*2-1:02d}", "duration": 2.7, "headline": f"POINT {i}A"},
                 {"id": f"beat_{i*2:02d}", "duration": 2.8, "headline": f"POINT {i}B"},
             ]}
            for i in range(1, 12)
        ],
    }

    trimmed = trim_manifest_for_preview_sample(manifest, max_seconds=20.0)
    assert trimmed["is_preview_sample"] is True
    assert len(trimmed["sentences"]) <= 4
    assert len(trimmed["beats"]) <= 8

    kit = generate_publishing_kit(manifest)
    assert len(kit["thumbnail_concepts"]) == 3
    assert len(kit["ab_titles"]) == 3
    assert "00:00" in kit["seo_description"]
    assert len(kit["chapters"]) >= 2
    assert len(kit["pinned_comment"]) > 20
    assert len(kit["shorts_crosscut_plan"]) >= 1
    assert len(kit["checklist"]) >= 4


# ==============================================================================
# FastAPI Integration: /api/copilot/antigravity-skills
# ==============================================================================
def test_antigravity_skills_api_endpoint():
    from fastapi.testclient import TestClient
    from backend.main import app

    client = TestClient(app)
    res = client.get("/api/copilot/antigravity-skills")
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "hybrid_mode_3"
    assert isinstance(body["unified_styles"], list)
    assert len(body["unified_styles"]) >= 8
