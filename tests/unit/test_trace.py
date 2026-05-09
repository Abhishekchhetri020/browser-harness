"""Tests for browser_harness._trace: per-user shadow cache."""
import json
import types
from pathlib import Path

import pytest

from browser_harness import _trace


def test_autotrace_records_decorated_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    @_trace.record
    def visit(url, retries=0):
        return "ok"

    with _trace.autotrace("example.com", "demo"):
        visit("https://example.com", retries=2)

    out = tmp_path / "example.com" / "demo.json"
    assert out.exists(), "trace file should be written on clean exit"
    trace = json.loads(out.read_text())
    assert trace["host"] == "example.com"
    assert trace["intent"] == "demo"
    assert trace["success_count"] == 1
    assert len(trace["steps"]) == 1
    step = trace["steps"][0]
    assert step["fn"] == "visit"
    assert step["args"] == ["https://example.com"]
    assert step["kwargs"] == {"retries": 2}


def test_autotrace_discards_on_exception(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    @_trace.record
    def boom():
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        with _trace.autotrace("err.com", "blowup"):
            boom()

    out = tmp_path / "err.com" / "blowup.json"
    assert not out.exists(), "trace file must NOT be written on exception exit"


def test_autotrace_no_recorder_no_overhead(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    calls = []

    @_trace.record
    def fn(x):
        calls.append(x)
        return x * 2

    assert fn(3) == 6
    assert calls == [3]
    assert not any(tmp_path.iterdir()), "no trace files should be created without an active recorder"


def test_replay_skill_runs_steps_in_order(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    host_dir = tmp_path / "site.test"
    host_dir.mkdir()
    trace = {
        "version": 1,
        "host": "site.test",
        "intent": "checkout",
        "created_at": "2026-05-09T00:00:00Z",
        "last_used_at": "2026-05-09T00:00:00Z",
        "success_count": 1,
        "steps": [
            {"i": 0, "fn": "step_a", "args": ["one"], "kwargs": {}, "elapsed": 0.1},
            {"i": 1, "fn": "step_b", "args": [], "kwargs": {"k": 7}, "elapsed": 0.05},
            {"i": 2, "fn": "step_a", "args": ["three"], "kwargs": {}, "elapsed": 0.02},
        ],
    }
    (host_dir / "checkout.json").write_text(json.dumps(trace))

    calls = []
    fake = types.ModuleType("fake_helpers")
    fake.step_a = lambda v: calls.append(("step_a", v))
    fake.step_b = lambda k: calls.append(("step_b", k))

    result = _trace.replay_skill("site.test", "checkout", helpers_module=fake)
    assert result["ok"] is True
    assert result["completed_steps"] == 3
    assert result["total_steps"] == 3
    assert result["failure"] is None
    assert calls == [("step_a", "one"), ("step_b", 7), ("step_a", "three")]

    saved = json.loads((host_dir / "checkout.json").read_text())
    assert saved["success_count"] == 2


def test_replay_skill_returns_no_trace_when_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    result = _trace.replay_skill("nope.example", "ghost", helpers_module=types.ModuleType("empty"))
    assert result["ok"] is False
    assert result["failure"] == "no_trace_for_host_intent"
    assert result["completed_steps"] == 0
    assert result["total_steps"] == 0
    assert result["host"] == "nope.example"
    assert result["intent"] == "ghost"
