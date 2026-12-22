# Changelog

## [0.8.0] — 2026-12-23 (upstream v0.1.16 merged)

Merged `browser-use/browser-harness` `v0.1.16` (covering `v0.1.10`–`v0.1.16`)
while preserving all `v0.7.0` fork extras (Playwright CLI parity, `-c` one-liner
CLI flag, `BH_LOCAL_ONLY=1` egress guard, `set_select`, `page_info` session
signals/refs/console/screenshot, `peek_events`, `--health-check`, and fork
`SKILL.md` identity).

### New from upstream (`v0.1.10`–`v0.1.16`)
- **Multi-agent shared Chrome & tab ownership (`v0.1.14`):** `BH_OWNER`
  per-agent tab isolation, single shared local daemon, `name_session`,
  `mark_tab`, `release_tabs`, `list_browsers`, `use_browser`, `tab-taken` /
  `tab-closed` guards, `BH_TAB_MARKER=0` opt-out.
- **macOS & Chrome 153+ fixes (`v0.1.12`, `v0.1.14`):** background cold start
  (`open -g`) with `Local State` remote-debugging pref, Chrome 153+ sheet
  support in `mac-approve`, Brave Origin/Edge/Arc support, single pending
  approval per daemon.
- **Daemon, IPC & page reliability:** 32 MiB IPC payloads, 30 s nav/`js()`
  timeouts (`BH_IPC_TIMEOUT`), `page_info()` root-element wait loop,
  cross-target `wait_for_network_idle()` fix, `BH_OWNER_PID` / `BH_IDLE_TIMEOUT`
  / `BH_REQUIRE_EXISTING_DAEMON=1`, physical key codes, OS-aware select-all,
  binary `http_get()`, and `upload_file(target, path)` with `backendNodeId` +
  cloud fallback.
- **Security & dependencies:** `pillow==13.0.0` (5 CVE fixes), `mcp==2.2.0`,
  opt-in `BH_CDP_DENY=tokens`, CDP `?token=` URL preservation, and stripped
  telemetry (`cli_event` no longer carries scripts, stdout, args, error text, or
  hostnames).

## [0.7.0] — 2026-08-24 (Playwright CLI parity pass)

Learned from Playwright (v1.62) and ported the capabilities browser-harness
lacked. Seven new MCP tools (33 → 40), five new `-c` helpers.

### New helpers + MCP tools
- **save_pdf()** / `save_pdf` MCP tool — Page.printToPDF export with
  landscape/print_background/scale options (Playwright `page.pdf()` analog).
  Verified live in headful Chrome.
- **export_session()/import_session()** / `export_session`, `import_session`
  — Playwright storageState analog: cookies for the active origin +
  localStorage + sessionStorage dumped to JSON and restored into any tab
  (survives daemon restarts; cookies are live tokens, store accordingly).
- **block_requests(patterns)** / `block_requests` — Playwright page.route
  blocking analog via Network.setBlockedURLs; no event-loop needed. Pass []
  to clear.
- **allow_downloads(directory)** / `allow_downloads` — Browser-level download
  routing into a directory.
- **hover_ref(ref)** / `hover_ref` — CSS :hover menus/tooltips via
  Input.dispatchMouseEvent mouseMoved at ref center.
- **drag_ref(source, target|x,y, steps)** / `drag_ref` — stepped mouse drag
  for sliders, sortables, canvas UIs.

### Not ported (already covered or out of scope)
- codegen/trace-viewer → fork's autotrace shadow-cache + recording pipeline
- multi-browser engines (ff/wk) → fork's multi-Chromium fan-out
- wait_for_element/wait_for_network_idle/iframes/select_option → pre-existing

12 new unit tests in tests/unit/test_playwright_parity.py (243 total).
## [0.6.0] — 2026-08-24 (upstream v0.1.9 merged; 164 commits)

Full merge of browser-use/browser-harness main into the fork. Fork identity
(SKILL.md `name: browser`, README, package metadata) preserved; all upstream
features now available on top of every fork-only feature.

### New from upstream
- **Session recording + video rendering** (`recorder.py`, `video.py`,
  `video_render.py`, `telemetry.py`): opt-in action recording
  (`BH_RECORD=1` / `start_recording()`), MP4 production pipeline with
  zooms/captions, secret redaction in traces and pixelation of credential
  fields. CLI: `recordings`, `video init/review/export`.
