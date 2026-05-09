"""Tests for browser_harness._skills: validate, package, publish (dry-run)."""
import ast
import json
import os
from pathlib import Path

import pytest

from browser_harness import _skills


SAMPLE_SKILL_SRC = '''"""---
host: example.com
intent: visit_homepage
steps_skipped: 3
last_verified: 2026-05-09
success_count: 4
auto_codified: true
---

Auto-codified test skill."""
from browser_harness.helpers import goto_url, wait_for_load


def visit_homepage():
    """Replay."""
    goto_url('https://example.com')
    wait_for_load(timeout=15)
'''


def _seed_workspace(tmp_path, src=SAMPLE_SKILL_SRC, host="example.com", intent="visit_homepage"):
    ws = tmp_path / "ws"
    sd = ws / "domain-skills" / host
    sd.mkdir(parents=True)
    (sd / f"{intent}.py").write_text(src)
    return ws


def _seed_trace(tmp_path, host="example.com", intent="visit_homepage"):
    learn = tmp_path / "learn"
    td = learn / host
    td.mkdir(parents=True)
    (td / f"{intent}.json").write_text(json.dumps({
        "version": 1, "host": host, "intent": intent,
        "success_count": 4,
        "steps": [
            {"i": 0, "fn": "goto_url", "args": ["https://example.com"], "kwargs": {}, "elapsed": 0.1},
            {"i": 1, "fn": "wait_for_load", "args": [], "kwargs": {"timeout": 15}, "elapsed": 0.5},
        ],
        "codified_path": str(tmp_path / "ws" / "domain-skills" / host / f"{intent}.py"),
        "source_trace": str(tmp_path / "learn" / host / f"{intent}.json"),
    }))
    return learn


def test_list_skills_returns_codified_metadata(tmp_path, monkeypatch):
    ws = _seed_workspace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    out = _skills.list_skills()
    assert len(out) == 1
    s = out[0]
    assert s["host"] == "example.com"
    assert s["intent"] == "visit_homepage"
    assert s["ext"] == ".py"
    assert s["auto_codified"] is True
    assert s["steps_skipped"] == 3


def test_validate_skill_passes_clean(tmp_path, monkeypatch):
    ws = _seed_workspace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is True
    assert val["errors"] == []
    assert val["frontmatter"]["host"] == "example.com"
    assert val["frontmatter"]["intent"] == "visit_homepage"


def test_validate_skill_missing_file(tmp_path, monkeypatch):
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(tmp_path))
    val = _skills.validate_skill("nope.test", "ghost")
    assert val["ok"] is False
    assert "skill not found" in val["errors"][0]


def test_validate_skill_blocks_secret_leaks(tmp_path, monkeypatch):
    bad_src = SAMPLE_SKILL_SRC + '\n\nAPI_KEY = "sk-abcdefghijklmnopqrstuvwxyz12345"\n'
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    # Should match either OpenAI sk- pattern or generic api_key= pattern
    joined = " ".join(val["errors"])
    assert "secret" in joined or "api_key" in joined.lower() or "sk-" in joined.lower()


def test_validate_skill_blocks_bearer_token(tmp_path, monkeypatch):
    bad_src = SAMPLE_SKILL_SRC.replace(
        "Auto-codified test skill.",
        "Auto-codified test skill.\nHEADER = 'Authorization: Bearer abc123def456ghi789jkl012mno345pqr'",
    )
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("Bearer" in e for e in val["errors"])


def test_validate_skill_warns_on_missing_frontmatter(tmp_path, monkeypatch):
    bad_src = "def x(): pass\n"
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("frontmatter" in e for e in val["errors"])


def test_package_skill_writes_files_and_manifest(tmp_path, monkeypatch):
    ws = _seed_workspace(tmp_path)
    learn = _seed_trace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    pkg = _skills.package_skill("example.com", "visit_homepage", output_dir=tmp_path / "pkg")
    assert pkg["ok"] is True
    pdir = Path(pkg["package_dir"])
    assert (pdir / "skill.py").exists()
    assert (pdir / "trace.json").exists()
    assert (pdir / "manifest.json").exists()
    manifest = json.loads((pdir / "manifest.json").read_text())
    assert manifest["host"] == "example.com"
    assert manifest["intent"] == "visit_homepage"
    assert manifest["step_count"] == 2
    assert len(manifest["sha256"]) == 16


