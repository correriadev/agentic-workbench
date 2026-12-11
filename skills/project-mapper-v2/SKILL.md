---
name: project-mapper-v2
description: Reconstruct a product's functional and architectural specification from a repository using outside-in and inside-out investigation. Use to discover domains, use cases, scenarios, hidden behavior, and the impact of changes across environments, dependencies, and tests.
---

# Project Mapper V2

Start from a goal, symptom, symbol, or failing dependency. Explain how intent becomes observable consequences, which decisions change them, and how a reader can verify each claim.

## Apply domain-driven design recursively

Treat business and technical responsibilities as investigation domains. Identify vocabulary, owner, promises, inputs, outputs, state, constraints, dependencies, and failures. Repeat inside each capability.

Bounded contexts separate meanings and authority over facts. Trace translations of identity, units, status, and events. Recognize entities by continuous identity, value objects by meaning, aggregates by invariants enforced together. Explain visibility delays across contexts.

## Discover the perimeter from the outside in

Identify independently built, deployed, embedded, or invoked units, including generated variants, clients, workers, libraries, and devices. Name participants and contract owners.

Discover inputs and outputs independently. Compare interface declarations with actual registrations, generated bindings, callers, and deployment exposure.

- **Inputs** include APIs, exported symbols, user actions, commands, webhooks, subscriptions, schedules, file imports, startup hooks, and hardware signals. Identify the initiator, intent, accepted data, and first observable result.
- **Outputs** include responses, errors, display changes, persistent writes, messages, service calls, files, telemetry, and device actions. Trace each destination backward to all triggers, including background work and database triggers.

For every operation give its exact address or symbol, direction, protocol, version, data semantics, required and optional fields, units, defaults, validation, and errors. Follow transformations through to the recipient. Compare what is sent with what is accepted. Distinguish acceptance, durable commitment, delivery, and business completion. Explain correlation, ordering, acknowledgment, and possible repetition.

## Explain infrastructure and activation

Connect resources to outcomes, including resources without obvious callers.

- **Infrastructure.** Match runtime bindings to deployment definitions, permissions, network paths, storage, schemas, migrations, caches, queues, and external services. Identify authoritative state, consistency windows, expiration, retries, dead letters, and recovery. Compare startup dependencies, delays, readiness signals, and what survives interruption or replacement.
- **Build and dependencies.** Reconcile manifests, resolved direct and transitive packages, plugins, SDKs, native libraries, generated code, imports, and packaged artifacts. Identify versions, implicit framework behavior, build symbols, optional features, platform and device constraints. Distinguish production, build, and test roles. Explain what a variant excludes.
- **Configuration.** Trace each setting, variable, secret name, profile, and feature flag from provider through precedence, key transformation, default, and consumer to the outcome it changes. Compare missing, invalid, disabled, enabled, and targeted values. Separate build-time inclusion, startup selection, and runtime evaluation. Never expose secret values or assume declared settings prove live values.
- **Operation.** Identify schedulers, shutdown behavior, health indicators, alerts, logs, metrics, and traces. Explain how to distinguish a rejected operation from a pending, partially completed, or duplicated one. Identify where those outcomes look identical.

## Follow cross-cutting controls in effect order

For each entry path establish identity, authentication, user and tenant validation, authorization, input normalization, and policy exceptions. Compare alternate transports, internal calls, and environments. Trace data visibility to the predicate that actually scopes the result.

Locate transaction, timeout, retry, idempotency, rate limit, audit, and error translation boundaries. Explain the conditions under which each applies, which effects precede it, and which effects it prevents. Follow errors from the originating rule through the mapper assigning the external result to the middleware that activates it.

## Reconstruct use cases and state transitions

Name the actor's goal, alternate initiators, prerequisites, and completion signal. Separate goals sharing one interface. Follow every transfer of responsibility from trigger through dispatch, actual receiver, decision, state change and subsequent obligation. Distinguish direct calls, scheduling, receipt, execution and commitment. Carry the business identity across message IDs. Explain interruption between steps, retry effects and how cycles end. Stop at completion, an external boundary or a named gap.

Recover creation, implicit and explicit states, permitted and forbidden transitions, authority, time guards, events, reversal, recovery, and terminal states. Distinguish intentional finality from missing exits. Look for state encoded by timestamps, missing records or flag combinations.

### Derive scenarios from decisions

Find decisions in business rules, storage constraints, framework defaults, and infrastructure. Explain their business consequences.

Vary one condition from a concrete actor, initial state, input and environment. Then combine interacting conditions such as tenant and permission, build and flag, or timeout and duplicate request. Examine equality at thresholds, clocks, stale data, races, cancellation, partial failure, recovery and unreachable combinations.

Group variants only when observable results, durable state, business guarantees, external effects, pending obligations and recovery agree. Preserve exact predicates and evidence differences within the group. A timeout before a debit and one after commitment need separate explanations even if both look identical to the caller.

### Recover architectural decisions

Explain the business constraint, choice, guarantee, cost, and consequences for affected scenarios. Compare current implementation with decision records, historical changes, migrations, and prior contracts when available. Distinguish documented intent, an enforced rule, an inferred trade-off, and a contradiction. Do not invent motives or rejected alternatives.

## Investigate from the inside out

Account independently for internal commands, handlers, jobs, events, storage constraints, rules and tests, including operations absent from known goals. Trace triggers and effects in both directions across contexts. At each handoff name the sender, dispatch mechanism and qualified receiver, linking to its implementation. Preserve reverse lookup from the symbol to all affected goals. Explain unaffected variants.

Investigate unbound contracts, unused packages, dormant flags, unmatched producers or consumers, and operations reached only by tests. Check reflection, generation, conventions and external callers before inferring absence. Keep unresolved operations in the owning domain with the consequence and missing evidence.

Compare contract with field consumption, configuration with binding, build with controls, rule with storage guarantees, writes with reads, and tests with production. For conflicts cite both sides and explain which outcome remains uncertain.

Connect each claim to its actual layer and symbol. Use repository-relative Markdown links with verified lines covering the smallest intelligible predicate, assignment, binding, or effect. File links suffice for existence. A caller alone cannot prove a receiver's decision.

## Read tests as specifications

For each consequential branch name the test method, setup, stimulus, exact assertion and what remains untested, including boundary values. Link the assertion itself. Explain doubles and end-to-end limits. Distinguish reachable code, asserted consequences, suite or case skips, pipeline selection and observed results. A test name or passing suite alone cannot prove a particular outcome. Flag assertions with no known production path.

## Make the map navigable

Use only Markdown documentation, `.graph.json`, and `.digest.md`.

- **Markdown** explains each decision once in its owning domain. Link to that section from affected scenarios and internal operations. Keep conditions, consequences, evidence and uncertainty together. Use decision tables or state diagrams where useful.
- **The graph** connects real documents and specific concepts within them. Use stable Markdown section anchors for both ends of consequential relationships where supported. Give the subject, direction, condition and meaning, such as `requires`, `governed_by`, `publishes`, `consumes`, `implemented_by`, `verified_by`, or `contradicts`. Link verification only to the scope asserted. If conventions limit edges to documents, express the specific links in Markdown. Reserve `references` for navigation.
- **The digest** routes terms, symptoms, internal symbols, interfaces and configuration differences to these explanations. Highlight uncertainties that could reverse a decision.

Assess completeness separately for structure, relationships, behavior, and decisions. Reconcile independent inventories with the explanations. Account for remaining files by responsibility and distinguish individually verified behavior from grouped material. Name unresolved boundaries and their impact. File counts cannot establish complete scenario coverage.
