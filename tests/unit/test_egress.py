"""Tests for browser_harness._egress — local-only mode."""
import os

import pytest

from browser_harness import _egress, _policy


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.delenv("BH_LOCAL_ONLY", raising=False)
    monkeypatch.delenv("BH_POLICY_FILE", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(_policy, "_cached", None)
    monkeypatch.setattr(_policy, "_cached_path", None)
    yield


def test_is_local_only_default_false():
    assert _egress.is_local_only() is False


def test_is_local_only_via_env(monkeypatch):
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    assert _egress.is_local_only() is True


def test_is_local_only_via_policy(tmp_path, monkeypatch):
    p = tmp_path / "policy.toml"
    p.write_text("[network]\nlocal_only = true\n")
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    _policy.reload_policy()
    assert _egress.is_local_only() is True


def test_assert_local_egress_allowed_passes_when_off():
    # Should not raise
    _egress.assert_local_egress_allowed("test action")


def test_assert_local_egress_allowed_raises_when_on(monkeypatch):
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    with pytest.raises(_egress.LocalOnlyError, match="local-only mode"):
        _egress.assert_local_egress_allowed("provision cloud daemon")


def test_local_only_error_message_mentions_action_and_hint(monkeypatch):
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    try:
        _egress.assert_local_egress_allowed("phone home", hint="ditch the analytics ping")
    except _egress.LocalOnlyError as e:
        assert "phone home" in str(e)
        assert "ditch the analytics ping" in str(e)
        assert "BH_LOCAL_ONLY" in str(e)
    else:
        pytest.fail("LocalOnlyError not raised")


def test_start_remote_daemon_raises_under_local_only(monkeypatch):
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    from browser_harness import admin
    with pytest.raises(_egress.LocalOnlyError, match="cloud"):
        admin.start_remote_daemon("test")


def test_print_update_banner_skips_github_check_under_local_only(monkeypatch, capsys, tmp_path):
    """Local-only must skip the GitHub release check (network egress).
    v0.5.0: the local skills-stats banner is still allowed (purely local
    stats, no network) — it might appear or not depending on cache state.
    What's NOT allowed is anything containing 'update available'."""
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    monkeypatch.setenv("HOME", str(tmp_path))  # fresh cache so banner state is clean
    from browser_harness import admin
    admin.print_update_banner()
    captured = capsys.readouterr()
    combined = captured.err + captured.out
    # No GitHub-derived "update available" line under local-only
    assert "update available" not in combined


def test_is_local_only_env_wins_over_policy(tmp_path, monkeypatch):
    """When env says =1 AND policy says false, env must win (it short-circuits)."""
    p = tmp_path / "p.toml"
    p.write_text("[network]\nlocal_only = false\n")
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    _policy.reload_policy()
    assert _egress.is_local_only() is True


def test_http_get_local_only_blocks_cross_origin_urllib(monkeypatch):
    """P0-1 (Hermes audit): under BH_LOCAL_ONLY=1, cross-origin http_get
    must be refused, not just the fetch-use proxy."""
    from browser_harness import helpers
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    monkeypatch.delenv("BH_ALLOW_CROSS_ORIGIN_FETCH", raising=False)
    # Mock _live_page_host so http_get sees the user is on example.com
    monkeypatch.setattr(helpers, "_live_page_host", lambda: "example.com")
    with pytest.raises(_egress.LocalOnlyError):
        helpers.http_get("https://api.github.com/zen")


def test_http_get_local_only_allows_same_origin(monkeypatch):
    """Local-only must NOT raise LocalOnlyError on same-origin — same-origin is a
    continuation of user-driven navigation. (We don't assert successful body
    fetch here since that requires real network mocking; we just assert the
    egress gate doesn't fire.)"""
    from browser_harness import helpers, _egress
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    monkeypatch.delenv("BH_ALLOW_CROSS_ORIGIN_FETCH", raising=False)
    monkeypatch.setattr(helpers, "_live_page_host", lambda: "example.com")
    # The egress gate must NOT fire for same-origin. We make the actual fetch
    # raise something easily distinguishable so we know we got past the gate.
    import urllib.request
    def fake_urlopen(*a, **k): raise RuntimeError("past_egress_gate")
    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    # Should NOT raise LocalOnlyError; should reach urllib (then our marker)
    with pytest.raises(RuntimeError, match="past_egress_gate"):
        helpers.http_get("https://example.com/path")
