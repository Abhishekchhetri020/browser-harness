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


def test_launch_browser_raises_when_not_installed(monkeypatch):
    monkeypatch.setattr(_browsers, "detect_browsers", lambda: {
        "brave": {"binary": None, "profile": None, "installed": False}
    })
    monkeypatch.setattr(_browsers, "_table_for_platform", lambda: {
        "brave": (["/never/installed"], [Path("/never/installed/profile")])
    })
    with pytest.raises(RuntimeError, match="not installed"):
        _browsers.launch_browser("brave")
