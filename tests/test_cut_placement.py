"""Shot changes land between words, preferring pauses and phrase breaks."""
from backend.engine.cut_placement import place_cuts


def _words(spec):
    """spec: list of (text, start, duration) relative to the sentence audio."""
    return [{"text": t, "start": s, "duration": d} for t, s, d in spec]


# "In 1974 the CIA built a claw, but nobody knew why it was there."
# Speech starts at 0.25s (pause_before). Comma pause after "claw".
SENTENCE = "In 1974 the CIA built a claw, but nobody knew why it was there."
WORDS = _words([
    ("In", 0.25, 0.12), ("1974", 0.40, 0.55), ("the", 0.98, 0.08), ("CIA", 1.08, 0.40),
    ("built", 1.52, 0.25), ("a", 1.79, 0.05), ("claw", 1.86, 0.35),
    # 0.45s pause after the comma
    ("but", 2.66, 0.15), ("nobody", 2.84, 0.35), ("knew", 3.22, 0.22), ("why", 3.47, 0.18),
    ("it", 3.68, 0.08), ("was", 3.79, 0.14), ("there", 3.96, 0.30),
])
DUR = 4.55  # includes 0.25s silence at the end


def _cut_times(durations):
    out, t = [], 0.0
    for d in durations[:-1]:
        t += d
        out.append(round(t, 2))
    return out


def _inside_a_word(t, words):
    return any(w["start"] + 0.02 < t < w["start"] + w["duration"] - 0.02 for w in words)


def test_two_shots_cut_on_the_comma_pause_not_the_middle():
    durations, _ = place_cuts(WORDS, SENTENCE, DUR, weights=[1.0, 1.0])
    (cut,) = _cut_times(durations)
    # An even split would cut at 2.27s; the comma pause runs 2.21s to 2.66s.
    assert 2.21 <= cut <= 2.66
    assert abs(sum(durations) - DUR) < 0.011


def test_cuts_never_land_inside_a_word():
    for weights in ([1, 1, 1], [2, 1, 1], [1, 1, 1, 1], [0.6, 1.4]):
        durations, _ = place_cuts(WORDS, SENTENCE, DUR, weights=weights)
        for t in _cut_times(durations):
            assert not _inside_a_word(t, WORDS), (weights, t)
        assert abs(sum(durations) - DUR) < 0.011


def test_every_shot_respects_the_minimum_length():
    durations, _ = place_cuts(WORDS, SENTENCE, DUR, weights=[1, 1, 1, 1], min_shot=0.65)
    assert all(d >= 0.65 - 0.011 for d in durations)


def test_weights_still_steer_where_cuts_go():
    # Asking for a short first shot should cut early, at a word boundary.
    durations, _ = place_cuts(WORDS, SENTENCE, DUR, weights=[0.25, 1.0])
    assert durations[0] < 1.6


def test_reports_which_word_each_cut_follows():
    _, after = place_cuts(WORDS, SENTENCE, DUR, weights=[1.0, 1.0])
    assert after == ["claw"]


def test_falls_back_when_it_cannot_place_cuts():
    assert place_cuts([], SENTENCE, DUR, weights=[1, 1]) is None
    # Too short for three shots of 0.65s.
    assert place_cuts(WORDS[:3], "In 1974 the", 1.5, weights=[1, 1, 1]) is None


def test_single_shot_takes_the_whole_sentence():
    durations, after = place_cuts(WORDS, SENTENCE, DUR, weights=[1.0])
    assert durations == [DUR] and after == []


def test_avoids_cutting_right_after_a_linking_word():
    text = "The operational context of Stickman centers on the claw."
    words = _words([
        ("The", 0.25, 0.10), ("operational", 0.38, 0.55), ("context", 0.96, 0.40),
        ("of", 1.40, 0.10), ("Stickman", 1.53, 0.45), ("centers", 2.01, 0.40),
        ("on", 2.44, 0.10), ("the", 2.57, 0.08), ("claw", 2.68, 0.35),
    ])
    _, after = place_cuts(words, text, 3.3, weights=[1.0, 1.0])
    assert after[0].lower() not in {"of", "on", "the"}