- **macOS remote-debugging approval helper** (`macos.py`, `mac-approve`):
  auto-approves Chrome's "Allow remote debugging?" sheet — kills the #1
  first-run friction on macOS.
- **Chrome 144+ permission-pop-up fix**: one persistent CDP connection is
  reused so Chrome stops re-prompting; stale `DevToolsActivePort` files are
  no longer trusted.
- **Named daemon tabs**: reusable named tabs, background tab automation,
  serialized stale-session recovery.
- **Auto-launch/reuse Chrome** when closed; tabs the harness didn't open
  are left alone.
- **auth.py** Browser Use Cloud device-code login (optional; irrelevant in
  local-only mode).
- `paths.py` runtime-dir module, `doctor --fix-snap` (Linux), Helium/Snap
  Chromium detection, `close_tab()`, UTF-8 hardening, pillow 12.3.0.

### Fork additions on top of the merge
- `BH_LOCAL_ONLY=1` / `[network] local_only` now force-disables upstream
  telemetry (`is_enabled()` gates on `_egress.is_local_only()`); status
  reports `disabled_by_local_only`.
- MCP surface grows to 33 tools (recording/video/auth commands reachable).

### Compatibility notes
- Upstream replaced the hand-rolled JS `return`-detector in `js()` with a
  simpler IIFE-wrap + "Illegal return statement" retry; fork's
  `@_trace.record` decorators and audit hooks re-applied on top.
- Test suite: 231 unit tests pass.

## [0.5.5] — 2026-05-09 (gstack third-pass review: 10 findings closed)

Independent gstack review of the v0.5.2..v0.5.4 patch series surfaced 3
P1, 4 P2, and 3 P3 issues that Hermes's two prior audit passes had not
caught. All 10 are closed in this release. The headline is the MCP
parity gap (P1-1) — v0.5.4's stated motivation was "every browser
lifecycle primitive reachable by short name", but the patch only
covered the `helpers.*` surface; MCP-driven agents still couldn't kill
what they spawned. v0.5.5 closes that, plus collapses the residual
`_OWNED_PIDS` / `_OWNED_PROCS` dual-tracking footgun the v0.5.3 patch
left behind.

### P1 — bugs / contract violations

- **MCP exposure parity** (mcp_server.py): `t_kill_browser` and
  `t_verify_browser_ready` are now exposed as MCP tools alongside
  `t_launch_browser`. Without these, an MCP-driven agent calling
  `t_launch_browser` had no way to reap the result — every spawned
  Chromium leaked until the MCP server itself exited. Same failure
  category as Hermes T6.

- **`kill_browser` is now genuinely idempotent** (_browsers.py:196-247):
  the docstring claimed idempotence; the code returned True then False on
  back-to-back calls because the second call found `proc is None` and
  refused. Fixed by treating "untracked + not alive" as success — the
  call's intent (be dead) is satisfied. Agent retry loops no longer
  misread the second call as a hung process.

- **Re-export regression test strengthened** (test_browsers.py): the v0.5.4
  test only checked `hasattr(helpers, name)`. Replaced with
  `helpers.X is _browsers.X` which catches accidental shadowing
  (`kill_browser = None`, or a later import overwriting the symbol) —
  the actual failure mode the test was created to prevent.

### P2 — footguns / latent races

- **`_OWNED_PIDS` removed** (_browsers.py): the parallel list "kept for
  back-compat" in v0.5.3 was a footgun, not a shim. `_OWNED_PROCS` is
  now the single source of truth; the four bug categories that
  depended on the dual-tracking (drift, SIGKILL race, `list.remove`
  TOCTOU, zombies-from-Popen-less-PIDs) collapse into one fix.

- **SIGKILL confirmation race fixed** (_browsers.py:218-241): the
  force-fallback path used to check `os.kill(pid, 0)` immediately after
  `os.kill(pid, signal.SIGKILL)` and return False if the kernel hadn't
  reaped yet. Now polls existence for up to 1s after SIGKILL — same
  pattern as the SIGTERM phase, just shorter window.

- **atexit + threaded `kill_browser` race eliminated** (_browsers.py:172-180):
  the `_OWNED_PIDS.remove()` TOCTOU between `in` check and `remove`
  call is gone with the list itself. Atomic dict.pop replaces it.

