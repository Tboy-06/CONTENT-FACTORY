import os

from backend.engine.plan_schema import BEAT_TYPES, PLAN_SCHEMA, validate_plan


def test_schema_lists_every_beat_type_the_renderer_knows():
    enum = PLAN_SCHEMA["properties"]["sentences"]["items"]["properties"]["beats"]["items"]["properties"]["type"]["enum"]
    assert set(enum) == set(BEAT_TYPES)
    assert {"hero_hook", "treated_image", "motion_card", "broll_video"} <= set(enum)


def test_validate_accepts_a_good_plan():
    plan = {"sentences": [{"text": "In 1974 the CIA built a claw.",
                           "beats": [{"type": "hero_hook", "visual_prompt": "x"}]}]}
    assert validate_plan(plan) == (True, [])


def test_validate_reports_problems():
    plan = {"sentences": [{"text": "", "beats": []},
                          {"text": "ok", "beats": [{"type": "flying_banana"}]}]}
    ok, problems = validate_plan(plan)
    assert not ok and len(problems) == 2
    assert validate_plan({"sentences": []}, min_sentences=4)[0] is False


def test_plan_schema_sets_a_minimum_sentence_count():
    from backend.engine.plan_schema import plan_schema
    assert plan_schema(6)["properties"]["sentences"]["minItems"] == 6
    assert PLAN_SCHEMA["properties"]["sentences"]["minItems"] == 1  # original untouched


def test_every_listed_sound_has_a_file_and_old_names_map_to_one():
    import os
    from backend.engine.plan_schema import SFX, SFX_ALIASES, sfx_file
    sfx_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "sfx")
    for name in SFX + list(SFX_ALIASES.values()):
        assert os.path.isfile(os.path.join(sfx_dir, name)), name
    assert sfx_file("hit.wav") == "thud.wav" and sfx_file("pop") == "click.wav"
    assert sfx_file("assets/sfx/Riser.wav") == "riser.wav"
    assert sfx_file("none") == "" and sfx_file(None) == "" and sfx_file("") == ""


def test_planner_never_picks_a_sound_without_a_file():
    import re
    from backend.engine.plan_schema import SFX
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "backend", "engine", "planner.py"), encoding="utf-8").read()
    for name in set(re.findall(r'"([a-z_]+\.wav)"', src)):
        assert name in SFX, name
