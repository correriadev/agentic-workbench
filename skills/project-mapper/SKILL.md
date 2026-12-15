---
name: project-mapper
description: Recover a repository's business rules, architecture, contracts, scenario evidence and change impact across environments, dependencies and tests.
---

<project_mapper>

# Project Mapper

Write for an agent entering an unfamiliar repository. Help them predict current behavior, locate the code that decides it and assess which scenarios an edit could break.

Use the tagged sections as recurring actions. Start with coverage, apply the relevant actions as each path crosses boundaries, and reconcile evidence before publication. Keep these tags out of the generated map.

<investigate_cumulatively>

## Investigate cumulatively

Discover material behavior across the requested scope before drafting detailed explanations. The coordinator keeps one ledger for the pinned scope in temporary run memory, or in a temporary file outside the target repository and working map when the runtime lacks a persistent Python session. Never commit or publish it. If memory is lost, rebuild both inventories and recheck the evidence before closing.

Use the bundled [coverage check](coverage_check.py) in one persistent Python session when available. Start with `from coverage_check import Coverage` from the skill directory and `ledger = Coverage()`. In stateless shell runtimes, use `ledger.save(temp_path)` and `Coverage.load(temp_path)` in a temporary scratch path outside the repo and map, then delete the file when the run ends. Otherwise apply the same checks in temporary working memory and disclose manual verification.

Before seeing owner findings, the coordinator inventories the pinned tree by domain and behavior family. Call `ledger.scan_map(docs)` alongside the initial `ledger.inventory(root, rules)` with targeted file globs and patterns for entries, receivers, jobs, writers, reads, tests and activating configuration. Expand `ledger.inventory(root, ...)` for every in-scope `inventory:dir:` and `inventory:family:` candidate rather than dismissing them as assumed covered; `assign()` rejects `inventory:` leads directly. Avoid broad declaration or data-line patterns that repeat the same behavior. Inspect common wiring once and link its evidence to each affected branch. Group leads by shared implementation and check for distinct conditions or effects before assigning or dismissing their individual locations.

Inventory a bounded family at a time using one meaningful match per file where practical. Triage its leads together against the domain inventory, then use `assign_many()` or `dismiss_many()` for locations with the same evidence and rationale. Inspect distinct predicates and outcomes before grouping; do not dismiss a family solely because its name resembles a covered one. Save the ledger before replacing a context or ending a session and reload it for the next pass.

1. **Build the domain inventory from source.** Each owner follows public entries and internal commands forward, then works backward independently from receivers, jobs, state writers, reads, observable outputs and test assertions. Check declarations, configuration and fixtures for missed paths. Cite every assigned material `source:` path in the owning page's prose.
2. **Account for each path in the owning pages.** Include material goals, reads, internal effects and branches changing eligibility, timing, state or downstream work. Use a small table when helpful. Explain each path as follows.
   - **Explained.** Cite the source and give the trigger, decisive condition, result and relevant downstream effect or observation.
   - **Accounted for by another explanation.** Link to its section and explain why the same behavior applies. Explain differences in actor, guard, result or downstream effect separately.
   - **Proven boundary.** Cite the last proven step and the evidence that settles the scoped question there. Explain the consequence and the limits of the conclusion. A missing host binding can explain why a declared route cannot activate.
   - **Pending.** Name the affected conclusion, last established fact and next evidence to inspect. Distinguish available but uninspected evidence from missing or conflicting evidence that prevents an answer.
3. **Reconcile before deepening.** Use a stable domain, goal and branch key. Register owner findings with `ledger.discover("owner", key, owner, location)`. Inspect `ledger.candidates()` and link each material source location with `ledger.assign(location, key, owner)`. This records the independent source finding even when the owner missed it. A location may support several distinct branches. Keep every branch open until both sides have investigated it. For fresh comparisons, keep the scan separate from owners until draft freeze.

On revision, first reopen the owning section, decisive source and graph links. Carry forward supported inputs, guard order, failure branches, observations and exact assertions. Record corrections beside the decision and update affected summaries and graph conditions. Keep current entry points, open questions and next investigations distinct from history in the digest.

Continue until independent checks of the perimeter and internals yield no significant new behavior or a concrete limit intervenes. Apply the completion criteria in the reconciliation phase. Distinguish source-derived findings from observed execution.