### P3 — minor

- **`claim_port` no longer leaks sockets on non-OSError listen failures**
  (_browsers.py:281-294): `try/finally` shape with broadened exception
  catch closes the socket on any failure path.

- **`verify_browser_ready` now surfaces `last_error`** (_browsers.py:296-326):
  HTTPError (4xx/5xx from a DevTools auth wall — possible on newer Chrome
  versions) is captured separately from URLError, so callers can
  distinguish "endpoint never came up" from "endpoint up but rejected".
  `elapsed` is now measured from start, not derived from deadline.

- **Test isolation parity** (test_skills.py): `_cached_mtime = None`
  reset added to match `test_policy.py`. Both autouse fixtures now
  clear the same three policy cache fields.

### Tests

- New `test_kill_browser_idempotent_returns_true_on_second_call` —
  reproduces the P1-2 bug pre-fix.
- `test_helpers_reexports_browser_lifecycle_surface` strengthened
  with `is` identity check (P1-3).
- `test_kill_browser_refuses_unowned_live_pid_without_force` replaces
  the previous test that relied on the now-removed `_OWNED_PIDS`.

### Live-tested

End-to-end against a real production site (not example.com). Verified:
launch_browser → verify_browser_ready → CDP attach → page navigate →
page_info → kill_browser → second kill_browser (idempotent True) →
process actually gone (no helpers/zombies via `pgrep -P`).

---

## [0.5.4] — 2026-05-09 (helpers re-exports: kill_browser, verify_browser_ready, claim_port)

Bug surfaced when running T6 against the live Hermes venv after v0.5.3:
`verify_browser_ready` (added in v0.5.0) and `kill_browser` (added in
v0.4.1) were never re-exported via `helpers.py`. They lived only in the
underscore-prefix module `browser_harness._browsers` — agents using
`browser-harness -c '...'` (where `helpers.*` is auto-imported) couldn't
reach them by short name.

### Fixed

- `browser_harness.helpers` now re-exports `kill_browser`,
  `verify_browser_ready`, and `claim_port` alongside the existing
  `detect_browsers`, `find_free_port`, `launch_browser`.

### Test added (regression)

- `test_helpers_reexports_browser_lifecycle_surface` — asserts every
  v0.5+ public browser primitive is reachable as
  `from browser_harness.helpers import …`. Catches future re-export drift.

181/181 unit tests still pass + new regression.

## [0.5.3] — 2026-05-09 (Hermes T6 fix — kill_browser actually reaps)

Hermes's third-pass smoke audit ran v0.5.2 against real Chrome and surfaced
T6: **`kill_browser(pid)` returned `False` for owned PIDs even when the
kill succeeded**. Root cause Hermes named correctly: we stored only
`proc.pid`, not the `Popen` object, so kill_browser could only fire signals
— it couldn't `.wait()` to reap the child or confirm termination. The
SIGKILL path returned `False` unconditionally instead of polling once more
to verify the kill landed.

### Fixed

- **`_browsers.kill_browser` now reaps children properly.** New
  `_OWNED_PROCS = {pid: Popen}` tracking dict; `launch_browser` populates
  it alongside `_OWNED_PIDS`. `kill_browser` for owned Popens calls
  `proc.terminate()` + `proc.wait(timeout)`, falls back to `proc.kill()` +
  second `wait()`. Returns `True` once the child has actually exited (no
  more zombie processes lingering until parent exit). Tested against
  Hermes's exact T6 scenario via two new mock-based regression tests.
- **`_cleanup_owned_browsers` (atexit hook) uses the same Popen path** —
  consistent terminate+reap semantics across the manual call and the
  process-shutdown cleanup.
- **`_OWNED_PIDS` preserved** as a public list for back-compat with the
  existing tests + any third-party code that references it. Source of
  truth is `_OWNED_PROCS`; `_OWNED_PIDS` is kept in sync.

### Test isolation hardening (side effect of v0.5.0 wiring)

When v0.5.2 added `~/.browser-harness/policy.toml` to wire registry across
agents, several unit tests started accidentally reading the user's real
policy file. Hardened the test fixtures to redirect `HOME` to a tmp dir,
so policy/skills tests are now fully isolated. 181/181 unit tests pass.

### Upgrade

```
pip install --upgrade browser-harness-extended==0.5.3
```

