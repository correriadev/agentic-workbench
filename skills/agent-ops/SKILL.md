---
name: agent-ops
description: Compile post-project-mapper operational control-plane artifacts (risk-index, tripwires, manifest), bounded CLAUDE.md/AGENTS.md launchpads, and evidence-backed playbooks with drift and tripwire checks.
---

<agent_ops>

# Agent Ops

Compile a repository's mapped knowledge (`docs/`, `docs/.graph.json`, `docs/patterns/*.md`) into a compact, machine-verified operational control plane under `docs/.ops/` (sandbox-native, outside protected `.agents/`), paired with strictly bounded `CLAUDE.md` (`<= 512 B`) and `AGENTS.md` (`<= 2048 B`) start-here launchpads.

Use [Templates](references/templates.md) for compact output structures.

---

## Core Contracts

1. **Strict byte budgets & self-contained launchpads:**
   - `CLAUDE.md` `<= 512 B` (thin pointer to `AGENTS.md`, build/test entry, and `docs/.ops/`).
   - `AGENTS.md` `<= 2048 B` (Build/Test commands, Proportionality & Risk Signals, Navigation with required `Open / Unmatched` row pointing to `docs/.digest.md`, preserved `<!-- human-rules:start -->` / `<!-- human-rules:end -->` block).
   - **Never** embed `<skill_dir>` paths in `CLAUDE.md` or `AGENTS.md` — incoming agents may not have `agentic-workbench` installed.
   - Optional `docs/.ops/playbooks/*.md` `<= 2560 B` (emit **only** when a boundary has non-obvious, repo-specific procedures not already in `docs/patterns/*.md`; otherwise link `docs/patterns/*.md` directly in `AGENTS.md`).
   - `impossibles/<slug>.md` `<= 2048 B` each — deduplicated history (`First-Seen`, `Last-Seen`, `Occurrences`, `Status: open | wontfix`) of requests an agent could not reach after exhausting `docs/.digest.md` and `>= 2` concrete probes (never for normal bugs/tests). Redact all secrets/tokens; maintainer-committed `wontfix` entries live in `docs/.ops/impossibles/`, while runtime `log-impossible` falls back to `.workbench/impossibles/` -> `$TMPDIR` when read-only and prints `IMPOSSIBLE_REPORT` to stdout.
2. **Recipes vs. Hard Invariants (No Receipt, No Rule):**
   - `## Start Here` and `## Conventions` sections (plain pointers, `SHOULD DO` guidance, and workflow recipes) carry **zero receipt tax** — write them concisely without `[ev: ...]`/`[cmd: ...]` clutter.
   - Reserve `MUST DO`, `MUST NOT`, and `MUST NOT DO` bullets exclusively for **proven, costly traps** (`## Hard Invariants`). Every `MUST DO` / `MUST NOT` / `MUST NOT DO` bullet outside `<!-- human-rules:start -->`...`<!-- human-rules:end -->` and fenced code blocks must include `[ev: <path>#...]` or `[cmd: <path>#...]`, and every cited `<path>` (plus `#anchor`, `#Lx-Ly`, or non-empty directory) must exist in the repository or `docs/`.
3. **Advisory risk signals:** `ops_check.py compile` classifies mapped source files into advisory `gate` signals:
   - `doc_conflict`: active `contradicts` edge exists; reconcile the doc/code discrepancy when touching this area.
   - `untested_surface`: unverified (`verified_by` empty) with high fan-in, writer/enforcement/entrypoint role, or async peers; consider adding characterization tests alongside changes.
   - `standard`: normal edit workflow.
4. **Severity-tiered tripwires (`warn` vs `block`):** `tripwires.json` entries default to `severity: "warn"` (prints `TRIPWIRE [WARN]` to `stderr`, `WARN: ...` to `stdout`, exits `0`). Promote proven high-cost regressions to `severity: "block"` (exits `1`) and scope with `target_paths`, `ignore_paths`, and `scan_removed`.
5. **Preserve human rules:** Never overwrite content inside `<!-- human-rules:start -->` ... `<!-- human-rules:end -->` when regenerating `AGENTS.md`.

---

## 4-Step Workflow

### Step 1: Compile Control-Plane Artifacts

Run `compile` against the `project-mapper` output and source tree:

```bash
python3 <skill_dir>/ops_check.py compile --docs <docs> --source <src> --out <docs>/.ops [--facts <tmp>/facts.json]
```

For monorepos or multi-package repositories, pass the repository root as `--source <repo>` so all packages share one `risk-index.json`.

