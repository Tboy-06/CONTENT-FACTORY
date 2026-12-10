"""
Turn the harvested dataset.jsonl into a clean training file and a fixed test set.

    python scripts/prepare_training_set.py            # writes train.jsonl + eval_set.jsonl
    python scripts/prepare_training_set.py --dry-run  # report only

Input and output live in CF_TRAINING_DIR (default C:\\cf_training), never on D:.

What it fixes, compared with feeding dataset.jsonl to the notebook directly:
- Answers stored as JSON objects are written as real JSON. The old notebook used str(),
  which produced Python-style text with single quotes that the app cannot parse.
- JSON answers are re-serialised compactly, so formatting is consistent and examples
  are shorter (fewer get cut by the sequence limit).
- Duplicate answers are dropped (same normalised answer text, keep the first).
- Rows with placeholder beat titles ("BEAT 3") or empty text are dropped.
- A test set is held out per House with a fixed seed, so before/after scores compare
  the same prompts and the model never trains on them.

Your review decisions (feedback.jsonl, written by backend/engine/feedback_log.py) are
added on top:
- The latest approved plan of each job becomes a training example, repeated
  FEEDBACK_REPEAT times.
- prefs.jsonl gets "chosen / rejected" pairs for preference training (DPO): the approved
  plan against the model's original when you edited it, and against any plan you
  rejected for the same job before approving the redo.
"""

import argparse
import json
import os
import random
import re
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

TRAINING_DIR = os.path.abspath(os.environ.get("CF_TRAINING_DIR", r"C:\cf_training"))
RAW_PATH = os.path.join(TRAINING_DIR, "dataset.jsonl")
TRAIN_PATH = os.path.join(TRAINING_DIR, "train.jsonl")
EVAL_PATH = os.path.join(TRAINING_DIR, "eval_set.jsonl")
FEEDBACK_PATH = os.path.join(TRAINING_DIR, "feedback.jsonl")
PREFS_PATH = os.path.join(TRAINING_DIR, "prefs.jsonl")

# Must match SYSTEM_DIRECTIVE in scripts/colab_finetune_spark_4b_gguf.ipynb and eval_model.py.
SYSTEM_DIRECTIVE = (
    "You are the elite AI Creative Director and Universal Video Director of CONTENT-FACTORY. "
    "Follow the 5-House Knowledge Matrix, U1-U8 visual engine rules, 3-layer soundtrack layout, "
    "and high-retention pacing cadence. Output clean, production-valid JSON or structured directives."
)

EVAL_PER_HOUSE = 40
# Your own approved plans are few next to the harvested rows, so each one is repeated.
FEEDBACK_REPEAT = 3
SEED = 3407
PLACEHOLDER_HEADLINE = re.compile(r'"headline"\s*:\s*"BEAT\s*\d+"', re.IGNORECASE)