def test_package_skill_sanitizes_home_path(tmp_path, monkeypatch):
    home = str(Path.home())
    src_with_home = SAMPLE_SKILL_SRC.replace(
        "Auto-codified test skill.",
        f"Auto-codified test skill.\nsource_trace: {home}/.browser-harness/learn/example.com/visit_homepage.json",
    )
    ws = _seed_workspace(tmp_path, src=src_with_home)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    pkg = _skills.package_skill("example.com", "visit_homepage", output_dir=tmp_path / "pkg")
    assert pkg["ok"] is True
    out = (Path(pkg["package_dir"]) / "skill.py").read_text()
    assert home not in out
    assert "~/.browser-harness" in out


def test_publish_skill_dry_run_returns_instructions(tmp_path, monkeypatch):
    ws = _seed_workspace(tmp_path)
    learn = _seed_trace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.delenv("BH_SKILLS_REGISTRY", raising=False)
    result = _skills.publish_skill("example.com", "visit_homepage", dry_run=True)
    assert result["ok"] is True
    assert result["dry_run"] is True
    assert result["package_dir"]
    assert any("skill/example.com-visit_homepage" in line for line in result["instructions"])


def test_publish_skill_dry_run_with_registry(tmp_path, monkeypatch):
    ws = _seed_workspace(tmp_path)
    learn = _seed_trace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    monkeypatch.setenv("BH_SKILLS_REGISTRY", "myorg/my-bh-skills")
    result = _skills.publish_skill("example.com", "visit_homepage", dry_run=True)
    assert result["ok"] is True
    instructions_text = " ".join(result["instructions"])
    assert "myorg/my-bh-skills" in instructions_text


def test_publish_skill_fails_when_validation_fails(tmp_path, monkeypatch):
    bad_src = SAMPLE_SKILL_SRC + '\nAPI_KEY = "sk-abcdefghijklmnop1234567890qrstuv"\n'
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    result = _skills.publish_skill("example.com", "visit_homepage")
    assert result["ok"] is False
    assert result["step"] == "package"
    assert any("secret" in e.lower() for e in result["errors"])


def test_extract_frontmatter_parses_keys():
    fm = _skills._extract_frontmatter(SAMPLE_SKILL_SRC)
    assert fm["host"] == "example.com"
    assert fm["intent"] == "visit_homepage"
    assert fm["steps_skipped"] == 3
    assert fm["auto_codified"] is True


# --- Audit fixes (2026-05-09) ---

def test_extract_frontmatter_tolerates_shebang_and_encoding(tmp_path):
    """Audit P1-3: regex must tolerate shebang/encoding cookie before docstring."""
    src = (
        "#!/usr/bin/env python3\n"
        "# -*- coding: utf-8 -*-\n"
        "from __future__ import annotations\n"
        + SAMPLE_SKILL_SRC
    )
    fm = _skills._extract_frontmatter(src)
    assert fm["host"] == "example.com"
    assert fm["intent"] == "visit_homepage"


def test_publish_skill_local_only_forces_dry_run(tmp_path, monkeypatch):
    """Audit P0-2: BH_LOCAL_ONLY=1 must convert live publish to dry-run."""
    ws = _seed_workspace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("BH_LOCAL_ONLY", "1")
    # Even with dry_run=False and a configured registry, local-only wins
    result = _skills.publish_skill("example.com", "visit_homepage",
                                   registry_repo="myorg/skills", dry_run=False)
    assert result["ok"] is True
    assert result["dry_run"] is True
    assert result["reason"] == "local_only_forced_dry_run"
    # No PR url — we never actually published
    assert "pr_url" not in result


def test_package_manifest_sanitizes_home_path_in_frontmatter(tmp_path, monkeypatch):
    """Audit P0-3: manifest.frontmatter must not contain absolute $HOME paths."""
    home = str(Path.home())
    src_with_home = SAMPLE_SKILL_SRC.replace(
        "auto_codified: true",
        f"auto_codified: true\nsource_trace: {home}/.browser-harness/learn/example.com/visit_homepage.json",
    )
    ws = _seed_workspace(tmp_path, src=src_with_home)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    pkg = _skills.package_skill("example.com", "visit_homepage", output_dir=tmp_path / "pkg2")
    assert pkg["ok"] is True
    fm = pkg["manifest"]["frontmatter"]
    # source_trace value should be sanitized in the manifest copy
    if "source_trace" in fm:
        assert home not in fm["source_trace"]
        assert "~/.browser-harness" in fm["source_trace"]


