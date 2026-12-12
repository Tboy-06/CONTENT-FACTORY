"""Which harvested rows teach nothing about editing.

Shared by scripts/prepare_training_set.py (they are left out of training) and
backend/engine/vault_graph.py (they are never shown to a model as examples).
"""
import json
import re
from typing import Any, Dict, Optional

_EDIT_WORDS = re.compile(
    r"\b(beat|beats|cut|cuts|scene|shot|clip|video|edit|music|voice|caption|subtitle|sfx|sound|"
    r"slower|faster|pace|pacing|zoom|transition|hook|intro|outro|b-?roll|image|footage|timeline|"
    r"render|genre|shorts?|thumbnail|title|redo|replace|swap|trim|shorten|lengthen|louder|quieter)\b",
    re.IGNORECASE,
)


def junk_reason(row: Dict[str, Any]) -> Optional[str]:
    """Why a harvested row teaches nothing about editing (None = keep it).

    Found in the December 2026 review of dataset.jsonl:
    - children's-story prompts turned into "hooks" (3,276 rows);
    - general questions ("Give three tips for staying healthy") paired with Copilot edit
      actions, which teaches the model to answer anything with edit commands (1,176 rows);
    - "editing rules" rows whose rules are the harvester's 7 hard-coded sentences (242 rows);
    - Reddit writing prompts turned into beat sheets;
    - "scene" sound-and-cut sheets (794 rows) whose shot types, grades and sounds came from a
      fixed rotation in the harvester, not from the video. They taught a shot type the
      renderer does not have (forensic_doc) and the new brain copied the rotation badly.
    """
    instr = str(row.get("instruction") or row.get("prompt") or "")
    inp = str(row.get("input") or "")
    out = row.get("output") if row.get("output") is not None else row.get("response")
    out_text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False) if out is not None else ""
    if re.search(r"young children|children's story|bedtime story|educational story", inp, re.IGNORECASE):
        return "children_story"
    if "copilot actions" in instr.lower() and not _EDIT_WORDS.search(inp):
        return "copilot_unrelated_question"
    if '"category": "editing_rules"' in out_text or "'category': 'editing_rules'" in out_text:
        return "templated_editing_rules"
    if isinstance(out, dict) and out.get("category") == "editing_rules":
        return "templated_editing_rules"
    if re.match(r"\s*\[\s*WP\s*\]", inp):
        return "reddit_writing_prompt"
    if '"scene_count"' in out_text and '"beat_1"' in out_text:
        return "rotation_scene_sheet"
    return None
