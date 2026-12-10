"""Harvested rows the training set throws away must not reach live prompts as few-shot examples."""
import json

from backend.engine import vault_graph


def test_junk_dataset_rows_are_not_indexed(tmp_path, monkeypatch):
    rows = [
        {"house": "HOUSE_5_COPILOT_AND_REFLEXION", "genre": "crime_doc",
         "instruction": "Translate user request into structured copilot actions.",
         "input": "Find the area of a rectangle 4cm by 7cm", "output": {"message": "Area is 28", "actions": []}},
        {"house": "HOUSE_1_HOOK_PSYCHOLOGY", "genre": "crime_doc", "instruction": "Formulate hook",
         "input": "Write a bedtime story for young children", "output": "Once upon a time"},
        {"house": "HOUSE_5_COPILOT_AND_REFLEXION", "genre": "crime_doc",
         "instruction": "Translate user request into structured copilot actions.",
         "input": "make the intro faster and punch up beat 2", "output": {"message": "Tightened", "actions": []}},
    ]
    data = tmp_path / "dataset.jsonl"
    data.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    monkeypatch.setattr(vault_graph, "DATASET_FILE", str(data))
    monkeypatch.setattr(vault_graph, "VAULT_DIR", str(tmp_path / "no_vault"))
    monkeypatch.setattr(vault_graph, "HARVEST_VAULT_CACHE_DIR", str(tmp_path / "no_cache"))
    monkeypatch.setattr(vault_graph, "_cached_corpus", None)

    corpus = vault_graph.get_vault_corpus()
    texts = [d["text"] for d in corpus.docs]
    assert len(texts) == 1 and "Tightened" in texts[0]
