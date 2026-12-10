"""What the copilot chat tells the brain, the answer format it must use, and how an answer is checked.

Kept free of heavy imports so the cloud dataset builder (scripts/cloud_dataset.py) gives its
teacher model the exact prompt the app sends, and keeps only answers the app can carry out.
"""
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from backend.engine.genre_physics import GENRES
from backend.engine.plan_schema import BEAT_TYPES, GRADES, MOTION_TEMPLATES, SFX

ACTIONS = ["modify_timeline_beats", "recut_genre", "clone_reference_style", "edit_uploaded_video",
           "slice_viral_shorts"]
STYLE_PRESETS = ["Dark Documentary", "Vintage 35mm", "Cyberpunk Neo-Noir"]
VOICES = ["en-US-AriaNeural", "en-US-ChristopherNeural"]
UPLOAD_GRADES = ["teal_split", "hard_bw", "amber", "none"]
BEAT_FIELDS = ["type", "template", "headline", "highlight", "grade", "sfx", "prompt", "spoken_sentence"]


def _q(values: List[str]) -> str:
    return " | ".join(f'"{v}"' for v in values)


def beat_sentences(manifest: Dict[str, Any]) -> List[str]:
    """What the narrator says during each timeline beat ("" where the timeline does not say)."""
    beats = manifest.get("beats") or []
    said: List[str] = []
    for s in manifest.get("sentences") or []:
        if isinstance(s, dict):
            said += [str(s.get("text") or "")] * max(1, len(s.get("beats") or []))
    if len(said) != len(beats):
        said = [str(b.get("spoken_sentence") or "") for b in beats]
    return said


def timeline_context(job_id: Any, manifest: Dict[str, Any]) -> str:
    """The loaded job's timeline as the copilot sees it: each spoken sentence once, then its beats
    with only the fields they use (short, so prompt and answer fit the brain's training length)."""
    beats = manifest.get("beats") or []
    lines: List[str] = []
    last_said = None
    for idx, (b, said) in enumerate(zip(beats, beat_sentences(manifest))):
        if said and said != last_said:
            lines.append(f'Sentence: "{said[:160]}"')
        last_said = said
        fields = [f"type={b.get('type')}"]
        fields += [f'{k}="{b[k]}"' for k in ("headline", "highlight") if b.get(k)]
        fields += [f"{k}={b[k]}" for k in ("template", "grade", "sfx") if b.get(k)]
        lines.append(f"  Beat {idx + 1} (idx={idx}): " + ", ".join(fields))
    return (
        f"Current Job #{job_id} Topic: \"{manifest.get('topic')}\"\n"
        f"Duration: {manifest.get('total_duration', 50)}s | Beats: {len(beats)}\n"
        f"Timeline:\n" + "\n".join(lines)
    )


def video_context(vc: Dict[str, Any]) -> str:
    """Measurements of a video the user uploaded."""
    pacing = vc.get("pacing", {}) or {}
    audio = vc.get("audio", {}) or {}
    dims = vc.get("dimensions", {}) or {}
    return (
        f"Uploaded Video Telemetry:\n"
        f"- File: {vc.get('filename')}\n"
        f"- Duration: {vc.get('duration')}s | Resolution: {dims.get('width')}x{dims.get('height')}\n"
        f"- Pacing: {pacing.get('cuts_per_minute', 'N/A')} cuts/min (avg cut every {pacing.get('avg_cut_interval', 'N/A')}s)\n"
        f"- Speech: {audio.get('words_per_minute', 'N/A')} WPM | Silences: {audio.get('total_silence_seconds', 'N/A')}s dead air\n"
        f"- Spoken Narration: \"{str(vc.get('full_text', ''))[:350]}\"\n"
    )


