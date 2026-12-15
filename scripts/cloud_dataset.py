"""
Builds training examples from public datasets, for the cloud notebook
scripts/kaggle_build_dataset.ipynb. Pure functions, no downloads: the notebook streams
the data and calls these, and tests/test_cloud_dataset.py checks them offline.

The aim is a brain that knows how videos are made, not one that only fills in one format.
Every example is tagged with the House it trains:

- HOUSE_1 hooks: real documentary cold opens (YouTube-Commons transcripts, CC-BY).
- HOUSE_2 story: how real videos are split into scenes and storylines (FineVideo).
- HOUSE_3 visuals: full shot plans in the app's exact format, written by a teacher model
  from real documentary narration, plus "the search found nothing, what else?" answers,
  so the modules can ask the brain when they are stuck.
- HOUSE_4 cutting: what an editor did in each real scene, and why (FineVideo).

Examples use the same {"house", "messages"} rows as scripts/prepare_training_set.py, so the
Colab notebook trains on both together.
"""

import json
import os
import re
import sys
from typing import Any, Dict, Iterable, List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_ROOT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.engine.plan_schema import (  # noqa: E402
    BEAT_SCHEMA,
    BEAT_TYPES,
    PLANNER_SYSTEM_PROMPT,
    plan_schema,
    validate_plan,
)
from prepare_training_set import SYSTEM_DIRECTIVE, _EDIT_WORDS, dedupe_key  # noqa: E402
from backend.engine import copilot_prompt as cp  # noqa: E402
from backend.engine.genre_physics import GENRES, physics_lines  # noqa: E402

# Beats that show a photo or clip need a search query; the others are drawn as text.
IMAGE_TYPES = {"hero_hook", "treated_image", "broll_video"}
_BEAT_KEYS = set(BEAT_SCHEMA["properties"].keys())

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def example(house: str, sub_room: str, user_text: str, answer: Any, credit: str = "") -> Dict[str, Any]:
    """One training row. Objects are stored as compact JSON, like prepare_training_set does.
    `credit` keeps the original video link for CC-BY attribution; training ignores it."""
    if isinstance(answer, (dict, list)):
        answer = json.dumps(answer, ensure_ascii=False, separators=(", ", ": "))
    return {
        "house": house,
        "source": sub_room,
        "credit": credit,
        "messages": [
            {"role": "system", "content": SYSTEM_DIRECTIVE},
            {"role": "user", "content": f"[HOUSE: {house} | SUB_ROOM: {sub_room} | GENRE: auto]\n{user_text}"},
            {"role": "assistant", "content": str(answer).strip()},
        ],
    }


def _text(value: Any) -> str:
    """Readable text from the nested shapes FineVideo uses (str, {"description": ...}, lists)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("description", "text", "name", "title"):
            if value.get(key):
                return _text(value[key])
        return ""
    if isinstance(value, list):
        return "; ".join(t for t in (_text(v) for v in value) if t)
    return str(value).strip()


def dedupe(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drop rows whose answer repeats an earlier one (same rule as prepare_training_set)."""
    seen, out = set(), []
    for row in rows:
        key = dedupe_key(row["messages"][-1]["content"])
        if key and key not in seen:
            seen.add(key)
            out.append(row)
    return out


# ---------------------------------------------------------------------------
# YouTube-Commons transcripts -> documentary cold opens
# ---------------------------------------------------------------------------

DOC_WORDS = re.compile(
    r"\b(documentary|history|mystery|mysteries|unsolved|true crime|crime|declassified|disaster|"
    r"investigation|secret|lost|ancient|war|cold war|heist|conspiracy|explained|the story of|"
    r"what happened|incident|expedition|shipwreck|cia|kgb|fbi)\b",
    re.IGNORECASE,
)
# Openings that are channel chatter, not narration.
CHATTER = re.compile(
    r"\b(subscribe|welcome back|hey guys|hi guys|what's up|sponsor|patreon|link in the description|"
    r"smash that|like button|today's video is brought|before we (get started|begin))\b",
    re.IGNORECASE,
)
# A hook that greets instead of opening on the story ("Welcome to...", "Hey dolls, today we're...").
# The training notebook keeps its own copy of this pattern (a test checks they match).
GREETING = re.compile(
    r"^\W*(welcome( back)?\b|hey\b|hi\b|hello\b|howdy\b|what'?s up\b|good (morning|afternoon|evening)\b|"
    r"today,? (we|i)\b|today on\b|in (this|today'?s) (video|episode)\b|my name is\b|i'?m your host\b|"
    r"(so,? )?(guys|everyone|everybody|folks)\b|this is \w+ (and|here)\b)",
    re.IGNORECASE,
)
_NOISE = re.compile(r"\[(music|applause|laughter|inaudible|__)\]|>>|♪", re.IGNORECASE)


