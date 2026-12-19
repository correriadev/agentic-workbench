# Output Layout, `mapper-routing`, and `.graph.json` Schema

Preserve existing target documentation. Only `README.md`, `.digest.md`, and `.graph.json` belong at the map root. Place all generated topic pages under these responsibility folders (adapt names below them and omit empty branches):

```text
docs/
  README.md
  .digest.md
  .graph.json
  architecture/
    boundaries.md
    communication.md
    tech-debt.md  (optional; omit if clean)
    decisions/
  contracts/
    inbound/
    outbound/
  infrastructure/
    persistence/
    messaging/
    deployment/
  configuration/
    environments/
    features/
    dependencies/
  cross-cutting/
    identity/
    authorization/
    consistency/
  domains/
    {domain}/
      {capability}.md              # small cohesive capability (<= ~180 prose lines, <= 2 entrypoints)
      {capability}/                # large/multi-surface capability: split by topic, omit empty topics
        overview.md                # (or lifecycle.md) state machine, use cases, orchestration
        rules.md                   # invariants, domain rules, sibling contrasts
        contracts.md               # inbound/outbound DTOs, HTTP/CLI/RPC perimeter
        queries.md                 # read models, SQL/view predicates & schema drift
        events.md                  # domain/integration events published & consumed
        tests.md                   # test specs, setup literals, asserted operands, gaps
  patterns/
    code-patterns.md
    feature-wiring.md
    testing-patterns.md
    data-and-migrations.md  (omit if stateless)
```

## Root Files
- **`README.md`**: Introduces owners, domain vocabulary, and entry points; includes `## Implementation Patterns` linking `docs/patterns/`.
- **`.digest.md`**: Routes symptoms, aliases, contract families, and builder intents (`## Build & Change Routing`, e.g. add endpoint/test/migration -> `patterns/*.md`) to decisive sections; marks `Complete within scope` or `Partial` with linked open questions.

## `mapper-routing` Block
Place one fenced `mapper-routing` JSON block directly after each topic page's H1 title:

```mapper-routing
{"id":"accounts:access","aliases":["account access","access denied"],"sources":[{"role":"enforcement","path":"src/access.py","locator":"can_access_account"}],"related":[{"target":"identity:sessions","when":"Checking session validity"}]}
```

