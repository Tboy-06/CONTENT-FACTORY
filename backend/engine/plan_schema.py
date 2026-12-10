"""
JSON schema for the planner's answer.

llama-server turns a schema into a grammar and can then only produce JSON with this shape:
valid beat types, a text for every sentence, 1-3 beats per sentence. Cloud models get the
same rules in the prompt; this makes the small local model follow them too, instead of
inventing beat types or returning half an object.
"""
from typing import Any, Dict, List, Tuple

BEAT_TYPES = [
    "hero_hook", "treated_image", "broll_video", "motion_card",
    "declassified_scan", "evidence_board", "map_flyover", "explainer_2d",
]
GRADES = ["hard_bw", "teal_split", "amber", "skit_warm", "action_crush", "cinema_scope"]
CAMERA_MOVES = ["push_in", "orbital", "dolly_vertigo", "rack_focus_bokeh", "snap_zoom", "camera_shake"]
SFX = ["thud.wav", "whoosh.wav", "click.wav", "hit.wav"]

_STR = {"type": "string"}

BEAT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": BEAT_TYPES},
        "search_query": _STR,
        "visual_prompt": _STR,
        "template": _STR,
        "headline": _STR,
        "highlight": _STR,
        "grade": {"type": "string", "enum": GRADES},
        "camera_movement": {"type": "string", "enum": CAMERA_MOVES},
        "sfx": {"type": "string", "enum": SFX},
        "duration": {"type": "number"},
    },
    "required": ["type", "search_query", "visual_prompt"],
    "additionalProperties": False,
}

SENTENCE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "text": _STR,
        "beats": {"type": "array", "items": BEAT_SCHEMA, "minItems": 1, "maxItems": 3},
    },
    "required": ["text", "beats"],
    "additionalProperties": False,
}

PLAN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "topic": _STR,
        "sentences": {"type": "array", "items": SENTENCE_SCHEMA, "minItems": 1},
    },
    "required": ["sentences"],
    "additionalProperties": False,
}


def plan_schema(min_sentences: int = 1) -> Dict[str, Any]:
    """PLAN_SCHEMA requiring at least `min_sentences` sentences (small models otherwise
    tend to stop after one)."""
    import copy
    schema = copy.deepcopy(PLAN_SCHEMA)
    schema["properties"]["sentences"]["minItems"] = max(1, int(min_sentences))
    return schema


def validate_plan(plan: Any, min_sentences: int = 1) -> Tuple[bool, List[str]]:
    """Light check of a parsed plan against the rules above, for any model's answer."""
    problems: List[str] = []
    if not isinstance(plan, dict):
        return False, ["plan is not an object"]
    sentences = plan.get("sentences")
    if not isinstance(sentences, list) or len(sentences) < min_sentences:
        return False, [f"needs at least {min_sentences} sentences"]
    for i, s in enumerate(sentences):
        if not isinstance(s, dict) or not str(s.get("text") or "").strip():
            problems.append(f"sentence {i + 1} has no text")
            continue
        beats = s.get("beats")
        if not isinstance(beats, list) or not beats:
            problems.append(f"sentence {i + 1} has no beats")
            continue
        for j, b in enumerate(beats):
            if not isinstance(b, dict) or b.get("type") not in BEAT_TYPES:
                problems.append(f"sentence {i + 1} beat {j + 1} has an unknown type")
    return not problems, problems
