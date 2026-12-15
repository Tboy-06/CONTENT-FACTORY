"""
Places the shot changes inside one narrated sentence on word boundaries.

Before this, each sentence's audio time was split evenly between its beats, so cuts could
land in the middle of a word. Here every possible cut sits in the gap between two spoken
words, and the choice prefers places an editor would cut:

- a pause in the voice (longer is better),
- after a full stop, question, colon or comma,
- right before a turn word like "but", "so" or "then",

and avoids cutting right after a linking word ("of", "the", "to"), which splits a phrase.

The planner's beat durations still count: they become target positions, and each cut moves
to the best word boundary near its target. Every shot keeps a minimum length. When the
sentence has no word timings or is too short for its shots, `place_cuts` returns None and
the caller keeps its old even split.
"""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

MIN_SHOT_SECONDS = 0.65

# How much a good cut point is worth, in seconds of distance from the target.
_PAUSE_WEIGHT = 0.30  # full weight at a 0.6s pause
_STRONG_PUNCT_WEIGHT = 0.45  # . ! ? ; : and dashes
_COMMA_WEIGHT = 0.25
_TURN_WORD_WEIGHT = 0.15
_LINKING_WORD_PENALTY = 0.35  # cutting right after "of", "the"... splits a phrase

_TURN_WORDS = {
    "but", "so", "then", "and", "because", "until", "when", "while", "yet", "instead",
    "now", "suddenly", "meanwhile", "after", "before", "which", "who", "where",
}
_LINKING_WORDS = {
    "a", "an", "the", "of", "to", "in", "on", "at", "for", "with", "by", "from", "into",
    "and", "or", "my", "your", "his", "her", "its", "their", "our", "this", "that", "these",
    "those", "is", "are", "was", "were", "be", "very", "most", "more",
}
_STRONG = set(".!?;:—–")


def _punctuation_after(words: Sequence[Dict[str, Any]], text: str) -> List[str]:
    """For each word, the punctuation written right after it in the sentence text."""
    out: List[str] = []
    lower = text.lower()
    cursor = 0
    for w in words:
        token = re.sub(r"[^\w']", "", str(w.get("text", ""))).lower()
        found = lower.find(token, cursor) if token else -1
        if found < 0:
            out.append("")
            continue
        end = found + len(token)
        tail = ""
        while end < len(text) and not text[end].isalnum():
            tail += text[end]
            end += 1
        out.append(tail.strip())
        cursor = found + len(token)
    return out


def _candidates(words: Sequence[Dict[str, Any]], text: str) -> List[Tuple[float, float, str]]:
    """(cut time, bonus, word before the cut) for every gap between two words."""
    punct = _punctuation_after(words, text)
    out: List[Tuple[float, float, str]] = []
    for i in range(len(words) - 1):
        end_i = float(words[i]["start"]) + float(words[i].get("duration") or 0.0)
        next_start = float(words[i + 1]["start"])
        gap = max(0.0, next_start - end_i)
        cut = (end_i + next_start) / 2 if gap > 0 else next_start
        bonus = _PAUSE_WEIGHT * min(gap, 0.6) / 0.6
        p = punct[i]
        if any(ch in _STRONG for ch in p):
            bonus += _STRONG_PUNCT_WEIGHT
        elif "," in p:
            bonus += _COMMA_WEIGHT
        nxt = re.sub(r"[^\w]", "", str(words[i + 1].get("text", ""))).lower()
        if nxt in _TURN_WORDS:
            bonus += _TURN_WORD_WEIGHT
        before = re.sub(r"[^\w]", "", str(words[i].get("text", ""))).lower()
        if before in _LINKING_WORDS and not p:
            bonus -= _LINKING_WORD_PENALTY
        out.append((cut, bonus, str(words[i].get("text", ""))))
    return out


def place_cuts(
    words: Sequence[Dict[str, Any]],
    sentence_text: str,
    sentence_duration: float,
    weights: Sequence[float],
    min_shot: float = MIN_SHOT_SECONDS,
) -> Optional[Tuple[List[float], List[str]]]:
    """
    Shot durations for one sentence (summing to its duration) and, for each cut, the word it
    follows. `words` carry start/duration in seconds relative to the sentence audio.
    Returns None when cuts can't be placed on word boundaries.
    """
    n = len(weights)
    dur = float(sentence_duration)
    if n <= 1:
        return [round(dur, 2)], []
    if not words or dur < n * min_shot:
        return None

    w = [max(0.05, float(x or 0.0)) for x in weights]
    total_w = sum(w)
    targets, acc = [], 0.0
    for x in w[:-1]:
        acc += x
        targets.append(dur * acc / total_w)

    cands = [c for c in _candidates(words, sentence_text) if min_shot <= c[0] <= dur - min_shot]
    k = n - 1
    if len(cands) < k:
        return None

    inf = float("inf")
    # best[j][c]: lowest cost with cut j placed at candidate c; prev for backtracking.
    best = [[inf] * len(cands) for _ in range(k)]
    prev = [[-1] * len(cands) for _ in range(k)]
    for c, (t, bonus, _) in enumerate(cands):
        best[0][c] = abs(t - targets[0]) - bonus
    for j in range(1, k):
        for c, (t, bonus, _) in enumerate(cands):
            cost_here = abs(t - targets[j]) - bonus
            for p in range(c):
                if best[j - 1][p] == inf or t - cands[p][0] < min_shot:
                    continue
                total = best[j - 1][p] + cost_here
                if total < best[j][c]:
                    best[j][c], prev[j][c] = total, p

    last = min(range(len(cands)), key=lambda c: best[k - 1][c])
    if best[k - 1][last] == inf:
        return None
    chosen = [last]
    for j in range(k - 1, 0, -1):
        chosen.append(prev[j][chosen[-1]])
    chosen.reverse()

    times = [cands[c][0] for c in chosen]
    durations: List[float] = []
    t0 = 0.0
    for t in times:
        durations.append(round(t - t0, 2))
        t0 = t
    durations.append(round(dur - sum(durations), 2))
    return durations, [cands[c][2] for c in chosen]
