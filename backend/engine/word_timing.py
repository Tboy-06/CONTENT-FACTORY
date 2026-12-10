"""
Word timings for a voice that doesn't report them (Kokoro).

Edge-TTS reports when each word starts; Kokoro only returns audio. Spreading words evenly over
the sentence put captions and cuts in the wrong places: a long word and "a" got the same time,
and pauses at commas were ignored. Here the real pauses are found in the audio and matched to
the punctuation in the text, then each phrase's words share its speech time by syllable count.
"""
import re
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_FRAME_SECS = 0.02
_MIN_GAP_SECS = 0.12
_BREAK_END = re.compile(r"[,.;:!?—–-][\"'”)]*$")


def count_syllables(word: str) -> int:
    """Rough syllable count: vowel groups in letters, ~2 per digit pair in numbers."""
    w = word.lower()
    digits = sum(ch.isdigit() for ch in w)
    letters = re.sub(r"[^a-z]", "", w)
    groups = len(re.findall(r"[aeiouy]+", letters))
    if letters.endswith("e") and groups > 1 and not letters.endswith(("le", "ee")):
        groups -= 1
    if letters and groups == 0:
        groups = 1
    if word.isupper() and len(letters) > 1 and groups <= 1:
        groups = len(letters)  # acronyms are spelled out: C-I-A
    return max(1, groups + digits)


def _speech_frames(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    frame = max(1, int(sample_rate * _FRAME_SECS))
    n = len(samples) // frame
    if n == 0:
        return np.zeros(0, dtype=bool)
    x = np.asarray(samples[: n * frame], dtype=np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    rms = np.sqrt(np.mean(x.reshape(n, frame) ** 2, axis=1))
    peak = float(rms.max()) if n else 0.0
    if peak <= 1e-6:
        return np.zeros(n, dtype=bool)
    return rms > max(peak * 0.08, 1e-4)


def _find_pauses(speech: np.ndarray) -> Tuple[float, float, List[Tuple[float, float]]]:
    """(speech start, speech end, internal silent gaps) in seconds."""
    idx = np.flatnonzero(speech)
    if len(idx) == 0:
        return 0.0, 0.0, []
    first, last = int(idx[0]), int(idx[-1]) + 1
    gaps: List[Tuple[float, float]] = []
    run_start = None
    for i in range(first, last):
        if not speech[i]:
            if run_start is None:
                run_start = i
        elif run_start is not None:
            if (i - run_start) * _FRAME_SECS >= _MIN_GAP_SECS:
                gaps.append((run_start * _FRAME_SECS, i * _FRAME_SECS))
            run_start = None
    return first * _FRAME_SECS, last * _FRAME_SECS, gaps


def _spread(words: Sequence[str], start: float, end: float) -> List[Dict[str, Any]]:
    weights = [count_syllables(w) for w in words]
    total = float(sum(weights)) or 1.0
    span = max(0.0, end - start)
    out: List[Dict[str, Any]] = []
    t = start
    for w, wt in zip(words, weights):
        d = span * wt / total
        out.append({"text": w, "start": round(t, 3), "duration": round(d * 0.92, 3)})
        t += d
    return out


def estimate_word_timings(text: str, samples: Any, sample_rate: int) -> List[Dict[str, Any]]:
    """[{text, start, duration}] for each word of `text`, spoken in `samples`."""
    words = str(text or "").split()
    if not words:
        return []
    arr = np.asarray(samples)
    total_secs = len(arr) / float(sample_rate) if sample_rate else 0.0
    speech = _speech_frames(arr, sample_rate) if total_secs > 0 else np.zeros(0, dtype=bool)
    start, end, gaps = _find_pauses(speech)
    if end <= start:
        return _spread(words, 0.0, total_secs)

    # Phrase ends: words followed by punctuation (not the last word).
    breaks = [i for i, w in enumerate(words[:-1]) if _BREAK_END.search(w)]
    if breaks and gaps:
        # Use the longest pauses, one per punctuation break, in time order.
        k = min(len(breaks), len(gaps))
        chosen = sorted(sorted(gaps, key=lambda g: g[1] - g[0], reverse=True)[:k])
        if k < len(breaks):
            # Fewer pauses than commas: keep the breaks with the strongest punctuation.
            strength = lambda i: 2 if re.search(r"[.;:!?]", words[i]) else 1  # noqa: E731
            breaks = sorted(sorted(breaks, key=lambda i: (-strength(i), i))[:k])
        phrases: List[Tuple[List[str], float, float]] = []
        prev_word, prev_t = 0, start
        for b, (g0, g1) in zip(breaks, chosen):
            phrases.append((words[prev_word : b + 1], prev_t, g0))
            prev_word, prev_t = b + 1, g1
        phrases.append((words[prev_word:], prev_t, end))
        if all(p[2] > p[1] for p in phrases if p[0]):
            out: List[Dict[str, Any]] = []
            for ws, a, z in phrases:
                if ws:
                    out.extend(_spread(ws, a, z))
            return out
    return _spread(words, start, end)