The fix is fully backwards-compatible: `kill_browser(pid)` callers that
were getting `False` and relying on it as "didn't work, try again" will
now get `True` on first call. No API changes.

## [0.5.2] — 2026-05-09 (license metadata fix)

Metadata-only fix. The PyPI classifier and README mistakenly said
`Apache-2.0` — the upstream `LICENSE` file (and therefore this fork) is
**MIT**. v0.5.2 corrects:

- `pyproject.toml` classifier: `License :: OSI Approved :: MIT License`
  (was `Apache Software License`)
- `README.md`: "MIT (inherited from upstream)" + bumped test count to 179
- `CHANGELOG.md` v0.4.0 entry's "Apache-2.0" mention left in place
  historically since the actual file content has always been MIT — the
  classifier was wrong, the file wasn't

No code changes; same 179 passing tests.

## [0.5.1] — 2026-05-09 (PyPI publish)

Metadata-only release. Same code as v0.5.0; the only changes are:

- **PyPI distribution name → `browser-harness-extended`.** The upstream
  `browser-harness` PyPI slot is squatted at 0.0.1 ("Name reserved for
  future use") so we publish under a distinct, descriptive name.
- **The Python import name is UNCHANGED** — `import browser_harness`
  still works. Only the `pip install` line differs:
  `pip install browser-harness-extended` instead of `pip install browser-harness`.
- Added PyPI metadata: long_description (README), license file pointer,
  authors, classifiers (Apache-2.0, Python 3.11/3.12, beta status,
  cross-platform), keywords, project URLs (homepage, repo, changelog,
  skill registry, upstream).
- 179/179 unit tests still pass.

Install:

```bash
pip install browser-harness-extended
# or
pip install "git+https://github.com/Abhishekchhetri020/browser-harness@v0.5.1"
```

## [0.5.0] — 2026-05-09 (Polish-to-mature release)

The 7-item polish pass that closes Hermes's deferred limitations and
addresses every "we'll get to it" note from v0.4.1's CHANGELOG. Sets
the foundation for PyPI publish.

179/179 unit tests green (171 prior + 8 new).

### Added

- **`_extract_frontmatter(strict=True)`** — strict mode raises
  `ValueError` on YAML constructs we don't support (lists, multi-line
  values, anchors, inline maps) instead of silently mis-parsing. Default
  remains lax for backwards compat.
- **`_browsers.claim_port()`** — atomic port reservation that closes
  `find_free_port`'s TOCTOU race. Returns `(port, claim_socket)`; caller
  closes the socket immediately before binding the spawned browser.
- **`_browsers.verify_browser_ready(cdp_url, timeout=10)`** — polls
  `/json/version` after spawn so callers can fail-fast if the chosen
  port turned out to be unreachable.
- **`BH_TRACE_STRICT_JSON=1`** — when set, `_safe_jsonable` raises
  `TypeError` on un-JSON-able trace args instead of `repr()`-falling-back.
  Catches type-drift bugs at record time, not replay time.
- **Codified-skill primitive verification** — `validate_skill` now
  parses the skill's `from browser_harness.helpers import …` line and
  refuses if any imported name doesn't exist in the current helpers.
  Catches version-drift where a v0.4 codified skill lands on v0.6 with
  a renamed primitive.
- **`skills_banner()`** — one-line summary of local + auto-codified
  skills + registry status, cached 24h. Surfaces on first daemon
  invocation per day via `print_update_banner`. Local-only safe (no
  network egress).
- **Real sandbox-replay CI job** in the registry template
  (`docs/registry-template/.github/workflows/skill-verify.yml` +
  `sandbox_replay.py`). Activated when repo variable
  `SANDBOX_REPLAY_ENABLED=1`. Spawns headless Chromium per skill PR
  via `launch_browser`, replays under `BH_LOCAL_ONLY=1`, fails the PR
  if any step diverges. Skills that need authenticated state will
  fail-closed — that's intentional, those should never auto-merge.
- **Real-browser integration tests** at
  `tests/integration/test_real_browser.py` — opt-in via
  `BH_INTEGRATION=1`. Two tests: (1) real `confirm()` dialog accepted
  by `wait_for_load(auto_handle_dialogs="accept")`; (2) real select2
  widget driven by `set_select(label="Beta")` with the change event
  observed in the page. Closes Hermes's "theatrical tests" complaint
  for these two primitives.

