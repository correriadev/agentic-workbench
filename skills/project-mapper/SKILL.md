---
name: project-mapper
description: Recover a repository's business rules, architecture, contracts, scenario evidence and change impact across environments, dependencies and tests.
---

<project_mapper>

# Project Mapper

Write for an agent entering an unfamiliar repository. Help them predict current behavior, locate the code that decides it, and assess which scenarios an edit could break. Keep `SKILL.md` rules and `coverage_check.py` gates aligned; keep XML/internal tags out of the generated map.

Use the three bundled references for details as needed:
- [Inspection Checklists](references/inspection-checklists.md) — perimeter/DTOs, activation/config, callees/sibling contrasts, tests, reproduction.
- [Output Schema](references/output-schema.md) — `docs/` responsibility layout, `mapper-routing`, `.graph.json` example, `verified_by` rules.
- [Reconciliation Guide](references/reconciliation-guide.md) — `coverage_check.py` CLI workflow, `ingest_map`, batched reader check, `partial` rules.

---

## 1. Scope, Tree Scan & Sharding

1. **Pin one source snapshot and working `docs/` root.** Preserve existing target `docs/` and ADRs (reconcile recorded ADR choices against active code). Keep any temporary ledger file **outside** both the source repo and working map, and delete it at the end.
2. **Inspect the tree before inventing globs:**
   - Run `python3 <skill_dir>/coverage_check.py tree --source <src> --docs <docs>` and `scan-map --ledger <tmp> --docs <docs>`.
   - Optionally run `python3 <skill_dir>/coverage_check.py facts --source <src> --out <tmp>/facts.json` to extract deterministic manifest `scripts`, `env_keys`, `test_pairing`, and JS/TS `fan_in` leads before sharding.
   - Run `inventory --ledger <tmp> --source <src> --docs <docs> --rule <GLOB=REGEX> [--per-file]`. Use `--per-file` for bulk/read-model/boilerplate globs so large files emit 1 summary lead instead of hundreds of per-line leads; expand `inventory` for every in-scope `inventory:dir:`, `inventory:family:`, `inventory:ext:`, and `inventory:build:` lead.
3. **Shard large repos (> ~15–20 material files):**
   - Assign one owner per domain/module plus infrastructure/host/ADRs on the same pinned snapshot.
   - Workers write Markdown + `mapper-routing` directly to their owning pages. The coordinator owns the temp ledger, `README.md`, `.digest.md`, `.graph.json`, and reconciliation (one primary path: `inventory` -> `sync-documents` -> `ingest` -> `verify` -> `status`; avoid mixing manual `discover`/`submit` keys with `ingest`).

---

## 2. Non-Negotiable Quality Rules

