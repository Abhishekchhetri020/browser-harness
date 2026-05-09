# Contributing

## Domain skills

Domain skills live in `agent-workspace/domain-skills/<sld>/<topic>.md`
(`<sld>` = second-level domain, e.g. `amazon`).

Each file **must** open with a YAML frontmatter block:

```markdown
---
host: "*.amazon.com"
steps_skipped: 8
last_verified: 2025-04-18
---
# Title …
```

### Frontmatter keys

| Key | Type | Description |
|---|---|---|
| `host` | string (glob) | URL pattern this skill applies to |
| `steps_skipped` | int | Manual exploration steps saved by reading this skill |
| `last_verified` | ISO date | When the skill was last confirmed working |

### Rules

- Values are plain strings or integers — no YAML arrays or nested maps.
- `steps_skipped` must be a whole number ≥ 1.
- Update `last_verified` whenever you field-test the skill.
- Files without frontmatter are tolerated but excluded from `total_steps_skipped`.