def clean_transcript(text: str) -> str:
    text = _NOISE.sub(" ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def opening_narration(text: str, max_words: int = 110, min_words: int = 45) -> str:
    """The first sentences of a transcript, cut at a sentence end, or "" if it is not usable."""
    sentences = re.split(r"(?<=[.!?])\s+", clean_transcript(text))
    out: List[str] = []
    words = 0
    for s in sentences:
        n = len(s.split())
        if words + n > max_words:
            break
        out.append(s)
        words += n
    opening = " ".join(out).strip()
    if words < min_words or CHATTER.search(opening) or GREETING.match(opening) or not opening.endswith((".", "!", "?")):
        return ""
    return opening


def is_documentary(row: Dict[str, Any]) -> bool:
    lang = str(row.get("transcription_language") or row.get("original_language") or "en").lower()
    if not lang.startswith("en"):
        return False
    title = f"{row.get('title') or ''} {row.get('channel') or ''}"
    return bool(DOC_WORDS.search(title)) and len(str(row.get("text") or "").split()) >= 300


_TITLE_TAIL = re.compile(
    r"\s*[|\-–—:]\s*(full |free |complete )?(documentary|doc|history documentary)\b.*$", re.IGNORECASE
)


def clean_title(title: str) -> str:
    """A video title as a topic: no "| Full Documentary" tail, no hashtags."""
    title = re.sub(r"#\w+", "", str(title or ""))
    title = _TITLE_TAIL.sub("", title)
    title = re.sub(r"\((full )?documentary\)|\[(full )?documentary\]", "", title, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", title).strip(" -|:")


def transcript_examples(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not is_documentary(row):
        return []
    title = clean_title(str(row.get("title") or ""))
    opening = opening_narration(str(row.get("text") or ""))
    if not title or not opening:
        return []
    return [example(
        "HOUSE_1_HOOK_PSYCHOLOGY", "documentary_cold_open",
        f"Write the spoken cold open (the first 30 seconds of narration) for a documentary titled: \"{title}\". "
        "Open on the most surprising concrete fact, no greetings.",
        opening,
        credit=str(row.get("video_link") or ""),
    )]


def narration_excerpt(row: Dict[str, Any], max_words: int = 220) -> str:
    """Source notes for a teacher plan: the start of the narration, chatter removed."""
    sentences = re.split(r"(?<=[.!?])\s+", clean_transcript(str(row.get("text") or "")))
    kept = [s for s in sentences if not CHATTER.search(s)]
    return " ".join(" ".join(kept).split()[:max_words])


# ---------------------------------------------------------------------------
# FineVideo annotations -> scene structure and editing knowledge
# ---------------------------------------------------------------------------


def finevideo_meta(row: Dict[str, Any]) -> Dict[str, Any]:
    """The annotation object, whichever way the row wraps it."""
    meta = row.get("json", row)
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except json.JSONDecodeError:
            return {}
    if isinstance(meta, dict) and isinstance(meta.get("content_metadata"), dict):
        meta = meta["content_metadata"]
    return meta if isinstance(meta, dict) else {}


def _scene_summary(scene: Dict[str, Any]) -> Dict[str, Any]:
    out = {
        "title": _text(scene.get("title")),
        "mood": _text(scene.get("mood")),
        "what_happens": _text(scene.get("narrativeProgression")) or _text(scene.get("activities")),
    }
    return {k: v[:300] for k, v in out.items() if v}


def finevideo_examples(row: Dict[str, Any], max_scenes: int = 8) -> List[Dict[str, Any]]:
    meta = finevideo_meta(row)
    title = _text(meta.get("title"))
    description = _text(meta.get("description"))[:500]
    scenes = [s for s in (meta.get("scenes") or []) if isinstance(s, dict)][:max_scenes]
    if not title or not scenes:
        return []
    rows: List[Dict[str, Any]] = []

    structure = [_scene_summary(s) for s in scenes]
    structure = [s for s in structure if s.get("what_happens")]
    if len(structure) >= 2:
        answer: Dict[str, Any] = {"scenes": structure}
        storyline = meta.get("storylines")
        if storyline:
            answer["storyline"] = _text(storyline)[:400]
            climax = _text(storyline.get("climax")) if isinstance(storyline, dict) else ""
            if climax:
                answer["climax"] = climax[:300]
        rows.append(example(
            "HOUSE_2_SCREENWRITER_ARC", "scene_structure",
            f"Break this video into scenes, with the mood and what happens in each.\n"
            f"Title: {title}\nDescription: {description or 'none'}",
            answer,
        ))

    for scene in scenes:
        editing = _text(scene.get("videoEditingDetails"))
        happens = _text(scene.get("activities")) or _text(scene.get("narrativeProgression"))
        if not editing or not happens or len(editing.split()) < 6:
            continue
        rows.append(example(
            "HOUSE_4_SOUND_AND_CUT_EDITOR", "scene_editing",
            f"How should this scene be cut and edited?\nVideo: {title}\n"
            f"Scene: {_text(scene.get('title')) or 'untitled'}\nWhat happens: {happens[:400]}\n"
            f"Mood: {_text(scene.get('mood'))[:200] or 'unknown'}",
            {"editing": editing[:600]},
        ))

    trims = _text(meta.get("trimmingSuggestions"))
    if trims and len(structure) >= 2 and len(trims.split()) >= 8:
        rows.append(example(
            "HOUSE_4_SOUND_AND_CUT_EDITOR", "trim_suggestions",
            "Which parts of this video should be trimmed to make it more dynamic, and why?\n"
            f"Title: {title}\nScenes: " + json.dumps(structure, ensure_ascii=False),
            {"trim": trims[:600]},
        ))

    for qa in meta.get("qAndA") or []:
        if not isinstance(qa, dict):
            continue
        q, a = _text(qa.get("question")), _text(qa.get("answer"))
        if q and a and _EDIT_WORDS.search(q):
            rows.append(example(
                "HOUSE_4_SOUND_AND_CUT_EDITOR", "video_understanding",
                f"About the video \"{title}\": {q}", a,
            ))
    return rows


# ---------------------------------------------------------------------------
# Teacher model -> shot plans in the app's exact format, and search rescue
# ---------------------------------------------------------------------------


def plan_user_prompt(topic: str, notes: str, seconds: int = 45) -> str:
    """The request as the student will see it (close to what planner.py sends)."""
    return (
        f"Plan a {seconds}-second high-retention 9:16 vertical documentary short on the topic: '{topic}'.\n"
        f"[SOURCE NOTES]: {notes}"
    )


def plan_teacher_messages(topic: str, notes: str) -> List[Dict[str, str]]:
    """What the teacher model gets: the planner's full rules, plus the source notes."""
    return [
        {"role": "system", "content": PLANNER_SYSTEM_PROMPT},
        {"role": "user", "content": plan_user_prompt(topic, notes) + (
            "\nUse only facts from the source notes; do not invent numbers or names. "
            "Return only the JSON object."
        )},
    ]


def _first_json(text: str) -> Optional[Any]:
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


PLAN_MIN_SENTENCES = 4


def plan_json_schema() -> Dict[str, Any]:
    """The schema the teacher's answer is locked to: the app's own plan schema, capped at
    14 sentences so a 45-second plan cannot run past the answer length and get cut off."""
    schema = plan_schema(PLAN_MIN_SENTENCES)
    schema["properties"]["sentences"]["maxItems"] = 14
    return schema


def strict_plan_json_schema() -> Dict[str, Any]:
    """plan_json_schema, plus: a photo shot (hero_hook, treated_image, broll_video) must have a
    search_query of at least 3 characters. Uses anyOf and minLength; if the teacher's server
    does not accept that, the notebook falls back to plan_json_schema."""
    import copy

    schema = plan_json_schema()
    beats = schema["properties"]["sentences"]["items"]["properties"]["beats"]
    image, other = copy.deepcopy(beats["items"]), copy.deepcopy(beats["items"])
    image["properties"]["type"] = {"type": "string", "enum": [t for t in BEAT_TYPES if t in IMAGE_TYPES]}
    image["properties"]["search_query"] = {"type": "string", "minLength": 3}
    other["properties"]["type"] = {"type": "string", "enum": [t for t in BEAT_TYPES if t not in IMAGE_TYPES]}
    beats["items"] = {"anyOf": [image, other]}
    return schema


RESCUE_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"queries": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3}},
    "required": ["queries"],
    "additionalProperties": False,
}