def test_secret_scanner_blocks_anthropic_key(tmp_path, monkeypatch):
    """Audit P0-5: sk-ant- pattern was missed before; must block now."""
    bad_src = SAMPLE_SKILL_SRC + '\nKEY = "sk-ant-api03-abcdefghijklmnopqrstuvwxyz1234567890"\n'
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("Anthropic" in e or "sk-ant" in e for e in val["errors"])


def test_secret_scanner_blocks_google_api_key(tmp_path, monkeypatch):
    """Audit P0-5: AIzaSy... Firebase/GCP API key must be caught."""
    bad_src = SAMPLE_SKILL_SRC + '\nFB = "AIzaSyA1B2C3D4E5F6G7H8I9J0K1L2M3N4O5P6Q7R"\n'
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("Google" in e or "AIza" in e for e in val["errors"])


def test_secret_scanner_blocks_fill_input_password(tmp_path, monkeypatch):
    """Audit P0-5: fill_input on a password field with literal value must be caught."""
    bad_src = SAMPLE_SKILL_SRC + '\nfill_input("#password", "MyActualP@ssw0rd")\n'
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("fill_input" in e or "secret" in e.lower() for e in val["errors"])


def test_validate_skill_syntax_error(tmp_path, monkeypatch):
    """Skill with valid frontmatter but broken Python must be flagged."""
    bad_src = '''"""---
host: example.com
intent: visit_homepage
steps_skipped: 1
last_verified: 2026-05-09
---
"""
def visit_homepage(:  # syntax error
    pass
'''
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("syntax error" in e.lower() for e in val["errors"])


def test_publish_skill_live_gh_not_installed(tmp_path, monkeypatch):
    """When dry_run=False but gh CLI missing, must downgrade to dry-run with reason."""
    ws = _seed_workspace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("BH_SKILLS_REGISTRY", "myorg/skills")
    monkeypatch.delenv("BH_LOCAL_ONLY", raising=False)
    monkeypatch.setattr(_skills.shutil, "which", lambda name: None)
    result = _skills.publish_skill("example.com", "visit_homepage", dry_run=False)
    assert result["ok"] is True
    assert result["dry_run"] is True
    assert result["reason"] == "gh_not_installed"


def test_extract_frontmatter_preserves_colons_in_values():
    """source_trace: /path/with/colons:and-stuff must keep the full value."""
    src = '''"""---
host: example.com
intent: demo
steps_skipped: 1
last_verified: 2026-05-09
source_trace: ~/.browser-harness/learn/example.com/demo.json
notes: see KB:topic-42 for details
---
"""'''
    fm = _skills._extract_frontmatter(src)
    assert fm["source_trace"] == "~/.browser-harness/learn/example.com/demo.json"
    assert fm["notes"] == "see KB:topic-42 for details"


# --- v0.4.1: Hermes audit fixes ---

def test_secret_count_is_19(tmp_path, monkeypatch):
    """P1-1 (Hermes audit): CHANGELOG claimed 19 patterns; was actually 18.
    v0.4.1 adds Stripe to round to a truthful 19."""
    assert len(_skills.SECRET_PATTERNS) == 19


def test_secret_scanner_blocks_stripe_key(tmp_path, monkeypatch):
    # Runtime-assembled fixture — string concat happens at test time, so the
    # source file doesn't contain the literal pattern (which would trip
    # GitHub's push-protection scanner).
    stripe_fixture = "sk" + "_live_" + "4eC39HqLyjWDarjtT1zdp7dc"  # noqa: assembled secret-shaped literal
    bad = SAMPLE_SKILL_SRC + f'\nKEY = "{stripe_fixture}"\n'
    ws = _seed_workspace(tmp_path, src=bad)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("Stripe" in e for e in val["errors"])