</investigate_cumulatively>

<verify_consequences>

## Make each consequence verifiable

Ask what could look successful while the business result is still wrong. Choose the observation that would expose that difference.

Distinguish intent, implementation, tests, observation and inference by build, environment and state. Cite conflicting authorities.

Keep decisive conditions beside claims. Pair each effect with its receiver, guard and completion signal. Give observations separating competing explanations. At a gap state the last proven result, missing fact and affected conclusion.

</verify_consequences>

<map_domains>

## Map domains recursively

Open each capability with the business problem, the initiator’s goal and the observable result that satisfies it. Introduce the terms and guarantees needed to understand that result before explaining implementation. Link callers to the owner that enforces each guarantee.

Treat business and technical responsibilities as domains. When several components represent the same fact, explain what each owns, how updates propagate and how to distinguish expected delay from inconsistent state. Trace meaning, identity, units and visibility across contexts. Recognize state ownership by entities, aggregates, tables, module state, structs, or hardware/peripheral state.

<challenge_handoffs>

### Investigate with independent perspectives

Assign one owner per domain. For multi-module or multi-domain repositories, default to domain-sharded subagents (one investigator per module/domain plus infrastructure/host/ADRs) using the same pinned snapshot and scope so each worker opens every entrypoint, state transition, guard, query/read, build/config switch, and test in its slice without exhausting a single context window. Schedule waves when concurrency is limited; otherwise investigate domains sequentially.

Use the inventory to divide broad domains into bounded capability assignments. Investigate one coherent set of goals and outcomes per assignment, using separate contexts or successive passes. The owner integrates results and checks interactions across modules, interfaces, infrastructure and configuration. Keep one author per section, link shared rules to their owner and flag new responsibilities for the coordinator.

An owner handoff includes finished anchors, unresolved questions with source locations, and the next bounded assignment. The coordinator immediately dispatches that assignment or investigates it locally, and keeps the run active while work is available. Reuse an available owner when a new agent cannot be created; a thread limit alone does not end reconciliation. Carry forward the ledger and completed checks across handoffs instead of rebuilding them.

Use two independent starting points before publication. The coordinator checks coverage from source across the requested scope. A fresh reader checks depth on a sample, starting from the digest. Neither result establishes the other.

Give the reader concrete behavior questions and plausible edits across all applicable modules and boundary types: (1) write rules and sibling contrasts (explicitly noting when a side effect does not apply), (2) scoped query predicates and parameter sources, (3) specific test assertions and boundary/equality gaps, (4) configuration, activation, compile-time, linker, feature-flag, or build-variant overrides, (5) async, client/server, concurrency/ISR, or cross-boundary handoffs through receiver decision and failure windows, and (6) external error mappings or internal-only operations. First, using only the map, have them predict the result, locate the decisive symbol and relevant tests, and name affected callers, scenarios that would change or remain stable, downstream effects and assertion gaps. Then have them open the cited evidence, verify their answers and report what they had to infer or could not locate. Keep the first answer separate from corrections made after reading source.

If independent contexts are unavailable, perform both perspectives locally and disclose self-review. Use the host’s available delegation mechanism without requiring a provider or coordination artifact.

</challenge_handoffs>

</map_domains>

<discover_perimeter>

## Discover the perimeter from the outside in

Match each exposed input to its first result and each output to its possible origins. Use unmatched items to reopen discovery in the owning capability.

Identify built, deployed, embedded and invoked units, clients, workers, libraries and devices. Compare declarations, registrations, generated bindings and actual exposure.

- Trace inputs from APIs, exports, user actions, commands, webhooks, subscriptions, schedules, imports, startup hooks and hardware signals to the first result.
- Independently trace outputs back to all triggers, including background work and database triggers. Include responses, displays, writes, messages, service calls, files, telemetry and device actions.

For each operation give owner, exact address or symbol, direction, protocol, version, headers and encoding. Open each endpoint's request/response DTO or schema alongside its controller/handler (never list bare route + permission alone). Describe request and response as serialized, including envelopes, field names, types, units, formats, requiredness, nulls, defaults, enums, limits, validation, ordering and pagination. Pair success and error codes with bodies or explicit absence (`200`/`204` empty). Show minimal valid and invalid examples where supported. Trace transformations to the recipient. Flag unknown wire details.

