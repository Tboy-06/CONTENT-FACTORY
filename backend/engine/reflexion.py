"""
CONTENT-FACTORY Engine: Reflexion & Editorial Mistake Logger (reflexion.py)
----------------------------------------------------------------------------
Implements Verbal Reinforcement Learning (Reflexion) and continuous mistake logging
for autonomous documentary production (0 MB VRAM, 0 API cost).

Architecture:
1. Logs self-critic catches and human user corrections into `director_vault/mistakes/`
   with occurrence counters and YAML frontmatter.
2. Appends instruction-tuning pairs to configured `dataset_file` & `reflexion_log_file`.
3. Provides deterministic `audit_and_heal_beats` to auto-correct pacing, typography, and retention errors.
4. Supplies top-ranked learned mistake rules for BM25 Vault-RAG injection into planner & copilot.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple
from backend.config import get_settings

logger = logging.getLogger("engine.reflexion")

_CFG = get_settings()
VAULT_MISTAKES_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "director_vault", "mistakes")
)
USER_PREFERENCES_FILE = os.path.abspath(
    os.path.join(os.path.dirname(VAULT_MISTAKES_DIR), "user_preferences.json")
)
DATASET_FILE = _CFG.dataset_file
REFLEXION_LOG_FILE = _CFG.reflexion_log_file


def _slugify(text: str, max_words: int = 6) -> str:
    """Creates a clean filename slug from a rule or lesson string."""
    clean = re.sub(r"[^a-zA-Z0-9\s_-]", "", text.lower()).strip()
    words = clean.split()[:max_words]
    return "_".join(words) if words else "rule_unspecified"


def log_editorial_mistake(
    category: str,
    context_topic: str,
    bad_state: Any,
    fixed_state: Any,
    lesson_rule: str,
    occurrences: int = 1
) -> Dict[str, Any]:
    """
    Logs an editorial mistake caught by the Auto-Critic or human user edits.
    1. Updates or creates an interlinked Markdown rule in director_vault/mistakes/.
    2. Appends an instruction-tuning record to dataset.jsonl and reflexion_log.jsonl.
    """
    os.makedirs(VAULT_MISTAKES_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(REFLEXION_LOG_FILE), exist_ok=True)

    slug = _slugify(lesson_rule)
    rule_filename = f"rule_{slug}.md"
    rule_filepath = os.path.join(VAULT_MISTAKES_DIR, rule_filename)

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    total_occurrences = occurrences

    # If rule already exists, increment occurrences and retain initial creation date
    created_at = now_iso
    if os.path.exists(rule_filepath):
        try:
            with open(rule_filepath, "r", encoding="utf-8") as rf:
                content = rf.read()
            m_occ = re.search(r"occurrences:\s*(\d+)", content)
            if m_occ:
                total_occurrences = int(m_occ.group(1)) + occurrences
            m_created = re.search(r"created_at:\s*([^\n]+)", content)
            if m_created:
                created_at = m_created.group(1).strip()
        except Exception as e:
            logger.warning(f"[Reflexion] Error reading existing rule {rule_filename}: {e}")

    # Serialize bad and fixed states cleanly
    bad_str = json.dumps(bad_state, indent=2) if isinstance(bad_state, (dict, list)) else str(bad_state)
    fixed_str = json.dumps(fixed_state, indent=2) if isinstance(fixed_state, (dict, list)) else str(fixed_state)

    rule_md = f"""---
category: {category}
occurrences: {total_occurrences}
created_at: {created_at}
last_updated: {now_iso}
context_topic: {context_topic}
---
# Mistake Rule: {lesson_rule}

## Category & Frequency
- **Category:** `#{category}`
- **Occurrences Caught:** {total_occurrences}
- **Last Encountered Topic:** [[topics/{_slugify(context_topic)}|{context_topic}]]

## Bad Pattern (Mistake Caught)
```json
{bad_str}
```

## Corrected State (Optimal Heuristic)
```json
{fixed_str}
```

