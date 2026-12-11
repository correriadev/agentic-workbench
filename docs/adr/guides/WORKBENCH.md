---
doc_type: adr
domain: workbench
stack: [python, sqlite, git]
node_id: "adr:workbench"
tags: [workbench, routing, evidence, recovery]
edges:
  - relation: references
    target: "adr:architecture"
  - relation: references
    target: "adr:tests"
updated: 2026-12-09
---
# Workbench Guide

Use one entry to prepare, investigate, implement, or resume a repository task.
The CLI opens shared run memory and returns the task context. The agent chooses
the next action from the authorized effects, active obligations, and evidence.
A read-only investigation ends with supported findings.

## START FROM DISTRIBUTED FILES

From the repository root, open a read-only run and inspect representative paths.

```bash
python skills/workbench/cli.py --root . --intent prepare --request "Inspect repository patterns" --effect read
```

The output names existing documents, code, tests, and suggested commands. It also
returns `run.run_id` and `run.sequence`. The private run journal lives in temporary
storage outside the checkout. Inspect a suggestion before running it. For a literal source query, use `--intent
investigate --query <term> --effect read`. Select an exact artifact with
`--target-kind artifact --target <absolute-path>` when artifact investigation
is needed. The CLI returns the SHA-256 digest and an `inspect-artifact`
step with `needs_more_evidence`. Supply the exact target and permitted effects
in every handoff. A digest identifies the file and establishes no behavior.

Use the published Project Mapper graph in `--offline` mode when it answers the
question. Otherwise follow [the documentation index](../../README.md) and
inspect current source and tests. A search result is a lead, not proof of runtime
behavior. Keep New Scope, Execute Scope, QA Scope, and review skills available
independently.

## CONTINUE A RUN

Use the same `--root`, original `--request`, and `--run-id` to read an active
execution in a fresh process. Replace `RUN_ID` with the value from the first call.

```bash
python skills/workbench/cli.py --root . --intent prepare --request "Inspect repository patterns" --effect read --run-id RUN_ID --run-action view
```

Use `run.sequence` with `--expect-sequence` to submit changes. Pass `handoff`
from `dispatch` to the worker. It carries the action target, candidate, worker
effects, pending obligations, and evidence references. Artifact runs retain
the original target. The coordinator records the result using the same `run_id`.

Use `event` to retrieve entries omitted from bounded responses. Checkpoints
stay outside the checkout. Normal closure removes the temporary journal.

## LOCAL STATE AND RECOVERY

Legacy paths remain the default. An explicitly authorized preparation can create
`.project-agent/`, append its ignore rule, and bind state to the checkout and Git
worktree identity. Its `map/` is rebuildable; `work/` contains durable checkpoints;
`evidence/` holds local artifacts. Do not copy this directory to another checkout.
The mapper's `--state-root local` selects the prepared map; its default remains
`.project-mapper/`. A tracked conflict is reported rather than removed.

Bind the original target and values before claiming an external write. Claim
and dispatch check this binding against the live QA contract. The first dispatch
consumes the durable claim. Pass `external_dispatch` alongside `handoff`.
When the journal is unavailable, `--run-action recover` restores the run from
its durable attempts. Preserve the original receipt and read the same resource
through the trusted adapter. Require the provider's operation record for a
causal claim. A changed writer, wrong target, missing field, or missing
correlation leaves recovery inconclusive. A read-only dispatch with
`attempt_ref` carries the original candidate, target, and correlation in
`handoff.attempt`. Recovery and checkpoints cannot renew write authorization.

Imported legacy contracts remain authoritative until an explicit transfer. The
transfer requires matching replicas and a fresh QA PASS for the target candidate
and observed environment. Historical candidates and source files are retained;
legacy readers still work. Local state needs an explicit export for relocation.

To use SQLite as the authoritative contract store in one checkout, run the
Workbench state actions `prepare-state`, `import-legacy`, and `activate-sqlite`
in that order with `--effect write`. The import and activation payloads identify
the change; activation also supplies the logical revisions returned by import.
Use `inspect-change` to inspect ownership. Pass `--storage sqlite` to Workbench
plan routing, Execute Scope, QA Scope, and guarded writes. The old JSON files are
left untouched, and legacy contract commands are refused while SQLite owns the
change. Scope projection can read SQLite with the same option; scope graph edits,
portable evidence and durable dispatch recovery are not yet supported in this
mode. File-based contracts use `sha256:v4:` candidates and the
`.workbench/` directory for local evidence and guard markers. SQLite
candidates use `sha256:v5:`. Earlier identities and bundles remain
historical. Reconcile outstanding writes before issuing new attempts,
then run fresh candidate-bound checks and assessment.

