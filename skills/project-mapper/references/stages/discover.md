# Discover

## Read

Set the scope, revision, available profiles and exclusions. Use a pinned inventory when supplied. Otherwise enumerate the target tree, including hidden build and deployment inputs, nested projects and unavailable boundaries. Use actual evidence for the stack. Keep one set of findings that grows into the map.

## Investigate

### 1. Establish the perimeter

Find each independently built, consumed, deployed or started unit. Trace workspace membership, CI, build recipes, generated sources, packaging, distribution, startup and shutdown. Include tools, workers, libraries, migrations, devices and maintenance paths. Separate the host, a dependency and a test substitute. Name platform, process, trust and ownership boundaries.

For each unit inspect **both sides independently**. Start from specifications, exports, manifests, schemas, registrations and provisioned resources. Then start again from readers, writers, calls, side effects, assertions and operational signals. Compare the sets. A consumer with no local producer, an orphaned resource and an unregistered handler are findings. Search beyond familiar directories and language profiles.

| Family | What to establish |
|---|---|
| Inputs | User actions, screens, links, APIs, callbacks, exported symbols, commands, files, streams, subscriptions, clocks, jobs, startup, interrupts and device signals. Find the actual dispatcher and recipient. |
| Outputs | Responses, error envelopes, exit codes, state mutations, generated artifacts, notifications, messages, callbacks, device effects, telemetry and downstream requests. Follow failures, cancellation and partial results too. |
| State and communication | Database, schema, migration, trigger, transaction, object store, filesystem, queue, topic, stream, cache, lock and external API. Identify readers and writers, authority, keys, consistency, expiry, invalidation, delivery, retry and recovery. |
| Runtime and infrastructure | Processes, images, platform services, devices, networks, endpoints, routing, identities, permissions, volumes, certificates, resource limits, health checks and external operators. Map each requirement to its supplier and consumer. |
| Dependencies | Workspace references, direct and transitive packages, shared libraries, plugins, SDKs, toolchains, native binaries, base images, UI components, assets and build or test tools. Match requested and resolved versions, scope, conditions and usage. Keep lock-only entries distinct. |
| Activation | Build targets, compiler defines, conditional imports, generated bindings, profiles, overlays, configuration, environment variables, secrets by name, remote flags, tenant or device selection. Find the writer, precedence, default, empty/invalid behavior, read time, scope, override and affected branches. |

Record each distinct contract by direction relative to the unit, parties, transport, operation or channel, version, shape, required and optional values, semantics, constraints, error and acknowledgment behavior, activation and evidence. Use the actual schema as the field reference and explain transformations and exceptions. Track outbound calls and their responses. Reconcile producers with consumers by effective address, environment, namespace, version and payload. A shared name never proves delivery.

Follow aliases, wrappers, reexports, dependency injection, reflection, globs and generated registrations. For selectors, enumerate candidates and fallback, then identify what selects each. Check both sides of migrations and mixed-version rollouts. Preserve separate evidence for declared, resolved, built, deployed and observed facts. Reuse exact ranges or selectors for large equivalent sets only when membership is recoverable. Keep an exception list. No need to copy a lockfile.

### 2. Reconstruct cross-cutting behavior

For each boundary, follow the effective chain in order, including upstream gateways, framework defaults, shared code, interceptors and downstream enforcement. Record principal creation, credential validation, user status, tenant and object ownership, roles, permissions, input validation, normalization, quotas and exceptions. Separate authentication, authorization and business eligibility.

Follow context and identity propagation, logging and redaction, error translation, timeouts, caching, transaction scope, idempotency, retries and compensation. At each short circuit, show the returned signal, prior effects and prevented work. Compare direct, background, administrative, anonymous and alternate-version paths. Group identical chains and name every exception. An installed middleware or a passing mocked test does not establish enforcement. Distinguish a verified bypass from missing gateway evidence.

### 3. Recover business decisions

Group by actor, goal and observable responsibility. Find invariants in requirements, ADRs, user-visible messages, domain guards, state transitions, schema constraints, tests and recovery behavior. Include negative cases and effects that no synchronous request explains. Ask which outcomes must remain true when identity, input, state, timing, dependencies or configuration change. Examine combinations where decisions interact, including races, duplicates, replay and rollback.

For each distinct outcome trace starting conditions → ordered decisions → result → durable and deferred effects. Identify the first point of divergence and when each effect commits relative to response or acknowledgment. Include the failure immediately before and after a consequential write. Establish reachability before calling a possible branch a scenario.

Apply the [decision test](../ARCHITECTURE-RULES.md#when-to-record-a-decision). State the business constraint, architectural choice, consequences and confidence in plain language. Keep unknown intent open. A documented rule contradicted by the implementation needs both accounts.

### 4. Locate the implementation and check coverage

Only now summarize the actual layers and dependency direction. Bind contracts, controls and decisions to registration, implementation, state, configuration, build and test locators. Include cross-unit calls, UI wrappers and shared components with their variants, accessibility, localization and consumers where applicable. Identify what tests arrange, replace and assert, including the boundary of any E2E claim.

Reconcile the perimeter against the implementation in reverse. For each unit and profile, can every registered operation, dependency, selector, policy exception and observed effect be located in the map? Can every documented scenario be reached from an entry or independent trigger? Follow unmatched items until explained, excluded with a reason, or recorded with the missing evidence and affected outcome. Track uninspected families separately from inspected families with no findings. Report partial coverage for unresolved areas.

On refresh compare both bases. A changed consumer, alias, dependency version, overlay, shared policy or registration can invalidate a decision while its declaration stays unchanged. Follow dependents in both directions, preserve stable anchors and retire obsolete routes. If the prior basis is unavailable, re-enumerate affected units and disclose the limit.

For an ordinary map, finish here with the [handoff](../../SKILL.md#deliver-a-navigable-map). The remaining steps apply to combined publication.

## Verify decisive findings

Give the verifier the requested scope and pinned inventory and source. Use an
independent context when available. In local mode, start again from those
inputs. Before opening the author's findings or documentation, start from
build or runtime registrars, consuming entrypoints, and the refresh diff as
applicable. Trace both directions. Record confirmed edges and concrete limits
as required outcomes. Brief notes in the owned run can retain inspected roots,
profiles and excluded candidates for resumption.

Keep the outcomes in the returned `plan.json`. Each combined question has
one or more typed `required_relations` with stable IDs unique within the
question. For confirmed behavior, record the exact direction, endpoint
identities and condition. For unavailable evidence, use a specific gap that
names the missing fact and what would settle it.

```json
[
  {"id":"detail-consumer","edge":{"source":"contract:Meetings.ProposalDto","relation":"consumed-by","target":"file:src/Detail.cs","condition":""}},
  {"id":"persisted-types","gap":"Determining the persisted message types requires a snapshot of the deployed inbox."}
]
```

Compare the author's findings with these outcomes and reconcile omissions
before accepting any affected shards. Use the [worker contract](../worker.md)
and [shard acceptance commands](../workflow.md#review-and-publish) with the
absolute graph run path. The accepted shard carries an evidenced claim for
each required edge or the exact gap text in a partial or blocked outcome.
Keep confirmed edges in the plan when an implementation or documentation
omission is found. Reopen pinned evidence before changing a requirement.

## Finish

Assign every inventoried entry to a documented responsibility, a group with an
explanation, or a gap. Account for discovered units, dependencies, components,
contracts, infrastructure, shared policies and capabilities. Use the
[ontology rules](../ONTOLOGY-RULES.md) for consequential claims. Keep detailed
proof and qualifications in the owning documents.
