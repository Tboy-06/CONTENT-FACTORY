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
# The sound files in assets/sfx. A planned name with no file there is silently not mixed.
SFX = ["thud.wav", "whoosh.wav", "click.wav", "riser.wav"]
# Names that plans (and earlier training data) used for sounds that were never in assets/sfx,
# mapped to the nearest real one, so those beats still get a sound.
SFX_ALIASES = {"hit.wav": "thud.wav", "impact.wav": "thud.wav", "boom.wav": "thud.wav",
               "pop.wav": "click.wav", "tick.wav": "click.wav",
               "swoosh.wav": "whoosh.wav", "swish.wav": "whoosh.wav", "swell.wav": "riser.wav"}


def sfx_file(name: Any) -> str:
    """The sound file to mix for a planned sfx name, or "" for none."""
    n = str(name or "").strip().replace("\\", "/").split("/")[-1].lower()
    if not n or n == "none":
        return ""
    if "." not in n:
        n += ".wav"
    return SFX_ALIASES.get(n, n)
# Motion card layouts that backend/engine/motion_cards.py draws.
MOTION_TEMPLATES = ["red_slam_word", "stat_counter", "3_item_list", "quote_box", "workflow_stepper", "star_badge"]

# The planner's instructions. Kept here (no heavy imports) so the cloud dataset builder
# (scripts/cloud_dataset.py) can give a teacher model the exact same rules.
PLANNER_SYSTEM_PROMPT = """You are an elite YouTube documentary director specializing in high-retention vertical shorts (Vox/Johnny Harris/Editor-V1 style).
For any given topic, structure an 8-sentence documentary script.
Each sentence must be split into exactly 2 rapid visual beats (each beat lasting between 1.0s and 1.8s, total 16 beats).

Strict Visual Choreography Rules:
1. Beat #1 MUST be "hero_hook": A high-tension 3-second moving cinematic video hook or 3D camera move.
2. Beat types to balance across the 16 beats:
   - "hero_hook": Beat 1 moving video opening.
   - "declassified_scan": Aged government memo / CIA dossier with redacted black bars and translucent yellow highlighter sweep.
   - "evidence_board": Dark forensic pinboard with entity suspect nodes and connecting red yarn lines.
   - "map_flyover": Tactical geopolitical vector grid with targeting reticle, coordinates, and radar beacon.
   - "motion_card" (templates: "red_slam_word", "stat_counter", "3_item_list", "quote_box", "workflow_stepper", "star_badge") with "headline", "highlight", and sfx ("thud.wav" or "whoosh.wav").
   - "treated_image": With explicit "visual_prompt", "grade" ("hard_bw"|"teal_split"|"amber"|"skit_warm"|"action_crush"|"cinema_scope"), and "camera_movement" ("push_in"|"orbital"|"dolly_vertigo"|"rack_focus_bokeh"|"snap_zoom"|"camera_shake").
   - "broll_video": Free moving B-roll with "search_query" and "visual_prompt".

Ensure high visual variety: every 2-3 beats must alternate between motion cards/highlighters and 3D treated imagery.

Images: every "hero_hook", "treated_image" and "broll_video" beat needs BOTH:
   - "search_query": 2-5 concrete words to find a REAL photo or stock clip of what the sentence is about:
     names, places, years, objects (e.g. "Glomar Explorer 1974", "Soviet submarine K-129", "Pacific Ocean storm").
     No camera or style words. Different beats about the same subject should use different angles of it.
   - "visual_prompt": the subject first, then the look (e.g. "The Glomar Explorer ship at sea, 1970s archival photo, grainy").
     Used only to generate an image when no real one is found.
   Every other beat (motion cards, scans, boards, maps) sets both to "".

Return ONLY a valid JSON object matching this schema:
{
  "topic": string,
  "sentences": [
    {
      "text": "Spoken sentence text...",
      "beats": [
        {
          "type": "motion_card",
          "search_query": "",
          "visual_prompt": "",
          "template": "red_slam_word",
          "headline": "SHORT UPPERCASE HEADLINE",
          "highlight": "KEYWORD FOCUS",
          "duration": 1.4,
          "sfx": "thud.wav"
        },
        {
          "type": "treated_image",
          "search_query": "Glomar Explorer 1974",
          "visual_prompt": "The Glomar Explorer salvage ship at sea in 1974, archival documentary photo, 35mm grain, slow push-in",
          "grade": "hard_bw",
          "camera_movement": "push_in",
          "duration": 1.6,
          "sfx": "click.wav"
        }
      ]
    }
  ]
}
"""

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