This generates:
- `docs/.ops/risk-index.json` — normalized (`version: 2`) sparse index with `nodes` (`verified_by`, `async_peers`, `contradictions`, and Level -1 `flows` stored once per `node_id`), `files` (excluding test/doc/config files and low-signal `standard` entries unless `--full-index`), optional top-level `flows` map, and `summary`. Merges optional `--facts` (`fan_in`, `test_pairing`) + local test pairing.
- `docs/.ops/tripwires.json` — structured traps parsed from `docs/patterns/*.md` `## Do-Not-Copy Traps` Markdown tables (including optional `Regex` column; `compile` fails if `## Do-Not-Copy Traps` has prose with 0 table rows; preserves `severity`, `target_paths`, `ignore_paths`, `scan_removed`, and `pattern_regex` across re-compiles).
- `docs/.ops/manifest.json` — SHA-256 hashes of `docs/.graph.json`, `docs/patterns/*.md`, mapped docs/sources, detected build/CI manifests (recursing across the repo while pruning build/cache/VCS directories), and control-plane outputs.
- `docs/.ops/check.py` *(conditional)* — emitted **only** when `risk-index.json` exceeds `40 KB` or `tripwires.json` has at least one active `pattern_regex` (or `--emit-check` is passed). Provides standalone, read-only `inspect`, `tripwire`, and `diff` commands with zero external dependencies; omitted on smaller repos so agents read `risk-index.json` and `tripwires.json` directly.
- `docs/.ops/impossibles/` — directory created on `compile` (and preserved across re-compiles) where maintainer-committed `wontfix` boundaries live.

### Step 2: Synthesize Bounded Launchpads & Optional Playbooks

1. **Write `CLAUDE.md` (`<= 512 B`):** Point to `AGENTS.md`, build/test commands, and `docs/.ops/` (never reference `<skill_dir>`).
2. **Write `AGENTS.md` (`<= 2048 B`):**
   - Preserve any existing `<!-- human-rules:start -->` ... `<!-- human-rules:end -->` section verbatim.
   - Add **Build, Test & Verify** (actual repo build/test/lint commands—per package/target in monorepos—plus optional `docs/.ops/check.py` line only if emitted and `python3` is available).
   - Add **Proportionality & Risk Signals** (scale rigor by blast radius: edit & test directly for isolated `standard` changes; consult `docs/.ops/risk-index.json` and `tripwires.json` for `high`-tier, `untested_surface`, `doc_conflict`, async, or cross-cutting work, and allow build/smoke verification where unit-testing is impractical such as rendering, UI, or hardware).
   - Add the **Navigation** table linking observed intents directly to `docs/patterns/*.md` / `docs/.digest.md` (and optional playbooks only where non-obvious), plus the mandatory `Open / Unmatched` open-ramp row pointing to `docs/.digest.md`.
   - Cite every `MUST DO` / `MUST NOT` / `MUST NOT DO` bullet (outside `human-rules` and code fences) with `[ev: ...]` or `[cmd: ...]`.
3. **Write `docs/.ops/playbooks/*.md` (`<= 2560 B` each, optional):**
   - Emit **only** when a boundary has non-obvious, repo-specific steps not already covered in `docs/patterns/*.md`. Skip boilerplate playbooks that merely wrap doc links.
   - Structure any emitted playbook with `## Start Here` (plain pointers, zero receipt tax) and optional `## Hard Invariants` (only proven traps with `[ev: <path>#...]` or `[cmd: <path>#...]`).

### Step 3: Sync Manifest & Validate

Refresh output hashes and run validation until exit code `0`:

```bash
python3 <skill_dir>/ops_check.py sync-manifest --root <repo> --docs <docs> --ops <docs>/.ops
python3 <skill_dir>/ops_check.py validate --root <repo> --docs <docs> --ops <docs>/.ops
```

`validate` fails (exit `1`) on any byte-cap breach, unresolved `<skill_dir>` placeholder in `CLAUDE.md`/`AGENTS.md`, missing `Open / Unmatched` row in `AGENTS.md`, missing `[ev: ...]`/`[cmd: ...]` receipt on a `MUST DO`/`MUST NOT`/`MUST NOT DO` bullet, broken citation path/anchor/line-range/directory, secret leaks in `impossibles/*.md`, or malformed `docs/.ops/*.json`.

### Step 4: Maintainer Drift & Triage (Do Not Put `drift` in Runtime `AGENTS.md`)

`drift` is a **maintainer** tool for checking whether `docs/` or code/manifests changed before regenerating `project-mapper` / `agent-ops` — do not instruct incoming coding agents to run `drift` as a pre-flight gate (source edits legitimately trigger `MAP_DRIFT`):

```bash
python3 <skill_dir>/ops_check.py drift --root <repo> --ops <docs>/.ops
```

Returns `0` (`OK`) or `1` (`OPS_STALE` when `docs/` changed -> re-run `agent-ops`; `MAP_DRIFT` when manifests/code changed -> re-run `project-mapper` then `agent-ops`).

When `compile` or `drift` prints `NOTE: <N> open impossible(s) in docs/.ops/impossibles/`:
1. **Context/contradiction:** Fix `docs/`, `AGENTS.md`, or `Do-Not-Copy Traps` -> re-run `agent-ops`, then **delete** `<slug>.md`.
2. **Missing env/tool:** Document the prerequisite in `AGENTS.md` (`Build, Test & Verify`) or provision the tool, then **delete** `<slug>.md`.
3. **Permanent boundary:** Set `Status: wontfix` in `<slug>.md` so future agents see it and stop immediately.

</agent_ops>