- **`id`**: Unique stable page ID (keep on rename; retain established `#section` anchors).
- **`aliases`**: Sorted list of search terms a reader would actually query.
- **`sources`**: Only routes that answer a real question. `role` is one of `entrypoint`, `enforcement`, `writer`, `observer`, or `test`; `path` is repository-relative (must also be cited inline in the page's Markdown prose); `locator` names a decisive symbol (preferred for whole types/methods), assertion, or complete-block `#Lx-Ly` line range present in `path` (never a truncated read window).
- **`related`**: Target page IDs and a short `when` condition.
- **Domain split/merge & completeness:** Keep `{capability}.md` (or `{capability}/overview.md`) as one file when `<= ~180` prose lines or `<= 2` entrypoints. Split into topic files under `{capability}/` when `> ~200` lines or spanning distinct surfaces (`rules.md`, `contracts.md`, `queries.md`, `events.md`, `tests.md`), omitting empty topics and keeping `>= 15` prose lines and `>= 450` prose chars per non-test domain page when `domains/{domain}/` has `>= 3` pages. Completeness is enforced by `inventory` -> `ingest` -> `candidates == 0`, not fixed filenames.
- **Cross-domain symmetry (`domains/{d1}` <-> `domains/{d2}`):** Caller/consumer owns full dependency prose (DTOs, predicates, failure windows); callee/producer must not duplicate it, and instead records a reciprocal `mapper-routing.related` entry plus a thin `## Downstream Consumers` pointer linking `page#section` and shared contract/event. `validate` enforces reciprocal `related` links across distinct `domains/{domain}/` folders (both for `related` targets and non-`references` `.graph.json` edges).

## `.graph.json` Schema
Write `.graph.json` as compact single-line JSON (no indentation/whitespace) to minimize file size. Use `python3 <skill_dir>/coverage_check.py sync-documents <docs>` to derive and sort `documents` deterministically from `mapper-routing` blocks and compact the file, while maintaining `nodes` and `edges` (shown indented here for readability only):

```json
{
  "nodes": [
    {"id": "accounts:access#rules", "path": "domains/accounts/access/lifecycle.md#rules"},
    {"id": "accounts:access#verification", "path": "domains/accounts/access/lifecycle.md#verification"}
  ],
  "edges": [
    {
      "source": "accounts:access#rules",
      "target": "accounts:access#verification",
      "relation": "verified_by",
      "condition": "test_denied_when_inactive asserts false for inactive accounts"
    }
  ],
  "documents": [
    {
      "id": "accounts:access",
      "path": "domains/accounts/access/lifecycle.md",
      "title": "Account Access",
      "aliases": ["access denied", "account access"],
      "related": [{"target": "identity:sessions", "when": "Checking session validity"}]
    }
  ]
}
```

- **Allowed edge `relation` values:** `requires`, `governed_by`, `publishes`, `consumes`, `implemented_by`, `verified_by`, `contradicts`, `references`, `realized_by`, `enforced_by`, `triggers` (reserve `references` for navigation; `realized_by`/`enforced_by` link Level -1 `scenario:*` `"layer": "business"` nodes from `docs/flows.md` down to Level 0 nodes).
- **`verified_by` rule:** Every page declaring `"role": "test"` in `mapper-routing` requires at least one incident `verified_by` edge with a nonempty `condition` and distinct source/target `path#anchor` endpoints.
- **`patterns/` rules:** When `patterns/` or `domains/` exists (or `--require-patterns` is passed), require `code-patterns.md`, `feature-wiring.md`, and `testing-patterns.md` (plus optional `data-and-migrations.md` or `anti-patterns.md`). Each `patterns/*.md` page must contain `## Do-Not-Copy Traps` as a Markdown table (`| Trap | Anti-Pattern | Safe Alternative | Evidence | Regex (when syntactic) |`, e.g., `UseInMemoryDatabase` or `—` for omissions), >= 1 non-`references` edge in `.graph.json` (`implemented_by`, `requires`, `governed_by`, `verified_by`, `contradicts`), links from `.digest.md` and `README.md`, and fenced code blocks <= 45 lines (distilled <= 25 lines) inside cited sections (`#Lx-Ly` or `sources[].path`).
- Validate with `python3 <skill_dir>/coverage_check.py <docs> --source <source>`.

## Optional `docs/architecture/tech-debt.md`
Omit if no concrete structural/behavioral debt is found. Use `id: "architecture:tech-debt"` in `mapper-routing` (every row must cite a concrete `src/...#Lx-Ly` or symbol locator):

| ID | File / Scope | Category | Severity | Evidence | Safe Rule / Impact | Status |
| --- | --- | --- | --- | --- | --- | --- |
| `billing:no-idempotency` | `src/Billing.cs` | `missing_guard` | `high` | `src/Billing.cs#L40-L55` | Pass `idempotencyKey` on new/modified charge paths | `open` |

- **ID:** deterministic `<file-stem>:<slug>` (shard-safe).
- **File / Scope:** repo-relative file path (e.g., `src/Billing.cs`), not a prose phrase.
- **Category:** `missing_guard` | `legacy_coexistence` | `schema_drift` | `dead_wiring`. Do **not** log `TODO`/`FIXME`s, style nits, or items already represented by `contradicts` edges or empty `verified_by`.
- **Severity:** `high` | `medium` | `low`.
- **Status:** `open` | `accepted` | `resolved`. Preserve `accepted` rows across re-maps so intentional legacy quirks are not re-filed.

## Canonical `patterns/` Skeletons
- **`patterns/code-patterns.md`** (`id: "patterns:code"`): `## Slice Anatomy & Placement`, `## Canonical Archetypes & Distilled Skeletons` (Write, Read, Async/Event, Scoped Variants), `## Error, Validation & State Conventions`, `## Reusable Shared Primitives`, `## Do-Not-Copy Traps`.
- **`patterns/feature-wiring.md`** (`id: "patterns:wiring"`): `## Auto-Discovered vs Explicit Registration Matrix`, `## Touchpoint Checklists` ("When Adding X, Update Y and Z"), `## Silent Failure & Startup-Guard Traps`, `## Do-Not-Copy Traps`.
- **`patterns/testing-patterns.md`** (`id: "patterns:testing"`): `## Test Suites, Boundaries & Runners`, `## Setup, Fixtures, Clocks & Reset Patterns`, `## Assertion & Boundary Conventions`, `## Do-Not-Copy Traps`.
- **`patterns/data-and-migrations.md`** (`id: "patterns:data"`): `## Write vs Read Persistence & Transaction Boundaries`, `## Schema Evolution & Migration Workflow`, `## Mapping, Type & Parity Conventions`, `## Do-Not-Copy Traps`.
