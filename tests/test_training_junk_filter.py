"""The prep script drops harvested rows that teach nothing about editing."""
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