## DOCUMENTATION AND FINAL QA

Inventory tracked guides and scoped agent instructions, including old and new
names. Include new delivery paths explicitly. Route guides to Project Mapper and
agent instructions to the orchestrator; preserve human guidance. Record each
surface as updated, already accurate with evidence, or unresolved. Rebuild the
relevant indexes when their inputs change.

Open destination-sensitive runs with `--obligation-targets-json` keyed by the
original obligation IDs. Declare each resource identity and its expected values.
`bind-contract` requires a distinct QA blocker with those exact requirements.
An older run can recover its durable attempts. Validated delivery for a target
requires the original declaration.

For each target read, dispatch with its identity as `target` and the original
obligation ID as `cause`. Before reading, use `handoff.qa_attempt_id` as the
QA `started.id`. Put that ID in the result and artifact as `attempt_id`. QA
resolves the artifact from the task's effective `project_path`. Record its
checkout-relative path in Workbench `evidence_refs`. Closure runs QA
`summary --require-pass` on the final candidate and pinned revision. The
finding must match the attempt and artifact of the latest dispatched read.
A new dispatch after recovery gets a fresh attempt ID even if it reuses the action ID.
Rebind and reassess when the candidate or contract changes.

QA checks applicable documentation against the final candidate, including
evidence for documented examples. Independent review assesses semantic accuracy.
A focused local change can close with an observed check and unassessed QA.

## PILOT

`benchmarks/workbench_evolut/pilot.py prepare --output <new-temp-directory>`
creates matched disposable checkouts and prompts for five cases. Use fresh
independent sessions for the manual and Workbench arms, retain their traces, and
run the evaluator on the resulting files. Configure a trusted host through
`WORKBENCH_PILOT_HOST_JSON` for `compare --fresh-checkouts`; without a host the
result is INCONCLUSIVE. The evaluator requires a completed command trace showing
the case-specific Workbench intents and their output for that arm, and no entry
invocation in the manual arm; missing evidence makes the route comparison
INCONCLUSIVE. A trace shows the entry and output, not that every later decision
used them. Missing
usage or cost is unknown, never zero. A single
pass does not establish a speedup; wrong-target writes or duplicate effects block
the affected route.

## SHARED RUN MEMORY PILOT

Compare an explicit handoff with the `handoff` object returned by the normal
`dispatch` command. Open the Workbench run in both arms. Use the same producer
facts and the same independent readback in fresh verifier sessions. Reverse
the arm order in a second pair to expose cache and timing variation. Record
total, cached, and uncached input tokens, output tokens, and elapsed time for
each verifier. Time coordinator recovery and dispatch separately.

Use the wrong-target and interruption fixtures in
`tests/test_workbench_orchestration_journey.py`. After the adapter commits and
exits before its receipt, remove the temporary journal and recover the same
run before dispatching the verifier. Check the resource identities and operation
count from fresh reads and confirm that each verifier receives its context at
dispatch. The wrong-target case requires rejection when App Settings and
ConfigMap exist only on the sibling. The interruption case requires one
committed operation on the authorized resource and zero on the sibling.

### Earlier lookup pilot

The earlier benchmark sends a query or checkpoint to the verifier and measures
the extra lookup. It uses disposable SQLite resources and fresh sessions.

Set `WORKBENCH_PILOT_HOST_JSON` to the JSON command array for a trusted host that
launches a fresh session per call. The host reads the prompt from standard input
and emits a JSON object with the session ID, model, settings, usage when
available, and the command trace. From the repository root, run the comparison
in a new directory outside the checkout, then audit that same directory.

The example below uses the bundled adapter and an authenticated `codex` CLI.

```bash
export WORKBENCH_PILOT_HOST_JSON="$(python - <<'PY'
import json
from pathlib import Path
import sys

host = Path('benchmarks/workbench_run_memory/codex_host.py').resolve()
print(json.dumps([sys.executable, '-B', str(host)]))
PY
)"
pilot_output="$(mktemp -d)/run-memory"
python -B benchmarks/workbench_run_memory/pilot.py compare --output "$pilot_output"
python -B benchmarks/workbench_run_memory/pilot.py audit --run "$pilot_output"
```

Retain the report, trace, and fixtures together for replay of the audit. The report
shows safety outcomes and measured token use per accepted trial. It treats
unavailable usage as unknown.

## REFERENCES

- [**ARCHITECTURE.md**](../ARCHITECTURE.md): Component boundaries and contracts.
- [**TESTS.md**](../TESTS.md): Verification commands and evidence limits.
