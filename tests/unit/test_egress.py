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


def test_print_update_banner_silent_under_local_only(monkeypatch, capsys):
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    from browser_harness import admin
    admin.print_update_banner()
    captured = capsys.readouterr()
    # Local-only mode skips even checking for updates — output must be empty
    assert captured.err == ""
    assert captured.out == ""


def test_is_local_only_env_wins_over_policy(tmp_path, monkeypatch):
    """When env says =1 AND policy says false, env must win (it short-circuits)."""
    p = tmp_path / "p.toml"
    p.write_text("[network]\nlocal_only = false\n")
    monkeypatch.setenv("BH_POLICY_FILE", str(p))
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    _policy.reload_policy()
    assert _egress.is_local_only() is True
