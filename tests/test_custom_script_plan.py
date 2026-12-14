"""A pasted script gets shots chosen from what each sentence says, not by rotation.

Before, the card template and camera move came from the sentence number, so a sentence
with no figure could get a stat counter and a quote could get a 3-item list.
"""
import pytest

from backend.engine.plan_schema import CAMERA_MOVES, SFX
from backend.tools.instant_pipeline import build_manifest_from_custom_script

SCRIPT = "\n".join([
    "In 1974 the CIA built a giant claw to steal a Soviet submarine.",
    "It cost 800 million dollars to build.",
    '"We never found the rest of it," one engineer said.',
    "First they lifted the hull, then the claw broke, then half the sub sank.",
    "The ship, the claw and the crew vanished from the record.",
    "Nobody talked.",
])


@pytest.fixture(autouse=True)
def _no_learned_preferences(monkeypatch):
    # The user's own learned preferences (e.g. banned templates) must not decide this test.
    from backend.engine import reflexion
    monkeypatch.setattr(reflexion, "load_user_preferences", lambda: {})


def _cards(manifest):
    return [s["beats"][0] for s in manifest["sentences"]]


def test_each_sentence_gets_the_card_its_content_calls_for():
    m = build_manifest_from_custom_script("Project Azorian", SCRIPT, job_id=1)
    cards = _cards(m)
    assert cards[0]["type"] == "hero_hook"
    assert [c.get("template") for c in cards[1:]] == [
        "stat_counter", "quote_box", "workflow_stepper", "3_item_list", "red_slam_word",
    ]


def test_a_stat_card_shows_the_figure_from_the_sentence():
    stat = _cards(build_manifest_from_custom_script("Project Azorian", SCRIPT, job_id=1))[1]
    assert "800" in stat["highlight"]


def test_only_moves_and_sounds_the_renderer_has():
    m = build_manifest_from_custom_script("Project Azorian", SCRIPT, job_id=1)
    for s in m["sentences"]:
        for b in s["beats"]:
            if b.get("camera_movement"):
                assert b["camera_movement"] in CAMERA_MOVES
            assert b["sfx"] in SFX


def test_same_script_same_plan():
    a = build_manifest_from_custom_script("Project Azorian", SCRIPT, job_id=1)
    b = build_manifest_from_custom_script("Project Azorian", SCRIPT, job_id=1)
    assert a["sentences"] == b["sentences"]


def test_a_percentage_or_amount_wins_over_a_bare_year():
    from backend.tools.instant_pipeline import choose_card_for_line
    card = choose_card_for_line("In 2019, over 40% of Americans could not cover a $400 emergency.")
    assert card["template"] == "stat_counter"
    assert card["highlight"] == "40%"
    assert choose_card_for_line("In 1974 the claw was finished.")["highlight"] == "1974"


def _steps_as_drawn(highlight):
    # How backend/engine/motion_cards.py splits a stepper's text into steps.
    return [s.strip() for s in highlight.replace(">", ",").replace("·", ",").split(",") if s.strip()]


def test_stepper_steps_draw_without_stray_characters():
    from backend.tools.instant_pipeline import choose_card_for_line
    card = choose_card_for_line("Then the bank called, then the lawyer, and finally the police.")
    assert card["template"] == "workflow_stepper"
    assert all(s.replace(" ", "").isalnum() for s in _steps_as_drawn(card["highlight"]))


def test_quote_card_shows_the_quote_as_the_quote():
    from backend.tools.instant_pipeline import choose_card_for_line
    card = choose_card_for_line('"I knew it was over," she told reporters.')
    assert card["template"] == "quote_box"
    assert card["headline"] == "I KNEW IT WAS OVER"  # drawn inside the quote marks


@pytest.mark.parametrize("line", [
    "Years later, the files were found and burned.",
    "However, the ship and the crew vanished.",
])
def test_an_intro_clause_is_not_a_list(line):
    from backend.tools.instant_pipeline import choose_card_for_line
    assert choose_card_for_line(line)["template"] != "3_item_list"


def test_reported_speech_with_a_figure_is_a_stat():
    from backend.tools.instant_pipeline import choose_card_for_line
    card = choose_card_for_line("The report, released in 2019, said 40% of the money was gone.")
    assert (card["template"], card["highlight"]) == ("stat_counter", "40%")


def test_a_number_inside_a_name_is_not_a_stat():
    from backend.tools.instant_pipeline import choose_card_for_line
    card = choose_card_for_line("The Soviet submarine K-129 sank without warning.")
    assert card["template"] != "stat_counter"


def test_photo_shots_search_for_the_story_not_the_style_words():
    from backend.engine.image_search import stamp_search_queries
    m = stamp_search_queries(build_manifest_from_custom_script("Project Azorian", SCRIPT, job_id=1))
    photo_queries = [b["search_query"] for s in m["sentences"] for b in s["beats"]
                     if b["type"] in ("treated_image", "hero_hook")]
    for q in photo_queries:
        assert not any(w in q.lower() for w in ("editorial", "cinematic", "adapted", "dynamically", "lighting")), q
    # "It cost 800 million dollars to build." names nothing, so it shows the topic.
    assert m["sentences"][1]["beats"][1]["search_query"] == "Project Azorian"
    assert "1974" in m["sentences"][0]["beats"][0]["search_query"]


@pytest.mark.parametrize("line, shown", [
    ("It cost 800 million dollars to build.", "$800 MILLION"),
    ("Over 40 percent of the crew never spoke again.", "40%"),
    ("The claw lifted 1,750 tons from the seabed.", "1,750 TONS"),
])
def test_a_stat_card_shows_the_whole_figure(line, shown):
    from backend.tools.instant_pipeline import choose_card_for_line
    card = choose_card_for_line(line)
    assert (card["template"], card["highlight"]) == ("stat_counter", shown)
