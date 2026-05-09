"""Tests for browser_harness._policy: trust-layer policy file."""
from pathlib import Path

import pytest

from browser_harness import _policy


@pytest.fixture(autouse=True)
def isolated_policy(tmp_path, monkeypatch):
    """Each test runs in a tmp cwd with no inherited policy file and a fresh cache.
    v0.5.3: also redirect HOME so the third candidate path
    `~/.browser-harness/policy.toml` doesn't resolve to a real file the user
    happens to have on their system."""
    monkeypatch.delenv("BH_POLICY_FILE", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(_policy, "_cached", None)
    monkeypatch.setattr(_policy, "_cached_path", None)
    monkeypatch.setattr(_policy, "_cached_mtime", None)
    yield


def test_policy_loads_from_env_file(tmp_path, monkeypatch):
    p = tmp_path / "my-policy.toml"
    p.write_text('[http_get]\nallow_cross_origin_to = ["api.example.com"]\n')
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    cfg, path = _policy.reload_policy()
    assert path == p
    assert cfg["http_get"]["allow_cross_origin_to"] == ["api.example.com"]


def test_policy_falls_back_when_no_file(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_POLICY_FILE", str(tmp_path / "does-not-exist.toml"))
    cfg, path = _policy.reload_policy()
    assert path is None
    assert cfg == {}
    # Default queries return safe values
    assert _policy.http_get_cross_origin_allowed("api.example.com") is False
    assert _policy.js_sensitive_allowed_on("anywhere.example.com") is False
    # Auth-walls fall back to DEFAULT_AUTH_WALLS
    assert _policy.is_auth_wall("https://accounts.google.com/signin") is True


def test_http_get_cross_origin_allowed_glob(tmp_path, monkeypatch):
    p = tmp_path / "p.toml"
    p.write_text('[http_get]\nallow_cross_origin_to = ["*.example.com", "api.github.com"]\n')
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    _policy.reload_policy()
    assert _policy.http_get_cross_origin_allowed("api.example.com") is True
    assert _policy.http_get_cross_origin_allowed("anything.example.com") is True
    assert _policy.http_get_cross_origin_allowed("api.github.com") is True
    assert _policy.http_get_cross_origin_allowed("evil.tld") is False
    assert _policy.http_get_cross_origin_allowed("") is False
    assert _policy.http_get_cross_origin_allowed(None) is False


def test_js_sensitive_allowed_on_glob(tmp_path, monkeypatch):
    p = tmp_path / "p.toml"
    p.write_text('[js]\nallow_sensitive_on = ["docs.example.com", "*.internal.corp"]\n')
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    _policy.reload_policy()
    assert _policy.js_sensitive_allowed_on("docs.example.com") is True
    assert _policy.js_sensitive_allowed_on("anything.internal.corp") is True
    assert _policy.js_sensitive_allowed_on("evil.tld") is False


def test_is_auth_wall_uses_defaults_when_no_override():
    # No policy file set
    assert _policy.is_auth_wall("https://accounts.google.com/signin") is True
    assert _policy.is_auth_wall("https://login.microsoftonline.com/") is True
    assert _policy.is_auth_wall("https://example.com/login") is False


def test_is_auth_wall_user_override(tmp_path, monkeypatch):
    p = tmp_path / "p.toml"
    p.write_text('[auth_walls]\ndomains = ["custom.example.com"]\n')
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    _policy.reload_policy()
    # User explicitly cleared the default Google entry — only custom is matched
    assert _policy.is_auth_wall("custom.example.com/login") is True
    assert _policy.is_auth_wall("https://accounts.google.com/signin") is False


def test_policy_path_returns_none_when_no_file(tmp_path, monkeypatch):
    """Audit C: policy_path() returns None when no policy file exists anywhere."""
    monkeypatch.setenv("BH_POLICY_FILE", str(tmp_path / "does-not-exist.toml"))
    _policy.reload_policy()
    assert _policy.policy_path() is None


def test_policy_path_returns_loaded_path(tmp_path, monkeypatch):
    p = tmp_path / "p.toml"
    p.write_text("[http_get]\nallow_cross_origin_to = []\n")
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    _policy.reload_policy()
    assert _policy.policy_path() == p


def test_policy_auto_invalidates_on_mtime_change(tmp_path, monkeypatch):
    """Audit P2: policy file edits mid-process should be picked up automatically."""
    import time as _t
    p = tmp_path / "p.toml"
    p.write_text('[http_get]\nallow_cross_origin_to = ["original.example"]\n')
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    _policy.reload_policy()
    assert _policy.http_get_cross_origin_allowed("original.example") is True
    # Edit the file
    _t.sleep(0.05)  # ensure mtime changes
    p.write_text('[http_get]\nallow_cross_origin_to = ["changed.example"]\n')
    import os as _os
    new_mtime = _os.path.getmtime(p) + 1
    _os.utime(p, (new_mtime, new_mtime))  # bump mtime explicitly
    # Next query should auto-reload
    assert _policy.http_get_cross_origin_allowed("changed.example") is True
    assert _policy.http_get_cross_origin_allowed("original.example") is False


def test_policy_picks_up_newly_created_file(tmp_path, monkeypatch):
    """P1-3 (Hermes audit): when no policy existed at first load, creating
    one later should still be auto-detected on next query."""
    monkeypatch.setenv("BH_POLICY_FILE", str(tmp_path / "policy.toml"))
    _policy.reload_policy()
    assert _policy.policy_path() is None
    assert _policy.http_get_cross_origin_allowed("api.example.com") is False
    # Now CREATE the policy file
    (tmp_path / "policy.toml").write_text(
        '[http_get]\nallow_cross_origin_to = ["api.example.com"]\n'
    )
    # Without explicit reload, next query should auto-pick-up the new file
    assert _policy.http_get_cross_origin_allowed("api.example.com") is True


def test_malformed_toml_falls_through_to_defaults(tmp_path, monkeypatch, capsys):
    p = tmp_path / "broken.toml"
    p.write_text("this is not = valid toml [")
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    cfg, path = _policy.reload_policy()
    assert cfg == {}
    assert path is None
    err = capsys.readouterr().err
    assert "policy file" in err and "unreadable" in err