def system_prompt(vault_context: str = "", timeline: str = "", video: str = "") -> str:
    """The copilot's instructions, with the vault notes, the loaded timeline and any uploaded video."""
    return f"""You are the elite AI Creative Director & Chief Video Editor of CONTENT-FACTORY.
You can inspect videos and run real editing operations on the video timeline.

{vault_context}

{timeline or "No job timeline is loaded."}
{video or "No video is uploaded."}

ACTIONS YOU CAN TRIGGER (each action is an object with an "action" key plus its parameters):
1. "modify_timeline_beats": change specific beats of the loaded timeline.
   {{"action": "modify_timeline_beats", "beat_modifications": [
     {{"beat_index": 0,  // 0-based: Beat 1 is index 0
      "type": {_q(BEAT_TYPES)},
      "template": {_q(MOTION_TEMPLATES)},  // motion_card layouts
      "headline": "SHORT UPPERCASE HEADLINE",
      "highlight": "KEYWORD",
      "grade": {_q(GRADES)},
      "sfx": {_q(SFX)},
      "prompt": "visual prompt: the subject first, then the look"}}]}}
   Include only the fields that should change.
2. "recut_genre": re-render the whole timeline with another genre's editing style.
   {{"action": "recut_genre", "genre": {_q(GENRES)}}}
3. "clone_reference_style": make a brand-new documentary Short with this video's pacing.
   {{"action": "clone_reference_style", "topic": "new topic", "style_preset": {_q(STYLE_PRESETS)},
    "voice": {_q(VOICES)}}}
4. "edit_uploaded_video": color grade, burn karaoke subtitles or cut silences in the uploaded video.
   {{"action": "edit_uploaded_video", "color_grade": {_q(UPLOAD_GRADES)}, "burn_subtitles": true | false,
    "cut_silences": true | false}}
5. "slice_viral_shorts": cut the 3 best 9:16 Shorts (30-50s) with burned karaoke subtitles from the
   uploaded video or a YouTube URL.
   {{"action": "slice_viral_shorts", "target_count": 3, "youtube_url": "https://..." (optional)}}

RULES:
- modify_timeline_beats and recut_genre need a loaded timeline; edit_uploaded_video needs an uploaded
  video; slice_viral_shorts needs an uploaded video or a YouTube URL. Without them, explain what is
  missing and set "actions": [].
- Change only what the user asked for. If the request is unclear, ask one short question instead.
- Advice, questions and small talk get "actions": [].
- Requests that have nothing to do with video editing get a one-line reply and "actions": [].

OUTPUT FORMAT:
Output strictly a valid JSON object:
{{"message": "What you changed and why it helps retention, or your answer.", "actions": [ ... ]}}
No markdown fences.
"""


_STR = {"type": "string"}


def _action(name: str, props: Dict[str, Any], required: List[str]) -> Dict[str, Any]:
    return {"type": "object", "properties": {"action": {"type": "string", "enum": [name]}, **props},
            "required": ["action"] + required, "additionalProperties": False}


_BEAT_MOD = {
    "type": "object",
    "properties": {
        "beat_index": {"type": "integer", "minimum": 0},
        "type": {"type": "string", "enum": BEAT_TYPES},
        "template": {"type": "string", "enum": MOTION_TEMPLATES},
        "headline": _STR,
        "highlight": _STR,
        "grade": {"type": "string", "enum": GRADES},
        "sfx": {"type": "string", "enum": SFX},
        "prompt": _STR,
        "spoken_sentence": _STR,
    },
    "required": ["beat_index"],
    "additionalProperties": False,
}

# The only answers the app can carry out. Given to llama-server (and the teacher) so every answer
# has this shape.
ANSWER_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "message": {"type": "string", "minLength": 1},
        "actions": {"type": "array", "maxItems": 3, "items": {"anyOf": [
            _action("modify_timeline_beats", {"beat_modifications": {
                "type": "array", "items": _BEAT_MOD, "minItems": 1, "maxItems": 16}}, ["beat_modifications"]),
            _action("recut_genre", {"genre": {"type": "string", "enum": GENRES}}, ["genre"]),
            _action("clone_reference_style", {
                "topic": {"type": "string", "minLength": 3},
                "style_preset": {"type": "string", "enum": STYLE_PRESETS},
                "voice": {"type": "string", "enum": VOICES}}, ["topic"]),
            _action("edit_uploaded_video", {
                "color_grade": {"type": "string", "enum": UPLOAD_GRADES},
                "burn_subtitles": {"type": "boolean"},
                "cut_silences": {"type": "boolean"}}, ["color_grade", "burn_subtitles", "cut_silences"]),
            _action("slice_viral_shorts", {
                "target_count": {"type": "integer", "minimum": 1, "maximum": 5},
                "youtube_url": _STR}, ["target_count"]),
        ]}},
    },
    "required": ["message", "actions"],
    "additionalProperties": False,
}