1. **Inline evidence, self-contained context & prose grounding:** Cite decisive repo-relative `src/...#Lx-Ly` links inline in Markdown prose using standard backticks (never `§...§`). Every `sources[].path` in `mapper-routing` must also appear in the owning page's prose, and its `locator` must exist in that file. Every `domains/` non-test page must be **edit-ready without opening source** (`<= 6` non-test `sources[]` per page, and `prose_lines >= max(3, symbol_bullets // 2)`), stating: (a) owned state/maps & types, (b) entrypoints, guard order & exact error literals, (c) state/DB/event mutations & sibling non-effects, and (d) numeric invariants/timers/formulas.
2. **Serialized perimeter contracts:** Open each endpoint's request/response DTO or schema alongside its controller/handler (never list bare route + permission alone). State serialized request fields/types/requiredness and paired success + error status codes/bodies (or explicit `200`/`204` empty).
3. **Delegated callees & negative sibling contrasts:** Follow delegated methods to their internal checks, mutations, events, or deliberate non-effects (never write bare `calls foo() (#L10-L20)`). Explicitly contrast sibling operations when one omits a side effect (e.g., one promotes from a waitlist while a sibling does not).
4. **Scoped queries & schema parity:** For every query/read, reproduce the exact `WHERE`/filter/join predicate, parameter origin (auth claim, route, query), ordering/paging, and any drift between migrations, views, and mappings.
5. **Config & activation overrides:** Trace env vars, flags, and build variants (`#if DEBUG`, `Kconfig`, `NEXT_PUBLIC_*`, `AddEnvironmentVariables` prefix stripping vs nested `ConnectionStrings:`/`__`) through normalization to actual consumers.
6. **Tests as specifications:** Never summarize test suites by count alone (`FooTests (4)`, `test_calc.py (4)`), never use bare line ranges (`Tests.cs#L8-L67`), and never dump raw verbatim `it(...)`/`test(...)` code blocks inside `<details>` or large fences. State the formula/rule, exact test method/function name, setup literals/clocks, stimulus, exact asserted operand paths, and untested equality/boundary cases.
7. **Distinguish authority & backtick state names:** Separate intent, implementation, tests, observation, and inference. Wrap domain state names like `` `Pending` `` in backticks so `scan-map` does not flag them as open map gaps.
8. **Pattern synthesis & grounding (`docs/patterns/`):** Synthesize construction conventions into `docs/patterns/` (`code-patterns.md`, `feature-wiring.md`, `testing-patterns.md`, and `data-and-migrations.md` when stateful). Claim repo-wide conventions only with >= 2 independent exemplars (`#Lx-Ly`); label single-module styles as `Scoped Variant (<scope>)`. Keep distilled skeletons <= 25 lines (no invented templates), list mandatory wiring touchpoints, and end each file with a `## Do-Not-Copy Traps` Markdown table (`| Trap | Anti-Pattern | Safe Alternative | Evidence | Regex (when syntactic) |`, e.g., `UseInMemoryDatabase` or `—` for omissions).

---

## 3. Map Organization & Graph Parity

- Organize under `docs/` (`README.md`, `.digest.md`, `.graph.json` at root; optional `flows.md` + adaptive `use-cases/` Level -1 layer when `>= 2` distinct layers/domains have cross-boundary flows; `architecture/`, `contracts/`, `infrastructure/`, `configuration/`, `cross-cutting/`, `domains/`, `patterns/`). Link `patterns/` (and `flows.md` / `use-cases/` if present) from `README.md` and `.digest.md`.
- **Level -1 `docs/flows.md` (`<= 4096 B`, `<= 15` flows) & adaptive `docs/use-cases/` (optional):** Emit only for multi-layer/multi-package repos (omit for single-package libs/CLIs). `flows.md` uses one table (`| Flow (Actor + Trigger -> Outcome) | Level 0 Hops | E2E / Integration Spec |`) grounded in `facts.json` `flow_seeds`/tests, written as plain **Actor + Trigger -> Business Outcome** (never bare event/class names). Default each use case to one file `docs/use-cases/{use-case}.md` (`<= ~180` lines; `id: "uc:<slug>"` in `mapper-routing`, `sources: []`, non-empty `related` pointing to Level 0 `domains/`), with `## Goal & Actors` (`>= 10` words naming human/external actor, entry trigger, and business value, never internal service/event plumbing), `## Business Rules` (`>= 2` bullets and `>= 30` words covering concrete limits/invariants, async/read-model side effects, and failure/support impact or atomic no-partial-state + Level 0 links), and `## Scenarios & Test Matrix` (`| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |`). Group `flow_seeds` by business journey (document no-op consumers in Level 0 / `tech-debt.md` rather than standalone fake use cases), require concrete `Preconditions & Test Data` (`>= 3` words or value/comparison), `Stimulus` (`>= 2` words: actor + action), and `Expected Outcome` (`>= 4` words with observable status/message/state effect—never bare `Not found` or `Validation rejects`) across all failure/compensation paths plus key single-service entrypoints and user-initiated write flows, and make `Automated Test` a clickable `[test-doc#anchor](../domains/.../tests.md#...)` link (or explicit `No automated spec — <reason>` when unverified). Split into `{use-case}/use-case.md` + `scenarios/*.md` only if `> ~180` lines; never emit `src/...#Lx-Ly` citations, `automated-tests/` code copies, or `evidences/` blobs in `use-cases/`. `sync-documents` compiles `flows.md` and `uc:*` pages into `.graph.json` `"layer": "business"` nodes (`scenario:*`, `uc:*`) and `realized_by` / `verified_by` edges.
- **Adaptive domain layout & cross-domain symmetry:** Use single-file `domains/{domain}/{capability}.md` for small cohesive capabilities (`<= ~180` lines) and topic-split `{capability}/{overview,rules,contracts,queries,events,tests}.md` for large/multi-surface ones (omit empty topics; keep `>= 15` prose lines and `>= 450` prose chars per non-test domain page when a domain has `>= 3` files). Prefer symbol locators (`ClassName`, `MethodName`) for whole symbols; when using `#Lx-Ly`, span the complete block (never a truncated read window). Whenever `domains/{d1}` depends on `domains/{d2}`, the caller owns full dependency prose and the producer records a reciprocal `mapper-routing.related` entry plus a thin `## Downstream Consumers` pointer.
- Put one `mapper-routing` JSON block after each topic page's title (`id`, `aliases`, `sources`, `related`).
- Wire `.graph.json` `nodes` (`path#anchor`), semantic `edges` (`requires`, `governed_by`, `publishes`, `consumes`, `implemented_by`, `verified_by`, `contradicts`), and `documents` (via `sync-documents`).
- **Every page declaring `"role": "test"` in `mapper-routing` must have at least one incident `verified_by` edge** in `.graph.json` with a nonempty `condition` and distinct source/target `path#anchor` endpoints, and every `patterns/*.md` page must have at least one non-`references` semantic edge.
- **Optional `docs/architecture/tech-debt.md`:** Record only concrete, evidence-backed `missing_guard`, `legacy_coexistence`, `schema_drift`, or `dead_wiring` items (never `TODO`s or items already covered by `contradicts` / empty `verified_by`), using deterministic `<file-stem>:<slug>` IDs and preserving `Status: accepted` rows across re-maps.