## Permanent Director Directive
> **Rule:** {lesson_rule}
"""

    try:
        from backend.engine.failsafe import atomic_append_jsonl
        tmp_md = f"{rule_filepath}.tmp.{os.getpid()}"
        with open(tmp_md, "w", encoding="utf-8") as f:
            f.write(rule_md.strip() + "\n")
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp_md, rule_filepath)
        logger.info(f"[Reflexion] Saved mistake rule to {rule_filepath} (occurrences={total_occurrences})")
    except Exception as e:
        logger.error(f"[Reflexion] Failed writing markdown rule: {e}")

    # Append to training datasets for offline and future LoRA fine-tuning
    tuning_record = {
        "task": "copilot",
        "house": "HOUSE_5_COPILOT_AND_REFLEXION",
        "sub_room": "reflexion_mistake_fixes",
        "timestamp": now_iso,
        "category": category,
        "occurrences": total_occurrences,
        "instruction": f"Avoid this editorial mistake: {lesson_rule}",
        "input": json.dumps({"topic": context_topic, "bad_state": bad_state}),
        "output": json.dumps({"lesson": lesson_rule, "healed_state": fixed_state}),
        "prompt": f"Act as an expert documentary short director. Fix this editorial mistake for topic '{context_topic}': {lesson_rule}",
        "response": json.dumps({"corrected": fixed_state, "rule": lesson_rule, "category": category})
    }

    try:
        from backend.engine.failsafe import atomic_append_jsonl
        atomic_append_jsonl(REFLEXION_LOG_FILE, tuning_record)
    except Exception as e:
        logger.warning(f"[Reflexion] Could not append to reflexion_log.jsonl: {e}")

    try:
        from backend.engine.failsafe import atomic_append_jsonl
        if os.path.exists(os.path.dirname(DATASET_FILE)):
            atomic_append_jsonl(DATASET_FILE, tuning_record)
    except Exception as e:
        logger.warning(f"[Reflexion] Could not append to dataset.jsonl: {e}")

    return {
        "rule_file": rule_filename,
        "category": category,
        "occurrences": total_occurrences,
        "lesson": lesson_rule,
        "context_topic": context_topic
    }


def get_learned_mistakes(query_topic: str = "", limit: int = 5) -> List[Dict[str, Any]]:
    """
    Scans director_vault/mistakes/ and retrieves top learned mistake rules.
    Sorts by occurrence frequency and relevance to `query_topic`.
    """
    if not os.path.exists(VAULT_MISTAKES_DIR):
        return []

    rules: List[Dict[str, Any]] = []
    q_words = set(re.findall(r"\b\w{3,}\b", query_topic.lower())) if query_topic else set()

    for fn in os.listdir(VAULT_MISTAKES_DIR):
        if not fn.endswith(".md"):
            continue
        fp = os.path.join(VAULT_MISTAKES_DIR, fn)
        try:
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()

            category = "editorial"
            m_cat = re.search(r"category:\s*([^\n]+)", content)
            if m_cat:
                category = m_cat.group(1).strip()

            occurrences = 1
            m_occ = re.search(r"occurrences:\s*(\d+)", content)
            if m_occ:
                occurrences = int(m_occ.group(1))

            m_rule = re.search(r"# Mistake Rule:\s*([^\n]+)", content)
            lesson = m_rule.group(1).strip() if m_rule else fn.replace("rule_", "").replace(".md", "").replace("_", " ")

            m_topic = re.search(r"context_topic:\s*([^\n]+)", content)
            topic = m_topic.group(1).strip() if m_topic else ""

            # Score relevance based on occurrences + query overlap
            relevance_score = float(occurrences) * 2.0
            if q_words:
                content_words = set(re.findall(r"\b\w{3,}\b", content.lower()))
                overlap = len(q_words.intersection(content_words))
                relevance_score += overlap * 5.0

            rules.append({
                "file": fn,
                "category": category,
                "occurrences": occurrences,
                "lesson": lesson,
                "context_topic": topic,
                "score": relevance_score
            })
        except Exception as e:
            logger.debug(f"[Reflexion] Error parsing mistake file {fn}: {e}")

    rules.sort(key=lambda r: r["score"], reverse=True)
    return rules[:limit]


def audit_and_heal_beats(
    beats: List[Dict[str, Any]],
    topic: str = "Documentary"
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Automated Self-Critic & Healing Hook:
    Audits beat sequence for objective editorial mistakes and auto-corrects them in-place:
    1. Consecutive identical beat types / templates (Pacing Monotony) -> Auto-diversify.
    2. Headline / Highlight text overflow (Typography Clipping) -> Auto-trim punchy text.
    3. Sluggish durations (> 4.0s) without camera movement -> Auto-inject 3D camera shader.
    Logs each caught failure pattern to director_vault/mistakes/ and dataset.jsonl.
    """
    if not beats:
        return beats, []

    healed_beats: List[Dict[str, Any]] = [dict(b) for b in beats]
    logged_mistakes: List[Dict[str, Any]] = []

    # Alternative templates for motion cards when duplicate is caught
    card_template_rotation = ["stat_counter", "quote_box", "3_item_list", "workflow_stepper", "red_slam_word", "star_badge"]

    for i in range(len(healed_beats)):
        beat = healed_beats[i]

        # -------------------------------------------------------------
        # Rule 1: Pacing Monotony (Consecutive Identical Types/Templates)
        # -------------------------------------------------------------
        if i > 0:
            prev_beat = healed_beats[i - 1]
            prev_type = prev_beat.get("type", "")
            curr_type = beat.get("type", "")
            prev_tmpl = prev_beat.get("template", "")
            curr_tmpl = beat.get("template", "")

            # Check consecutive motion cards with identical template
            if curr_type == "motion_card" and prev_type == "motion_card" and curr_tmpl == prev_tmpl:
                bad_state = {"beat_index": i, "prev_template": prev_tmpl, "curr_template": curr_tmpl}
                # Pick different template
                new_tmpl = next((t for t in card_template_rotation if t != curr_tmpl), "stat_counter")
                beat["template"] = new_tmpl
                fixed_state = {"beat_index": i, "prev_template": prev_tmpl, "new_template": new_tmpl}
                
                lesson = f"Avoid consecutive identical motion card templates ('{curr_tmpl}'); rotate to '{new_tmpl}' to maintain visual velocity."
                logged = log_editorial_mistake("pacing_monotony", topic, bad_state, fixed_state, lesson)
                logged_mistakes.append(logged)

            # Check 3 consecutive identical types (e.g. 3 treated_images in a row)
            elif i >= 2 and curr_type == prev_type and prev_type == healed_beats[i - 2].get("type", ""):
                bad_state = {"beat_index": i, "repeated_type": curr_type, "count": 3}
                beat_genre = (beat.get("genre") or "crime_doc").lower()
                if curr_type == "treated_image":
                    if beat_genre == "crime_doc":
                        new_type = "declassified_scan"
                        beat["type"] = new_type
                        if not beat.get("text"):
                            beat["text"] = beat.get("headline", topic.upper()[:24])
                    else:
                        new_type = "motion_card"
                        beat["type"] = new_type
                        beat["template"] = "quote_box" if beat_genre in ("comedy_skit", "movie_cinema") else "stat_counter"
                        if not beat.get("headline"):
                            beat["headline"] = topic.upper()[:24]
                else:
                    new_type = "treated_image"
                    beat["type"] = new_type
                fixed_state = {"beat_index": i, "diversified_to": new_type}

                lesson = f"Never allow 3 consecutive beats of type '{curr_type}'; alternate with '{new_type}' to prevent viewer drop-off."
                logged = log_editorial_mistake("pacing_monotony", topic, bad_state, fixed_state, lesson)
                logged_mistakes.append(logged)

        # -------------------------------------------------------------
        # Rule 2: Typography Overflow (9:16 Canvas Clipping)
        # -------------------------------------------------------------
        headline = beat.get("headline", "")
        if headline and len(headline) > 28:
            bad_state = {"beat_id": beat.get("id"), "headline": headline, "length": len(headline)}
            # Auto-trim to 26 chars at word boundary
            words = headline.split()
            trimmed = ""
            for w in words:
                if len(f"{trimmed} {w}".strip()) <= 26:
                    trimmed = f"{trimmed} {w}".strip()
                else:
                    break
            if not trimmed:
                trimmed = headline[:25].strip()
            beat["headline"] = trimmed.upper()
            fixed_state = {"beat_id": beat.get("id"), "healed_headline": beat["headline"], "length": len(beat["headline"])}

            lesson = "Headline text on 9:16 cards must not exceed 28 characters to avoid layout edge clipping."
            logged = log_editorial_mistake("typography_overflow", topic, bad_state, fixed_state, lesson)
            logged_mistakes.append(logged)

        highlight = beat.get("highlight", "")
        if highlight and len(highlight) > 35:
            bad_state = {"beat_id": beat.get("id"), "highlight": highlight, "length": len(highlight)}
            words = highlight.split()
            trimmed = ""
            for w in words:
                if len(f"{trimmed} {w}".strip()) <= 32:
                    trimmed = f"{trimmed} {w}".strip()
                else:
                    break
            if not trimmed:
                trimmed = highlight[:30].strip()
            beat["highlight"] = trimmed
            fixed_state = {"beat_id": beat.get("id"), "healed_highlight": beat["highlight"], "length": len(beat["highlight"])}

            lesson = "Card highlight badges must not exceed 35 characters to fit high-contrast pill geometry."
            logged = log_editorial_mistake("typography_overflow", topic, bad_state, fixed_state, lesson)
            logged_mistakes.append(logged)

        # -------------------------------------------------------------
        # Rule 3: Sluggish Retention (Durations > 4.0s without 3D camera move)
        # -------------------------------------------------------------
        dur = float(beat.get("duration", 1.5))
        b_type = beat.get("type", "")
        camera_move = beat.get("camera_movement")

        if dur > 4.0 and b_type in ("treated_image", "hero_hook", "ai_video") and not camera_move:
            bad_state = {"beat_id": beat.get("id"), "duration": dur, "camera_movement": None}
            # Inject dynamic 3D camera motion
            beat["camera_movement"] = "orbital"
            fixed_state = {"beat_id": beat.get("id"), "duration": dur, "camera_movement": "orbital"}

            lesson = "Visual shots exceeding 4.0s must include active 3D camera movements (orbital/dolly) to sustain attention."
            logged = log_editorial_mistake("sluggish_retention", topic, bad_state, fixed_state, lesson)
            logged_mistakes.append(logged)

    # Apply user-taught structured preferences on top of deterministic healing
    healed_beats = apply_learned_preferences_to_beats(healed_beats, topic=topic)
    return healed_beats, logged_mistakes


