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
