"""Word timings for voices that don't report them (Kokoro), from the audio's real pauses."""
import numpy as np

from backend.engine.word_timing import count_syllables, estimate_word_timings

SR = 24000


def _audio(parts):
    """parts: list of ("speech"|"silence", seconds)."""
    out = []
    rng = np.random.default_rng(0)
    for kind, secs in parts:
        n = int(SR * secs)
        out.append(rng.normal(0, 0.3, n) if kind == "speech" else np.zeros(n))
    return np.concatenate(out).astype(np.float32)


def test_syllables():
    assert count_syllables("cat") == 1
    assert count_syllables("submarine") == 3
    assert count_syllables("1974") >= 2


def test_phrases_line_up_with_real_pauses():
    # "In nineteen seventy-four, | the CIA built a claw." with a 0.5s pause at the comma
    audio = _audio([("silence", 0.2), ("speech", 1.0), ("silence", 0.5), ("speech", 1.3), ("silence", 0.2)])
    words = estimate_word_timings("In 1974, the CIA built a claw.", audio, SR)
    texts = [w["text"] for w in words]
    assert texts == ["In", "1974,", "the", "CIA", "built", "a", "claw."]
    first_after_pause = words[2]
    assert abs(first_after_pause["start"] - 1.7) < 0.08  # starts when speech resumes
    assert words[1]["start"] + words[1]["duration"] <= 1.25  # "1974," ends before the pause
    assert abs(words[0]["start"] - 0.2) < 0.08  # leading silence skipped


def test_long_words_get_more_time():
    audio = _audio([("speech", 2.0)])
    words = estimate_word_timings("a extraordinarily", audio, SR)
    assert words[1]["duration"] > words[0]["duration"] * 2


def test_monotonic_and_inside_audio():
    audio = _audio([("speech", 0.7), ("silence", 0.3), ("speech", 0.6), ("silence", 0.4), ("speech", 0.9)])
    words = estimate_word_timings("One two, three four. Five six seven, eight.", audio, SR)
    starts = [w["start"] for w in words]
    assert starts == sorted(starts)
    assert words[-1]["start"] + words[-1]["duration"] <= len(audio) / SR + 1e-6


def test_silent_audio_falls_back_to_even_spread():
    words = estimate_word_timings("one two three", np.zeros(SR * 3, dtype=np.float32), SR)
    assert len(words) == 3 and words[1]["start"] > 0
