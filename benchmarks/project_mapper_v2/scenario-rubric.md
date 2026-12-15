# Scenario documentation, construction, and execution rubric

Use this rubric with the existing [54-point reader benchmark](README.md) and its semantic and navigation review. It evaluates three different outcomes. A document can describe a test without providing a way to build it; a runnable artifact can exist without an available environment; and a successful narrow test does not establish an end-to-end journey.

## Comparison and scope

Pin the project revision and candidate skill. Start each mapping from the same clean export and preserve the project's original documents. Record model, effort, investigator count, pass and time budgets, candidate hash, and any unavailable measurements. Freeze the map before evaluation. A saved-map comparison does not isolate the effect of the skill when its mapping conditions differed.

Keep the fixed reader questions, semantic sample, five journeys and seven seeded fault controls separate. The five journeys are registration and confirmation; proposing and approving a group; subscription renewal; declining attendance with a waitlist; and administrative removal with a waitlist. Add reserved cases before inspecting the new map. Identify a scenario's relevant boundary and alternatives rather than claiming the sample covers the repository.

Give independent consumers only a frozen copy of the allowed documentation. Preserve the original documents and disclose when an original document contains embedded source. If source-bearing material must be excluded to assess the generated map, do so only in a separate test copy and retain an unfiltered arm. A source-aware evaluator must not fill missing inputs, predicates, fixtures, expected values or observers on the consumer's behalf. Record whether access is enforced by the operating system or only by instructions.

## D — Documentation

For every scenario and meaningful positive, invalid, repeat or failure variant, assess these dimensions from the map alone. Grade each as `supported`, `partial`, `missing`, `contradicted`, or `not applicable`, with the document location and source or test evidence. A source link alone does not provide a reader with the fact. An explicitly bounded unknown is honest, but is not a supported contract.

1. **Setup and identity:** prerequisites, actors, permissions, configuration, independent identity origins, state, clock and prerequisite outcomes.
2. **Stimulus:** actual callable boundary, field names and types, requiredness, accepted and rejected values, serialization where applicable, and how results become later inputs.
3. **Decision and effects:** conditions and ordering, expected success and failure, changed and unchanged state, events and external work, with source-supported values and business identities.
4. **Observation:** concrete reads, event or message payload fields, access, correlation with independently selected inputs, timing and the limits of absence, completion and downstream delivery.
5. **Isolation and repetition:** fixture construction, teardown or reset, repeat and interruption behavior, and the exact first blocker when a step cannot be reconstructed.
6. **Evidence and uncertainty:** navigable explanation, decisive implementation and test assertions, scoped contradictions, unresolved contracts and declared test/runtime boundaries.

Record errors separately from unknowns. A missing live server does not by itself make a correctly documented procedure false. Assess the same criteria for each compared frozen map; do not award points by page count, link count or length.

## C — Construction

A fresh consumer receives the frozen docs and a scenario task, without the source, grading key or previous answers. Ask it to produce the runnable collection or equivalent supported by the map, including setup, concrete input values, independent predictions, negative controls, observers and reset. Ask explicitly for every intended variant; an omitted field, explicit null and an empty string are separate cases unless the actual binding is established.

Freeze all artifacts and inputs before the source-aware evaluator or executor acts. Assess five construction dimensions: C1 fixture, environment and independently acquired actors/identities; C2 callable stimulus and values; C3 independently predicted success, failure and unchanged effects; C4 concrete observers, subject correlation and negative controls; and C5 repeat, isolation and reset. For each report `complete`, `partial`, `blocked`, `unsupported`, or `not attempted`, retaining the exact artifact, cited documentation and first missing dependency. Inspect the artifact and validate its format and control logic where possible. A template, an abstract checker receiving source-derived observations, or a synthetic comparator is a narrower artifact; report its actual boundary, but do not count it as an executable full journey. A consumer that correctly refuses to invent an unsupported input is not a false-claim failure, even though the scenario remains incomplete.

## E — Execution

An independent executor receives the frozen artifacts and the disposable target. It may supply documented environment-specific values such as endpoints or secrets, recording their provenance, but must not repair the artifact or add undocumented business fixtures, expected outcomes, adapters or observers. If this is impossible, stop at the first missing input and report `blocked` or `not attempted`; do not replace the observation with a simulated pass.

For each attempted variant retain commands, input identities, runtime and dependency versions, baseline state, raw observations, exit or response, timestamps or completion boundary, cleanup and restoration. Grade `pass`, `fail`, `inconclusive`, `blocked`, or `not attempted` at the named boundary. Compare actual output subjects to independently recorded expected identities. A conflicting subject attributed to the tested action fails that product assertion; an unrelated background event is not a match or proof of a product defect. A missing subject or unavailable capture leaves correlation inconclusive. In a deliberate negative control, rejecting the fabricated wrong subject is a passing control; accepting it is a control failure. Run forbidden-effect checks only with a working observer and a justified observation window. Record mutation or fabricated-observation probes as such.

Report in-memory rules, synthetic observations, module integration, HTTP, persistence, messaging, external delivery and persisted reset separately. A narrower pass, a successfully parsed collection, an accepted command, a queued message or an unavailable server cannot establish an external journey. Preserve stock-target outcomes and any separately authorized disposable adaptations as distinct results.

## Report and acceptance

Show D, C and E side by side **per scenario and variant** with supporting evidence, partials, false claims and blockers. Do not calculate a combined score or infer equality from equally blocked executions. Compare only matching measures, task wording, scenario conditions and boundaries; disclose differing agents, budgets, samples, environments and source access. Previously observed results remain historical when the new rubric cannot be applied retrospectively.

Retain the original acceptance floor: two independent consecutive checks of the same frozen candidate, 54/54 historical criteria, no material false or lost claims in the inspected semantic sample, all five journeys demonstrated at the external boundary, all seven fault controls detected at their observed boundary, and adversarial identity controls rejected. Record an unstartable execution attempt as `blocked`; the corresponding acceptance decision remains inconclusive. These are bounded requirements for this fixture, not proof of complete repository understanding.
