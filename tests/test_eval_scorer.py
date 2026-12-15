import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from eval_model import score  # noqa: E402

REF = json.dumps({"beats": [{"type": "hero_hook", "duration": 1.5}, {"type": "motion_card", "duration": 1.5}]})


def test_invented_shot_types_fail():
    bad = json.dumps({"beats": [{"type": "flying_banana", "duration": 1.5}, {"type": "motion_card", "duration": 1.5}]})
    assert score(REF, bad)["beat_types"] is False


def test_known_shot_types_pass():
    assert score(REF, REF)["beat_types"] is True