def load_user_preferences() -> Dict[str, Any]:
    """Loads structured user editing preferences learned from past human corrections."""
    from backend.engine.failsafe import safe_load_json
    default_prefs: Dict[str, Any] = {
        "max_headline_words": None,
        "max_beat_duration": None,
        "preferred_grade": None,
        "preferred_voice": None,
        "banned_templates": [],
        "custom_directives": [],
        "updated_at": None,
    }
    loaded = safe_load_json(USER_PREFERENCES_FILE, default=None)
    if isinstance(loaded, dict):
        default_prefs.update(loaded)
    return default_prefs


def delete_learned_mistake(rule_file: str) -> bool:
    """Deletes a learned mistake rule markdown file safely from VAULT_MISTAKES_DIR."""
    safe_name = os.path.basename(str(rule_file or "").strip())
    if not safe_name.endswith(".md"):
        safe_name = f"{safe_name}.md"
    target = os.path.join(VAULT_MISTAKES_DIR, safe_name)
    if os.path.exists(target) and os.path.isfile(target):
        try:
            os.remove(target)
            return True
        except OSError:
            return False
    return False


# Phrases that mark a lasting preference ("from now on...", "never use...").
# Ordinary edit requests ("make it dark", "change the voice") are NOT lessons and
# must not be stored as permanent rules or training data.
_CORRECTION_TRIGGER_KEYWORDS = (
    "always", "never", "from now on", "remember", "i prefer", "i'd prefer", "we prefer",
    "don't ever", "dont ever", "stop using", "stop adding", "avoid ", "no more ",
    "too fast", "too slow", "too long", "too short", "every time", "in future", "going forward",
)

