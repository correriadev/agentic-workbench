---
name: workbench
description: Route repository preparation, investigation, implementation, and recovery with bounded, target-specific handoffs.
---

# Workbench

Start with the request, exact target, authorized effects, and explicit blocking
obligations. Run `python <this-skill>/cli.py --root <project> --intent <intent>
--request <excerpt>`, adding `--effect`, `--obligation`, and `--evidence-ref`
as needed. Every invocation opens a private temporary run, including read-only
requests. Preserve the returned `run.run_id` and pass `--run-id <id>` in later
processes. Use the same original request; later effects must be a subset of the
original authorization. The CLI records state but does not dispatch agents,
perform project work, or turn a journal claim into a QA verdict.

Record a separate blocking obligation for each requested configuration surface.
At run opening, use `--obligation-targets-json` for destination-sensitive
requirements. Key the object by the original `--obligation` IDs and supply each
exact project, environment, and resource identity with nonsecret expected values
from the request. For example,
`{"QA-MAP":{"identity":{"project":"ledger","environment":"staging","resource":"staging-a"},"expected_values":{"rows":[["config:feature","on"]]}}}`
declares a ConfigMap check. Declare App Settings separately.

Choose one action at a time from the request, observations, obligations, and
permitted effects. A focused tool, direct work, a skill, or delegation can be
appropriate. `eligible_actions` and existing guidance are options, not a required
sequence. Investigations may close with supported findings. Use Project Mapper
offline when its published snapshot answers a relevant question; otherwise
inspect the current sources and project documentation. Suggestions are not
evidence that a command ran or succeeded.

## Run transitions

Use `--run-action view` to read the current sequence and pending obligations.
Send `--run-action dispatch --expect-sequence <n> --run-payload-json <object>`
with a unique `id`, `action`, `cause`, `producer`, and the action's `effects`.
Add the applicable `candidate`, `revision`, and exact `target`. An artifact
run keeps its original target. Pass the top-level `handoff` with the worker's
assignment. It carries the authorized action, pending obligations, scoped
evidence, and recovered attempt references.
The worker starts with this projection and retrieves older details when needed.
Record the worker's result with `--run-action record` and the current
sequence. Its payload has a unique `id`, `action_id`, `producer`, `outcome`
(`observed`, `failed`, or `inconclusive`), `summary`, `evidence_refs`, and
optional `resolves`. Only an observed result with evidence may resolve a pending
obligation. A changed candidate invalidates prior actions, resolutions, and
evidence, including actions that omitted an explicit candidate.
Bounded responses count omitted history and evidence. Retrieve older entries
with `--run-action event` or use `project` for a fresh bounded view. A stale
sequence is rejected. Identical journal result retries keep one record.

`--run-action checkpoint` with `{"path":"<new-absolute-path>"}` and the current
sequence explicitly saves a checkpoint outside the checkout. `restore` opens it
in another process under the same run and request. `close` with `mode`
`investigation` needs resolved obligations and supporting evidence; `local`
needs an observed focused check and reports QA as unassessed. `abandon` closes
without a delivery claim. A normal close removes the temporary run workspace.
If an action fails, preserve the reported run ID, last confirmed action, and
unresolved obligations before choosing what to do next.

## Effects and validated delivery

Before a material external write, use `bind-contract` to match the original
target declarations. Then use `--state-action claim` with `--effect write`, the
official QA Scope CLI, current revisions, candidate, exact target identity,
expected values, and operation correlation. Claim and dispatch both enforce the
original target, values, and bound contract.
The claim commits the run identity and attempt before the effect. Dispatch the
external action with `external: true`, its `attempt_ref` (`change_id` and
`attempt_key`), and the same target and candidate. When `external_dispatch.authorized`
is true, pass `external_dispatch` with the `handoff` for the planned Execute Scope
guarded write. Before that response, the durable attempt advances from `claimed` to
`uncertain` and records `dispatch_authorized`. Authorization is single-use.
Preserve a receipt on its original attempt. For a possibly committed effect,
reconcile the original correlation through the trusted read-only adapter. A
missing operation record or unverifiable correlation is INCONCLUSIVE. QA still
assesses the observation.

Dispatch a read-only reconciliation with `attempt_ref` and its exact target.
`handoff.attempt` carries the original candidate and correlation whether the
journal stayed active or was recovered.

If temporary memory is missing, `--run-id <id> --run-action recover` locates
durable attempts for that run, preserves their correlations and original
authorization, and does not repeat the write. If their candidate bindings
disagree, bind the current contract again before validated closure. A restored
or recovered prior attempt cannot be dispatched again, even when older durable
state still calls it `claimed`; reconcile the original operation. SQLite-owned
contracts cannot authorize this dispatch until durable recovery is implemented.

For validated delivery, `--run-action bind-contract --expect-sequence <n>`
binds `change_id`, current `candidate`, and the official `qa_cli` to the run.
Give each original obligation its own blocking QA obligation. Use `bindings`
when their IDs differ. For target checks, the QA identity and expected values
must match the original declaration. Workbench pins the published QA revision.
Dispatch each decisive read with its exact `target` and original obligation ID
as `cause`. Before reading, publish the QA evidence `started` event with
`handoff.qa_attempt_id` as its `id`. Use the same `attempt_id` in the result
and the observation artifact. QA resolves its `artifact_ref` from the task's
effective `project_path`. Record the artifact path relative to the Workbench
checkout in `evidence_refs`. Closure checks the latest read by dispatch order.
Its attempt, artifact, and hash must match the passing QA finding. A new dispatch
after recovery gets a fresh attempt ID even if it reuses the action ID. Rebind
and reassess after a candidate or QA contract change.

`close` with `mode: "validated"`, the same binding, and observed `environments`
runs QA Scope `summary --require-pass`. Every durable attempt also needs a
current, correlated read-only reconciliation on that candidate. A passing independent
assessment and applicable closure can produce `qa_verdict: "PASS"`; journal
results and reconciliation alone cannot. Reconcile versioned guidance before
final QA where it applies.

Legacy contract paths remain the default. Explicitly authorized preparation,
legacy import, and SQLite activation are available as state actions; inspect
authority before writing a published contract. A selected `--storage sqlite`
does not silently fall back to frozen JSON. Keep the underlying skills usable
independently and retain original target, candidate, and evidence bindings in
each handoff.