</discover_perimeter>

<trace_activation>

## Explain activation and infrastructure

Start with the target build and entry. Identify the first binding that could prevent execution or select a different handler, then trace the selected path.

Trace literal launch keys through normalization to consumers. Explain mismatches. Name each process, dependency, wait and timeout with its actual owner. Trace startup to the first mandatory external operation and what fails before readiness.

For each entry, trace activation through its actual host, router/decorator, import-time hook, DI container, implicit interface/`init()`, feature flag/`build.rs`, linker script/devicetree/`Kconfig`/weak symbol, constructor dependencies and registrations to the invoked handler. Initializing a module does not by itself establish that an entry's dependencies resolve; identify missing or unverified bindings and their scope.

- Match deployments, permissions, networks, storage, schemas, migrations, caches, queues and external services to runtime bindings, including resources without callers. Explain startup dependencies, readiness, shutdown, authoritative state, consistency, expiry, retries, dead letters and recovery after replacement.
- Reconcile manifests, resolved direct and transitive packages, plugins, SDKs, native libraries, generated code, imports and packaged artifacts. Identify versions, framework defaults, build symbols, optional features, platform and device exclusions. Separate build, production and test roles.
- Trace variables, profiles, settings, secret names and flags through providers, precedence, key transformations (including prefix stripping vs nested section keys such as `ConnectionStrings:` vs `__`, `NEXT_PUBLIC_*`/macro inlining, and `Kconfig`/`#ifdef` vs `#if`), defaults and consumers. Compare missing, invalid, disabled, enabled and targeted values at build, startup and runtime. Never expose secrets or assume live values.
- Connect schedulers, health checks, alerts, logs, metrics and traces to rejection, delay, partial completion and duplication.

</trace_activation>

<trace_controls>

## Follow controls in effect order

Walk the same request through successive checks. At each possible stop, identify what has already happened and which later operations cannot run.

Per entry path explain how actors obtain credentials and sessions, required parameters, claims, scopes, roles, ownership, tenant, expiry and renewal. Map authentication, user validation, authorization, normalization and exceptions across transports, environments and internal calls. For scoped reads reproduce the exact predicate alongside each parameter assignment and identity source.

Locate transaction, timeout, retry, idempotency, rate limit, lock/ISR/critical-section and audit boundaries. Explain when each applies and which effects precede or survive it. Trace errors from rule through result mapper and activating middleware.

</trace_controls>

<reconstruct_use_cases>

## Reconstruct use cases

For every material outcome, establish who or what initiates it, where the effective decision is made, which inputs and ordered guards determine it, what changes and who observes the result. Follow any dependency that can change that answer, including activation, authorization, build differences, defaults, identities, timing and persistence precision. Cite decisive source and distinguish tested guarantees from unasserted outcomes.

Once this baseline spans the scope, deepen interactions, competing explanations and edit risks. Prioritize neighboring operations with different guards, shared rules, asynchronous handoffs, identity changes, persistence boundaries and conflicts among code, configuration, schemas and tests.

Compose related operations into sequences where order changes the outcome. If a subject changes, is reassigned, removed, replaced or restored while work is pending, compare the identity captured at initiation with the receiver’s lookup at completion. Explain whether the original subject, the current subject, both or neither are affected and what that means for the initiator. When a receiver selects recipients, compare subjects created before and after selection. Check whether initialization, replay or later updates supply the missing state.

Distinguish goals behind shared operations when their purpose, rules or expected result differs. Include goals completed by a read, calculation or decision without a write. Compare the nearest alternative that changes the outcome even when the response stays the same.

Trace each initiator through dispatch, qualified receiver, decision, write and pending work. Name each event or message. Distinguish message, business, actor and path-parameter identities; give their types, transformations and equality relationships across observations. Distinguish acceptance, scheduling, delivery, execution, commit and business completion. Explain acknowledgment, ordering, interruption, retry and cycle termination.

A locally raised domain event is an output even when no external receiver is established. For consequential transitions, identify the event type and relevant payload fields, including the business subject and its relationship to the initiating input; distinguish the event's own identity. Record when an expected event or receiver is unestablished.

