"""Editing rules for each genre (pacing, cameras, grades, cards, sound).

Kept free of heavy imports so the copilot prompt (backend/engine/copilot_prompt.py) and the cloud
dataset builder (scripts/cloud_dataset.py) can show a model the same rules the app does.
"""
from typing import Dict, List

GENRES = ["crime_doc", "comedy_skit", "action_hype", "movie_cinema", "viral_edu"]

GENRE_EDITING_PHYSICS: Dict[str, Dict[str, str]] = {
    "crime_doc": {
        "pacing_cpm": "18-24 CPM (2.5s - 3.3s interval)",
        "camera": "cosine_in, pan_right, dolly_vertigo",
        "filter": "teal_split, hard_bw, amber",
        "motion_type": "declassified_scan, evidence_board, map_flyover, quote_box",
        "sfx": "thud.wav, whoosh.wav, click.wav",
        "audio_rules": "Archival radio voice filter (300Hz-3200Hz bandpass), dialogue -14 LUFS, music ducking -16dB.",
        "hook_focus": "Curiosity gap, classified document reveal, unsolved anomaly."
    },
    "comedy_skit": {
        "pacing_cpm": "25-35 CPM jump-cuts (1.7s - 2.4s interval)",
        "camera": "snap_zoom (1.35x sudden punch-in on punchlines), cosine_in",
        "filter": "skit_warm (bright, saturated)",
        "motion_type": "red_slam_word, quote_box, treated_image",
        "sfx": "click.wav, whoosh.wav",
        "audio_rules": "0.3s comedic dead-air pause (pause_before: 0.3) right before twist punchline lines.",
        "hook_focus": "Relatable absurdity, dramatic overreaction, comedic premise subversion."
    },
    "action_hype": {
        "pacing_cpm": "40-55 CPM (1.0s - 1.8s beat cuts)",
        "camera": "camera_shake (handheld impact shake), dolly_vertigo, snap_zoom",
        "filter": "action_crush (high-contrast crushed blacks)",
        "motion_type": "red_slam_word, treated_image, stat_counter",
        "sfx": "thud.wav, whoosh.wav",
        "audio_rules": "Heavy bass thud/impact on reveals, rapid whoosh transitions, sidechain ducking -18dB.",
        "hook_focus": "High-velocity danger, immediate physical threat, adrenaline countdown."
    },
    "movie_cinema": {
        "pacing_cpm": "12-18 CPM (3.3s - 5.0s interval)",
        "camera": "orbital, rack_focus_bokeh, cosine_in, cosine_out",
        "filter": "cinema_scope (35mm film grain, anamorphic teal/amber)",
        "motion_type": "2.35:1 widescreen anamorphic letterbox bars, minimal text overlays, treated_image",
        "sfx": "whoosh.wav, none",
        "audio_rules": "Orchestral swell, atmospheric environmental room tone, subtle cinematic sound design.",
        "hook_focus": "Atmospheric mystery, philosophical dilemma, grand cinematic scale."
    },
    "viral_edu": {
        "pacing_cpm": "28-38 CPM (1.8s - 2.5s visual switches)",
        "camera": "cosine_in, snap_zoom",
        "filter": "teal_split, amber",
        "motion_type": "stat_counter, workflow_stepper, 3_item_list",
        "sfx": "click.wav, whoosh.wav, thud.wav",
        "audio_rules": "Punchy compressed vocal presence (-14 LUFS), kinetic text sound sync.",
        "hook_focus": "Counter-intuitive metric, 'How X really works', high-value actionable insight."
    }
}


def physics_lines(genre: str) -> List[str]:
    """The genre block the vault puts at the top of a prompt (crime_doc for unknown genres)."""
    genre = genre if genre in GENRE_EDITING_PHYSICS else "crime_doc"
    p = GENRE_EDITING_PHYSICS[genre]
    return [
        f"\n[OBSIDIAN SECOND BRAIN RAG — ACTIVE GENRE: {genre.upper()}]:",
        f"• EDITING PHYSICS FOR {genre.upper()}:",
        f"  - Target Pacing: {p['pacing_cpm']}",
        f"  - Allowed Cameras: {p['camera']}",
        f"  - Allowed Color Grades: {p['filter']}",
        f"  - Allowed Motion Cards: {p['motion_type']}",
        f"  - Allowed SFX: {p['sfx']}",
        f"  - Audio Mastering Rules: {p['audio_rules']}",
        f"  - Hook Focus: {p['hook_focus']}",
    ]
