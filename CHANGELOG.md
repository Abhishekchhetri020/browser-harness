# Changelog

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