def to_text(value: Any) -> str:
    """Answer as training text. Objects become JSON; JSON strings are re-serialised compactly."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
    text = str(value).strip()
    if text[:1] in "{[":
        try:
            return json.dumps(json.loads(text), ensure_ascii=False, separators=(", ", ": "))
        except json.JSONDecodeError:
            pass
    return text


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
    - Reddit writing prompts turned into beat sheets.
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
    return None


def normalise_row(row: Dict[str, Any]) -> Optional[Tuple[str, Dict[str, Any]]]:
    house = str(row.get("house") or "HOUSE_1_HOOK_PSYCHOLOGY").strip()
    sub_room = str(row.get("sub_room") or "general").strip()
    genre = str(row.get("genre") or "auto").strip()

    if "instruction" in row or "output" in row:
        instr = str(row.get("instruction") or "").strip()
        inp = str(row.get("input") or "").strip()
        user_text = f"{instr}\n\n{inp}".strip() if inp else instr
        answer = to_text(row.get("output"))
    else:
        user_text = str(row.get("prompt") or "").strip()
        answer = to_text(row.get("response"))

    if not user_text or not answer:
        return None
    if PLACEHOLDER_HEADLINE.search(answer):
        return None
    if not user_text.startswith("[HOUSE:"):
        user_text = f"[HOUSE: {house} | SUB_ROOM: {sub_room} | GENRE: {genre}]\n{user_text}"

    return house, {
        "house": house,
        "messages": [
            {"role": "system", "content": SYSTEM_DIRECTIVE},
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": answer},
        ],
    }


def dedupe_key(answer: str) -> str:
    return re.sub(r"\s+", " ", answer).strip().lower()


def build(raw_path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Counter]:
    stats: Counter = Counter()
    by_house: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    seen = set()
    with open(raw_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            stats["read"] += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                stats["bad_line"] += 1
                continue
            reason = junk_reason(row)
            if reason:
                stats[f"dropped_junk_{reason}"] += 1
                continue
            if isinstance(row.get("output"), (dict, list)) or isinstance(row.get("response"), (dict, list)):
                stats["object_answer_fixed"] += 1
            result = normalise_row(row)
            if result is None:
                stats["dropped_empty_or_placeholder"] += 1
                continue
            house, example = result
            key = dedupe_key(example["messages"][2]["content"])
            if key in seen:
                stats["dropped_duplicate"] += 1
                continue
            seen.add(key)
            by_house[house].append(example)

    rng = random.Random(SEED)
    train: List[Dict[str, Any]] = []
    evals: List[Dict[str, Any]] = []
    for house in sorted(by_house):
        items = by_house[house]
        rng.shuffle(items)
        n_eval = min(EVAL_PER_HOUSE, len(items) // 10)
        evals.extend(items[:n_eval])
        train.extend(items[n_eval:])
        stats[f"kept_{house}"] = len(items)
    rng.shuffle(train)
    # Mixed order, so `eval_model.py --limit 20` samples every House, not just the first.
    rng.shuffle(evals)
    stats["train"] = len(train)
    stats["eval"] = len(evals)
    return train, evals, stats


def feedback_prompt(rec: Dict[str, Any]) -> str:
    """Same wording for every feedback example, so pairs share one prompt."""
    ratio = str(rec.get("aspect_ratio") or "9:16")
    fmt = "16:9 horizontal YouTube documentary" if ratio == "16:9" else "9:16 vertical short"
    genre = str(rec.get("genre") or "auto")
    style = str(rec.get("unified_style") or "auto")
    dur = rec.get("duration_target") or 45
    return (
        f"[HOUSE: HOUSE_2_SCREENWRITER_ARC | SUB_ROOM: review_feedback | GENRE: {genre}]\n"
        f"Plan a {fmt} of about {dur} seconds about: {rec.get('topic') or 'untitled'}. "
        f"Style: {style}. Return the narration sentences and their visual beats as JSON."
    )


def plan_answer(plan: Dict[str, Any]) -> str:
    body = {k: plan[k] for k in ("sentences", "beats") if k in plan}
    return json.dumps(body, ensure_ascii=False, separators=(", ", ": "))


def load_feedback(path: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Counter]:
    """Training examples and preference pairs from the user's approvals and rejections."""
    stats: Counter = Counter()
    if not os.path.exists(path):
        return [], [], stats
    by_job: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                stats["feedback_bad_line"] += 1
                continue
            by_job[rec.get("job_id")].append(rec)

    examples: List[Dict[str, Any]] = []
    pairs: List[Dict[str, Any]] = []
    for job_id, recs in by_job.items():
        recs.sort(key=lambda r: r.get("timestamp") or 0)
        approved = [r for r in recs if r.get("type") == "approved" and r.get("approved_plan")]
        if not approved:
            stats["feedback_jobs_without_approval"] += 1
            continue
        final = approved[-1]
        prompt = feedback_prompt(final)
        chosen = plan_answer(final["approved_plan"])
        messages = [
            {"role": "system", "content": SYSTEM_DIRECTIVE},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": chosen},
        ]
        for _ in range(FEEDBACK_REPEAT):
            examples.append({"house": "HOUSE_2_SCREENWRITER_ARC", "source": "review", "job_id": job_id, "messages": messages})
        stats["feedback_approved_jobs"] += 1

        losers = []
        first = approved[0]
        if first.get("edited") and first.get("original_plan"):
            losers.append(("edited", plan_answer(first["original_plan"])))
        for r in recs:
            if r.get("type") == "rejected" and r.get("rejected_plan") and (r.get("timestamp") or 0) <= (final.get("timestamp") or 0):
                losers.append(("rejected", plan_answer(r["rejected_plan"])))
        seen_losers = set()
        for why, rejected in losers:
            if rejected == chosen or rejected in seen_losers:
                continue
            seen_losers.add(rejected)
            pairs.append({
                "job_id": job_id,
                "why": why,
                "system": SYSTEM_DIRECTIVE,
                "prompt": prompt,
                "chosen": chosen,
                "rejected": rejected,
            })
            stats[f"pref_pairs_{why}"] += 1
    return examples, pairs, stats


def write_jsonl(path: str, rows: List[Dict[str, Any]]) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--input", default=RAW_PATH)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--keep-eval",
        action="store_true",
        help="Reuse an existing eval_set.jsonl so scores stay comparable across dataset updates",
    )
    args = ap.parse_args()

    if not os.path.exists(args.input):
        print(f"Dataset not found: {args.input}", file=sys.stderr)
        return 1

    train, evals, stats = build(args.input)
    fb_examples, pairs, fb_stats = load_feedback(FEEDBACK_PATH)
    stats.update(fb_stats)

    if args.keep_eval and os.path.exists(EVAL_PATH):
        with open(EVAL_PATH, "r", encoding="utf-8") as f:
            evals = [json.loads(l) for l in f if l.strip()]
        held = {dedupe_key(e["messages"][2]["content"]) for e in evals}
        train = [t for t in train if dedupe_key(t["messages"][2]["content"]) not in held]
        stats["train"] = len(train)
        stats["eval"] = len(evals)
        stats["eval_reused"] = 1

    if fb_examples:
        # Mixed into training only; the test set stays harvested rows so scores stay comparable.
        train.extend(fb_examples)
        random.Random(SEED).shuffle(train)
        stats["train"] = len(train)
        stats["train_from_reviews"] = len(fb_examples)

    for k in sorted(stats):
        print(f"{k:32} {stats[k]:>7,}")

    if args.dry_run:
        print("Dry run: nothing written.")
        return 0
    write_jsonl(TRAIN_PATH, train)
    if not (args.keep_eval and stats.get("eval_reused")):
        write_jsonl(EVAL_PATH, evals)
    if pairs:
        write_jsonl(PREFS_PATH, pairs)
        print(f"Wrote {PREFS_PATH}")
    print(f"Wrote {TRAIN_PATH}")
    print(f"Wrote {EVAL_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
