# Deep Inspection Checklists

Use these checklists while investigating a domain or infrastructure slice so material behavior is traced from boundary to persistence and tests.

## 1. Perimeter & Serialized Contracts
- Trace inputs from APIs, exports, user actions, commands, webhooks, subscriptions, schedules, imports, startup hooks, and hardware signals to the first result.
- Independently trace outputs back to all triggers, including background jobs and database triggers: responses, displays, writes, messages, service calls, files, telemetry, and device actions.
- For each exposed operation, open its request/response DTO or schema alongside its controller/handler (never list bare route + permission alone). Document address/symbol, direction, protocol, headers, serialized fields, types, units, formats, requiredness, nulls, defaults, enums, limits, validation, ordering, pagination, and paired success/error status codes + bodies (or explicit `200`/`204` empty). Flag unknown wire details.
- When an internal contract, schema, or header package is shared across boundaries (e.g., server + client, host + device), wire `requires` or `governed_by` edges from each consuming boundary in `.graph.json` so `fan_in` reflects real cross-boundary impact.

## 2. Activation, Infrastructure & Controls
- Trace activation from target build and entry through host, router/decorator, import-time hook, DI container, implicit interface/`init()`, feature flag/`build.rs`, linker script/devicetree/`Kconfig`/weak symbol, constructor dependencies, and registrations. Initializing a module does not establish that an entry's dependencies resolve; identify missing or unverified bindings.
- Reconcile manifests, dependencies, build symbols, optional features, platform/device exclusions, and build/production/test roles.
- Trace env vars, profiles, settings, secret names, and flags through providers, precedence, key transformations (prefix stripping vs nested keys like `ConnectionStrings:` vs `__`, `NEXT_PUBLIC_*`/macro inlining, `Kconfig`/`#ifdef` vs `#if`), defaults, and consumers. Never expose secrets or assume live values.
- Walk each request through successive controls in effect order (auth, claims/scopes/roles/ownership/tenant, validation, normalization, transaction, timeout, retry, idempotency, rate limit, lock/ISR/critical-section, audit, error mappers).

## 3. Use Cases, Delegated Callees & Async Handoffs
- Follow every consequential transition through initiator -> dispatch -> qualified receiver -> decision -> write -> pending work. Distinguish acceptance, scheduling, delivery, execution, commit, and completion; explain retries, dead letters, and cycle termination.
- Trace periodic/tick/worker loops, step/clock deltas (`dt`), ordering, and disconnect/teardown cleanup; separate authoritative state from optimistic, cached, or cosmetic state.
- When a transition delegates to another method or helper, follow the callee to its internal checks, mutations, events, or deliberate non-effects (never use bare `calls foo() (#L10-L20)`), and explicitly contrast sibling operations when one omits a side effect.
- Track identity, field names, types, precision, units, clocks (system, DB, app, test), truncation, rounding, defaults, and visibility delays between queries, writes, and migrations/schemas.
- Compare same-named states across commands, counters, and reads; check replay/idempotency after success and reversal/terminal states. Never infer rejection from a rule name.
- Inventory existing `docs/` and ADR files in the target repository (when present) and reconcile each recorded decision against the active implementation.

## 4. Tests as Specifications
- Search tests independently by decision symbol, observable field, and effect type. Never summarize suites by count alone (`FooTests (4)`, `test_calc.py (4)`) or bare line ranges (`Tests.cs#L8-L67`).
- For every tested decision, state the formula/rule, exact test case/function/method name (including parametrized or table-driven cases), setup literals (clock, prior state), stimulus, and exact asserted operand paths.
- Keep both sides of thresholds, flag untested equality, resolve event/outbox collection helpers, and separate doubles, skipped tests (`[Ignore]`/`skip`), and observed runs.

## 5. Reproduction Procedures (Only When Reproduction Is in Scope)
- Document shared setup and reset once: working directory, target, grants, actors, seed data, and clock controls.
- Give exact invocation, inputs, ID lookup, capture timing, completion check, and reset/compensation steps; flag irreversible effects and narrower runnable boundaries.

## 6. Construction Patterns & Wiring Touchpoints (`docs/patterns/`)
- **Archetypes & prevalence:** Extract vertical-slice conventions (write, read, async/worker, or driver/task) across >= 2 independent exemplars (`#Lx-Ly`); label single-module styles as `Scoped Variant (<scope>)` with counts (`1/5 modules`). Distill skeletons <= 25 lines using only real symbols from the cited source.
- **Auto-discovery vs manual wiring:** Identify convention-based scans (`*Repository`, file-based routing, `@receiver`, `Kconfig`/linker sections) vs explicit registrations (DI containers, `CheckMappings`, `AuthorizationChecker`, `Cargo.toml` features, `ArchTests` allowlists) and the exact failure mode if missed.
- **Test harnesses & shared primitives:** Capture reusable test bases, fixture scopes, clock controls + teardown reset, DB cleaners/isolation, async pollers, and shared primitives (`TypedId`, error wrappers) so new features do not reimplement them.
- **Do-Not-Copy Traps:** Actively record observed bugs, copy-paste errors, dead abstractions, or legacy quirks as `Trap | Anti-Pattern | Safe Alternative | Evidence | Regex (when syntactic)` inside the owning pattern file.
- **Tech Debt (`docs/architecture/tech-debt.md`, optional):** Record concrete, evidence-backed `missing_guard`, `legacy_coexistence`, `schema_drift`, or `dead_wiring` items with `<file-stem>:<slug>` IDs and `#Lx-Ly` locators; exclude `TODO`s, style nits, and items already covered by `contradicts` or empty `verified_by`. Preserve `Status: accepted` rows on re-maps.
