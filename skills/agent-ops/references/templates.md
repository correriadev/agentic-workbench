# Agent Ops Templates

Keep all generated files within strict byte budgets (`CLAUDE.md <= 512 B`, `AGENTS.md <= 2048 B`, each playbook `<= 2560 B`). Plain pointers and `## Start Here` / `## Conventions` recipes carry zero receipt tax; reserve `MUST DO`, `MUST NOT`, and `MUST NOT DO` for proven traps with `[ev: <path>#...]` or `[cmd: <path>#...]`.

---

## `CLAUDE.md` (`<= 512 B`)

```markdown
# Project Agent Entry

Start with `AGENTS.md` for build/test commands, proportionality rules, and repo navigation.
Operational risk & trap data lives in `docs/.ops/risk-index.json` and `docs/.ops/tripwires.json`; architecture lives in `docs/.digest.md`.
```

---

## `AGENTS.md` (`<= 2048 B`)

```markdown
# AGENTS.md

<!-- human-rules:start -->
<!-- Preserve team-authored rules here verbatim on regeneration. -->
<!-- human-rules:end -->

## Build, Test & Verify
- Build / test / lint: `<per-target build, typecheck & test commands>` (`docs/patterns/testing-patterns.md#test-suites-boundaries--runners`)
- *(Optional, if `docs/.ops/check.py` exists & `python3` is available)*: `python3 docs/.ops/check.py inspect <path>` | `diff --root . --ops docs/.ops`

## Proportionality & Risk Signals
- **Small / `standard`:** Edit and run targeted tests directly.
- **High-risk (`high` tier, `untested_surface`, `doc_conflict`, async, cross-cutting):** Check `docs/.ops/risk-index.json` and `tripwires.json`; add a characterization test when uncovered (or build/smoke check for UI/rendering/hardware).
- **Known `debt`:** Never copy it; fix only if in-path, local, and test-covered.
- **Impossible request:** Only after `docs/.digest.md` + >=2 probes fail (never for normal bugs/tests), log `docs/.ops/impossibles/<slug>.md` (or `.workbench/impossibles/` if read-only; redact secrets).

## Navigation
| Intent | Primary Docs / Patterns | Optional Playbook |
| --- | --- | --- |
| Add endpoint/slice | `docs/patterns/feature-wiring.md` | — |
| Fix bug / debug | `docs/.digest.md`, `docs/patterns/testing-patterns.md` | — |
| Change schema | `docs/patterns/data-and-migrations.md` | — |
| Refactor shared | `docs/patterns/code-patterns.md` | — |
| Debug async | `docs/architecture/communication.md` | — |
| Release/config | `docs/configuration/environments.md` | — |
| Trace user flow | `docs/flows.md`, `docs/use-cases/` *(if emitted)* | — |
| Open / Unmatched | `docs/.digest.md`, `docs/.graph.json` | — (explore freely) |
```

---

## Optional Playbooks (`<= 2560 B` each)

Emit `docs/.ops/playbooks/*.md` **only** when a boundary has non-obvious, repo-specific procedures not already in `docs/patterns/*.md`. Omit `## Hard Invariants` if no proven traps exist for that boundary.

### `add-slice.md`
```markdown
# Playbook: Add Slice

## Start Here
- Canonical slice anatomy and registration: `docs/patterns/feature-wiring.md#touchpoint-checklists`
- Test suites, boundaries, and runners: `docs/patterns/testing-patterns.md#test-suites-boundaries--runners`

## Hard Invariants
- MUST NOT DO: Copy Do-Not-Copy anti-patterns listed in pattern docs [ev: docs/patterns/code-patterns.md#do-not-copy-traps]
```

### `fix-bug.md`
```markdown
# Playbook: Fix Bug

## Start Here
- Check advisory `gate` in `docs/.ops/risk-index.json`: add a characterization test alongside fixes when `untested_surface`, and reconcile docs/code when `doc_conflict`.
- Check sibling operations for intentional asymmetry: `docs/patterns/code-patterns.md#do-not-copy-traps`

## Hard Invariants
- MUST DO: Verify failing behavior with a targeted test before closing [ev: docs/patterns/testing-patterns.md#test-suites-boundaries--runners]
```

### `change-schema.md`
```markdown
# Playbook: Change Schema

## Start Here
- Persistence and migration workflow: `docs/patterns/data-and-migrations.md#schema-evolution--migration-workflow`

## Hard Invariants
- MUST NOT DO: Edit generated/applied migrations in place [ev: docs/patterns/data-and-migrations.md#do-not-copy-traps]
```

### `refactor-shared.md`
```markdown
# Playbook: Refactor Shared

## Start Here
- Inspect `fan_in` and `verified_by` in `docs/.ops/risk-index.json` before changing shared symbols.
- Prefer existing shared primitives over parallel helpers: `docs/patterns/code-patterns.md#reusable-shared-primitives`
```

### `debug-async.md`
```markdown
# Playbook: Debug Async

## Start Here
- Trace `async_peers` (`publishes`/`consumes`) in `docs/.ops/risk-index.json` before altering message payloads.
- Messaging architecture and retry flow: `docs/architecture/communication.md`

## Hard Invariants
- MUST NOT DO: Break idempotency or retry contracts documented in messaging [ev: docs/patterns/code-patterns.md#do-not-copy-traps]
```

### `release-config.md`
```markdown
# Playbook: Release & Config

## Start Here
- Environment precedence and build-time vs runtime resolution: `docs/configuration/environments.md`

## Hard Invariants
- MUST NOT DO: Bypass startup configuration guards or hardcode environment secrets [ev: docs/patterns/feature-wiring.md#do-not-copy-traps]
```

---

## Impossible Requests (`docs/.ops/impossibles/<slug>.md`, `<= 2048 B`)

```markdown
# Impossible: <short title>

- Status: open | wontfix
- Category: missing-capability | missing-context | blocked-environment | contradiction
- First-Seen: <YYYY-MM-DD>
- Last-Seen: <YYYY-MM-DD>
- Occurrences: 1

## Request
<1-2 sentence summary of what the user asked for>

## Blocker & Probes
<2+ commands/paths checked + exact non-secret errors; redact all env values, tokens, and credentials>

## Suggested Fix
<Specific doc, rule, env var, or tool change that would unblock this>
```
