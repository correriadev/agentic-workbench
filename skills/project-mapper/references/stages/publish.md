# Publish

## Read

Open the affected pages and saved findings, including human changes. Use the [architecture](../ARCHITECTURE-RULES.md), [tests](../TESTS-RULES.md), [index](../README-RULES.md), [document template](../DOCUMENT-TEMPLATE.md), and [ontology](../ONTOLOGY-RULES.md) references as applicable. Check links and stable IDs before moving sections.

## Document contract

Lead with the [perimeter](discover.md#investigate), then controls, decisions, scenarios and implementation. Index contracts, dependencies, flags and outcomes. Reuse shared conditions and link exceptions.

Keep `docs/README.md`, `.digest.md`, `.graph.json`, `COVERAGE.md`, `adr/ARCHITECTURE.md` and `adr/TESTS.md` in a combined handoff. Link each feature under `docs/feature/` through the root or domain index. Give each item one owner and use stable catalog anchors such as `<a id="module-id"></a>`.

Use the [document template](../DOCUMENT-TEMPLATE.md) for frontmatter and feature
graph fields. Keep stable document and claim IDs, relative source paths,
and `REFERENCES` last. Feature routes use `read: must | optional` and
reject an optional route if its `when` is missing or exceeds 300 characters.
A target cannot be both must and optional. Put the full
evidence in its owning feature and use the compact graph for routing.
Keep global edges in `{source,target,relation}` form. Preserve
`related_docs.must_read`, `related_docs.optional` and sorted
`related_projects` entries with verified `key` and `relation`. Use
`depends_on` for a capability this project consumes and `provides_to` for
one it supplies. Keep JSON payloads on one physical line.

Keep generated or updated Markdown within 10,000 characters including
frontmatter, fences, graph and prose. Split large pages by responsibility.
Load one relevant area and its decisive sources at a time.

Preserve human guidance in root `README.md`, `AGENTS.md` and `CLAUDE.md`. Route open questions to `docs/README.md`, the digest and the graph. Honor exact locators first. Readers need only Markdown, JSON and the referenced sources.

Keep the digest below 60 lines and within 3,000 characters. Summarize architecture, verification, important scope limits and routing from current evidence. Use relative plain-text paths. List the two baseline ADRs and direct digital readers to `docs/.graph.json` for the complete document index. Include a pointer to coverage when unresolved scope affects orientation. Refresh the digest when those inputs change.

In `docs/COVERAGE.md`, record the exact source commit or the source fingerprint in `discovery.json` at `snapshot.basis.identity` for a worktree or directory. Record the enumeration policy and coverage by unit, profile and boundary family. Distinguish confirmed, inactive, unmatched and unexamined items. Keep counts for paths separate from documented capabilities. Describe available contents, scoped artifact or execution observations, and material gaps with a document or source locator. Distinguish missing data from a confirmed inapplicable layer.

For a full map or refresh, record path dispositions in `coverage.json` inside the run directory. Each array entry uses one exact `path` or inventoried `directory`. A more specific scope takes precedence. Set `status` to `documented`, `grouped`, or `gap`. Set `document` to a project-relative documentation path with its section anchor when applicable. Include `reason` for groups, directory scopes, and gaps. The raw ledger stays private to the run.

```json
[{"directory":"src/billing","status":"grouped","document":"docs/feature/billing.md#implementation-and-verification","reason":"Files implement the billing flow routed from this section."},{"path":"src/billing/remote.cfg","status":"gap","document":"docs/COVERAGE.md#billing","reason":"The deployed provider supplies the effective value."}]
```

## Prepare the candidate

Stay within the requested documentation scope. For an isolated editorial change, preserve unaffected files and refresh the graph or navigation only when those inputs changed. For a full map, author against a stable source basis. Keep the original content of edited documents in the run directory while drafting. Reopen their saved versions before applying the diff and merge any intervening human changes. Replace working-file references in the official handoff with durable source locators, gap statements, or other references that survive cleanup.

For a combined map or refresh, review the plan after
[source verification](discover.md#verify-decisive-findings) and accept its
shards. Use the reviewed plan fingerprint to stage the SQLite graph. Verify
and query this candidate with the returned investigation path.

```sh
python -B "$skill_dir/scripts/project_mapper.py" "$repo" check-plan "$graph_run" --summary
python -B "$skill_dir/scripts/project_mapper.py" "$repo" publish "$graph_run" --reviewed-english-plan "$plan_fingerprint"
python -B "$skill_dir/scripts/project_mapper.py" "$repo" verify --run "$graph_run"
```

Use `node SELECTOR --run "$graph_run"` or `trace SELECTOR --run "$graph_run"`
to inspect staging. If a repair changes an accepted source finding, update
its shard and repeat staging and verification before approving.

Before doc review, compare the checked decisive assertions with their
projections in the SQLite graph and their owning document sections. Preserve
exact identities, direction, conditions and evidence limits. Reconcile the
confirmed inventory findings with their owning sections or coverage gaps,
including dependencies, components, flags, infrastructure, gateways and
cross-cutting behavior. Record the source verification counts separately from
the reader's outcomes in `docs/COVERAGE.md`.

```sh
python -B "$skill_dir/scripts/generate_docs_graph.py" "$repo/docs" --run-dir "$run_dir"
```

### Record source review

Save `source-review.json` in the owned run directory. Reference every
`(question, id)` in the reviewed plan's `required_relations` once, with the
verifier's actual reading mode and the owning passages on the candidate.

```json
{
  "snapshot": "<source_snapshot.identity>",
  "checks": [{
    "question": "proposal-impact",
    "id": "detail-consumer",
    "mode": "independent",
    "docs": [{"path": "docs/feature/proposals.md", "text": "The detail handler also consumes the Meetings proposal DTO."}]
  }]
}
```

Use `local` when the supervisor checked the code. Supply unique Markdown
passages as exact complete lines in pages reachable from `docs/README.md`.
For a required gap, include its exact text
in an owning passage and explain which tasks it limits. The verifier
compares the actual source meaning with both projections. The CLI requires
the reviewed relation in the accepted shard and candidate SQLite or the
reviewed gap in the accepted shard and handoff. If the candidate omits a
confirmed relation, repair the projection and retain the requirement.

## Reconcile and finalize

Finish the [docs-only review](review.md) and repair any discrepancies.
Reopen decisive sources only when the repair changes what the evidence
supports. Reuse unchanged review rows. Validate the candidate and approve
only the returned `review_candidate_sha256` for the exact bytes reviewed.

```sh
python -B "$skill_dir/scripts/validate_memory.py" "$repo/docs" --run-dir "$run_dir"
python -B "$skill_dir/scripts/validate_memory.py" "$repo/docs" --run-dir "$run_dir" --record-review "$review_candidate_sha256"
python -B "$skill_dir/scripts/validate_memory.py" "$repo/docs" --run-dir "$run_dir" --finalize
```

`generate_docs_graph.py docs --check` compares the current graph without writing. The `--run-dir` option checks source routing against the selected inventory. The validator checks baseline files, navigation, explicit anchors and plain heading fragments, budgets, graph and ontology structure, path dispositions, and source freshness. The reviewer checks that the same route leads to the intended section and resolves any renderer-specific fragments. Check semantic support, release identity, locator accuracy, and evidence gaps before approval.

`--record-review` binds the exact documentation, staged SQLite, and review
bytes. `--finalize` checks that approval again, promotes the SQLite candidate
in the selected state root, and updates its README. Any previous active
graph stays available until promotion. If another run changed the active
graph, start a new refresh from that graph. Missing or stale approval keeps
the working directory for repair. Report delivery after
`working_directory_removed` confirms cleanup.

For an isolated edit, confirm the applicable graph and ontology checks with `python -B` and remove its working directory if one was used. Use the following command for an owned scratch directory after a targeted check, an abandoned run, or an interrupted cleanup:

```sh
python -B "$skill_dir/scripts/inventory_repo.py" "$repo" --discard --output "$run_dir"
```

Use a JSON object between the existing `---` delimiters for new document frontmatter. The authoring scripts use the Python standard library for that form. Preserve legacy YAML frontmatter and use PyYAML if the graph includes it. When the helpers cannot run, verify the same contracts and the supervisor's review decision against the exact published files before removing the dedicated working directory owned by the current run.

If the source or working docs change during publication, reconcile the affected items and produce a fresh graph and index from the latest agreed documents. For historical source views, qualify the evidence by revision and apply documentation only to the requested delivery scope. Report the files and scope delivered, coverage gaps and structural checks actually performed.
