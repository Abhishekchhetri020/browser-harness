"""Tests for browser_harness._browsers — multi-Chromium detect/launch."""
import socket
from pathlib import Path

import pytest

from browser_harness import _browsers


def test_detect_browsers_returns_dict_with_known_keys():
    out = _browsers.detect_browsers()
    assert isinstance(out, dict)
    # On any supported platform, at least 'chrome' is in the table
    assert "chrome" in out
    # Each entry has the documented shape
    for name, info in out.items():
        assert set(info.keys()) == {"binary", "profile", "installed"}
        assert isinstance(info["installed"], bool)
        if info["installed"]:
            assert info["binary"]


def test_detect_browsers_marks_missing_as_not_installed(monkeypatch):
    # Force-resolve to a non-existent path
    monkeypatch.setattr(_browsers, "_resolve_binary", lambda candidates: None)
    out = _browsers.detect_browsers()
    for info in out.values():
        assert info["installed"] is False
        assert info["binary"] is None


def test_find_free_port_returns_open_port():
    port = _browsers.find_free_port(start=49200, end=49300)
    assert 49200 <= port < 49300
    # Must actually be bindable (proves it's free)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", port))
    s.close()


def test_find_free_port_skips_busy_ports(monkeypatch):
    # Bind a port to make it busy
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    busy_port = s.getsockname()[1]
    try:
        # Ask for a range starting at the busy port — find_free_port should skip it
        port = _browsers.find_free_port(start=busy_port, end=busy_port + 100)
        assert port != busy_port
        assert busy_port < port < busy_port + 100
    finally:
        s.close()


def test_find_free_port_raises_when_range_full(monkeypatch):
    # All ports in the range will report bind failure via mock
    class FailSock:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def bind(self, *a, **kw): raise OSError("simulated busy")
    monkeypatch.setattr(socket, "socket", FailSock)
    with pytest.raises(RuntimeError, match="no free port"):
        _browsers.find_free_port(start=60000, end=60010)


def test_launch_browser_rejects_unknown_name():
    with pytest.raises(ValueError, match="unknown browser"):
        _browsers.launch_browser("netscape")


def test_kill_browser_refuses_unowned_pid_without_force():
    """P2-1 (Hermes audit): kill_browser must not SIGTERM PIDs we didn't spawn."""
    _browsers._OWNED_PIDS.clear()
    fake_pid = 99999999
    # Not in _OWNED_PIDS → refuse
    assert _browsers.kill_browser(fake_pid, timeout=0.1) is False
    # With force=True it proceeds (and the dead pid is treated as success)
    assert _browsers.kill_browser(fake_pid, timeout=0.1, force=True) is True


# --- v0.5.0 additions ---

def test_claim_port_returns_socket_holding_port():
    """v0.5.0 atomic-claim helper closes find_free_port's TOCTOU window."""
    port, sock = _browsers.claim_port(start=49500, end=49600)
    try:
        assert 49500 <= port < 49600
        # Another bind to the same port must fail because we hold it
        s2 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with pytest.raises(OSError):
                s2.bind(("127.0.0.1", port))
        finally:
            s2.close()
    finally:
        sock.close()


def test_verify_browser_ready_handles_bad_url():
    """verify_browser_ready returns ready=False on unreachable URL within timeout."""
    out = _browsers.verify_browser_ready("http://127.0.0.1:1", timeout=0.5)
    assert out["ready"] is False
    assert out["browser"] is None


def test_kill_browser_owned_pid_proceeds():
    _browsers._OWNED_PIDS.clear()
    fake_pid = 99999998
    _browsers._OWNED_PIDS.append(fake_pid)
    # PID doesn't exist → returns True (idempotent), removes from owned list
    assert _browsers.kill_browser(fake_pid, timeout=0.1) is True
    assert fake_pid not in _browsers._OWNED_PIDS


def test_owned_pids_tracked_after_launch(monkeypatch):
    """Audit P1-1/P1-2: every launch should register its PID + tempdir for cleanup."""
    captured = {}
    class FakeProc:
        def __init__(self): self.pid = 12345
    def fake_popen(*a, **kw): captured["called"] = True; return FakeProc()
    monkeypatch.setattr(_browsers, "subprocess", type("S", (), {"Popen": fake_popen, "DEVNULL": -3}))
    monkeypatch.setattr(_browsers, "detect_browsers", lambda: {
        "chrome": {"binary": "/fake/chrome", "profile": "/fake/profile", "installed": True}
    })
    # Reset trackers
    _browsers._OWNED_PIDS.clear()
    _browsers._TEMP_PROFILES.clear()
    info = _browsers.launch_browser("chrome", port=49250, fresh_profile=True)
    assert info["pid"] == 12345
    assert 12345 in _browsers._OWNED_PIDS
    # Tempdir tracked for cleanup
    assert any("bh-chrome-" in p for p in _browsers._TEMP_PROFILES)


def test_launch_browser_headless_flag_in_command(monkeypatch):
    """Audit C: verify --headless=new ends up in the spawned command."""
    captured = {}
    class FakeProc:
        def __init__(self): self.pid = 23456
    def fake_popen(cmd, **kw):
        captured["cmd"] = cmd
        return FakeProc()
    monkeypatch.setattr(_browsers.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(_browsers, "detect_browsers", lambda: {
        "chrome": {"binary": "/fake/chrome", "profile": "/fake/profile", "installed": True}
    })
    _browsers._OWNED_PIDS.clear()
    info = _browsers.launch_browser("chrome", port=49251, headless=True, fresh_profile=True)
    assert info["pid"] == 23456
    assert "--headless=new" in captured["cmd"]
    assert "--remote-debugging-port=49251" in captured["cmd"]


def test_launch_browser_warns_on_default_profile_lock(tmp_path, monkeypatch):
    """Default-profile single-instance gotcha: when SingletonLock exists in
    the profile, the function must surface a `warning` field."""
    profile_dir = tmp_path / "default_profile"
    profile_dir.mkdir()
    (profile_dir / "SingletonLock").write_text("locked")

    class FakeProc:
        def __init__(self): self.pid = 34567
    monkeypatch.setattr(_browsers.subprocess, "Popen", lambda *a, **kw: FakeProc())
    monkeypatch.setattr(_browsers, "detect_browsers", lambda: {
        "chrome": {"binary": "/fake/chrome", "profile": str(profile_dir), "installed": True}
    })
    _browsers._OWNED_PIDS.clear()
    info = _browsers.launch_browser("chrome", port=49252, fresh_profile=False)
    assert info.get("warning") == "default_profile_already_in_use"


def test_launch_browser_raises_when_not_installed(monkeypatch):
    monkeypatch.setattr(_browsers, "detect_browsers", lambda: {
        "brave": {"binary": None, "profile": None, "installed": False}
    })
    monkeypatch.setattr(_browsers, "_table_for_platform", lambda: {
        "brave": (["/never/installed"], [Path("/never/installed/profile")])
    })
    with pytest.raises(RuntimeError, match="not installed"):
        _browsers.launch_browser("brave")
