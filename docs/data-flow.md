# Data flow — what the harness reads, where it goes, what stays local

This document is the public answer to "if I run browser-harness, what data
leaves my machine?". The short version: **with `BH_LOCAL_ONLY=1` set,
nothing the harness does on its own egresses beyond the local Chrome
process.** Without the flag, the harness has three optional integrations
with external services; each is opt-in and named below.

## Read surfaces (data the harness can see on your behalf)

When attached to your real Chrome via CDP, the harness can read:

| What | Mechanism | Audited |
|---|---|---|
| Page DOM (HTML, AX-tree, computed styles) | `Runtime.evaluate` / `Accessibility.getFullAXTree` | yes |
| Page screenshots | `Page.captureScreenshot` | yes (via callsite) |
| Cookies, localStorage, sessionStorage, IndexedDB | `js()` running JS in page | **gated** — `_js_is_sensitive` blocks unless override env or `[js] allow_sensitive_on` |
| Network requests/responses (URL, status, headers, type) | `Network.*` events buffered in daemon | yes |
| Console logs | `Runtime.consoleAPICalled` events | yes |
| Tab list, tab titles, URLs of all open tabs | `Target.getTargets` | no (read-only metadata) |

Every call to `js()`, `http_get()`, `upload_file()` and
sensitive CDP methods is appended to **`~/.browser-harness/audit.log`**
as one NDJSON line per call. The audit log is local-only by default.

## Write surfaces (effects on your behalf)

| What | Mechanism | Gate |
|---|---|---|
| Click / type / scroll / navigate | `Input.dispatchMouseEvent`, `Input.insertText`, `Page.navigate` | none — these are the harness's reason to exist |
| Submit forms | depends on the page; the harness clicks the button | site decides |
| Upload files | `DOM.setFileInputFiles` | no special gate |
| Cross-origin `http_get` | direct urllib OR `fetch_use` proxy when `BROWSER_USE_API_KEY` set | **gated** — origin check + `[http_get] allow_cross_origin_to` policy |

## What leaves your machine — the three named exits

There are exactly three external endpoints the harness ever talks to. **All
three are opt-in.** Local-only mode disables every one of them.

### 1. Browser-Use Cloud (cloud browser sessions)

Triggered by:
- `start_remote_daemon(...)` — provisions a cloud Chromium via `POST /browsers`
- Auto-spawn when both `BU_AUTOSPAWN=1` AND `BROWSER_USE_API_KEY` are set
- `http_get(url)` when `BROWSER_USE_API_KEY` is set — routes through their proxy for bot-evasion

What flows: every CDP message, every screenshot, every page byte.
What you give them: your `BROWSER_USE_API_KEY`.

**Disabled by `BH_LOCAL_ONLY=1`** — `start_remote_daemon` raises `LocalOnlyError`,
`http_get` falls back to direct urllib without the proxy.

### 2. GitHub release check

Triggered by: every successful `browser-harness -c ...` invocation, once per day,
calls GitHub's API to see if a new release is available. Banner is printed to
stderr if so.

What flows: a single GET to `api.github.com/repos/browser-use/browser-harness/releases/latest`.
What you give them: your IP address (no API key).

**Disabled by `BH_LOCAL_ONLY=1`** — `print_update_banner` returns immediately.

### 3. The skill registry (Sprint 4)

Triggered by: explicit `publish_skill(host, intent, dry_run=False)` only. **Default
is `dry_run=True`** which prints manual git steps without touching the network.

What flows: the packaged skill (`skill.py`, `trace.json`, `manifest.json`) as a
pull request to your configured registry GitHub repo.
What you give them: nothing the harness wouldn't have packaged anyway, plus
your GitHub credentials via the `gh` CLI you've already authenticated.

**Disabled by `BH_LOCAL_ONLY=1`** — wrap your `publish_skill` calls and they fall
through to dry-run mode (the registry CI clone step would also fail without `gh`,
but local-only is the explicit gate).

## What never leaves your machine

These stay local under all configurations:

- `~/.browser-harness/audit.log` — the NDJSON audit trail of every harness call
- `~/.browser-harness/learn/<host>/<intent>.json` — recorded skill traces (Sprint 2)
- `agent-workspace/domain-skills/<host>/<intent>.py` — auto-codified skills (Sprint 3) UNTIL you explicitly `publish_skill(dry_run=False)` them
- The CDP websocket between daemon and Chrome — bound to `127.0.0.1`
- The unix socket between agent and daemon — file-mode 0600 in `/tmp/`
- Your cookies, profile, and saved passwords — the harness reads through CDP
  but never copies them out unless the agent `js()`-s them out (which the
  policy gate blocks by default)

## The local-only contract

When `BH_LOCAL_ONLY=1` is set in env (or `[network] local_only = true` in
`bh-policy.toml`), the harness asserts:

1. Zero outbound HTTP from harness code to any host other than the user-driven
   page navigations (`http_get` direct mode permitted within origin policy).
2. No `start_remote_daemon` — `LocalOnlyError` raised at the call site.
3. No GitHub release check — `print_update_banner` no-ops.
4. No fetch-use proxy in `http_get` — falls back to direct urllib.
5. The audit log records every refusal so you can confirm it fired.

This is the GDPR / DSA Article 28 compliance posture. Codex can't ship it
because their model lives in OpenAI's cloud. browser-use can't ship it because
their loop lives in their cloud. We can ship it because the model is BYO.

## How to verify

```bash
# Smoke check
BH_LOCAL_ONLY=1 browser-harness -c '
print("local_only:", is_local_only())
try:
    start_remote_daemon("nope")
    print("✗ should have refused")
except LocalOnlyError as e:
    print("✓ cloud blocked:", e)
'
```

The audit log will contain a `LocalOnlyError`-flagged entry for each refused
egress so a human can review post-hoc.
