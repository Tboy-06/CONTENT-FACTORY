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