_BEAT_NOUN_RE = r"(?:beats?|cuts?|scenes?|shots?|clips?|plates?)"
_HEADLINE_NOUN_RE = r"(?:headlines?|titles?|cards?|on-screen text|text on screen)"


def should_learn_from_prompt(prompt: str, has_executed_edits: bool = False) -> bool:
    """
    Returns True only when a user prompt states a reusable preference or correction.
    `has_executed_edits` is accepted for compatibility but no longer forces learning:
    doing an edit once is not the same as asking for it on every future video.
    """
    p = (prompt or "").strip().lower()
    if not p or len(p) < 6:
        return False
    return any(kw in p for kw in _CORRECTION_TRIGGER_KEYWORDS)


def _extract_headline_word_limit(fb_lower: str) -> Optional[int]:
    """'keep headlines under 4 words' -> 4. Ignores word limits that are not about headlines."""
    if not re.search(_HEADLINE_NOUN_RE, fb_lower):
        return None
    m = re.search(r"(?:max(?:imum)?|under|at most|no more than|keep[^.]{0,30}?)\s*(\d+)\s+words?", fb_lower)
    if not m:
        return None
    val = int(m.group(1))
    return max(2, min(8, val)) if val <= 12 else None


def _extract_beat_duration_cap(fb_lower: str) -> Optional[float]:
    """
    'keep each cut under 2.5 seconds' -> 2.5. Only reads limits about individual
    beats/cuts/scenes, so 'make the video under 60 seconds' is ignored.
    """
    num = r"(\d+(?:\.\d+)?)\s*(?:s|sec|secs|seconds)\b"
    limit = r"(?:under|max(?:imum)?|faster than|below|shorter than|at most|no longer than|<=?)\s*"
    patterns = (
        _BEAT_NOUN_RE + r"[^.]{0,40}?" + limit + num,  # "cuts ... under 2s"
        limit + num + r"[^.]{0,20}?\b(?:per|each|every|a)\s+" + _BEAT_NOUN_RE,  # "under 2s per cut"
    )
    for pat in patterns:
        m = re.search(pat, fb_lower)
        if m:
            val = float(m.group(1))
            if 0 < val <= 10:
                return round(max(0.8, min(5.0, val)), 2)
    return None