def check_teacher_plan(text: str, min_sentences: int = PLAN_MIN_SENTENCES) -> Tuple[Optional[Dict[str, Any]], str]:
    """(plan reduced to the schema's fields, "") or (None, why it was rejected)."""
    plan = _first_json(text)
    if plan is None:
        return None, "no_json" if "{" not in (text or "") else "cut_off_or_broken_json"
    ok, problems = validate_plan(plan, min_sentences)
    if not ok:
        first = problems[0] if problems else ""
        if "needs at least" in first or "not an object" in first:
            return None, "too_few_sentences"
        if "unknown type" in first:
            return None, "unknown_beat_type"
        return None, "missing_text_or_beats"
    sentences = []
    for i, s in enumerate(plan["sentences"]):
        beats = []
        for j, b in enumerate(s.get("beats", [])[:3]):
            beat = {k: v for k, v in b.items() if k in _BEAT_KEYS and v not in (None, "")}
            for key in ("grade", "camera_movement", "sfx"):
                allowed = BEAT_SCHEMA["properties"][key]["enum"]
                if key in beat and beat[key] not in allowed:
                    beat.pop(key)
            if beat["type"] in IMAGE_TYPES and not str(beat.get("search_query") or "").strip():
                # A photo shot with nothing to search for cannot be placed. Drop it, unless it is
                # the opening hook or the sentence's only shot: then the whole plan is unusable.
                if i == 0 and j == 0:
                    return None, "image_beat_without_search_query"
                continue
            beat.setdefault("search_query", "")
            beat.setdefault("visual_prompt", "")
            beats.append(beat)
        if not beats:
            return None, "image_beat_without_search_query"
        sentences.append({"text": str(s["text"]).strip(), "beats": beats})
    if sentences and GREETING.match(sentences[0]["text"]):
        return None, "opens_with_greeting"
    return {"topic": str(plan.get("topic") or "").strip(), "sentences": sentences}, ""


