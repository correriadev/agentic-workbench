# Contract commands

Run the bundled `contract.py` next to this SKILL.md with Python 3.9+.
Pass the absolute `docs/specs/<change_id>` directory as the first argument.
Run `inspect` to obtain `scope_revision`, `qa_revision` and destination digests.
Use the script for contract writes. Pass the original file digest as
`--expect <destination_digest>` or use `--expect absent` for a new file.
Reconcile changed inputs before retrying. For a standalone scope, use
`scope --expect <scope_revision-or-absent>` with Markdown on stdin.
For a standalone scope, declare each acceptance ID and material risk ID on its
own Markdown line or table row, beginning with `A<number>`, `A-<name>` or
`A_<name>`, and `R<number>` respectively.
Existing standalone named IDs remain valid when declared in the scope and
referenced by the contract; use the explicit forms above for new criteria.
With `context.sqlite`, use active acceptance IDs from the rendered revision.
The QA revision hashes the canonical `qa.json.contract`. The destination digest
hashes the entire file. Republish flat legacy QA through `plan` and reconcile
dependent tasks.

Use `qa-plan` with only the proposed normative contract as stdin. The script
writes it under `contract` and preserves `assessments`.
Use `qa-evidence CANDIDATE --obligation QA-ID` to read matching results, excluded
records and unfinished attempts. It reports contract digests and counts.
Set `--limit` to change the number of returned records per category. Inspect
the referenced artifacts before judging the assertions.
Use `qa-check` with a single proposed assessment as stdin. Supply a unique
`id`, `candidate`, `scope_revision`, `qa_revision`, overall `status`, and
`findings` containing one object per obligation. Each finding uses the
obligation ID as `id` and includes `status`, `rationale` and
`evidence_ids` referencing result IDs from tasks.json. For a conclusive finding,
record the values of the relevant observables, including explicit zero counts,
false booleans or empty query results with their assertion and artifact. If a material contract gap prevents acceptance,
include the reason as `contract_gap`. If the contract is unreadable, stale,
or missing, report INCONCLUSIVE with the reason and defer persistence until
there is a valid contract to reference. A valid empty contract requires the
explicit rationale documented in plan.

For a planned implementation, include `documentation_review` in the assessment. Set `candidate`, `scope_revision`, and `qa_revision` to the assessed values. `surfaces` is an array of `{path, owner, status, reason, evidence, content_sha256}`: use `project-mapper` for guides and root README, `orchestrator` for AGENTS/CLAUDE, and `updated` or `already_accurate` with nonempty reason and evidence. Use a null content digest for an explicitly removed surface. In a Git checkout, the final summary reads tracked paths from the index and includes explicitly declared `new_paths` for new delivery guidance. Ignored and undeclared files do not count as distributed. A tracked removed guide remains in the inventory and needs an `updated` disposition with a null digest. Without a Git index, inventory local guidance conservatively. Local state and the specification directory remain excluded. `example_checks` needs `applicable: false` with a reason, or `applicable: true` with `examples` entries containing `path`, exact documented `command`, and the `evidence_id` of a successful result cited by a finding. The result must use that command and candidate. Independently review whether all material examples were selected; the structural gate does not establish semantic accuracy.

For a target-sensitive conclusive result, include `target_observation` on the
result as `{"identity": {"...": "..."}, "source": "resource identity query"}`.
Its identity must equal the planned target. The local JSON artifact must contain
the same `target_observation` and `observed_values`, plus the persisted start ID
as `attempt_id`. Every expected field must be present: PASS requires an exact
match, FAIL requires a demonstrated mismatch, and a missing field or failed
query is INCONCLUSIVE. Read identity and values from the authoritative target,
after any write has committed or been acknowledged. These checks bind claims
to an artifact; the reviewer must still verify the source, adapter and assertions.

Use `candidate --project-root ROOT` before and after each check and in the
assessment. `summary --project-root ROOT --environment-json
'{"T1/check":"observed environment identity"}'` validates current contracts,
candidate, local artifact hashes and caller-confirmed environment identities.
It does not establish the actual environment or prove assertions: the reviewer
must inspect those. Source symlinks cannot be fingerprinted by this adapter.
Artifacts must be local files within the task project; save snapshots of remote
evidence in `.workbench/` with provenance and inspect them before assessment.
Add `--require-pass` to `summary` for a nonzero exit on FAIL or INCONCLUSIVE;
without it, the existing JSON and exit behavior are unchanged. Old contracts
with acceptance coverage gaps remain readable, but cannot yield a PASS summary.
For runtime bindings, relocation, prior identities and portable bundles, use
[Evidence portability](references/evidence-portability.md).
