"""eval_model.py --compare says when the two runs share no test items."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eval_model  # noqa: E402


def _run(prompt):
    summary = {"items": 1, "score": 0.5, "checks": {}, "houses": {"H1": 0.5}, "errors": 0, "avg_seconds": 1.0}
    return {"summary": summary, "results": [{"prompt": prompt, "score": 0.5, "checks": {}, "house": "H1"}]}


def test_compare_says_when_no_items_are_shared(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(eval_model, "RESULTS_DIR", str(tmp_path))
    monkeypatch.setattr(eval_model, "EVAL_PATH", str(tmp_path / "missing_eval.jsonl"))
    (tmp_path / "a.json").write_text(json.dumps(_run("question one")), encoding="utf-8")
    (tmp_path / "b.json").write_text(json.dumps(_run("question two")), encoding="utf-8")
    assert eval_model.compare("a", "b") == 0
    assert "no test items in common" in capsys.readouterr().out.lower()