def clean_teacher_plan(text: str, min_sentences: int = PLAN_MIN_SENTENCES) -> Optional[Dict[str, Any]]:
    """The teacher's answer reduced to the schema's fields, or None if it breaks the rules."""
    return check_teacher_plan(text, min_sentences)[0]


def plan_example(topic: str, notes: str, teacher_answer: str) -> Optional[Dict[str, Any]]:
    plan = clean_teacher_plan(teacher_answer)
    if plan is None:
        return None
    plan["topic"] = plan["topic"] or topic
    return example("HOUSE_3_VISUAL_DIRECTOR", "shot_plan", plan_user_prompt(topic, notes), plan)


_TOPIC_IN_PROMPT = re.compile(r"on the topic: '(.*)'\.\n\[SOURCE NOTES\]")


def plan_topic(row: Dict[str, Any]) -> str:
    """The topic a shot-plan row was written for ("" for other rows), so a later run skips it."""
    if row.get("source") != "shot_plan":
        return ""
    m = _TOPIC_IN_PROMPT.search(row["messages"][1]["content"])
    return m.group(1) if m else ""


def rescue_user_prompt(sentence: str, failed_query: str) -> str:
    return (
        f"The photo search \"{failed_query}\" found nothing usable for this narration line:\n"
        f"\"{sentence}\"\n"
        "Give 3 different search queries (2-5 concrete words each: names, places, years, objects) "
        "that could find a real photo or stock clip for it, best first."
    )


