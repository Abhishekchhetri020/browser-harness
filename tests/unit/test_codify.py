"""Tests for browser_harness._codify: trace → .py auto-codification."""
import ast
import json
import types
from pathlib import Path

import pytest

from browser_harness import _codify, _trace


def _seed_trace(tmp_path, host="h.test", intent="demo", success_count=3, steps=None):
    """Write a synthetic trace JSON and return its path."""
    if steps is None:
        steps = [
            {"i": 0, "fn": "new_tab", "args": ["https://h.test"], "kwargs": {}, "elapsed": 0.1},
            {"i": 1, "fn": "wait_for_load", "args": [], "kwargs": {"timeout": 15}, "elapsed": 0.5},
            {"i": 2, "fn": "set_select", "args": ["#x"], "kwargs": {"value": "1"}, "elapsed": 0.2},
        ]
    p = tmp_path / host / f"{intent}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({
        "version": 1, "host": host, "intent": intent,
        "created_at": "2026-05-09T00:00:00Z",
        "last_used_at": "2026-05-09T00:00:00Z",
        "success_count": success_count,
        "steps": steps,
    }))
    return p


def test_codify_writes_skill_with_frontmatter(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    _seed_trace(learn)

    result = _codify.codify_trace("h.test", "demo")
    assert result["ok"] is True
    assert result["step_count"] == 3
    skill = Path(result["path"])
    assert skill.exists()
    src = skill.read_text()
    # Frontmatter present
    assert "host: h.test" in src
    assert "intent: demo" in src
    assert "auto_codified: true" in src
    # Imports + function body
    assert "from browser_harness.helpers import" in src
    assert "new_tab" in src and "wait_for_load" in src and "set_select" in src
    # Generated source must be syntactically valid Python
    ast.parse(src)
    # Trace JSON should now have codified_path stamped
    trace = json.loads((learn / "h.test" / "demo.json").read_text())
    assert trace["codified_path"] == str(skill)


def test_codify_skips_when_skill_exists_without_force(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    _seed_trace(learn)
    out_dir = ws / "domain-skills" / "h.test"; out_dir.mkdir(parents=True)
    (out_dir / "demo.py").write_text("# hand-authored\n")

    result = _codify.codify_trace("h.test", "demo")
    assert result["ok"] is False
    assert result["reason"] == "skill_exists_use_force"
    # Original content preserved
    assert (out_dir / "demo.py").read_text() == "# hand-authored\n"

    # With force=True, overwrites
    result = _codify.codify_trace("h.test", "demo", force=True)
    assert result["ok"] is True
    assert "auto_codified: true" in (out_dir / "demo.py").read_text()


def test_codify_rejects_invalid_intent():
    # Both validators raise ValueError on invalid intent; v0.4.1 _trace's
    # validator runs first with "Python-identifier-safe" message.
    with pytest.raises(ValueError, match="(must be lowercase|Python-identifier-safe)"):
        _codify.codify_trace("h.test", "Not-A-Valid Intent!")


def test_auto_codify_below_threshold(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    _seed_trace(learn, success_count=2)

    result = _codify.auto_codify_if_ready("h.test", "demo")
    assert result["ok"] is False
    assert result["reason"] == "below_threshold"
    assert result["success_count"] == 2
    assert result["threshold"] == 3
    assert not (ws / "domain-skills" / "h.test" / "demo.py").exists()


def test_auto_codify_at_threshold_writes_skill(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    _seed_trace(learn, success_count=3)

    result = _codify.auto_codify_if_ready("h.test", "demo")
    assert result["ok"] is True
    assert (ws / "domain-skills" / "h.test" / "demo.py").exists()


def test_auto_codify_idempotent(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    _seed_trace(learn, success_count=3)

    first = _codify.auto_codify_if_ready("h.test", "demo")
    assert first["ok"] is True
    second = _codify.auto_codify_if_ready("h.test", "demo")
    assert second["ok"] is False
    assert second["reason"] == "already_codified"


def test_render_arg_handles_nested():
    rendered = _codify._render_arg([{"k": "v"}, None, 42, True, "hi"])
    # Result must be valid Python that evaluates to the same data
    val = eval(rendered)
    assert val == [{"k": "v"}, None, 42, True, "hi"]


# --- Auditor C coverage gaps ---

def test_codify_trace_empty_steps(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    _seed_trace(learn, steps=[])
    result = _codify.codify_trace("h.test", "demo")
    assert result["ok"] is False
    assert result["reason"] == "trace_empty"


def test_codify_trace_malformed_json(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    (learn / "h.test").mkdir()
    (learn / "h.test" / "demo.json").write_text("not valid json {{{")
    result = _codify.codify_trace("h.test", "demo")
    assert result["ok"] is False
    assert "trace_unreadable" in result["reason"]


def test_auto_codify_no_trace(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    result = _codify.auto_codify_if_ready("ghost.test", "missing")
    assert result["ok"] is False
    assert result["reason"] == "no_trace"


def test_replay_skill_triggers_codification(tmp_path, monkeypatch):
    learn = tmp_path / "learn"; ws = tmp_path / "ws"; learn.mkdir(); ws.mkdir()
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    # Seed at success_count=2 so the next successful replay bumps to 3 and triggers codify
    _seed_trace(learn, success_count=2, steps=[
        {"i": 0, "fn": "noop_a", "args": [], "kwargs": {}, "elapsed": 0.1},
    ])

    fake = types.ModuleType("fake_helpers")
    fake.noop_a = lambda: None
    result = _trace.replay_skill("h.test", "demo", helpers_module=fake)
    assert result["ok"] is True

    # Trace bumped to 3, codified, .py file present
    trace = json.loads((learn / "h.test" / "demo.json").read_text())
    assert trace["success_count"] == 3
    assert trace.get("codified_path"), "trace should have codified_path stamped after auto-promote"
    assert (ws / "domain-skills" / "h.test" / "demo.py").exists()
