"""When cloud engines fail, the local model gets its own time budget."""
import asyncio

import pytest

from backend.engine import brain


def test_local_fallback_runs_after_cloud_timeout(monkeypatch):
    async def slow_cloud(**kwargs):
        assert kwargs["allow_local"] is False
        await asyncio.sleep(10)

    async def local(prompt, **kwargs):
        return '{"ok": true}'

    monkeypatch.setattr(brain, "MAX_BRAIN_DEADLINE_SECS", 0.05)
    monkeypatch.setattr(brain, "_ask_brain_inner", slow_cloud)
    monkeypatch.setattr(brain, "is_ollama_ready", lambda *a, **k: True)
    monkeypatch.setattr(brain, "call_ollama", local)
    assert '"ok"' in asyncio.run(brain.ask_brain("x"))


def test_error_raised_when_nothing_answers(monkeypatch):
    async def failing_cloud(**kwargs):
        raise RuntimeError("No LLM engine responded")

    monkeypatch.setattr(brain, "_ask_brain_inner", failing_cloud)
    monkeypatch.setattr(brain, "is_ollama_ready", lambda *a, **k: False)
    with pytest.raises(RuntimeError):
        asyncio.run(brain.ask_brain("x"))