When a transition delegates work, follow the called methods to their internal checks, mutations, events, or deliberate non-effects (never use bare line-range citations like `calls foo() (#L10-L20)`), and explicitly contrast sibling operations when one omits a side effect (e.g., one promotes or notifies while a sibling does not). Reconcile discovered events with the transition: name their types and source-assigned subject fields, or mark the unresolved effect. When a scenario expects that event, compare its independently observed subject to the independently established expected subject; a conflicting subject fails and an unavailable subject is inconclusive.

Expand guards to field comparisons, including missing rows and flags. Spell out which branch handles equality even when outputs coincide. When several conditions can affect the same decision, trace how they combine. Explain which must hold together, which are alternatives, which take precedence or override another, and what happens when none applies. For overlapping conditions, show a concrete combination that exposes the effective outcome and any effects already performed.

Compare same-named states across commands, counters and reads. Replay after success using the new state. Can it succeed again, overwrite history or emit twice? Explain reversal and terminal states. Never infer rejection from a rule name.

<trace_branch_evidence>

### Draft from evidence while it is in view

Before leaving a capability, examine its implementation, readers or receivers and branch-specific tests together. Write evidence once beside the owning decision and link from affected scenarios. Follow dependencies until further detail cannot change the answer or a proven boundary settles it. Keep incomplete traces pending.

- **Find the divergence.** Name the initiator and starting facts. Vary the closest alternative that changes the outcome. Trace both paths to the enforcing symbol and lines. Compare input sources, effective predicates, guard order and skipped checks, including paths that bypass the guard entirely.
- **Follow the consequence.** For writes, identify the subject, initialization, subsequent writers and persisted result. For delegated work, open both producer and receiver. Follow selection and execution to the receiver’s decision, resulting effect and evidence of commit where relevant. Distinguish scheduling from completion.
- **Identify the decisive observation.** Trace reads from transport and caller identity through parameter binding, underlying views, joins and filters to returned meaning. For a query, capture or probe, give the lookup key, returned field, expected value, visibility and relevant precision. Explain which wrong outcomes its filter could hide.
- **Check the assertion.** Open the test and selection helpers. Record the stimulus, actual selected subject and exact comparison, including presence or absence. Cite the assertion itself. Before identifying an unasserted outcome, search for relevant tests independently and state the search boundary. Uninspected tests remain pending.
- **Assess an edit.** Change one condition hypothetically. Follow its callers through persisted state and downstream work. Name scenarios that could change, nearby paths that should stay stable and the assertions that would detect regressions. Distinguish inferred impact from observed behavior.

</trace_branch_evidence>

<document_scenarios>

### Document scenarios and their evidence

Default to source-backed behavior and distinguishing observations. For each material branch, explain the starting facts, divergence, predicted result and what must remain unchanged. Link to the owning evidence. Describe only what varies across related scenarios. Preserve activation, authorization, schema, identity, timing and commit details whenever they affect the answer. Enqueue acknowledgment alone cannot establish a durable update.

Vary one condition at a time, then combine conditions that interact, such as permissions and tenant, build and flag, or timeout and retry. Check omitted, null and empty inputs when binding differs. Consider stale data, races, cancellation and partial failure where they affect predictions.

Derive expected values independently of observed output. Show how a plausible wrong result would differ. For correlated outputs, establish freshness and attribution independently of the field under test. Compare every attributed output, including extras. Distinguish a missing subject from no captured output. Explain when absence is meaningful and separate pending work, failure and completion from timeouts.

**Require a copy-ready procedure only when reproduction is in scope or the procedure is needed to resolve a material uncertainty.** Prefer an existing fixture or procedure and state precisely what it verifies. Document shared setup and reset once.

- Give the working directory, target, grants, actors, seed data and clock controls. Distinguish shipped behavior from privileged setup and substitutes.
- Give the exact invocation, inputs, ID extraction or unique lookup, capture timing, completion check, read and expected comparison. Reject ambiguous matches.
- Give reset or compensation steps after success and interruption. Flag irreversible effects. If blocked, identify the last executable step, missing capability and strongest runnable narrower check. Call only the supported boundary reproducible and state separately what actually ran.

</document_scenarios>

<recover_decisions>