### Changed

- **`print_update_banner` now also surfaces the skills-stats line**
  (`[skills] N local skills across H hosts · registry: ...`) once
  per day. Independent of update-banner cadence; both are 24h-cached.

### Known limitations remaining (v0.6.0+ backlog)

- Skill version-compatibility check verifies imports exist but not
  signature compatibility (renamed kwarg with same name keeps passing).
- Sandbox replay requires Ubuntu Chromium availability; may need
  apt-get retries on flaky GitHub runners.
- `find_free_port` still exists for non-claim callers; document that
  `claim_port()` is preferred for any port that will be bound shortly
  after.

## [0.4.1] — 2026-05-09 (Hermes audit response)

A **3-hour patch release** addressing every P0/P1 finding from an
independent audit by Hermes (peer AI on the same machine). Hermes's audit
verdict on v0.4.0: "use B for Abhishek's school ERP work, but treat it as
a strong private fork, not a truthy upstream release ... ship patches first
before public claims." This release ships those patches.

171/171 unit tests green (160 prior + 11 new regression tests for the
Hermes findings).

### P0 fixes — real correctness/safety bugs

- **`BH_LOCAL_ONLY=1` now actually blocks `http_get` cross-origin egress,
  not just the fetch-use proxy fallback.** Hermes's specific repro: under
  local-only with `page_host=None` (about:blank or no page attached), the
  existing security block was a no-op and `urllib.request.urlopen` ran.
  Fixed: local-only gate runs BEFORE the security check, refuses unless
  same-origin OR allowlisted in `[http_get] allow_cross_origin_to`. New
  audit event `http_get_local_only_blocked`.
- **`package_skill` now scans `trace.json` step args/kwargs for secrets**
  using the same 19-pattern set as `validate_skill`. Previously a password
  typed via `type_text("MyP@ssw0rd")` or `fill_input(..., "<otp>")` could
  publish in `trace.json` even when the generated `skill.py` passed
  validation.

### P1 fixes — credibility / consistency

- **Secret scanner expanded from 18 → 19 patterns** (added Stripe
  `sk_live_/pk_live_/rk_live_`). The v0.4.0 changelog claimed 19; actual
  count was 18. Honesty restored.
- **`publish_skill` docstring no longer claims to fork.** It does
  `gh repo clone` + push to origin + `gh pr create` — works only when the
  caller has push access to the registry repo. Docstring now says so
  explicitly.
- **Policy mtime auto-invalidation now also picks up newly created policy
  files.** Previously only existing files were re-checked on mtime drift;
  a freshly-written `bh-policy.toml` mid-process required an explicit
  `reload_policy()` call.
- **MCP `switch_tab` description corrected.** The tool only accepts a
  raw `targetId`, not URL/title substrings — docs now match behavior.
- **MCP `http_get` description corrected.** Says "pure HTTP, does NOT
  carry session cookies" — was previously implying the opposite.
- **MCP server now exposes the v0.4 surface.** Eight new tools registered:
  `replay_skill`, `list_traces`, `list_skills`, `validate_skill`,
  `publish_skill`, `detect_browsers`, `launch_browser`, `is_local_only`.
  MCP clients now have parity with the `browser-harness -c` surface.
- **"After 3 successful replays" wording corrected.** The trigger is
  3 successful runs total — 1 record + 2 replays — not 3 separate replays.
  Docstrings in `_trace.py`, `_codify.py`, and `_skills.py` updated.

### P2 fixes — hardening

- **`kill_browser(pid)` now refuses unowned PIDs unless `force=True`.**
  Previously sent `SIGTERM` to any pid passed in; could have killed
  unrelated local processes.
- **`host`/`intent` now validated against strict regexes before any
  filesystem path is built.** Closes a path-traversal hole where
  `host="../../etc"` would have written outside `learn/` or
  `domain-skills/`. `_validate_host_intent()` runs in `Recorder.__init__`,
  `autotrace.__init__`, `replay_skill`, and `codify_trace`.

### Known limitations remaining (deferred to v0.5.0)

- `_extract_frontmatter` is still a line-based parser, not real YAML.
- `find_free_port` TOCTOU race documented but not fully closed.
- `_safe_jsonable` still falls back to `repr()` for unknown arg types.
- Generated codified skills still trust trace `fn` names — corrupt traces
  could produce invalid Python.