def test_package_skill_blocks_secret_in_trace_args(tmp_path, monkeypatch):
    """P0-2 (Hermes audit): trace.json args were not scanned. A password typed
    via type_text/fill_input would publish in trace.json even when skill.py
    passed validation."""
    ws = _seed_workspace(tmp_path)
    learn = tmp_path / "learn"; learn.mkdir()
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("BH_LEARN_DIR", str(learn))
    # Trace contains a Stripe-shaped key in step args — must be caught
    stripe_fixture = "sk" + "_live_" + "4eC39HqLyjWDarjtT1zdp7dc"  # noqa
    (learn / "example.com").mkdir()
    (learn / "example.com" / "visit_homepage.json").write_text(json.dumps({
        "version": 1, "host": "example.com", "intent": "visit_homepage",
        "success_count": 4,
        "steps": [
            {"i": 0, "fn": "fill_input", "args": ["#api_key_field", stripe_fixture], "kwargs": {}},
        ],
    }))
    pkg = _skills.package_skill("example.com", "visit_homepage", output_dir=tmp_path / "pkg3")
    assert pkg["ok"] is False
    assert any("trace.json" in e and ("Stripe" in e or "secret" in e.lower()) for e in pkg["errors"])


# --- v0.5.0 additions ---

def test_extract_frontmatter_strict_rejects_lists():
    """v0.5.0: strict=True flags unsupported YAML constructs (lists)."""
    src = '''"""---
host: example.com
intent: demo
tags:
  - one
  - two
---
"""'''
    # Default mode: silently drops the list items
    fm_lax = _skills._extract_frontmatter(src)
    assert fm_lax["host"] == "example.com"
    assert "tags" in fm_lax  # captured the key, value is empty string
    # Strict mode: explicit error
    with pytest.raises(ValueError, match="(list|continuation|unsupported)"):
        _skills._extract_frontmatter(src, strict=True)


def test_extract_frontmatter_strict_rejects_inline_list():
    src = '''"""---
host: example.com
tags: [a, b]
---
"""'''
    with pytest.raises(ValueError, match="lists/maps/anchors"):
        _skills._extract_frontmatter(src, strict=True)


def test_validate_skill_catches_missing_primitive(tmp_path, monkeypatch):
    """v0.5.0 (codified-skill compatibility): if a skill imports a primitive
    that doesn't exist in the current helpers, fail-loud."""
    bad_src = '''"""---
host: example.com
intent: visit_homepage
steps_skipped: 1
last_verified: 2026-05-09
---
"""
from browser_harness.helpers import this_primitive_does_not_exist


def visit_homepage():
    this_primitive_does_not_exist()
'''
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("this_primitive_does_not_exist" in e for e in val["errors"])


def test_skills_banner_returns_one_liner(tmp_path, monkeypatch):
    """v0.5.0: skills_banner returns a status line (or None when nothing
    interesting to surface). v0.5.3: also clears policy cache + redirects
    HOME so the test isn't affected by the user's real ~/.browser-harness/policy.toml."""
    ws = _seed_workspace(tmp_path)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("BH_SKILLS_REGISTRY", raising=False)
    monkeypatch.delenv("BH_POLICY_FILE", raising=False)
    from browser_harness import _policy
    monkeypatch.setattr(_policy, "_cached", None)
    monkeypatch.setattr(_policy, "_cached_path", None)
    monkeypatch.setattr(_policy, "_cached_mtime", None)  # v0.5.5: parity with test_policy.py
    # Reset banner cache too
    _skills._SKILL_BANNER_CACHE.update(checked_today=False, summary=None, ts=0)
    line = _skills.skills_banner()
    assert line is not None
    assert line.startswith("[skills]")
    assert "1 local skills" in line
    assert "registry: unset" in line


def test_publish_skill_docstring_no_longer_claims_fork():
    """P1-2 (Hermes audit): docstring overstated 'forks (if needed)'.
    v0.4.1 says what it actually does."""
    doc = _skills.publish_skill.__doc__ or ""
    assert "does NOT call `gh repo fork`" in doc or "does NOT" in doc and "fork" in doc


def test_secret_scanner_blocks_private_key_block(tmp_path, monkeypatch):
    bad_src = SAMPLE_SKILL_SRC + '\nKEY = """-----BEGIN PRIVATE KEY-----\\nABC...\\n-----END PRIVATE KEY-----"""\n'
    ws = _seed_workspace(tmp_path, src=bad_src)
    monkeypatch.setenv("BH_AGENT_WORKSPACE", str(ws))
    val = _skills.validate_skill("example.com", "visit_homepage")
    assert val["ok"] is False
    assert any("Private" in e or "private" in e.lower() for e in val["errors"])