### Recover architectural decisions

Always inventory existing `docs/` and ADR files in the target repository (when present) and compare each recorded choice with the active implementation. Show which scenario would change if the alternative applied.

Explain the business constraint, choice, guarantee, cost and affected scenarios. Identify the exact historical record and current binding for each divergence. Label inferred trade-offs. Never invent motives.

</recover_decisions>

</reconstruct_use_cases>

<trace_backwards>

## Investigate from the inside out

Start independently from a receiver, stored field or assertion. Follow it back to all reachable initiators and compare them with the goals already documented.

Account independently for internal commands, handlers, jobs, events, storage constraints, rules and tests. Trace effects both ways from symbols to affected goals and unaffected variants.

Investigate unbound contracts, unused packages, dormant flags, unmatched producers or consumers and test-only operations. Check reflection, generation, conventions and external callers before inferring absence. Keep unresolved operations with their owner.

Compare queries and writes to actual migration statements, alternate schema definitions, mappings and test setup. Track identity, field names, types, precision, units, clocks and nullability through every handoff and persisted representation. Identify each timestamp's clock source, process and controllability, including system, database, application and test clocks; explain effects on correlation, expiry and reset. Explain truncation, rounding, defaults and visibility delays at the affected observation. Check names and columns even when logs agree. Link each binding, predicate, assignment, handoff and effect to decisive source lines using repository-relative Markdown. Cite both operations for ordering. File links suffice for existence.

</trace_backwards>

<reconcile_tests>

## Read tests as specifications

Search by decision symbol, observable field and effect type separately. For each assertion, ask which incorrect outcome could still pass and narrow the claim accordingly.

Find tests independently from the operation, its guards and its effects, not only from existing map links. Never summarize test classes or suites by count alone (e.g. `FooTests (4)` or `test_calc.py (4)`) and never use bare line-range citations (e.g. `CalculatorTests.cs#L8-L67`) without stating the formula/rule, exact test case/function/method name (including parametrized or table-driven cases), setup literals including clock and prior state, stimulus, and exact asserted output. Reconcile those assertions and their scope with the scenario; a test of one effect does not establish the rest of the journey. Cite setup and assertion lines separately; name the specific field and identity actually asserted. Resolve helpers, including event collection and filtering: distinguish effects accumulated before a call from those it adds. Keep both sides of a threshold and flag untested equality. Never infer inputs from outputs. Explain doubles, end-to-end limits, skips, pipeline selection and observed runs separately. Flag tests without a known production path.

Reproduce the actual assertion operands, including member-access paths and the owner of each compared value, in the prose and any verification relation. Establish a property's meaning from its definition: an event payload's business identifier is not necessarily the event's own identifier.

</reconcile_tests>

<reconciliation>

## Reconciliation phase

1. **Prepare the handoff.** Owners write directly to the map. Share only section anchors, cross-domain payloads and identities, discrepancies and exact evidence locations. Use targeted symbol and line reads. For fresh comparisons, freeze the independent draft before reconciliation and keep prior maps closed through the source check.
2. **Coverage check from source.** The coordinator independently derives the inventory for every in-scope domain from the pinned source and matches each material path to its account in the owning pages. Check the evidence behind each match. A topic heading cannot establish a readback without its query, filter and returned field, an endpoint cannot establish a contract without its serialized request fields and status/response shape, and test coverage cannot be claimed without the actual stimulus and assertion. Distinguish reachable behavior from dormant, test-only or unresolved paths. Follow consequential handoffs through the receiver’s decision and effect, comparing payload, subject identity, selection, timing and resulting state.
3. **Recover prior knowledge in fresh comparisons.** After independently reconciling source and recording what was rediscovered, compare the candidate with previously supported behavior in scope. Recheck omissions and conflicts against the pinned source. Restore supported claims, correct obsolete ones and keep unsettled questions pending.
4. **Depth check from the digest.** Compare the fresh reader’s map-only answer and edit assessment with the cited implementation and assertions. Treat unsupported guesses as gaps. After corrections, retry failed questions with a fresh reader.
5. **Check the draft itself.** Call `ledger.scan_map(docs)` on the working map. Review open questions in all pages, including omissions expressed without obvious gap words. `ledger.candidates()` and status checks refresh text matches. Assign actionable map findings to existing keys to reopen them, registering missing behavior first. Use `ledger.reopen(key, question)` for gaps found by reading. For incidental matches, out-of-scope material or established limits, use `ledger.dismiss(location, reason)` with the specific justification. Removing a sentence cannot close its finding.
6. **Resolve findings throughout these checks.** Use `ledger.pending()` to assign outstanding questions with their owners and source locations (or `ledger.ingest_map(docs)` in sharded runs to sync `mapper-routing` evidence and open claims for independent `verify()`, plus `assign_many()`/`dismiss_many()` for grouped items). Group related items by capability. Reassign available work before deepening supported paths. Record each owner's answer with `ledger.submit(key, kind, "page.md#section", evidence)` using a map-relative anchor and `explained`, `shared` or `boundary`. A submitted answer stays open.
7. **Check each resolution.** A reviewer other than the owner reopens the cited section and decisive source, including relevant tests. Record the comparison with `ledger.verify(key, reviewer, finding)` only after both inventories match and the evidence supports the explanation. On failure or changed dependencies, call `ledger.reopen(key, question)` for affected paths. Repair links, summaries and graph conditions. New locations and revised claims invalidate prior verification.