- Sandbox-replay CI job in the registry template is still a placeholder
  (`if: false`) until a real sandbox harness is built.
- The set_select / wait_for_load(auto_handle_dialogs) tests remain
  synthetic (mock dialog/widget). Real-browser integration tests for
  these are deferred.

### Hermes audit cost reference

Hermes's audit consumed ~3.5M input tokens across the main agent + two
delegated subagents, plus ~45–60 minutes wall-clock. Findings: 3 P0, 7 P1,
4 P2, plus 6 counter-findings (places where upstream A is better than B).
Spot-check of v0.4.0's self-audit claims: 8 of 9 verified true; 1 (the
"19 patterns" claim) was false — fixed in this release.

Audit document: `~/.mempalace/audits/browser-harness-comparison-2026-05-09.md`
MemPalace drawer: `wing_user/browser-harness-comparison-2026-05-09`

## [0.4.0] — 2026-05-09

A single-day push that materially shipped the five strategic wedges from the
yesterday's design council debate. ~3,200 LOC added across 9 commits. 160/160
unit tests green. Live-verified on Chrome 148 multiple times.

### Added — Sprint 1: agent-ergonomics quick wins

- **`wait_for_load(auto_handle_dialogs="accept"|"cancel"|None)`** — the
  long-known confirm-on-submit hang is now a single parameter. Each poll
  iteration first checks for an open native dialog and dismisses it via
  `Page.handleJavaScriptDialog` before testing readyState.
- **`set_select(selector, value=|label=|label_substring=)`** — first-class
  widget-aware dropdown primitive. Detects select2 / bootstrap-select / native
  via the underlying `<select>`'s sibling/parent class; sets value through the
  right API (`$(el).val().trigger('change')` / `selectpicker('val')` / direct
  DOM); reads back the visible widget text and verifies match. Solves the
  silent server-validation rejection that catches every modern web form.
- **`verify_action(action, expect_url_change=, expect_url_substring=,
  expect_notice_substring=, expect_no_notice_substring=, timeout=)`** —
  wraps a callable, polls page state, returns a structured outcome dict.
  Replaces the "trust ok=True from the function return" anti-pattern.
- **`page_info()` returns `session_signals`** — `header_text`, `breadcrumb`,
  `role_badge`, `account_text`. Surfaces who the page thinks the user is on
  every observation, so role-context drift can't go unnoticed.
- **Audit-log hygiene** — internal probes (`wait_for_load`,
  `wait_for_element`, `click_at_xy` debug overlay) now use `_runtime_evaluate`
  directly instead of routing through audited `js()`. Forensics signal:noise
  improved.

### Added — Sprint 2: per-user shadow cache (the keystone learn-and-grow primitive)

- **`autotrace(host, intent)`** context manager — records every
  `@_trace.record`-decorated primitive call to
  `~/.browser-harness/learn/<host>/<intent>.json`. Saves on clean exit;
  discards on exception. Thread-local recorder; nested decorated calls are
  suppressed (only outer call recorded).
- **`replay_skill(host, intent)`** — re-runs every recorded step
  deterministically against the helpers module. Returns
  `{ok, completed_steps, total_steps, failure, elapsed}`. Bumps
  `success_count` + `last_used_at` on success.
- **`list_traces(host=None)`** — discovery surface for what the agent has
  learned for which sites.
- **12 primitives decorated with `@_trace.record`**: `goto_url`, `new_tab`,
  `click_at_xy`, `set_select`, `fill_input`, `type_text`, `press_key`,
  `dispatch_key`, `upload_file`, `wait_for_load`, `wait_for_element`,
  `wait_for_network_idle`. Read-only / observation primitives intentionally
  not decorated.
- **First codified domain skill: gdgoenka.com** — README, prose recipe, and
  two Python skills (read-only birthday list + Compose+Send flow).

### Added — Sprint 3: auto-codification + trust-layer policy

- **Auto-codification** — after a trace's `success_count` crosses
  `BH_CODIFY_THRESHOLD` (default 3), the harness auto-promotes the trace
  from JSON cache to a committable Python skill at
  `agent-workspace/domain-skills/<host>/<intent>.py`. Generated source
  includes YAML frontmatter (host, intent, steps_skipped, last_verified,
  success_count, source_trace, auto_codified). Hand-authored skills are
  NEVER overwritten unless `force=True`.
