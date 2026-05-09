# browser-harness skill registry — template

This directory is a **template** for a community skill registry. Copy these files
into a fresh GitHub repo (e.g. `your-org/browser-harness-skills`) and you're set
up to receive PRs from `browser-harness -c "publish_skill('host', 'intent', dry_run=False)"`.

## What goes in the registry

```
skills/
  <host>/
    <intent>/
      skill.py       # the auto-codified Python skill (frontmatter + body)
      trace.json     # the source trace it was extracted from
      manifest.json  # sha256, byte/line counts, packaged_at, frontmatter copy
```

## What the CI gate does

`.github/workflows/skill-verify.yml` runs on every PR that touches `skills/**`:

1. **Static checks (mandatory):**
   - All three files (`skill.py`, `manifest.json`, optional `trace.json`) present
   - `manifest.sha256` matches actual `skill.py` content
   - YAML frontmatter has `host`, `intent`, `steps_skipped`, `last_verified`
   - `ast.parse(skill.py)` succeeds
   - Secret scan (BROWSER_USE_API_KEY, OpenAI sk-, JWT, Bearer, AWS, GitHub PAT, etc.)
2. **Sandbox replay (optional, when `SANDBOX_BROWSER_TOKEN` secret is set):**
   - Spins up a Browser-Use Cloud sandbox
   - Runs `replay_skill(host, intent)` against the recorded trace
   - Fails the PR if any step diverges

## Pointing your harness at this registry

```bash
export BH_SKILLS_REGISTRY=your-org/browser-harness-skills
```

Or in `~/.browser-harness/policy.toml`:

```toml
[skills]
registry = "your-org/browser-harness-skills"
```

Then:

```bash
# Default: dry-run — prints manual steps, no network
browser-harness -c "from pprint import pp; pp(publish_skill('example.com', 'visit_homepage'))"

# Live — requires `gh` CLI installed and authenticated
browser-harness -c "from pprint import pp; pp(publish_skill('example.com', 'visit_homepage', dry_run=False))"
```

## Trust model

- Per-user trust tier in `bh-policy.toml` `[skills]` section (`require_signed`,
  `require_verified_within_days`) gates which registry skills your local agent
  will load.
- Sandbox replay is the registry's gate; trust tier is the user's gate. Both
  layers compose so neither has to be perfect.
