# Architecture from the outside in

Use the shape below in the reader's language for a focused answer, or US English for repository documentation. Scale it to the system. Use stable section links or the existing catalogs. One fact has one owner. A linked schema, lock table or deployment manifest can carry the long list if the map identifies its scope, consumers and exceptions.

## What the reader gets

1. **Perimeter.** Name the source basis, units, environments and exclusions. Index inbound and outbound contracts by operation and counterpart. For each resource, library or setting link who supplies it, who uses it, when it applies and what breaks or changes without it. Include inactive and unmatched items. State what remains external.
2. **Controls.** Show shared enforcement in execution order, where it applies, exceptions and failure outcomes. Link each entry to its chain. Include outbound identity and data handling.
3. **Decisions and scenarios.** Give each consequential choice a heading in business language. Link the affected contracts and controls. Show the difference between cases by changing the decisive condition. State what the caller sees, what persists and what happens later.
4. **Implementation.** Locate responsibilities, dependency direction, shared components, deployment units, implementation and tests. Give exact routes from the preceding sections. Distinguish observed import patterns from enforced constraints.
5. **Limits.** Name unresolved connections, affected scenarios, missing evidence and how to settle them. Preserve alternative explanations for a symptom until an observation distinguishes them.

A reader should be able to start with a resource name and discover the business risk of changing it, or start with a business promise and find all paths that enforce or contradict it. Link both ways across pages.

## When to record a decision

Ask what a user, operator or other system could observe if a different design were used **under the same business conditions**. Record a decision when a durable choice allocates responsibility or changes trust, compatibility, delivery, consistency, availability, cost, timing or recovery for that goal. A local branch can implement a rule without constituting a separate architectural decision. Keep the rule and its scenarios in the domain page.

Use a short paragraph, with a stable anchor when shared. Explain the actor's need, the constraint or conflict, the chosen boundary or guarantee, its scope and cost, the contrasting scenarios and the evidence. Include alternatives only when documented, or label a counterfactual as an analytical comparison. Keep code details in the linked evidence. Cite the source of acceptance before calling a decision approved. If only implementation is known, label the choice reconstructed and the rationale unknown. Preserve disagreements and superseded decisions that still affect compatibility. Never silently rewrite a historical ADR.

### Example of the distinction

In a hypothetical shop, a customer may cancel until dispatch. That is a business rule. Both the storefront and phone support must honor it. A conditional in the storefront cannot establish that guarantee for phone orders.

**Cancellation and dispatch compete for the same order.** The order service accepts the first valid transition against the stored order version. If dispatch wins, cancellation returns a conflict and no refund is scheduled. If cancellation wins, the warehouse cannot claim the order. A stale operator view must reload. This is a reconstructed choice if transaction and conflict tests are the only evidence. The reason the team chose version checking over locking remains unknown.

A real record would link each entry, identity checks, transaction guard, state owner, refund handoff and competing-writer tests. If only one caller was examined, qualify the scope. If the refund consumer is missing, stop at scheduling.

## Combined publication

For a combined handoff, put the overview and routes in `docs/adr/ARCHITECTURE.md` using the existing frontmatter or this starting point. Keep `adr:architecture`, reference `adr:tests`, update edges for actual linked owners and keep REFERENCES last. Omit feature graph blocks in ADRs. Keep each page within the 10,000-character [size limit](../SKILL.md#total-context-budget). Split shared decisions into linked ADRs when needed. Feature pages own the detailed scenarios, source routes and [knowledge](ONTOLOGY-RULES.md).

```markdown
---
{"doc_type":"adr","domain":"architecture","node_id":"adr:architecture","tags":["architecture"],"edges":[{"relation":"references","target":"adr:tests"}]}
---
# Project architecture

## Perimeter and operating conditions
[Units and contract, resource, dependency and activation routes]

## Shared controls and exceptions
[Entry families, ordered controls and differing outcomes]

## Decisions and affected scenarios
[Business constraints, choices, consequences and evidence status]

## Layers and implementation
[Responsibilities, dependency rules, modules, files and checks]

## Evidence limits
[Open questions and impact, linked to coverage]

## REFERENCES
- [Index](../README.md)
- [Tests](TESTS.md)
```

Preserve existing anchors when updating older layouts. Use the [document template](DOCUMENT-TEMPLATE.md) for complementary pages.