def rescue_teacher_messages(sentence: str, failed_query: str) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": "You help a video editor find real archive photos and stock footage. Answer with JSON only."},
        {"role": "user", "content": rescue_user_prompt(sentence, failed_query) + ' Reply as {"queries": ["...", "...", "..."]}.'},
    ]


def rescue_example(sentence: str, failed_query: str, teacher_answer: str) -> Optional[Dict[str, Any]]:
    data = _first_json(teacher_answer)
    queries = data.get("queries") if isinstance(data, dict) else None
    if not isinstance(queries, list):
        return None
    clean = []
    for q in queries:
        q = re.sub(r"\s+", " ", str(q)).strip().strip('"')
        if 2 <= len(q.split()) <= 6 and q.lower() != failed_query.lower() and q not in clean:
            clean.append(q)
    if len(clean) < 2:
        return None
    return example("HOUSE_3_VISUAL_DIRECTOR", "search_rescue",
                   rescue_user_prompt(sentence, failed_query), {"queries": clean[:3]})


def rescue_tasks(plan_row: Dict[str, Any]) -> List[Dict[str, str]]:
    """(sentence, query) pairs from a finished plan, to ask the teacher for alternatives."""
    plan = json.loads(plan_row["messages"][-1]["content"])
    tasks = []
    for s in plan.get("sentences", []):
        for b in s.get("beats", []):
            if b.get("type") in IMAGE_TYPES and b.get("search_query"):
                tasks.append({"sentence": s["text"], "query": b["search_query"]})
                break
    return tasks


# ---------------------------------------------------------------------------
# Copilot chat (HOUSE 5): the teacher answers creators' requests with the app's actions
# ---------------------------------------------------------------------------
# A scenario is what the copilot sees: a timeline made from one of the teacher's own shot plans,
# an uploaded video, or both. The teacher first writes the requests a creator might type, then
# answers each one under the exact instructions the app sends (backend/engine/copilot_prompt.py).
# Only answers the app can carry out, and that do what the request asked, are kept.

COPILOT_KINDS = {
    "beat_edit": "asks to change one or two specific beats, naming them by number (\"beat 5\") or by what is said there",
    "style_edit": "asks for a broader change across several beats (darker look, punchier headlines, more motion cards, different sound)",
    "advice": "asks for advice or an opinion about the video without asking for a change",
    "recut": "asks to re-cut the whole video in another genre (comedy, action, cinematic, crime documentary, explainer)",
    "clone": "asks for a brand-new video on another topic in the same style",
    "upload_edit": "asks to color grade, add burned-in subtitles or cut the silences in the uploaded video",
    "shorts": "asks to cut short vertical clips from the uploaded video (or from a YouTube link they paste)",
    "off_topic": "asks something that has nothing to do with video editing",
    "unclear": "a vague request that cannot be done without one clarifying question",
}
# Kinds whose right answer changes nothing.
NO_ACTION_KINDS = {"advice", "off_topic", "unclear"}
_BEAT_NUMBER = re.compile(r"\bbeats?\s*#?\s*(\d+)(?:\s*(?:-|to|and|&)\s*#?(\d+))?", re.IGNORECASE)
_URL = re.compile(r"https?://\S+")

TEACHER_COPILOT_NOTE = (
    "\n\nYou are writing a reference answer that a smaller model will learn from. Do exactly what the "
    "request asks and nothing more. Keep \"message\" to 1-3 plain sentences and call beats by the "
    "number the user sees (Beat 1 is beat_index 0). Headlines are 1-4 UPPERCASE words. If the request "
    "needs a timeline or video that is not there, or is unclear, or is not about video editing, "
    "explain briefly and use no actions."
)