- **`bh-policy.toml` trust layer** — per-host policy file (TOML) gating the
  existing `http_get` and `js` guardrails. Sections: `[http_get]`
  `allow_cross_origin_to`, `[js]` `allow_sensitive_on`, `[auth_walls]`
  `domains`, `[skills]` (reserved), `[network] local_only`. Resolution:
  `$BH_POLICY_FILE` → `./bh-policy.toml` → `~/.browser-harness/policy.toml`.
  Mtime-based auto-invalidation. Glob matching via `fnmatch`.

### Added — Sprint 4: skill registry pipeline

- **`list_skills()`** — enumerates every codified skill with metadata.
- **`validate_skill(host, intent)`** — pre-publish gate: required frontmatter
  keys, `ast.parse`, **19 secret patterns** (BROWSER_USE_API_KEY, password=,
  api_key=, secret=, access_token=, Bearer, Anthropic sk-ant-, OpenAI sk-,
  JWT, AWS, GitHub ghp/gho/ghu/ghs/ghr/github_pat_, Google API/Firebase AIza,
  Google OAuth ya29., Slack xox*, GCP private-key blocks, fill_input on
  password fields, Twilio SK*).
- **`package_skill(host, intent)`** — produces a publish-ready directory with
  `skill.py` (sanitized — `$HOME` → `~`), `trace.json` (sanitized —
  `codified_path` stripped, `source_trace` rewritten), and `manifest.json`
  with sha256, byte/line counts, packaged_at, sanitized frontmatter.
- **`publish_skill(host, intent, dry_run=True)`** — defaults to dry-run;
  prints manual git steps. With `dry_run=False` and `gh` CLI installed, forks
  the registry repo, creates a branch, copies the package, commits, pushes,
  opens a PR. Returns `{ok, dry_run, package_dir, manifest, instructions|pr_url}`.
- **`docs/registry-template/`** — drop-in template for any registry repo:
  `.github/workflows/skill-verify.yml` (PR gate with manifest sha256 check,
  frontmatter validation, ast.parse, secret scan; optional sandbox replay
  job) plus README documenting the trust model.

### Added — Sprint 5: multi-Chromium fan-out + EU-friendly local-only mode

- **`detect_browsers()`** — enumerates installed Chromium variants on macOS
  (Chrome / Brave / Edge / Arc / Chromium / Comet / Dia), Linux (Chrome /
  Brave / Edge / Chromium), and Windows (Chrome / Brave / Edge).
  Distinguishes "installed" (binary present) from "has leftover profile".
- **`find_free_port(start=9222, end=9322)`** — picks a debug port not
  already bound. Required for parallel sessions.
- **`launch_browser(name, port=, profile_dir=, headless=, fresh_profile=,
  extra_args=)`** — spawns a fresh Chromium-variant instance with
  `--remote-debugging-port` and a chosen `--user-data-dir`. Returns
  `{pid, port, name, binary, profile_dir, cdp_url, warning?}`. Tracks
  PID + tempdir for atexit cleanup. Detects the default-profile
  single-instance lock and surfaces a `warning` field.
- **`kill_browser(pid)`** — explicit cleanup helper for mid-process teardown.
- **`BH_LOCAL_ONLY=1`** (or `[network] local_only = true`) — asserts no
  harness-initiated network egress beyond user-driven page navigations.
  Disables `start_remote_daemon`, the GitHub release check in
  `print_update_banner`, the fetch-use proxy fallback in `http_get`, and
  forces `publish_skill(dry_run=False)` to dry-run with
  `reason="local_only_forced_dry_run"`. The GDPR / DSA Article 28 wedge.
- **`docs/data-flow.md`** — public answer to "what data leaves my machine?".
  Tables for read surfaces, write surfaces, the three named exits
  (Browser-Use Cloud, GitHub release check, skill registry), what stays
  local, and the local-only contract.

### Fixed — 9 P0/P1 findings from a 4-auditor council review

- **Nested decorator double-record.** `new_tab` calls `goto_url`; both
  `@_trace.record` decorated → single agent call recorded both → replay
  double-executed. Fixed via depth counter in `_state.depth`.
- **`publish_skill(dry_run=False)` bypassed `BH_LOCAL_ONLY=1`.** Force-converts
  to dry-run with `reason="local_only_forced_dry_run"`.