---

## 4. 5-Step Reconciliation Loop

1. **Triage inventory & map candidates:** Review `candidates --ledger <tmp> --summary`. Expand `inventory` for in-scope families/dirs/extensions; batch-dismiss out-of-scope, passive asset/data/fixture directories, or passive families (`dismiss --prefix ... --reason "..."`).
2. **Sync & validate:** Run `sync-documents <docs>` and `validate <docs> --source <src> [--facts <tmp>/facts.json] [--require-patterns]` until exit code `0`.
3. **Ingest into ledger:** Run `ingest --ledger <tmp> --docs <docs>` (or `--draft` before `.graph.json` is complete) to sync `mapper-routing` evidence and open claims without wiping unchanged verifications.
4. **Independent review & batched fresh-reader pass:**
   - A reviewer other than the page owner checks prose against cited source/tests and runs `verify` (or `reopen` on gaps).
   - After coverage is clean, run **one batched fresh-reader pass** (source-excluded) across all `domains/` pages and boundary types: sample >=1 non-test `sources[]` file per `domains/` page and verify the reader can answer its exact owned state, guard order, error literals, and mutations **without opening the source file** (plus write+sibling contrast, scoped query, test assertion/boundary, config/build override, async/concurrency handoff, and `patterns/` wiring/traps). When `flows.md` / `use-cases/` exist, also include a non-technical PO/QA check verifying each flow/use-case explains who triggers it, why, what the user/support sees on failure, and how split steps connect end-to-end without decoding code identifiers. Consolidate failures, repair together, re-validate, and retry only failed questions.
5. **Close:** Run `status --ledger <tmp> --reader-passed`. Publish **Complete within scope** only when `status` prints `complete`; otherwise pass `--no-reader --limit "<reason>"` and mark **Partial** in `.digest.md`. Delete `<tmp>`.

</project_mapper>