def plan_manifest(plan_row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A job timeline (the shape copilot_prompt.timeline_context reads) from a shot-plan row."""
    try:
        plan = json.loads(plan_row["messages"][-1]["content"])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        return None
    sentences, beats, total = [], [], 0.0
    for s in plan.get("sentences") or []:
        sb = []
        for b in s.get("beats") or []:
            beat = {k: b[k] for k in ("type", "template", "headline", "highlight", "grade", "sfx") if b.get(k)}
            if b.get("visual_prompt"):
                beat["prompt"] = b["visual_prompt"]
            total += float(b.get("duration") or 1.5)
            sb.append(beat)
        if sb and s.get("text"):
            sentences.append({"text": s["text"], "beats": sb})
            beats += sb
    if len(beats) < 4:
        return None
    return {"topic": plan.get("topic") or plan_topic(plan_row), "total_duration": round(max(total, 20.0), 1),
            "sentences": sentences, "beats": beats}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40] or "clip"


def copilot_scenario(plan_row: Dict[str, Any], seed: int) -> Optional[Dict[str, Any]]:
    """What the copilot sees for one conversation, and which kinds of request to ask about.
    The same plan and seed always give the same scenario."""
    import random
    manifest = plan_manifest(plan_row)
    if manifest is None:
        return None
    rng = random.Random(f"{seed}:{manifest['topic']}")
    situation = rng.choices(["timeline", "both", "video"], weights=[70, 15, 15])[0]
    narration = " ".join(s["text"] for s in manifest["sentences"])
    video = None
    if situation != "timeline":
        vertical = rng.random() < 0.5
        cpm = round(rng.uniform(3, 40), 1)
        video = {
            "filename": f"{_slug(manifest['topic'])}_{rng.choice(['raw', 'final', 'v2', 'export'])}.mp4",
            "duration": round(rng.uniform(40, 900), 1),
            "dimensions": {"width": 1080 if vertical else 1920, "height": 1920 if vertical else 1080},
            "pacing": {"cuts_per_minute": cpm, "avg_cut_interval": round(60 / cpm, 1)},
            "audio": {"words_per_minute": rng.randint(110, 195),
                      "total_silence_seconds": round(rng.uniform(0, 45), 1)},
            "full_text": narration,
        }
    topic = manifest["topic"]
    if situation == "video":
        manifest = None
    kinds = ["beat_edit", "beat_edit", "style_edit", "advice", "recut", "clone", "off_topic", "unclear",
             "upload_edit", "shorts"]
    if situation == "video":
        kinds = ["upload_edit", "upload_edit", "shorts", "advice", "clone", "beat_edit", "off_topic", "unclear"]
    rng.shuffle(kinds)
    return {
        "topic": topic,
        "job_id": rng.randint(11, 480),
        "manifest": manifest,
        "video": video,
        "genre": rng.choice(GENRES),
        "kinds": kinds[:6],
        "credit": plan_row.get("credit", ""),
    }


def copilot_system(scenario: Dict[str, Any]) -> str:
    """The instructions the app would send in this scenario (vault part: the genre's editing rules)."""
    m = scenario.get("manifest")
    return cp.system_prompt(
        "\n".join(physics_lines(scenario["genre"])),
        cp.timeline_context(scenario["job_id"], m) if m else "",
        cp.video_context(scenario["video"]) if scenario.get("video") else "",
    )


def copilot_request_schema(n: int) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": {"requests": {"type": "array", "minItems": n, "maxItems": n, "items": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": list(COPILOT_KINDS)},
                           "text": {"type": "string", "minLength": 4}},
            "required": ["kind", "text"], "additionalProperties": False}}},
        "required": ["requests"], "additionalProperties": False,
    }


def copilot_request_messages(scenario: Dict[str, Any]) -> List[Dict[str, str]]:
    """Ask the teacher for the messages a creator might type in this scenario, one per kind."""
    m, v = scenario.get("manifest"), scenario.get("video")
    seen = []
    if m:
        seen.append(cp.timeline_context(scenario["job_id"], m))
    if v:
        seen.append(cp.video_context(v))
    wanted = "\n".join(f"{i + 1}. kind \"{k}\": the creator {COPILOT_KINDS[k]}"
                       for i, k in enumerate(scenario["kinds"]))
    return [
        {"role": "system", "content": "You write realistic chat messages that video creators send to an AI video-editing assistant. Answer with JSON only."},
        {"role": "user", "content": (
            "The creator has this open in the editor:\n\n" + "\n".join(seen) + "\n\n"
            f"Write {len(scenario['kinds'])} different messages they might type, in this order:\n{wanted}\n\n"
            "Write like a real person typing quickly: short, casual, sometimes lowercase, sometimes vague. "
            "Refer to things that are really on the timeline above. Do not number the messages. "
            'Reply as {"requests": [{"kind": "...", "text": "..."}, ...]}.'
        )},
    ]


