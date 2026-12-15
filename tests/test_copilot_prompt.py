"""The copilot's instructions only offer what the renderer can do, and answers the app cannot carry
out are caught (backend/engine/copilot_prompt.py, shared with the cloud dataset builder)."""
import json

from backend.engine import copilot_prompt as cp
from backend.engine.plan_schema import BEAT_TYPES, GRADES, MOTION_TEMPLATES, SFX

MANIFEST = {
    "topic": "Project Azorian",
    "total_duration": 45.0,
    "sentences": [
        {"text": "In 1974 a ship sailed into the Pacific.", "beats": [{}, {}]},
        {"text": "Officially it was mining the sea floor.", "beats": [{}, {}]},
    ],
    "beats": [
        {"type": "hero_hook", "headline": "1974", "sfx": "thud.wav"},
        {"type": "treated_image", "grade": "hard_bw"},
        {"type": "motion_card", "template": "red_slam_word", "headline": "COVER STORY", "highlight": "MINING"},
        {"type": "map_flyover"},
    ],
}


def _answer(actions, message="Done."):
    return json.dumps({"message": message, "actions": actions})


def test_instructions_offer_only_what_the_renderer_draws():
    text = cp.system_prompt()
    for value in BEAT_TYPES + MOTION_TEMPLATES + GRADES + SFX:
        assert f'"{value}"' in text
    assert "forensic_doc" not in text and "hit.wav" not in text  # no file in assets/sfx
    assert '"recut_genre"' in text


def test_timeline_lists_each_sentence_once_with_its_beats():
    text = cp.timeline_context(7, MANIFEST)
    assert text.count("In 1974 a ship sailed") == 1
    assert '  Beat 1 (idx=0): type=hero_hook, headline="1974", sfx=thud.wav' in text
    assert '  Beat 3 (idx=2): type=motion_card, headline="COVER STORY", highlight="MINING", template=red_slam_word' in text
    assert "Beats: 4" in text and "None" not in text


def test_timeline_without_sentences_still_lists_beats():
    m = {"topic": "x", "beats": [{"type": "treated_image"}, {"type": "motion_card"}]}
    text = cp.timeline_context(1, m)
    assert "Sentence:" not in text and "Beat 2 (idx=1): type=motion_card" in text


def test_good_answers_pass():
    edit = _answer([{"action": "modify_timeline_beats",
                     "beat_modifications": [{"beat_index": 2, "headline": "THE LIE", "grade": "amber"}]}])
    assert cp.answer_problems(edit, n_beats=4) == []
    assert cp.answer_problems(_answer([]), n_beats=0) == []
    url = _answer([{"action": "slice_viral_shorts", "target_count": 3}])
    assert cp.answer_problems(url, prompt="cut shorts from https://youtu.be/abc123") == []
    assert cp.answer_problems("```json\n" + _answer([]) + "\n```") == []


def test_answers_the_app_cannot_carry_out_are_caught():
    def problems(actions, **kw):
        return cp.answer_problems(_answer(actions), **kw)

    assert problems([{"action": "modify_timeline_beats", "beat_modifications": [{"beat_index": 4, "headline": "X"}]}],
                    n_beats=4) == ["beat_index_out_of_range"]
    assert "timeline_edit_without_timeline" in problems(
        [{"action": "modify_timeline_beats", "beat_modifications": [{"beat_index": 0, "headline": "X"}]}])
    assert problems([{"action": "modify_timeline_beats", "beat_modifications": [{"beat_index": 0, "type": "forensic_doc"}]}],
                    n_beats=4) == ["unknown_type:forensic_doc"]
    assert problems([{"action": "modify_timeline_beats", "beat_modifications": [{"beat_index": 0}]}],
                    n_beats=4) == ["beat_modification_changes_nothing"]
    assert problems([{"action": "edit_uploaded_video", "color_grade": "amber", "burn_subtitles": True,
                      "cut_silences": False}]) == ["video_edit_without_video"]
    assert problems([{"action": "slice_viral_shorts", "target_count": 3}]) == ["slice_without_video_or_url"]
    assert problems([{"action": "recut_genre", "genre": "horror"}], n_beats=4) == ["unknown_genre:horror"]
    assert problems([{"action": "delete_everything"}]) == ["unknown_action:delete_everything"]
    assert cp.answer_problems("Sure, I changed beat 3!") == ["not_json_object"]


def test_answer_schema_lists_every_action_once():
    variants = cp.ANSWER_SCHEMA["properties"]["actions"]["items"]["anyOf"]
    names = [v["properties"]["action"]["enum"][0] for v in variants]
    assert names == cp.ACTIONS
    mod = variants[0]["properties"]["beat_modifications"]["items"]
    assert mod["properties"]["type"]["enum"] == BEAT_TYPES
    assert set(mod["properties"]) - {"beat_index"} == set(cp.BEAT_FIELDS)


def test_answer_format_only_offers_what_the_open_job_allows():
    def names(schema):
        return [v["properties"]["action"]["enum"][0] for v in schema["properties"]["actions"]["items"]["anyOf"]]

    assert names(cp.answer_schema(0, False, "make it pop")) == ["clone_reference_style"]
    timeline = cp.answer_schema(16, False, "make beat 3 hit harder")
    assert names(timeline) == ["modify_timeline_beats", "recut_genre", "clone_reference_style"]
    mod = timeline["properties"]["actions"]["items"]["anyOf"][0]["properties"]["beat_modifications"]["items"]
    assert mod["properties"]["beat_index"]["maximum"] == 15
    assert "edit_uploaded_video" in names(cp.answer_schema(0, True))
    assert "slice_viral_shorts" in names(cp.answer_schema(0, False, "shorts from https://youtu.be/abc"))
    assert "maximum" not in cp.ANSWER_SCHEMA["properties"]["actions"]["items"]["anyOf"][0][
        "properties"]["beat_modifications"]["items"]["properties"]["beat_index"]