- **`package_skill` manifest leaked `$HOME`.** Sanitize manifest's
  frontmatter values, not just the source.
- **`autotrace.__exit__` silently swallowed save failures.** Now writes a
  WARNING to stderr with host/intent + the exception message.
- **Secret scanner gaps.** Expanded from 9 to 19 patterns (Anthropic,
  Firebase/GCP, Slack, additional GitHub formats, GCP private keys,
  fill_input password-field detection, Twilio).
- **`launch_browser` tempdir + subprocess leak.** atexit hook +
  `_OWNED_PIDS`/`_TEMP_PROFILES` trackers; public `kill_browser(pid)` helper.
- **`_extract_frontmatter` regex anchored at byte 0.** Now `re.search` on
  first 2KB; tolerant of shebang, encoding cookies, `from __future__`.
- **`bh-policy.toml.example` missing `[network]` section.** Added with
  explanatory comments.
- **`wait_for_load(auto_handle_dialogs)` had zero unit tests.** Three tests
  added covering accept, cancel, default-no-op paths.

### Polished

- **`_policy._cached` mtime-based auto-invalidation** — long-running daemons
  pick up `bh-policy.toml` edits without an explicit `reload_policy()` call.
- **`_audit._log_path()`** — resolves at call time. Supports `$BH_AUDIT_LOG`
  env override + tests that monkeypatch `HOME`.
- **`launch_browser` default-profile lock detection** — checks for
  `SingletonLock` in the profile dir before spawning; returns
  `warning="default_profile_already_in_use"` so callers can fail loud.
- **`_extract_frontmatter` tolerates colons inside values** (URLs, paths,
  notes with `topic:42`-style refs survive).
- **18 additional coverage tests** for the previously-untested paths flagged
  by Auditor C: `list_traces` host-filter, `replay_skill` unknown-function /
  step-exception / corrupt-JSON paths, `autotrace` nested-restoration,
  `codify_trace` empty-steps and malformed-JSON, `auto_codify_if_ready`
  no-trace, `validate_skill` syntax-error, `publish_skill`
  gh-not-installed, `launch_browser` headless flag + default-profile
  warning, env-vs-policy precedence, `policy_path` lazy / none cases,
  policy mtime auto-invalidation, frontmatter-with-colons.

### Known limitations (deferred — fix coming)

- `find_free_port` has a TOCTOU race: bind/close, then `launch_browser`
  re-uses the port. Brief window where another process can grab it. Low
  risk in practice.
- `_safe_jsonable` falls back to `repr()` for unknown arg types — replay
  passes the repr-string, target function fails with the wrong type. Not
  user-reachable from public helpers but worth documenting.
- `_extract_frontmatter` is a line-based parser, not real YAML. Lists
  (`tags: [a, b]`), nested values, and multi-line strings are silently
  treated as opaque strings.
- `launch_browser` Linux/Windows binary tables aren't live-tested
  (only macOS Chrome installed in dev env).
- Daemon banner showing community skills for hosts visited recently —
  not yet implemented.

## [0.2.0] — 2026-05-03

### Added
- **MCP server** (`browser-harness mcp`). Exposes 23 tools over stdio JSON-RPC.
  Add to Claude Code: `claude mcp add browser-harness -- browser-harness mcp`.
- **`accessibility_snapshot`** — one-shot, structured JSON of the page's a11y
  tree via `Accessibility.getFullAXTree`. Every actionable element gets a
  stable `ref` (e.g. `r42`) you can pass to `click_ref` / `type_in_ref` /
  `read_ref`. Vastly cheaper than screenshot+vision (3-15 KB vs 200-800 KB).
  Mirror of Playwright MCP's snapshot mode but on the user's REAL Chrome.
- **`click_ref` / `type_in_ref` / `read_ref`** — act on snapshot refs
  semantically (no pixel coords).
- **`network_requests` / `console_logs`** — Playwright-MCP-style observation.
  Pulls from the daemon's CDP event stream, last_seconds window.
- **CLI:** `browser-harness mcp` subcommand.

### Changed
- Bumped to v0.2.0.

## [0.1.0] — earlier

Initial release: thin CDP wrapper, daemon-based, drives the user's real
Chrome (with their real logins). 21 helper functions, `-c "expr"` mode.