def copilot_requests(scenario: Dict[str, Any], teacher_answer: str) -> List[Dict[str, str]]:
    """The requests the teacher wrote, matched to the kinds asked for (others are dropped)."""
    data = _first_json(teacher_answer)
    items = data.get("requests") if isinstance(data, dict) else None
    out = []
    for item, kind in zip(items if isinstance(items, list) else [], scenario["kinds"]):
        text = re.sub(r"\s+", " ", str(item.get("text") if isinstance(item, dict) else "")).strip()
        if isinstance(item, dict) and item.get("kind") == kind and 4 <= len(text) <= 400:
            out.append({"kind": kind, "text": text})
    return out


def copilot_answer_messages(scenario: Dict[str, Any], request: str) -> List[Dict[str, str]]:
    """The app's exact instructions plus a note for the teacher (the note is not trained on)."""
    return [
        {"role": "system", "content": copilot_system(scenario) + TEACHER_COPILOT_NOTE},
        {"role": "user", "content": request},
    ]


def _mentioned_beats(text: str) -> List[int]:
    nums = []
    for a, b in _BEAT_NUMBER.findall(text):
        nums.append(int(a))
        if b:
            nums.append(int(b))
    return nums


def check_copilot_answer(scenario: Dict[str, Any], request: Dict[str, str], teacher_answer: str
                         ) -> Tuple[Optional[Dict[str, Any]], str]:
    """(answer, "passed") if the app can carry it out and it does what the request asked;
    otherwise (None, reason)."""
    answer = cp.parse_answer(teacher_answer)
    if answer is None:
        return None, "not_json"
    n_beats = len((scenario.get("manifest") or {}).get("beats") or [])
    has_video = bool(scenario.get("video"))
    problems = cp.answer_problems(answer, n_beats=n_beats, has_video=has_video, prompt=request["text"])
    if problems:
        return None, problems[0].split(":")[0]
    if set(answer) != {"message", "actions"}:
        return None, "extra_keys"
    names = [a["action"] for a in answer["actions"]]
    kind = request["kind"]
    has_url = bool(_URL.search(request["text"]))
    expected = {
        "beat_edit": "modify_timeline_beats" if n_beats else None,
        "style_edit": "modify_timeline_beats" if n_beats else None,
        "recut": "recut_genre" if n_beats else None,
        "clone": "clone_reference_style",
        "upload_edit": "edit_uploaded_video" if has_video else None,
        "shorts": "slice_viral_shorts" if (has_video or has_url) else None,
    }.get(kind)
    if kind in NO_ACTION_KINDS or expected is None:
        if names:
            return None, "acted_when_it_should_not"
    elif expected not in names:
        return None, "wrong_action"
    if kind == "beat_edit" and n_beats:
        nums = [n for n in _mentioned_beats(request["text"]) if 1 <= n <= n_beats]
        if nums:
            lo, hi = min(nums), max(nums)
            touched = [m["beat_index"] + 1 for a in answer["actions"] if a["action"] == "modify_timeline_beats"
                       for m in a["beat_modifications"]]
            if any(not lo <= t <= hi for t in touched):
                return None, "wrong_beat_number"
    return answer, "passed"


def copilot_example(scenario: Dict[str, Any], request: Dict[str, str], teacher_answer: str
                    ) -> Optional[Dict[str, Any]]:
    answer, _ = check_copilot_answer(scenario, request, teacher_answer)
    if answer is None:
        return None
    return {
        "house": "HOUSE_5_COPILOT_AND_REFLEXION",
        "source": "copilot_chat",
        "credit": scenario.get("credit", ""),
        "topic": scenario.get("topic", ""),   # so a later run skips this plan
        "messages": [
            {"role": "system", "content": copilot_system(scenario)},
            {"role": "user", "content": request["text"]},
            {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False, separators=(", ", ": "))},
        ],
    }


def is_copilot_eval(row: Dict[str, Any], share: int = 20) -> bool:
    """About 1 in `share` copilot rows is held back as a test, the same rows on every run."""
    import hashlib
    key = row["messages"][0]["content"] + "\n" + row["messages"][1]["content"]
    return int(hashlib.sha1(key.encode("utf-8")).hexdigest(), 16) % share == 0

