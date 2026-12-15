"""
Records the user's review decisions as training data for the offline planner model.

Three moments are captured, all appended to `<storage root>/feedback.jsonl`
(C:\\cf_training by default, next to dataset.jsonl):

- The plan as the model first wrote it is kept in the job folder as
  `plan_original.json` (overwritten when a rejected job is re-planned).
- On approval, the original plan and the plan the user approved are stored together.
  Any Review edits (re-rolled prompts, Copilot changes) live in the approved manifest,
  so the difference between the two is the user's correction.
- On rejection, the rejected plan and the user's reason are stored. When the redo of
  that job is approved later, scripts/prepare_training_set.py pairs the two.

Only the fields the planner writes are kept (script text, beat types, prompts,
timing, sound cues); render paths, audio files and cache data are stripped.
Nothing here may break the pipeline: every public function swallows its own errors.
"""

import json
import logging
import os
import threading
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

PLAN_FILENAME = "plan_original.json"
FEEDBACK_FILENAME = "feedback.jsonl"

_TOP_FIELDS = ("topic", "genre", "unified_style", "duration_target", "aspect_ratio")
_SENTENCE_FIELDS = ("id", "text")
_BEAT_FIELDS = (
    "id", "type", "search_query", "visual_prompt", "headline", "highlight", "camera_movement",
    "duration", "sfx", "transition", "act", "is_hero_beat",
)
# Not kept: sound_design is filled in by code after planning (planner.spot_three_layer_sound),
# so the model should not be trained to write it.

_write_lock = threading.Lock()


def _feedback_path() -> str:
    from backend.config import get_settings

    return str(get_settings().storage_root_path / FEEDBACK_FILENAME)


def _job_dir(job_id: int) -> str:
    from backend.engine.assembler import get_job_scratch_dir

    return get_job_scratch_dir(job_id)


def _beat(b: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(b, dict):
        return None
    return {k: b[k] for k in _BEAT_FIELDS if k in b and b[k] not in (None, "")}


def extract_plan(manifest: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The planner's part of a manifest: script and beats, without render state."""
    if not isinstance(manifest, dict):
        return None
    plan: Dict[str, Any] = {k: manifest[k] for k in _TOP_FIELDS if manifest.get(k) not in (None, "")}
    sentences = manifest.get("sentences")
    if isinstance(sentences, list) and sentences:
        out: List[Dict[str, Any]] = []
        for s in sentences:
            if not isinstance(s, dict):
                continue
            item = {k: s[k] for k in _SENTENCE_FIELDS if k in s}
            beats = [x for x in (_beat(b) for b in (s.get("beats") or [])) if x]
            if beats:
                item["beats"] = beats
            out.append(item)
        plan["sentences"] = out
    else:
        beats = [x for x in (_beat(b) for b in (manifest.get("beats") or [])) if x]
        if not beats:
            return None
        plan["beats"] = beats
    return plan


def _append(record: Dict[str, Any]) -> None:
    path = _feedback_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with _write_lock:
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def snapshot_original_plan(job_id: int, manifest: Dict[str, Any]) -> None:
    """Keep the plan exactly as the model wrote it, before any Review edits."""
    try:
        plan = extract_plan(manifest)
        if not plan:
            return
        from backend.engine.failsafe import atomic_write_json

        atomic_write_json(
            os.path.join(_job_dir(job_id), PLAN_FILENAME),
            {"job_id": job_id, "saved_at": int(time.time()), "plan": plan},
        )
    except Exception:
        logger.warning("[Feedback] Could not save the original plan for job %s", job_id, exc_info=True)


def load_original_plan(job_id: int) -> Optional[Dict[str, Any]]:
    path = os.path.join(_job_dir(job_id), PLAN_FILENAME)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        plan = data.get("plan") if isinstance(data, dict) else None
        return plan if isinstance(plan, dict) else None
    except (OSError, ValueError):
        return None


def _base_record(kind: str, job_id: int, plan: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": kind,
        "job_id": job_id,
        "timestamp": int(time.time()),
        "topic": plan.get("topic"),
        "genre": plan.get("genre"),
        "unified_style": plan.get("unified_style"),
        "duration_target": plan.get("duration_target"),
        "aspect_ratio": plan.get("aspect_ratio"),
    }


def record_approval(job_id: int, manifest: Optional[Dict[str, Any]], notes: str = "", source: str = "approve") -> bool:
    """Store the approved plan, with the model's original when there is one. Returns True if written."""
    try:
        approved = extract_plan(manifest)
        if not approved:
            return False
        original = load_original_plan(job_id)
        rec = _base_record("approved", job_id, approved)
        rec.update(
            source=source,
            notes=(notes or "")[:500],
            approved_plan=approved,
            original_plan=original,
            edited=bool(original) and original != approved,
        )
        _append(rec)
        return True
    except Exception:
        logger.warning("[Feedback] Could not record approval for job %s", job_id, exc_info=True)
        return False


def record_rejection(job_id: int, manifest: Optional[Dict[str, Any]], reason: str = "") -> bool:
    """Store the rejected plan and the reason. Returns True if written."""
    try:
        rejected = extract_plan(manifest)
        if not rejected:
            return False
        rec = _base_record("rejected", job_id, rejected)
        rec.update(reason=(reason or "")[:500], rejected_plan=rejected)
        _append(rec)
        return True
    except Exception:
        logger.warning("[Feedback] Could not record rejection for job %s", job_id, exc_info=True)
        return False
