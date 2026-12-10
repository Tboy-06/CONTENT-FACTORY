"""The cloud dataset builder turns public data into training rows in the app's format."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import cloud_dataset as cd  # noqa: E402

NARRATION = (
    "In 1974 a ship called the Glomar Explorer sailed into the Pacific on a mission nobody was allowed to know about. "
    "Officially it was mining manganese nodules from the sea floor for Howard Hughes. "
    "In reality the CIA had built it to lift a sunken Soviet submarine from three miles down. "
    "The submarine, K-129, had vanished six years earlier with ninety-eight men aboard. "
    "What the crew brought up that summer is still partly classified today. "
) * 3


def _yt_row(**kw):
    row = {"title": "The CIA's Secret Submarine Heist | Documentary", "channel": "History Deep",
           "transcription_language": "en", "text": NARRATION * 3}
    row.update(kw)
    return row


def test_cold_open_from_documentary_transcript():
    rows = cd.transcript_examples(_yt_row())
    assert len(rows) == 1
    row = rows[0]
    assert row["house"] == "HOUSE_1_HOOK_PSYCHOLOGY"
    answer = row["messages"][-1]["content"]
    assert answer.startswith("In 1974") and answer.endswith(".")
    assert len(answer.split()) <= 110


def test_skips_non_documentary_and_chatter():
    assert cd.transcript_examples(_yt_row(title="My morning routine vlog", channel="Vlogs")) == []
    chatty = "Hey guys, welcome back to the channel, and don't forget to subscribe. " + NARRATION * 3
    assert cd.transcript_examples(_yt_row(text=chatty)) == []
    assert cd.transcript_examples(_yt_row(transcription_language="fr")) == []


def test_clean_title_removes_documentary_tail():
    assert cd.clean_title("The CIA's Secret Submarine Heist | Full Documentary") == "The CIA's Secret Submarine Heist"
    assert cd.clean_title("Lost City of Z (Documentary) #history") == "Lost City of Z"
    assert cd.clean_title("Chernobyl: What Really Happened") == "Chernobyl: What Really Happened"


def test_narration_excerpt_drops_chatter():
    text = "Don't forget to subscribe. " + NARRATION
    assert "subscribe" not in cd.narration_excerpt({"text": text})


FINEVIDEO = {"json": {"content_metadata": {
    "title": "Restoring a 1960s Diving Watch",
    "description": "A watchmaker restores a vintage diver.",
    "storylines": {"description": "A rusted watch is brought back to life.", "climax": {"description": "The watch ticks again."}},
    "scenes": [
        {"title": "The arrival", "mood": {"description": "Curious"},
         "activities": [{"description": "The watch is unboxed"}],
         "narrativeProgression": [{"description": "We see how damaged it is"}],
         "videoEditingDetails": [{"description": "Slow macro push-ins with a hard cut to the rusted crown"}]},
        {"title": "Teardown", "mood": {"description": "Focused"},
         "activities": [{"description": "Parts are removed one by one"}],
         "narrativeProgression": [{"description": "The movement is taken apart"}],
         "videoEditingDetails": [{"description": "Fast jump cuts timed to each click of the tools"}]},
    ],
    "trimmingSuggestions": [{"description": "Cut the long silent unboxing; start on the rusted crown close-up"}],
    "qAndA": [{"question": "Why are jump cuts used in the teardown?", "answer": "To compress a long process."},
              {"question": "What brand is the watch?", "answer": "Unknown."}],
}}}


def test_finevideo_gives_structure_editing_and_editing_questions_only():
    rows = cd.finevideo_examples(FINEVIDEO)
    subs = [r["source"] for r in rows]
    assert subs.count("scene_structure") == 1
    assert subs.count("scene_editing") == 2
    assert subs.count("video_understanding") == 1  # the brand question is not about editing
    assert subs.count("trim_suggestions") == 1
    structure = json.loads(rows[0]["messages"][-1]["content"])
    assert structure["scenes"][0]["mood"] == "Curious"
    assert structure["climax"] == "The watch ticks again."


def test_finevideo_accepts_json_string_and_skips_empty():
    as_string = {"json": json.dumps(FINEVIDEO["json"])}
    assert len(cd.finevideo_examples(as_string)) == 5
    assert cd.finevideo_examples({"json": {"content_metadata": {"title": "x"}}}) == []


GOOD_PLAN = {"topic": "Project Azorian", "sentences": [
    {"text": f"Sentence {i}.", "beats": [
        {"type": "treated_image", "search_query": "Glomar Explorer 1974", "visual_prompt": "The ship at sea",
         "grade": "hard_bw", "camera_movement": "slow_zoom_in", "id": "beat_01", "extra": 1},
        {"type": "motion_card", "template": "red_slam_word", "headline": "1974", "sfx": "thud.wav"},
    ]} for i in range(4)]}


def test_teacher_plan_is_reduced_to_schema_fields():
    row = cd.plan_example("Project Azorian", "notes", "Sure! " + json.dumps(GOOD_PLAN))
    assert row["house"] == "HOUSE_3_VISUAL_DIRECTOR"
    plan = json.loads(row["messages"][-1]["content"])
    beat = plan["sentences"][0]["beats"][0]
    assert "id" not in beat and "extra" not in beat
    assert "camera_movement" not in beat  # slow_zoom_in is not an allowed value
    assert plan["sentences"][0]["beats"][1]["search_query"] == ""


def test_teacher_plan_rejected_when_rules_broken():
    bad = json.loads(json.dumps(GOOD_PLAN))
    bad["sentences"][0]["beats"][0]["search_query"] = ""
    assert cd.plan_example("t", "n", json.dumps(bad)) is None
    unknown = json.loads(json.dumps(GOOD_PLAN))
    unknown["sentences"][1]["beats"][0]["type"] = "drone_shot"
    assert cd.plan_example("t", "n", json.dumps(unknown)) is None
    assert cd.plan_example("t", "n", "no json here") is None
    short = {"sentences": GOOD_PLAN["sentences"][:2]}
    assert cd.plan_example("t", "n", json.dumps(short)) is None


def test_search_rescue_round_trip():
    row = cd.plan_example("Project Azorian", "notes", json.dumps(GOOD_PLAN))
    tasks = cd.rescue_tasks(row)
    assert tasks[0] == {"sentence": "Sentence 0.", "query": "Glomar Explorer 1974"}
    answer = '{"queries": ["Hughes Glomar Explorer ship", "glomar explorer 1974", "K-129 submarine salvage", "x"]}'
    rescue = cd.rescue_example("Sentence 0.", "Glomar Explorer 1974", answer)
    queries = json.loads(rescue["messages"][-1]["content"])["queries"]
    assert queries == ["Hughes Glomar Explorer ship", "K-129 submarine salvage"]
    assert cd.rescue_example("s", "q", '{"queries": ["only one here"]}') is None


def test_dedupe_and_row_shape():
    a = cd.example("HOUSE_1_HOOK_PSYCHOLOGY", "x", "u", "same answer")
    b = cd.example("HOUSE_1_HOOK_PSYCHOLOGY", "y", "v", "Same  answer")
    assert len(cd.dedupe([a, b])) == 1
    assert [m["role"] for m in a["messages"]] == ["system", "user", "assistant"]
    assert a["messages"][1]["content"].startswith("[HOUSE: HOUSE_1_HOOK_PSYCHOLOGY")


def test_reject_reasons_explain_failures():
    assert cd.check_teacher_plan("Sorry, I cannot.")[1] == "no_json"
    assert cd.check_teacher_plan(json.dumps(GOOD_PLAN)[:300])[1] == "cut_off_or_broken_json"
    short = {"sentences": GOOD_PLAN["sentences"][:2]}
    assert cd.check_teacher_plan(json.dumps(short))[1] == "too_few_sentences"
    bad = json.loads(json.dumps(GOOD_PLAN))
    bad["sentences"][0]["beats"][0]["type"] = "drone_shot"
    assert cd.check_teacher_plan(json.dumps(bad))[1] == "unknown_beat_type"
    bad = json.loads(json.dumps(GOOD_PLAN))
    bad["sentences"][0]["beats"][0]["search_query"] = " "
    assert cd.check_teacher_plan(json.dumps(bad))[1] == "image_beat_without_search_query"
    plan, reason = cd.check_teacher_plan(json.dumps(GOOD_PLAN))
    assert plan is not None and reason == ""


def test_plan_topic_from_new_and_old_rows():
    row = cd.plan_example("Project Azorian", "notes", json.dumps(GOOD_PLAN))
    assert cd.plan_topic(row) == "Project Azorian"
    assert cd.plan_topic(cd.example("HOUSE_1_HOOK_PSYCHOLOGY", "x", "u", "a")) == ""


def test_plan_json_schema_requires_search_query():
    schema = cd.plan_json_schema()
    beat = schema["properties"]["sentences"]["items"]["properties"]["beats"]["items"]
    assert "search_query" in beat["required"]
    assert schema["properties"]["sentences"]["minItems"] == 4


def test_photo_shot_without_search_is_dropped_not_the_whole_plan():
    plan = json.loads(json.dumps(GOOD_PLAN))
    plan["sentences"][2]["beats"][0]["search_query"] = ""
    kept, reason = cd.check_teacher_plan(json.dumps(plan))
    assert reason == "" and kept is not None
    assert [b["type"] for b in kept["sentences"][2]["beats"]] == ["motion_card"]
    assert len(kept["sentences"][1]["beats"]) == 2


def test_sentence_left_without_shots_rejects_the_plan():
    plan = json.loads(json.dumps(GOOD_PLAN))
    plan["sentences"][3]["beats"] = [dict(plan["sentences"][3]["beats"][0], search_query="")]
    assert cd.check_teacher_plan(json.dumps(plan)) == (None, "image_beat_without_search_query")


def test_strict_schema_splits_photo_shots_from_others():
    schema = cd.strict_plan_json_schema()
    image, other = schema["properties"]["sentences"]["items"]["properties"]["beats"]["items"]["anyOf"]
    assert set(image["properties"]["type"]["enum"]) == cd.IMAGE_TYPES
    assert image["properties"]["search_query"]["minLength"] == 3
    assert not set(other["properties"]["type"]["enum"]) & cd.IMAGE_TYPES
    assert "minLength" not in other["properties"]["search_query"]
    assert "anyOf" not in json.dumps(cd.plan_json_schema())  # the fallback stays the plain schema