def learn_from_user_correction(
    source: str,
    user_feedback: str,
    context_topic: str = "Documentary",
    before_state: Any = None,
    after_state: Any = None,
) -> Dict[str, Any]:
    """
    Distills a human redo/rejection/chat edit into BOTH:
    1. Structured machine-enforceable rules (`user_preferences.json`), AND
    2. Semantic Vault-RAG & QLoRA training memory (`director_vault/mistakes/` + `dataset.jsonl`).
    """
    from backend.engine.failsafe import atomic_write_json

    feedback_clean = (user_feedback or "").strip()
    if not feedback_clean:
        return {"learned": False}

    fb_lower = feedback_clean.lower()
    prefs = load_user_preferences()

    # 1. Extract headline word-count limit (e.g., "max 3 words", "under 4 words", "shorter headlines")
    word_limit = _extract_headline_word_limit(fb_lower)
    if word_limit:
        prefs["max_headline_words"] = word_limit
    elif "shorter headline" in fb_lower or "headline too long" in fb_lower:
        prefs["max_headline_words"] = 4

    # 2. Extract beat duration cap (e.g., "under 2.4s", "faster than 2.5 seconds", "too slow")
    # Only per-beat limits count; a total video length ("under 60 seconds") is ignored
    beat_cap = _extract_beat_duration_cap(fb_lower)
    if beat_cap:
        prefs["max_beat_duration"] = beat_cap
    elif "too slow" in fb_lower or "faster pacing" in fb_lower or "faster cuts" in fb_lower:
        prefs["max_beat_duration"] = 2.2

    # 3. Extract preferred color grade
    known_grades = ("teal_split", "hard_bw", "amber", "cinema_scope", "action_crush", "skit_warm")
    after_grade = after_state.get("grade") if isinstance(after_state, dict) else None
    for g in known_grades:
        if g in fb_lower or (after_grade == g and ("prefer" in fb_lower or "always" in fb_lower or "grade" in fb_lower)):
            prefs["preferred_grade"] = g
            break

    # 4. Extract banned card templates (e.g. "never use red_slam_word", "stop using star_badge")
    known_templates = ("red_slam_word", "stat_counter", "quote_box", "3_item_list", "workflow_stepper", "star_badge")
    banned = set(prefs.get("banned_templates") or [])
    if any(neg in fb_lower for neg in ("never", "stop", "don't", "dont", "avoid", "no more")):
        for tmpl in known_templates:
            if tmpl in fb_lower or tmpl.replace("_", " ") in fb_lower:
                banned.add(tmpl)
    prefs["banned_templates"] = sorted(banned)

    # 5. Extract preferred voice if provided in after_state
    if isinstance(after_state, dict) and after_state.get("voice"):
        prefs["preferred_voice"] = str(after_state["voice"])

    # 6. Keep concise rolling list of custom human directives
    directives: List[str] = list(prefs.get("custom_directives") or [])
    concise_rule = re.sub(r"\s+", " ", feedback_clean)[:180]
    if concise_rule not in directives:
        directives.insert(0, concise_rule)
    prefs["custom_directives"] = directives[:20]
    prefs["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    atomic_write_json(USER_PREFERENCES_FILE, prefs)

    lesson_text = f"[{source.upper()}] {concise_rule}"
    mistake_info = log_editorial_mistake(
        category=f"user_correction_{source}",
        context_topic=context_topic or "Documentary",
        bad_state=before_state or {"context": "prior_ai_output"},
        fixed_state=after_state or {"applied_preferences": {
            "max_headline_words": prefs.get("max_headline_words"),
            "max_beat_duration": prefs.get("max_beat_duration"),
            "preferred_grade": prefs.get("preferred_grade"),
        }},
        lesson_rule=lesson_text,
    )

    # Invalidate in-memory Vault-RAG cache so the very next generation immediately sees this rule
    try:
        import backend.engine.vault_graph as vg
        vg._last_build_time = 0.0
    except Exception:
        logger.debug("Ignored non-fatal error", exc_info=True)

    return {
        "learned": True,
        "source": source,
        "rule_file": mistake_info["rule_file"],
        "lesson": mistake_info["lesson"],
        "occurrences": mistake_info["occurrences"],
        "active_preferences": prefs,
    }


def update_user_preferences(updates: Dict[str, Any]) -> Dict[str, Any]:
    """
    Directly updates or clears fields in `director_vault/user_preferences.json`
    atomically (with `.bak` fail-safe) and invalidates the Vault-RAG cache.
    """
    from backend.engine.failsafe import atomic_write_json

    prefs = load_user_preferences()
    allowed_keys = {
        "max_headline_words",
        "max_beat_duration",
        "preferred_grade",
        "preferred_voice",
        "banned_templates",
        "custom_directives",
    }
    for k, val in (updates or {}).items():
        if k not in allowed_keys:
            continue
        if k == "max_headline_words":
            prefs[k] = max(2, min(10, int(val))) if val not in (None, "", 0) else None
        elif k == "max_beat_duration":
            prefs[k] = round(max(0.8, min(6.0, float(val))), 2) if val not in (None, "", 0) else None
        elif k in ("preferred_grade", "preferred_voice"):
            cleaned = str(val).strip() if val is not None else ""
            prefs[k] = cleaned if cleaned else None
        elif k in ("banned_templates", "custom_directives"):
            if isinstance(val, list):
                prefs[k] = [str(x).strip() for x in val if str(x).strip()]
            elif val is None:
                prefs[k] = []

    prefs["updated_at"] = datetime.datetime.now(datetime.UTC).isoformat().replace("+00:00", "Z")
    atomic_write_json(USER_PREFERENCES_FILE, prefs)
    try:
        import backend.engine.vault_graph as vg
        vg._last_build_time = 0.0
    except Exception:
        logger.debug("Ignored non-fatal error", exc_info=True)
    return prefs


def apply_learned_preferences_to_beats(
    beats: List[Dict[str, Any]],
    topic: str = "Documentary",
) -> List[Dict[str, Any]]:
    """
    Deterministically applies user-learned preferences (`user_preferences.json`) to every new
    timeline's beats so human corrections stick permanently across future jobs.
    """
    if not beats:
        return beats
    prefs = load_user_preferences()
    max_words = prefs.get("max_headline_words")
    max_dur = prefs.get("max_beat_duration")
    pref_grade = prefs.get("preferred_grade")
    banned_tmpls = set(prefs.get("banned_templates") or [])
    fallback_tmpls = ["stat_counter", "quote_box", "3_item_list", "workflow_stepper", "star_badge", "red_slam_word"]

    out: List[Dict[str, Any]] = []
    for b in beats:
        nb = dict(b)
        if max_words and nb.get("headline"):
            words = str(nb["headline"]).split()
            if len(words) > int(max_words):
                nb["headline"] = " ".join(words[: int(max_words)]).upper()

        if max_dur and nb.get("duration") is not None:
            try:
                cur_d = float(nb["duration"])
                if cur_d > float(max_dur):
                    nb["duration"] = round(float(max_dur), 2)
            except (TypeError, ValueError):
                pass

        if pref_grade and nb.get("type") in ("treated_image", "broll_video", "hero_hook", None):
            nb["grade"] = pref_grade

        if banned_tmpls and nb.get("template") in banned_tmpls:
            replacement = next((t for t in fallback_tmpls if t not in banned_tmpls), "stat_counter")
            nb["template"] = replacement

        out.append(nb)
    return out


def log_system_fallback(
    service_name: str,
    context_topic: str,
    failed_params: Dict[str, Any],
    fallback_used: str,
    error_message: str
) -> Dict[str, Any]:
    """
    Logs an automated fallback event (e.g. ZeroGPU timeout -> Pollinations Flux)
    so future scripts optimize prompts and avoid repeatedly triggering timeouts.
    """
    lesson = f"Service '{service_name}' failed with '{error_message[:60]}'. Use fallback '{fallback_used}' or simplify parameters."
    return log_editorial_mistake(
        category="system_fallback",
        context_topic=context_topic,
        bad_state={"service": service_name, "params": failed_params, "error": error_message[:120]},
        fixed_state={"fallback": fallback_used},
        lesson_rule=lesson
    )