_ENUMS = {"type": BEAT_TYPES, "template": MOTION_TEMPLATES, "grade": GRADES, "sfx": SFX}
_YOUTUBE = re.compile(r"https?://(www\.)?(youtube\.com|youtu\.be)/\S+")


def answer_schema(n_beats: int = 0, has_video: bool = False, prompt: str = "") -> Dict[str, Any]:
    """ANSWER_SCHEMA narrowed to what can be done right now: timeline edits only when a timeline is
    open (and only on beats it has), video edits only with an uploaded video, shorts only with a
    video or a YouTube link. The local brain then cannot pick an action the app would have to skip."""
    import copy
    schema = copy.deepcopy(ANSWER_SCHEMA)
    keep = []
    for variant in schema["properties"]["actions"]["items"]["anyOf"]:
        name = variant["properties"]["action"]["enum"][0]
        if name in ("modify_timeline_beats", "recut_genre") and n_beats <= 0:
            continue
        if name == "edit_uploaded_video" and not has_video:
            continue
        if name == "slice_viral_shorts" and not (has_video or _YOUTUBE.search(prompt or "")):
            continue
        if name == "modify_timeline_beats":
            variant["properties"]["beat_modifications"]["items"]["properties"]["beat_index"]["maximum"] = n_beats - 1
        keep.append(variant)
    schema["properties"]["actions"]["items"]["anyOf"] = keep
    return schema


def parse_answer(text: str) -> Optional[Dict[str, Any]]:
    """The answer object (fences and chatter around it ignored), or None."""
    clean = re.sub(r"^```(?:json)?|```$", "", (text or "").strip(), flags=re.MULTILINE).strip()
    for candidate in (clean, clean[clean.find("{"):clean.rfind("}") + 1]):
        try:
            obj = json.loads(candidate)
        except (json.JSONDecodeError, TypeError):
            continue
        return obj if isinstance(obj, dict) else None
    return None


def answer_problems(answer: Any, n_beats: int = 0, has_video: bool = False, prompt: str = "") -> List[str]:
    """Why the app could not carry out this answer as written (empty list = it can)."""
    obj = parse_answer(answer) if isinstance(answer, str) else answer
    if not isinstance(obj, dict):
        return ["not_json_object"]
    problems: List[str] = []
    if not str(obj.get("message") or "").strip():
        problems.append("no_message")
    actions = obj.get("actions")
    if not isinstance(actions, list):
        return problems + ["actions_not_a_list"]
    for act in actions:
        name = act.get("action") if isinstance(act, dict) else None
        if name not in ACTIONS:
            problems.append(f"unknown_action:{name}")
            continue
        if name == "modify_timeline_beats":
            mods = act.get("beat_modifications")
            if not n_beats:
                problems.append("timeline_edit_without_timeline")
            if not isinstance(mods, list) or not mods:
                problems.append("no_beat_modifications")
                continue
            for mod in mods:
                if not isinstance(mod, dict):
                    problems.append("beat_modification_not_object")
                    continue
                idx = mod.get("beat_index")
                if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx < max(n_beats, 1):
                    problems.append("beat_index_out_of_range")
                if not any(mod.get(k) for k in BEAT_FIELDS):
                    problems.append("beat_modification_changes_nothing")
                for k, allowed in _ENUMS.items():
                    if mod.get(k) and mod[k] not in allowed:
                        problems.append(f"unknown_{k}:{mod[k]}")
        elif name == "recut_genre":
            if not n_beats:
                problems.append("recut_without_timeline")
            if act.get("genre") not in GENRES:
                problems.append(f"unknown_genre:{act.get('genre')}")
        elif name == "edit_uploaded_video":
            if not has_video:
                problems.append("video_edit_without_video")
            if act.get("color_grade", "none") not in UPLOAD_GRADES:
                problems.append(f"unknown_color_grade:{act.get('color_grade')}")
        elif name == "slice_viral_shorts":
            if not has_video and not _YOUTUBE.search(str(act.get("youtube_url") or "") + " " + prompt):
                problems.append("slice_without_video_or_url")
        elif name == "clone_reference_style":
            if len(str(act.get("topic") or "").strip()) < 3:
                problems.append("clone_without_topic")
            if act.get("style_preset") and act["style_preset"] not in STYLE_PRESETS:
                problems.append(f"unknown_style_preset:{act['style_preset']}")
            if act.get("voice") and act["voice"] not in VOICES:
                problems.append(f"unknown_voice:{act['voice']}")
    return problems
