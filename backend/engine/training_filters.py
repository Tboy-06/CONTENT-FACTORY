"""Which harvested rows teach nothing about editing.

Shared by scripts/prepare_training_set.py (they are left out of training) and
backend/engine/vault_graph.py (they are never shown to a model as examples).
"""
import json
import os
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
      renderer does not have (forensic_doc) and the new brain copied the rotation badly;
    - "visual rhythm" sheets (1,081 rows) built from 7 hard-coded rules, fixed headlines and
      a cut rate that is ~23 per minute for almost every video.
    """
    instr = str(row.get("instruction") or row.get("prompt") or "")
    inp = str(row.get("input") or "")
    out = row.get("output") if row.get("output") is not None else row.get("response")
    out_text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False) if out is not None else ""
    template = template_answer_reason(out_text)
    if template:
        return template
    if re.search(r"young children|children's story|bedtime story|educational story", inp, re.IGNORECASE):
        return "children_story"
    if "copilot actions" in instr.lower() and not _EDIT_WORDS.search(inp):
        return "copilot_unrelated_question"
    if isinstance(out, dict) and out.get("category") == "editing_rules":
        return "templated_editing_rules"
    if re.match(r"\s*\[\s*WP\s*\]", inp):
        return "reddit_writing_prompt"
    return None


def template_answer_reason(answer: str) -> Optional[str]:
    """Answers the harvester filled from a fixed template, whatever the video said.

    Needs only the answer text, so it also works on test-set items (chat messages).
    """
    if '"category": "editing_rules"' in answer or "'category': 'editing_rules'" in answer:
        return "templated_editing_rules"
    if '"scene_count"' in answer and '"beat_1"' in answer:
        return "rotation_scene_sheet"
    if '"motion_card_rules"' in answer and '"actionable_rules"' in answer:
        return "templated_rhythm_sheet"
    return None


_USABLE_CACHE: Dict[str, Any] = {}


def _answer_key(row: Dict[str, Any]) -> str:
    out = row.get("output") if row.get("output") is not None else row.get("response")
    text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, sort_keys=True)
    return re.sub(r"\s+", " ", text or "").strip().lower()


def usable_counts(dataset_path: str) -> Dict[str, Any]:
    """How many harvested rows training can actually use: not junk, not a repeat, not empty.

    The harvester's own count includes every row it wrote; most are later left out by
    scripts/prepare_training_set.py. Cached until the file changes.
    """
    try:
        st = os.stat(dataset_path)
    except OSError:
        return {"usable_total": 0, "usable_by_house": {}, "left_out": {}}
    stamp = (st.st_mtime_ns, st.st_size)
    cached = _USABLE_CACHE.get(dataset_path)
    if cached and cached[0] == stamp:
        return cached[1]
    by_house: Dict[str, int] = {}
    left_out: Dict[str, int] = {}
    seen = set()
    with open(dataset_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                left_out["unreadable"] = left_out.get("unreadable", 0) + 1
                continue
            reason = junk_reason(row)
            key = _answer_key(row)
            if not reason and len(key) < 20:
                reason = "empty"
            if not reason and key in seen:
                reason = "duplicate"
            if reason:
                left_out[reason] = left_out.get(reason, 0) + 1
                continue
            seen.add(key)
            house = str(row.get("house") or "unknown")
            by_house[house] = by_house.get(house, 0) + 1
    result = {"usable_total": sum(by_house.values()), "usable_by_house": by_house, "left_out": left_out}
    _USABLE_CACHE[dataset_path] = (stamp, result)
    return result
