"""The prep script drops harvested rows that teach nothing about editing."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from prepare_training_set import junk_reason  # noqa: E402


def test_drops_children_story_hooks():
    row = {"instruction": "[HOUSE: HOUSE_1_HOOK_PSYCHOLOGY] Formulate viral opening hook",
           "input": "Write an educational story (3-5 paragraphs) targeted at young children", "output": "{}"}
    assert junk_reason(row) == "children_story"


def test_drops_general_questions_mapped_to_edit_actions():
    row = {"instruction": "Translate user request into structured copilot actions.",
           "input": "Give three tips for staying healthy.", "output": "{}"}
    assert junk_reason(row) == "copilot_unrelated_question"


def test_keeps_real_edit_requests():
    row = {"instruction": "Translate user request into structured copilot actions.",
           "input": "Make beat 4 slower and swap the music", "output": "{}"}
    assert junk_reason(row) is None


def test_drops_templated_rules_and_writing_prompts():
    assert junk_reason({"instruction": "x", "input": "y", "output": {"category": "editing_rules", "rules": []}}) == "templated_editing_rules"
    assert junk_reason({"instruction": "x", "input": "[ WP ] Aliens have landed", "output": "{}"}) == "reddit_writing_prompt"


def test_keeps_real_video_rows():
    row = {"instruction": "Analyze the visual rhythm and cut pacing", "input": "Title: How I edit documentaries",
           "output": {"title": "x", "beats": []}, "video_id": "abc"}
    assert junk_reason(row) is None


def test_rotation_scene_sheets_are_dropped():
    from backend.engine.training_filters import junk_reason
    sheet = {"title": "x", "scene_count": 1, "scenes": [{"scene_idx": 1, "spoken_sentence": "s",
             "beat_1": {"type": "forensic_doc", "grade": "hard_bw", "sfx": "thud.wav"}}]}
    row = {"instruction": "[HOUSE: HOUSE_4_SOUND_AND_CUT_EDITOR | GENRE: auto] Convert the documentary narration",
           "input": "Title: x", "output": sheet}
    assert junk_reason(row) == "rotation_scene_sheet"
    row["output"] = json.dumps(sheet)
    assert junk_reason(row) == "rotation_scene_sheet"
    plan = {"sentences": [{"text": "s", "beats": [{"type": "hero_hook"}]}]}
    assert junk_reason({"instruction": "Plan", "input": "x", "output": plan}) is None


def test_usable_counts_leaves_out_junk_and_repeats(tmp_path):
    from backend.engine.training_filters import usable_counts
    good = {"house": "HOUSE_2_SCREENWRITER_ARC", "instruction": "Plan", "input": "x",
            "output": {"sentences": [{"text": "In 1974 the CIA built a claw.", "beats": [{"type": "hero_hook"}]}]}}
    story = {"house": "HOUSE_1_HOOK_PSYCHOLOGY", "instruction": "Hook",
             "input": "Write a bedtime story for young children", "output": "Once upon a time there was a fox."}
    path = tmp_path / "dataset.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in (good, good, story)) + "\nnot json\n", encoding="utf-8")
    counts = usable_counts(str(path))
    assert counts["usable_total"] == 1
    assert counts["usable_by_house"] == {"HOUSE_2_SCREENWRITER_ARC": 1}
    assert counts["left_out"] == {"duplicate": 1, "children_story": 1, "unreadable": 1}


def test_rhythm_template_sheets_are_dropped():
    from backend.engine.training_filters import junk_reason, template_answer_reason
    sheet = {"pacing": {"cuts_per_minute": 23.0}, "motion_card_rules": [{"template": "red_slam_word"}],
             "actionable_rules": ["Cut to archival or contextual B-roll every 2.0 to 2.8 seconds."]}
    row = {"instruction": "Analyze the visual rhythm", "input": "Title: x", "output": sheet}
    assert junk_reason(row) == "templated_rhythm_sheet"
    assert template_answer_reason(json.dumps(sheet)) == "templated_rhythm_sheet"
    assert template_answer_reason('{"message": "ok", "actions": []}') is None
