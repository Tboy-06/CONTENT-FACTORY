"""The training notebook runs on Kaggle or Colab, so check here what can be checked without a GPU:
every cell parses, the embedded training script parses, and the example-picking cell keeps the
user's rows and caps each kind of cloud example."""

import ast
import json
import os
import re

import pytest

NOTEBOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "scripts", "colab_finetune_spark_4b_gguf.ipynb")


def _cells():
    with open(NOTEBOOK, encoding="utf-8") as f:
        nb = json.load(f)
    return [("".join(c["source"]) if isinstance(c["source"], list) else c["source"])
            for c in nb["cells"] if c["cell_type"] == "code"]


def _cell_with(text):
    return next(c for c in _cells() if text in c)


def test_every_cell_and_the_training_script_parse():
    for src in _cells():
        ast.parse(src)
    script = re.search(r'TRAIN_SCRIPT = r"""(.*?)\n"""', _cell_with("TRAIN_SCRIPT"), re.DOTALL).group(1)
    ast.parse(script)


def _row(house, source, answer="{}"):
    return {"house": house, "source": source, "messages": [
        {"role": "system", "content": "s"}, {"role": "user", "content": "u"},
        {"role": "assistant", "content": answer}]}


def _write(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def _run_examples_cell(tmp_path, settings):
    ns = {"ON_KAGGLE": False, "ON_COLAB": False, "WORK_DIR": str(tmp_path / "work"), "os": os,
          "SMOKE_TEST": False, "HF_CLOUD_DATASET": "", "CLOUD_CAPS": {"shot_plan": 3, "search_rescue": 1},
          "OTHER_CLOUD_CAP": 2, **settings}
    os.makedirs(ns["WORK_DIR"], exist_ok=True)
    exec(_cell_with("def pick_cloud"), ns)
    with open(ns["ROWS_PATH"], encoding="utf-8") as f:
        return ns, [json.loads(line) for line in f]


def test_keeps_all_user_rows_and_caps_each_cloud_kind(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    _write(tmp_path / "train.jsonl", [_row("HOUSE_3_VISUAL_DIRECTOR", "approved", f'{{"n": {i}}}') for i in range(5)])
    cloud = ([_row("HOUSE_3_VISUAL_DIRECTOR", "shot_plan", f'{{"p": {i}}}') for i in range(10)]
             + [_row("HOUSE_3_VISUAL_DIRECTOR", "search_rescue") for _ in range(4)]
             + [_row("HOUSE_1_HOOK_PSYCHOLOGY", "documentary_cold_open") for _ in range(5)]
             + [{"house": "x", "source": "shot_plan", "messages": [{"role": "user", "content": "no answer"}]}])
    _write(tmp_path / "cloud_train.jsonl", cloud)
    ns, rows = _run_examples_cell(tmp_path, {})
    assert ns["kinds"]["yours: HOUSE_3_VISUAL_DIRECTOR"] == 5
    assert ns["kinds"]["cloud: shot_plan"] == 3
    assert ns["kinds"]["cloud: search_rescue"] == 1
    assert ns["kinds"]["cloud: documentary_cold_open"] == 2  # not listed: OTHER_CLOUD_CAP
    assert len(rows) == 11 and all(set(r) == {"messages"} for r in rows)
    # The same choice every run.
    _, again = _run_examples_cell(tmp_path, {})
    assert sorted(map(json.dumps, rows)) == sorted(map(json.dumps, again))


def test_trains_on_user_rows_alone_without_cloud_examples(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    _write(tmp_path / "train.jsonl", [_row("HOUSE_1_HOOK_PSYCHOLOGY", "approved") for _ in range(3)])
    _, rows = _run_examples_cell(tmp_path, {})
    assert len(rows) == 3


def test_refuses_the_raw_dataset(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    raw = _row("HOUSE_3_VISUAL_DIRECTOR", "approved")
    raw["messages"][-1]["content"] = {"sentences": []}  # dataset.jsonl keeps answers as objects
    _write(tmp_path / "train.jsonl", [raw])
    with pytest.raises(AssertionError):
        _run_examples_cell(tmp_path, {})


def test_smoke_test_needs_no_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    ns, rows = _run_examples_cell(tmp_path, {"SMOKE_TEST": True})
    assert len(rows) == 64
    json.loads(rows[0]["messages"][-1]["content"])


def _script_function(name):
    script = re.search(r'TRAIN_SCRIPT = r"""(.*?)\n"""', _cell_with("TRAIN_SCRIPT"), re.DOTALL).group(1)
    fn = next(n for n in ast.parse(script).body if isinstance(n, ast.FunctionDef) and n.name == name)
    return ast.get_source_segment(script, fn)


def test_training_settings_skip_what_the_installed_version_lacks():
    # The newest transformers dropped group_by_length; the run must go on without it.
    import dataclasses
    import inspect

    @dataclasses.dataclass
    class NewArgs:
        output_dir: str = ""
        fp16: bool = False
        train_sampling_strategy: str = "random"

    said = []
    ns = {"inspect": inspect, "say": lambda *a: said.append(" ".join(map(str, a)))}
    exec(_script_function("supported"), ns)
    kept = ns["supported"](NewArgs.__init__, {"output_dir": "x", "fp16": True, "group_by_length": True}, "transformers")
    assert kept == {"output_dir": "x", "fp16": True}
    assert "group_by_length" in said[0]
    kwargs_fn = lambda a=1, **kw: None  # noqa: E731
    assert ns["supported"](kwargs_fn, {"anything": 1}, "x") == {"anything": 1}


def test_hooks_that_greet_are_left_out(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    _write(tmp_path / "train.jsonl", [_row("HOUSE_1_HOOK_PSYCHOLOGY", "approved", "x")])

    def plan(first):
        return json.dumps({"sentences": [{"text": first, "beats": []}]})

    cloud = [_row("HOUSE_1_HOOK_PSYCHOLOGY", "documentary_cold_open", "Welcome to Sandwiches of History. Today..."),
             _row("HOUSE_1_HOOK_PSYCHOLOGY", "documentary_cold_open", "In 1974 the CIA raised a Soviet submarine."),
             _row("HOUSE_3_VISUAL_DIRECTOR", "shot_plan", plan("Hey dolls, today we're opening a mystery box.")),
             _row("HOUSE_3_VISUAL_DIRECTOR", "shot_plan", plan("Hiroshima, 8:15 in the morning."))]
    _write(tmp_path / "cloud_train.jsonl", cloud)
    ns, rows = _run_examples_cell(tmp_path, {"OTHER_CLOUD_CAP": 9})
    answers = [r["messages"][-1]["content"] for r in rows]
    assert not any("Welcome" in a or "Hey dolls" in a for a in answers)
    assert any("Soviet submarine" in a for a in answers) and any("Hiroshima" in a for a in answers)


def test_greeting_pattern_matches_the_cloud_builder():
    import sys
    sys.path.insert(0, os.path.dirname(NOTEBOOK))
    import cloud_dataset as cd
    src = _cell_with("GREETING = re.compile(")
    end = src.index("re.IGNORECASE,\n)") + len("re.IGNORECASE,\n)")
    scope = {"re": re}
    exec(src[src.index("GREETING = re.compile("):end], scope)
    assert scope["GREETING"].pattern == cd.GREETING.pattern
    assert cd.GREETING.match("Today we're making the Ham and Mustard Club.")
    assert not cd.GREETING.match("Today, the wreck lies 5,000 meters down.")
