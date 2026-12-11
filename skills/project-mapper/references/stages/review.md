# Review the portable handoff

Start from the files the next reader receives. Hide the author's notes, working paths and expected answers. If reviewing alone, state that limitation. Keep the same candidate throughout the check.

## What might the map have missed?

Before reading the narrative, independently enumerate production and maintenance triggers, published interfaces, resource bindings, package inputs, flag suppliers and output writers. Compare identities and profiles against the map in both directions. Check unmatched items and exclusions. A matching number of entries can hide a missing operation and a duplicate. Repeat this check on refresh even if the public interface is unchanged.

For each shared rule, try to find an entry that avoids it. Verify where identity is established and which writes survive rejection or downstream failure. For each decision, identify the business constraint and look for a credible alternative explanation. Require original support for acceptance and rationale. Record contradictions and uncertain attribution.

## Can a reader find the behavior?

Pick the requested goals and the riskiest remaining decisions from [discovery](discover.md). Begin at the repository entry or supplied locator. Follow the index to the owning section. Check that the graph points to the same page and that the section actually exists. For a shared catalog, check the individual entries against the units in the architecture and test guides.

Use two directions for each consequential decision.

- **From intent.** Given this input, identity, starting state and environment, what accepts it? Which configuration wins? Which component acts next? What does the caller see and what changes elsewhere?
- **From observation.** Given only a symptom, event, setting or failing assertion, which paths could cause it? What observation distinguishes them? Change one condition and predict the difference before opening the code.

If both routes land at a module list, the map has failed this task. If the evidence ends at a queue, the reader should know the last confirmed write, the missing binding and where to look next.

## Does the answer hold?

Reopen the pinned registration, decision and effect. Compare them with the answer and the graph's conditions. Check the consuming side of each handoff. Read the test setup and assertion. A stubbed sender proves neither delivery nor downstream state.

For implementation work, locate the change site and affected consumers. For E2E planning, locate the real entry, setup and observable assertion. For production questions, distinguish source defaults from deployed values and name the signal needed to disambiguate them.

## Reconcile and finish

Fix misleading routes in the index or owning page. Reopen [discovery](discover.md#verify-decisive-findings) for disputed claims. Restage changed source findings and regenerate affected graph inputs. Replay failed lookups from their original starting points.

In `docs/COVERAGE.md`, summarize boundary coverage, decisions, goals and variants checked, the review mode and remaining limits. Keep file counts separate. An unresolved deployment value can still support a useful navigation answer. It cannot establish a deployed outcome. Hold publication if required behavior is contradicted, missing or unreachable. Finish with the [publication checks](publish.md#reconcile-and-finalize).
