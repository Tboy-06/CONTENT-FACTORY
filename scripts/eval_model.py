"""
Score a local model on the held-out test set, so a fine-tune can be compared with the
model it replaces on the same 200 prompts.

    python scripts/eval_model.py --label base            # current model in C:\\models
    python scripts/eval_model.py --label tuned           # after swapping in the new GGUF
    python scripts/eval_model.py --compare base tuned    # side by side, no model needed

The model must already be served on the app's local endpoint (llama-server or Ollama,
both speak /v1/chat/completions). Start it from the app, or run llama-server yourself.
Use --limit 20 for a quick check; the full set takes a while on CPU.

Every answer gets simple, automatic checks against the reference answer in eval_set.jsonl:
- json_valid: when the reference is JSON, the answer must parse as JSON (no prose, no fences)
- keys: share of the reference's top-level keys present in the answer
- beats: when the reference has a beat list, the answer has one within +-35% of its length
- timing: when beats carry durations, the total is within +-25% of the reference total
- no_placeholder: no "BEAT 3"-style placeholder titles
- no_loop: no phrase repeated four or more times in a row (a sign of degenerate output)
- length: for prose answers, between a third and three times the reference length
The item score is the share of checks that apply and pass. These checks measure format
and structure, not taste; watch a few results yourself too.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.engine.plan_schema import BEAT_TYPES  # noqa: E402

# Old training data names a few shot kinds differently; they are still drawable.
_KNOWN_TYPES = set(BEAT_TYPES) | {"ai_video", "image", "video", "text_card"}

TRAINING_DIR = os.path.abspath(os.environ.get("CF_TRAINING_DIR", r"C:\cf_training"))
EVAL_PATH = os.path.join(TRAINING_DIR, "eval_set.jsonl")
RESULTS_DIR = os.path.join(TRAINING_DIR, "eval_results")
DEFAULT_BASE_URL = os.environ.get("LOCAL_LLM_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "copilot-brain:latest")

PLACEHOLDER = re.compile(r'"headline"\s*:\s*"BEAT\s*\d+"', re.IGNORECASE)
# Four or more in a row. Three ("whoa, whoa, whoa") is normal quoted speech in the data.
LOOP = re.compile(r"\b(\w+(?:[ ,]+\w+){0,3})(?:[ ,]+\1\b){3,}", re.IGNORECASE)
FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def parse_json(text: str) -> Optional[Any]:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return None


def beats_of(obj: Any) -> Optional[List[Any]]:
    if isinstance(obj, dict):
        for key in ("beats", "scenes", "shots"):
            if isinstance(obj.get(key), list):
                return obj[key]
    return None


def total_duration(beats: List[Any]) -> Optional[float]:
    vals = [b.get("duration") for b in beats if isinstance(b, dict)]
    nums = [float(v) for v in vals if isinstance(v, (int, float))]
    return sum(nums) if nums and len(nums) == len(beats) else None


def score(reference: str, answer: str) -> Dict[str, bool]:
    checks: Dict[str, bool] = {}
    answer = (answer or "").strip()
    ref_obj = parse_json(reference) if reference[:1] in "{[" else None

    if ref_obj is not None:
        ans_obj = parse_json(answer)
        checks["json_valid"] = ans_obj is not None
        if ans_obj is None:
            # Count fenced JSON as invalid (the app wants bare JSON) but still grade its structure.
            ans_obj = parse_json(FENCE.sub("", answer))
        if isinstance(ref_obj, dict) and ref_obj:
            got = set(ans_obj.keys()) if isinstance(ans_obj, dict) else set()
            checks["keys"] = len(got & set(ref_obj.keys())) / len(ref_obj) >= 0.6
        if isinstance(ref_obj, dict) and isinstance(ref_obj.get("actions"), list):
            # Copilot chat: the same edit actions as the reference (or none, when it changed nothing).
            def _names(obj: Any) -> List[str]:
                acts = obj.get("actions") if isinstance(obj, dict) else None
                return sorted(str(a.get("action")) for a in acts if isinstance(a, dict)) if isinstance(acts, list) else ["?"]
            checks["same_actions"] = _names(ans_obj) == _names(ref_obj)
        ref_beats = beats_of(ref_obj)
        ans_typed = [b for b in (beats_of(ans_obj) or []) if isinstance(b, dict) and "type" in b]
        if ans_typed:
            # Shots must be kinds the renderer can draw, not invented ones.
            checks["beat_types"] = all(str(b.get("type")) in _KNOWN_TYPES for b in ans_typed)
        if ref_beats:
            ans_beats = beats_of(ans_obj) or []
            checks["beats"] = abs(len(ans_beats) - len(ref_beats)) <= max(1, 0.35 * len(ref_beats))
            ref_t = total_duration(ref_beats)
            if ref_t:
                ans_t = total_duration(ans_beats) if ans_beats else None
                checks["timing"] = bool(ans_t) and abs(ans_t - ref_t) <= 0.25 * ref_t
    else:
        ratio = len(answer) / max(1, len(reference))
        checks["length"] = 1 / 3 <= ratio <= 3

    checks["no_placeholder"] = not PLACEHOLDER.search(answer)
    checks["no_loop"] = not LOOP.search(answer)
    return checks


def ask(base_url: str, model: str, messages: List[Dict[str, str]], json_mode: bool, timeout: float) -> Tuple[str, float]:
    payload: Dict[str, Any] = {"model": model, "messages": messages, "max_tokens": 2048, "temperature": 0.3}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(
        f"{base_url}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    text = (raw.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
    return text, time.perf_counter() - t0


def summarise(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    per_check: Dict[str, List[int]] = defaultdict(list)
    per_house: Dict[str, List[float]] = defaultdict(list)
    for r in results:
        for k, v in r["checks"].items():
            per_check[k].append(1 if v else 0)
        per_house[r["house"]].append(r["score"])
    mean = lambda xs: round(sum(xs) / len(xs), 3) if xs else None
    return {
        "items": len(results),
        "score": mean([r["score"] for r in results]),
        "checks": {k: mean(v) for k, v in sorted(per_check.items())},
        "houses": {k: mean(v) for k, v in sorted(per_house.items())},
        "errors": sum(1 for r in results if r.get("error")),
        "avg_seconds": mean([r["seconds"] for r in results if r.get("seconds")]),
    }


def print_summary(label: str, s: Dict[str, Any]) -> None:
    print(f"\n{label}: score {s['score']} over {s['items']} items ({s['errors']} errors, {s['avg_seconds']}s avg)")
    for k, v in s["checks"].items():
        print(f"  {k:16} {v}")
    for k, v in s["houses"].items():
        print(f"  {k:36} {v}")


def _current_prompts() -> Optional[set]:
    if not os.path.exists(EVAL_PATH):
        return None
    with open(EVAL_PATH, "r", encoding="utf-8") as f:
        return {json.loads(l)["messages"][1]["content"][:200] for l in f if l.strip()}


def compare(a: str, b: str) -> int:
    runs = {}
    for label in (a, b):
        path = os.path.join(RESULTS_DIR, f"{label}.json")
        if not os.path.exists(path):
            print(f"No results for '{label}' at {path}", file=sys.stderr)
            return 1
        with open(path, "r", encoding="utf-8") as f:
            runs[label] = json.load(f)
    # Score both runs on the same items: ones both answered that are still in the test set
    # (the test set drops items whose reference answer came from a harvester template).
    current = _current_prompts()
    prompts = [{r.get("prompt") for r in runs[x].get("results", [])} for x in (a, b)]
    common = prompts[0] & prompts[1]
    if current is not None:
        common &= current
    if common and None not in common:
        sa, sb = (summarise([r for r in runs[x]["results"] if r.get("prompt") in common]) for x in (a, b))
        print(f"Compared on the {len(common)} test items both runs answered.")
    else:
        sa, sb = runs[a]["summary"], runs[b]["summary"]
        print(f"No test items in common between '{a}' and '{b}' (that are still in the test set): "
              f"these totals are over different items, so they are not a like-for-like comparison.")
    print(f"{'':36} {a:>10} {b:>10}   change")
    rows = [("score", sa["score"], sb["score"])]
    rows += [(k, sa["checks"].get(k), sb["checks"].get(k)) for k in sorted(set(sa["checks"]) | set(sb["checks"]))]
    rows += [(k, sa["houses"].get(k), sb["houses"].get(k)) for k in sorted(set(sa["houses"]) | set(sb["houses"]))]
    for name, x, y in rows:
        diff = f"{y - x:+.3f}" if isinstance(x, float) and isinstance(y, float) else ""
        print(f"{name:36} {str(x):>10} {str(y):>10}   {diff}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--label", help="Name for this run, e.g. base or tuned")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="Compare two saved runs")
    ap.add_argument("--base-url", default=DEFAULT_BASE_URL)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--limit", type=int, default=0, help="Only the first N items (0 = all)")
    ap.add_argument("--timeout", type=float, default=180.0)
    args = ap.parse_args()

    if args.compare:
        return compare(*args.compare)
    if not args.label:
        ap.error("--label is required unless --compare is used")
    if not os.path.exists(EVAL_PATH):
        print(f"No test set at {EVAL_PATH}. Run scripts/prepare_training_set.py first.", file=sys.stderr)
        return 1

    with open(EVAL_PATH, "r", encoding="utf-8") as f:
        items = [json.loads(l) for l in f if l.strip()]
    if args.limit:
        items = items[: args.limit]

    results = []
    for i, item in enumerate(items, 1):
        msgs = item["messages"]
        reference = msgs[-1]["content"]
        json_mode = reference[:1] in "{["
        rec: Dict[str, Any] = {"house": item.get("house", "?"), "prompt": msgs[1]["content"][:200]}
        try:
            answer, secs = ask(args.base_url, args.model, msgs[:-1], json_mode, args.timeout)
            rec.update(answer=answer, seconds=round(secs, 2))
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if i == 1:
                print(f"Cannot reach a model at {args.base_url}: {e}. Start the local model first.", file=sys.stderr)
                return 1
            rec.update(answer="", error=str(e))
        rec["checks"] = score(reference, rec["answer"])
        rec["score"] = round(sum(rec["checks"].values()) / len(rec["checks"]), 3)
        results.append(rec)
        print(f"[{i}/{len(items)}] {rec['house'][:28]:28} score {rec['score']}", flush=True)

    summary = summarise(results)
    os.makedirs(RESULTS_DIR, exist_ok=True)
    out = os.path.join(RESULTS_DIR, f"{args.label}.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"label": args.label, "model": args.model, "summary": summary, "results": results}, f, ensure_ascii=False, indent=1)
    print_summary(args.label, summary)
    print(f"\nSaved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
