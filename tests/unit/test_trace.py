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


# Regression: nested decorated calls must record only the OUTER call.
# new_tab() internally calls goto_url(); both are @_trace.record. Before
# the fix, this recorded both — causing replay to double-execute.
def test_record_suppresses_nested_decorated_calls(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    @_trace.record
    def inner(x): return x

    @_trace.record
    def outer(x):
        inner(x)
        inner(x)
        return x

    with _trace.autotrace("nested.test", "demo"):
        outer("hello")

    import json
    trace = json.loads((tmp_path / "nested.test" / "demo.json").read_text())
    # Only the outer call should be recorded, NOT the two inner calls
    assert len(trace["steps"]) == 1
    assert trace["steps"][0]["fn"] == "outer"
    assert trace["steps"][0]["args"] == ["hello"]


def test_record_separate_outer_calls_each_recorded(tmp_path, monkeypatch):
    """Sanity: separate top-level decorated calls are still each recorded."""
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    @_trace.record
    def fn(x): return x

    with _trace.autotrace("top.test", "demo"):
        fn("a")
        fn("b")
        fn("c")

    import json
    trace = json.loads((tmp_path / "top.test" / "demo.json").read_text())
    assert len(trace["steps"]) == 3
    assert [s["args"][0] for s in trace["steps"]] == ["a", "b", "c"]


def test_autotrace_save_failure_warns_to_stderr(tmp_path, monkeypatch, capsys):
    """If rec.save() raises, the agent should be warned on stderr — not silently fail."""
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    @_trace.record
    def fn(): return None

    # Force save() to fail
    def boom(self): raise OSError("simulated disk full")
    monkeypatch.setattr(_trace.Recorder, "save", boom)

    with _trace.autotrace("err.test", "boom"):
        fn()

    captured = capsys.readouterr()
    assert "WARNING" in captured.err
    assert "err.test/boom" in captured.err
    assert "disk full" in captured.err


# --- Auditor C coverage gaps ---

def test_list_traces_all_hosts(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    (tmp_path / "h1.test").mkdir()
    (tmp_path / "h1.test" / "intent_a.json").write_text(
        json.dumps({"steps":[{"i":0,"fn":"x","args":[],"kwargs":{}}], "success_count":2}))
    (tmp_path / "h2.test").mkdir()
    (tmp_path / "h2.test" / "intent_b.json").write_text(
        json.dumps({"steps":[{"i":0,"fn":"y","args":[],"kwargs":{}}], "success_count":1}))
    out = _trace.list_traces()
    assert len(out) == 2
    hosts = {t["host"] for t in out}
    assert hosts == {"h1.test", "h2.test"}


def test_list_traces_single_host(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    (tmp_path / "h1.test").mkdir()
    (tmp_path / "h1.test" / "intent_a.json").write_text(
        json.dumps({"steps":[], "success_count":1}))
    (tmp_path / "h2.test").mkdir()
    (tmp_path / "h2.test" / "intent_b.json").write_text(
        json.dumps({"steps":[], "success_count":1}))
    out = _trace.list_traces(host="h1.test")
    assert len(out) == 1
    assert out[0]["host"] == "h1.test"


def test_replay_skill_unknown_function_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    (tmp_path / "site.test").mkdir()
    (tmp_path / "site.test" / "demo.json").write_text(json.dumps({
        "version": 1, "steps": [{"i": 0, "fn": "nonexistent_fn", "args": [], "kwargs": {}}],
    }))
    fake = types.ModuleType("fake")
    result = _trace.replay_skill("site.test", "demo", helpers_module=fake)
    assert result["ok"] is False
    assert "unknown function" in result["failure"]
    assert "nonexistent_fn" in result["failure"]


def test_replay_skill_step_exception_records_failure(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    (tmp_path / "site.test").mkdir()
    (tmp_path / "site.test" / "demo.json").write_text(json.dumps({
        "version": 1, "steps": [
            {"i": 0, "fn": "step_a", "args": ["x"], "kwargs": {}},
            {"i": 1, "fn": "step_b", "args": [], "kwargs": {}},
        ],
    }))
    fake = types.ModuleType("fake")
    fake.step_a = lambda x: None
    fake.step_b = lambda: (_ for _ in ()).throw(RuntimeError("kaboom"))
    result = _trace.replay_skill("site.test", "demo", helpers_module=fake)
    assert result["ok"] is False
    assert result["completed_steps"] == 1
    assert "step 1" in result["failure"]
    assert "kaboom" in result["failure"]


def test_replay_skill_corrupt_trace_json(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    (tmp_path / "site.test").mkdir()
    (tmp_path / "site.test" / "demo.json").write_text("{ not json")
    result = _trace.replay_skill("site.test", "demo", helpers_module=types.ModuleType("empty"))
    assert result["ok"] is False
    assert result["failure"].startswith("trace_unreadable")


# --- v0.4.1: Hermes audit fixes ---

def test_host_validation_rejects_path_traversal(tmp_path, monkeypatch):
    """P2-2 (Hermes audit): host/intent must be sanitized before path use."""
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="hostname-safe"):
        _trace.Recorder("../../etc/passwd", "demo")
    with pytest.raises(ValueError, match="hostname-safe"):
        _trace.autotrace("/etc/passwd", "demo")  # constructor validates via Recorder
        # Above won't raise — autotrace.__init__ doesn't call Recorder
    # autotrace itself defers to Recorder on __enter__, so check that path too:
    with pytest.raises(ValueError, match="hostname-safe"):
        with _trace.autotrace("../sneaky", "demo"):
            pass


def test_intent_validation_rejects_uppercase(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="Python-identifier-safe"):
        _trace.Recorder("good.host", "BadIntent")
    with pytest.raises(ValueError, match="Python-identifier-safe"):
        _trace.Recorder("good.host", "intent-with-dashes")


def test_replay_skill_validates_host_intent(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))
    with pytest.raises(ValueError):
        _trace.replay_skill("../escape", "demo", helpers_module=types.ModuleType("x"))


# --- v0.5.0: _safe_jsonable strict mode ---

def test_safe_jsonable_strict_raises_on_unknown_type(monkeypatch):
    monkeypatch.setenv("BH_TRACE_STRICT_JSON", "1")
    class Custom: pass
    with pytest.raises(TypeError, match="not JSON-safe"):
        _trace._safe_jsonable(Custom())


def test_safe_jsonable_lax_falls_back_to_repr(monkeypatch):
    monkeypatch.delenv("BH_TRACE_STRICT_JSON", raising=False)
    from pathlib import Path
    out = _trace._safe_jsonable(Path("/tmp/test"))
    assert isinstance(out, str)
    assert "/tmp/test" in out


def test_autotrace_nested_restores_outer_recorder(tmp_path, monkeypatch):
    """An inner autotrace replaces the outer recorder; on exit the outer must be restored."""
    monkeypatch.setenv("BH_LEARN_DIR", str(tmp_path))

    @_trace.record
    def fn(label): return label

    with _trace.autotrace("outer.test", "main"):
        fn("a")  # recorded in outer
        with _trace.autotrace("inner.test", "sub"):
            fn("b")  # recorded in inner
        fn("c")  # must be recorded back in outer

    outer = json.loads((tmp_path / "outer.test" / "main.json").read_text())
    inner = json.loads((tmp_path / "inner.test" / "sub.json").read_text())
    assert [s["args"][0] for s in outer["steps"]] == ["a", "c"]
    assert [s["args"][0] for s in inner["steps"]] == ["b"]