At each handoff, check `ledger.status(reader=passed)`. Gate `reader=True` on both `validate_map(docs, source)` returning 0 errors and a fresh source-excluded reader passing all sampled questions (or the full pinned benchmark question set when running a benchmark). On `continue`, choose the next unchecked family from the independent inventory, the next actionable group in `ledger.pending()`, or a reader check once source and map findings are reconciled. Dispatch the group to its owner with the exact question and evidence location, or inspect it directly if delegation is unavailable. On return, check the changed section and decisive evidence, update the ledger, and immediately take the next action. Work in bounded groups and reuse checked evidence whose claim and dependencies are unchanged. A fresh comparison freezes the source-reconciled map only after this source loop drains.

Batch reader questions into one pass after the coverage pass and map validation. Consolidate failures by owning capability, repair them together, then retry the failed questions. Earlier exploratory checks may inform the map but do not replace the final reader pass. Do not rerun a successful question unless its supporting explanation or dependencies change.

Publish partial only when a concrete constraint prevents the next decisive check and other available work is exhausted. Record the blocked check and why it cannot proceed before supplying `limit=reason`. An open inventory, an owner handoff, or a passed reader sample leaves the loop active. Discard the ledger when the run ends.

Call the map **complete within scope** only when all three checks hold independently.

- **Coverage.** Both scans ran, all candidates were reviewed and no material work remains pending. The coordinator independently confirms that every in-scope goal and outcome-changing branch is explained directly, through an equivalent explanation or by a proven boundary. The helper surfaces unscanned subtrees (`inventory:dir:`), unscanned naming/basename families (`inventory:family:`), and unscanned file extensions/build files (`inventory:ext:`, `inventory:build:`), but cannot detect non-family singletons inside an already-scanned directory or judge the meaning of an explanation.
- **Behavioral precision.** The evidence establishes each effective decision and its consequence, including what the tests establish and leave open. Consequential handoffs reach the receiver’s decision and resulting effect or a proven stop.
- **Usefulness for changes.** A fresh reader answers all sampled questions across applicable modules and boundary types, locates the edit points and assesses impact from the map, then verifies the answers against cited evidence. If independent review is unavailable or only a subset of applicable boundaries or benchmark questions was tested, pass `reader=False` with `limit=...` and mark the map **partial**.

Mark the map **partial** in the digest if any required check remains incomplete. Name open conclusions and link to the affected sections. A route whose activation was never inspected remains pending. A completed search finding no assertion can settle a question about test coverage without establishing runtime behavior.

For comparative runs, hold scope, snapshot and reader tasks constant. Separate independent draft findings, source reconciliation and prior-map recoveries. Compare goals retained, lost and added and evidence supporting map-only answers and edits. Compare reconstruction only when assessed. Count total and uncached tokens once per call for workers, coordinator and combined execution. Mark unavailable measurements and avoid comparing worker-only totals with whole runs.

</reconciliation>

<publish_map>

## Organize the map by responsibility

Preserve existing docs. Only README.md, .digest.md and .graph.json belong at the map root. Place all new topic pages under these responsibility folders. Adapt names below them and omit empty branches.

```text
docs/
  README.md
  .digest.md
  .graph.json
  architecture/
    boundaries.md
    communication.md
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
      {capability}/
        lifecycle.md
        {use-case}.md
        {policy}.md
```

- **README.md** introduces owners, vocabulary and entry points. Index ambiguous topics locally.
- **Markdown** explains decisions once with their owner, effects, conditions, evidence and gaps. Link from scenarios and operations.
- **Digest** routes symptoms, aliases and contract families to decisive sections. Link open questions to their owning explanations.
- **Graph** connects decisions to triggers, receivers, effects and tests using stable section anchors. Use nodes with id and relative path#anchor, edges with source, target, condition and relation (`requires`, `governed_by`, `publishes`, `consumes`, `implemented_by`, `verified_by`, `contradicts`). Give each `verified_by` edge a distinct target assertion/test anchor (not the same `path#anchor` as source) and a nonempty `condition` stating the asserted behavior and test boundary; capability pages declaring `"role": "test"` in `mapper-routing` require at least one incident `verified_by` edge in `.graph.json`. Split mixed sections into precise anchors instead of implying that one test verifies the whole section. Reserve `references` for navigation. Keep section links in Markdown too.

Before publishing, follow sampled decisions through the prose and graph to affected use cases, consumers and exact assertion sections. Check navigation both ways. Repair missing semantic links supported by evidence. Explain isolated nodes, inventory gaps and grouped coverage. Keep summaries within the evidence and preserve explicit gaps.

<route_sources>

### Route readers from pages to source

Try a concrete reader question from the digest. Lead the destination section with the business answer and decisive conditions. Make mechanics, distinguishing scenarios and exact assertions directly reachable. If unrelated behavior obscures the answer, split the section and link to shared explanations. Follow the route to the decisive symbol and correct any detour to a different operation.

Give each generated topic page a stable `id` such as `accounts:access`. Keep it on rename and retain established section anchors or repair their inbound links. Put one fenced `mapper-routing` JSON object after the page title. Include `id` and `aliases`, using a few names a reader would actually search for. Leave existing target documentation alone.

On capability pages, add only the source routes that answer a real question. Use `sources` entries with a `role` of `entrypoint`, `enforcement`, `writer`, `observer`, or `test`, a repository-relative `path`, and a `locator` naming the decisive symbol or assertion present in that file. Cite each `sources` path inline in the owning page's Markdown prose (with `#Lx-Ly` line ranges where helpful) rather than placing paths only in `mapper-routing`. A file may serve several roles when the locators identify different evidence. Add `related` entries with a target page ID and a short `when` condition if the reader needs another page for a particular task. For example, route to authorization when investigating hosted access and to the domain guard when investigating module behavior. Leave a material unresolved route explicit in the prose.

Assign roles by what the cited symbol does. A writer changes state. Enforcement applies a guard. An observer is a callable query, probe or capture that exposes the output the scenario must compare. Open its implementation and verify the returned field and selection key. Explain filters and conversions that affect interpretation. If no available observer exposes the field, name that gap beside the expected effect.

```mapper-routing
{"id":"accounts:access","aliases":["account access","access denied"],"sources":[{"role":"enforcement","path":"src/access.py","locator":"can_access_account"}],"related":[{"target":"identity:sessions","when":"Checking session validity"}]}
```

This block is an example. Fill metadata from inspected evidence. Keep rules, conditions, and test meaning in their owning prose. Source routes locate evidence and carry no claim of behavior or test execution.

Derive a top-level `documents` array in `.graph.json` from the generated topic pages. Each entry contains the page's `id`, current path relative to the graph, its heading title, `aliases`, and any `related` entries. Keep source routes in the owning page. Sort documents by ID, aliases lexically and related entries by target and `when`. Retain the existing section `nodes` and `edges`. Validate unique IDs, related page IDs, source paths in the target snapshot and section anchors using `validate_map(docs, source)` (or `python skills/project-mapper/coverage_check.py <docs> --source <source>`). An exported map may live outside the source checkout, so resolve document paths from the graph and source routes from the identified target root.

</route_sources>

</publish_map>

</project_mapper>
