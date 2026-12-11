# Investigation protocol

For a combined map or refresh, start with the
[publication tools](../SKILL.md#publication-tools). Use the shared commands
below for working with plans and shards. The graph-only recipes apply to
standalone investigations.

## JSON export

`python "<mapper>" . export --output map.json` streams the published SQLite tables to a new file inside `.project-mapper/`. It never overwrites an existing file. SQLite remains authoritative; editing the JSON does not change the graph. The export includes snapshot metadata, graph, semantic discoveries, evidence, inventory and coverage. It contains the graph's stored content, including accepted findings; review before sharing.

Add `--dimension NAME` to select matching memberships, all edges incident to those nodes, their endpoints and unresolved candidates, plus supporting evidence. The selection identifies this one-hop scope; inventory, metadata, tasks, coverage and discrepancies remain global. No result for a dimension means the export is rejected. Output is a snapshot; regenerate after changes. JSON-valued SQLite columns are represented as JSON values and other fields retain their SQLite values. The command checks SQLite integrity but does not replay semantic claims against the source; use `verify` separately when needed.

## Multidimensional map

Start with `python "<mapper>" . map --commit HEAD` (or `--worktree`) for the dedicated static source graph. The command inventories the snapshot and publishes `.project-mapper/graph.sqlite` plus its README. For the combined workflow, `--docs-run <working-directory>` starts an agent investigation as described in [Inventory](stages/inventory.md). Managed documentation outputs are outside the combined worktree source fingerprint. Mapper reads source without running target code. `search` returns structural node candidates as well as discoveries, `node KEY` shows evidence and adjacent relationships, and `trace KEY` traverses them. Start with `coverage --summary` and `dimensions --summary` before interpreting missing results.

### Refresh a committed map

After committing changes, run `python "<mapper>" . refresh --commit HEAD`. The command pins the target revision, checks whether the published commit is its ancestor, and reads the changed paths from the Git trees. Git treats moves as a deletion and an addition. If the commit and profile already match, the graph stays in place. A compatible `cache.sqlite` lets the mapper reuse file-local Python, JS/TS and optional C# extraction. It rebinds relationships against the full target inventory, including import and project candidates. A missing cache, changed profile or unprovable ancestry triggers a full extraction from the target commit. Refresh uses local Git objects and inherits the published C# option. Use `map --worktree` to include local edits.

The receipt reports `mode`, `base_revision`, `snapshot.revision`, `changed_paths`, `extracted_files` and `reused_files`. Committed maps retain a single extraction cache for the next refresh. `verify` independently rebuilds the graph rows from the published revision. A failed build before publication leaves the current graph readable.

If there are published semantic questions, refresh creates a run at the target commit and reports `reused_questions` and `pending_questions`. With compatible extraction and identical mapped inputs, it revalidates the reviewed evidence before carrying it forward. If the inputs changed or reuse could not be established, questions reopen for review, with available seeds and static assignments. Earlier accepted answers are available as reference in that run's `prior-review.json`. Resume with `check-plan RUN --summary` and review against the new snapshot. Extend the plan when new code introduces new questions.

### Clean publication artifacts

`map`, `build`, `refresh` and `publish` discard their construction directories. They recover abandoned workspaces whose mapper ownership can be verified under the publication lock. The directory retains the graph, README, lock, any current extraction cache and saved runs for preparation or investigation.

Use `python "<mapper>" . cleanup` to preview additional removals. Use `cleanup --apply` to delete recognized stale workspaces and residual publication attempts, including old static map runs that contain only their generated bookkeeping. The command preserves saved investigations, manual exports and files of uncertain ownership.

The JavaScript/TypeScript profile uses lexical recognition, not an AST or type checker: imports, symbol definitions, configuration properties and tool-like objects are candidates, and a resolved file target does not establish runtime execution. It does not resolve calls or construct a complete MCP-to-service flow; investigate those relationships. The configuration profile covers selected package, MCP, Wrangler and GitHub Actions declarations. The existing Python AST profile is also included. The map does not determine deployed state or store arbitrary configuration values. See the recorded profile and coverage for exact limitations and unhandled inputs. A submodule is a boundary, not an indexed repository.

## C# profile

Install the optional parser into the same Python environment that runs the mapper: `python -m pip install -r "<skill>/scripts/requirements-csharp.txt"`. Then run `python "<mapper>" . map --commit HEAD --csharp` (or `--worktree --csharp`). Exact pinned parser versions are part of the recorded profile and are required again for replay and verification. If they are unavailable, this command fails before creating a run; ordinary maps remain available without the optional packages.

The parser reads C# syntax and project XML without building or executing the target. It indexes type and method declarations, constructor type references, syntactic calls, common HTTP attributes and minimal API declarations, selected dependency-injection registrations, configuration-key candidates, test attributes and project/package references. Project inclusion, type binding, calls, dependency injection, routes, MSBuild conditions, conditional compilation, generated code, reflection and deployed behavior are not resolved. HTTP templates are only literal fragments; compose and validate full routes against source. Coverage stays partial and candidate relations are not runtime claims.

Existing static profiles remain readable and verifiable. A C# map cannot replace an active semantic investigation. To retain reviewed work, create a separate checkout of the exact same snapshot, publish its C# static map, and run `python "<mapper>" <new-checkout> import-run --source-repo <old-checkout> --source-run RUN`. The command verifies both maps and replays the old accepted evidence against the source, checks graph identities and composition, then copies the old plan, decisions and shards into a new target run. It adds assignments for newly found C# nodes and leaves the original run and graph untouched. If the source changes while copying, the command rejects the attempt. `check-plan` and review the entire resulting plan, then publish and verify it normally. Imported evidence remains subject to its original semantic limitations. Inspect other unassigned nodes and extend the plan where needed. Do not delete or overwrite the prior run to bypass the active-map protection.

To add reviewed semantic findings, run `investigate --from-graph` on the same snapshot **after** publishing the multidimensional map. Publication composes the static facts and accepted discoveries; `verify` replays both. An investigation started without `--from-graph` retains its original standalone behavior. The mapper protects an active investigation from replacement by a static-only rebuild on the same snapshot.

## Graph-derived plan

Run `python "<mapper>" . investigate --commit REV --from-graph` using the published map's exact revision (or `--worktree --from-graph` for its unchanged worktree). The mapper checks and replays that graph once, derives `plan.json` from its node IDs and saves `graph-plan.json` as an informational coverage report. Per-unit limits bound the assigned inputs without imposing a repository-wide task limit. Directory-based areas are scheduling buckets, not architectural claims. Nodes can appear in multiple units; unreadable inputs, submodules and nodes without usable source paths remain explicit boundaries or gaps.

For a new graph-derived plan, inspect boundary leads first, then controls and remaining files. The order uses inventory signals, graph memberships and external references. File groups still cover readable paths with no recognized signal. Reconcile declarations against effects before inferring use cases. Flow assignments start at `scope.anchor` and collect bounded leads. Trace beyond those leads through controls, business decisions, immediate and deferred effects and test definitions. Record each unresolved transition with the missing evidence. Apply the [same discovery method](stages/discover.md#investigate) across assignments. Preserve the IDs, questions and accepted decisions of an existing run. Add needed flow questions with an assigned anchor and a concrete boundary. Keep prior partial results until a reviewer accepts new evidence for their gaps.

Use `check-plan RUN --summary` for counts and fingerprint, `check-plan RUN --list --offset 0 --limit 50` for paginated units and progress, and `check-plan RUN --question ID` for one complete assignment. Review all authored questions, including unanswered ones, before confirming the fingerprint; the summary alone does not constitute that review. Group independent units by area or another evidence-based work split and use `worker-prompt RUN ID --also ID2` to dispatch them together. Each unit still owns its own shard and review decision.

The worker begins with `graph-unit RUN ID --summary`, then pages its nodes and edges with `--node-offset`, `--node-limit`, `--edge-offset` and `--limit`, and follows `node`/`trace` plus source reads. Pass the first response's graph fingerprint as `--expect-graph` on subsequent pages; if publication changed the graph, restart pagination from the new generation. A graph fingerprint binds the assignment to the verified graph; unexpected graph changes block the assignment. Publishing accepted results can advance the pin for the same run. Review `graph-plan.json` for unassigned inputs and frontier truncation. The plan and previews are not semantic coverage: complete a unit only to the extent supported by its sources.

## Semantic context

Semantic investigation is part of the default mapping workflow. Group related files and symbols into components and concrete flows rather than generating an ungrounded description for every file. Cover the repository's detected entrypoints, major modules, configurations, integrations, infrastructure and tests, and trace their important cross-boundary connections. Dispatch independent assignments in parallel where available. Publish supported results progressively; explicitly report areas without reviewed context.

For each investigated component or flow, create a discovery with a concise title and summary and content appropriate to the evidence: its role, entrypoints or callers, relevant inputs and outputs, dependencies, conditions, related tests and known gaps. Omit fields that cannot be established. Attach source ranges to the supported content fragments. Add an evidenced `describes` claim from that discovery to each relevant structural node, and explicit claims for verified flow relationships. A single flow discovery can contextualize several nodes, but its role is not automatically the role of each node. For node-specific roles, create a discovery with `content.subject_node` equal to the exact node ID and a nonempty `role`, support both fields with source locators, and link it to that node. Do not claim a component's purpose, test coverage or deployed state from path names or imports alone.

Use `node KEY` for direct context, linked flow discoveries, edge direction, conditions, evidence and known investigation gaps. `context_diagnostics` lists declared subjects without supported linkage. Open the discovery and inspect its defining question or add a cited link. `open DISCOVERY_ID` returns the whole discovery and all support. `field_scope=node` attributes a role to its subject. Shared flow fields remain scoped to their discovery. `check-plan --summary` and `graph-unit --summary` count unconditional node-specific roles. `coverage --summary` reports file citations, direct context links and scoped flow outcomes separately. Earlier plans without a flow scope have no recorded flow assignment counts.

## Orient

Set `<mapper>` to the absolute path of `scripts/project_mapper.py`. Pass the target Git root as its first argument. The initial `investigate` command returns the run ID and paths of the inventory, plan, decisions and shards directory. Before adding questions, use `@` as the reader's question ID.

```text
python "<mapper>" . read-input RUN @ package.json --start 1 --count 30
python "<mapper>" . search-input RUN "dotnet test" --glob "*.ps1" --limit 10
```

Search is case-sensitive and returns locators, skipped unreadable inputs and a truncation flag. Repeat `--glob` to search multiple patterns. Open a match to see its meaning. Consult optional `hints RUN path.py` when an AST would help.

Commit mode reads Git blobs. Worktree mode includes tracked files and eligible untracked files under Git's standard excludes, records deletions and fingerprints bytes. Both modes exclude mapper output and treat links and submodules as boundaries. When worktree bytes change, start a new run.

## Plan and resume

For a combined run, [check its status](../SKILL.md#publication-tools) and
continue with the reported action. For a standalone investigation, inspect
the existing questions, shards and decisions before resuming.

Preserve the initial snapshot identity in `plan.json`. Keep `output_language`
set to `en`. Give each question a stable lowercase slug, seed paths, and
`depends_on` prerequisites when acceptance relies on earlier findings. Use
the smallest set of questions that establishes the requested behavior. For
combined questions, include the typed `required_relations` from
[source verification](stages/discover.md#verify-decisive-findings). This
example is for a standalone question:

```json
{"snapshot":"<identity>","output_language":"en","questions":[{"id":"launch","question":"Which executable does the E2E command invoke?","seeds":["package.json"],"depends_on":[]}]}
```

## Dispatch

Standalone questions can use a `required_relations` list of strings to
describe what must be traced. For combined questions, preflight checks
typed requirements against exact claims or reported gaps. During review
reopen each witness and check the correspondence. Changing a requirement
changes the question fingerprint.

```text
python "<mapper>" . worker-prompt RUN launch
python "<mapper>" . worker-prompt RUN launch --repair "The cited condition includes backend B. Recheck its registration."
```

Pass the returned `prompt` string verbatim to a worker with access to those paths. The [worker contract](worker.md) is the reusable prefix. The command appends the active assignment in deterministic key order and a diagnostic only on repair. Use the same skill version for retries. The same assignment can run locally. A worker returns a pointer and any follow-up lead. A missing shard remains unexamined. For a recoverable failure, retry the same assignment with the specific diagnostic. If the same blocker persists, record the gap and continue the independent questions.

## Review and publish

For a combined run, substitute the returned absolute run path for `RUN`. Use
[source verification](stages/discover.md#verify-decisive-findings) before
accepting the findings. Review and accept a shard for every question, then
follow [candidate preparation and verification](stages/publish.md#prepare-the-candidate).

For operational findings, reopen the producer and consumer under each material entry point. Check whether a deployment claim has evidence beyond a runnable command. Review the entire plan and shard for credential values before acceptance: the database embeds the accepted records. After publication inspect the embedded records and generated files as well as the reader-facing discoveries. Source readers can return raw lines; use credential names and locators in review messages.

```text
python "<mapper>" . check-shard RUN launch
python "<mapper>" . accept RUN launch FINGERPRINT --reviewed-english
python "<mapper>" . check-plan RUN
```

`check-shard` checks the envelope, pointers and source ranges. The supervisor checks the assigned question and shard for English before using `--reviewed-english`. Inspect nested keys and values, relationship conditions, terms and gap messages. Return mixed-language authored material to the worker with an English repair. When translating an authored key or ID, update every JSON Pointer and cross-shard link that refers to it. Preserve exact source identifiers and their original locators. Reopen each decisive range. Ask what would change the answer if a value were absent, an override applied or a different consumer ran. For a field transformation, follow origin, conversion and destination. For a cross-service link, check producer, registration, consumer and transport namespace. Two documents repeating one source count as one basis.

Judge the content against the question. For example, a subtitle discovery might contain `{"missing_translation":"use original","null_translation":"suppress"}` with separate support for each branch. Another node might hold a complete wire contract. Use the content structure that preserves each finding. Group facts under one pointer when the same lines support them all. For keys containing `/` or `~`, encode them as `~1` or `~0` in a JSON Pointer. An array index identifies an element in this revision.

Reserve colon-qualified keys for existing endpoints. Give each discovery one defining shard and an ID independent of its title. Workers can describe the same evidence differently. Compare scope, conditions and consequences before consolidating overlapping findings. Retain separate identities for homonyms. When the manual and implementation differ, preserve both attributed statements and their locators. Identify what would resolve the disagreement. For a scoped absence, inspect the places that could supply an exception.

Use claims for evidenced links between findings, including across shards. `check-shard` can flag a missing local subject link. Publication reconciles all accepted shards and reports any remaining diagnostics. If a `describes`, `explained-by` or `conflicts-with` claim awaits an accepted defining discovery, publication keeps the accepted record, defers the edge and reports the missing ID. Accept the defining shard or review a correction and republish. Other opaque endpoints need an accepted definition at publication. `member-of` indexes the target ID as the group in `dimensions`. Accept prerequisites before dependents and carry unresolved prerequisite gaps forward. Recheck any changed question, shard or prerequisite decision.

Use `conflicts-with` to connect two supported, attributed discoveries whose conclusions disagree in a comparable scope. Cite both accounts and the conditions of the disagreement. From `node` or `coverage`, follow `reviewed_discrepancies` to either account and open it to inspect its original wording, conditions and supporting ranges.

`check-plan` returns the full plan and its fingerprint. The supervisor
reviews every question and authored ID, then passes the fingerprint to
`publish`. After any edit, check the plan again. For a changed snapshot,
review affected findings against the new sources.

For a standalone investigation, use these commands after review. Publication
compiles accepted shards and records open questions in the active graph. A
complete graph for the same snapshot survives a partial retry, including
when the plan changes. `verify` replays the recorded evidence.
`coverage --area QUESTION_ID` reports the outcome and discrepancies.
“Complete” applies to planned questions. Use separate checkouts to retain and
compare published revisions. To upgrade an older map, review its findings and
rebuild from the pinned sources. Verify the rebuilt database and reopen any
English export before delivery.

```text
python "<mapper>" . publish RUN --reviewed-english-plan PLAN_FINGERPRINT
python "<mapper>" . verify
python "<mapper>" . coverage --family investigation
```

## Query a published map

For consumers that cannot invoke Git, put `--offline` between the root and the
query command, for example `python "<mapper>" . --offline search "payment"`.
`coverage`, `dimensions`, `search`, `open`, `node` and `trace` are supported;
run-pinned queries, publication, export and `verify` are not. Each response
includes `graph_identity` with the graph SHA-256, recorded snapshot, status and
profile. Offline checks graph integrity but neither replays evidence nor verifies
that the current working tree matches the snapshot. Compare graph identities
across queries. For a committed graph, obtain the intended full commit hash
from Git or the task context and pass `--expect-revision COMMIT` before the
subcommand. Queries and `verify` reject a different recorded revision or a
worktree graph with this option. `verify` replays the recorded snapshot.
Inspect decisive current files and compare their content IDs when the working
tree may have changed.

From the target Git root, with the same mapper path:

```text
python "<mapper>" . search "missing subtitle translation" --limit 5
python "<mapper>" . search "Onde as legendas ausentes são detectadas?" --terms "missing subtitle translation"
python "<mapper>" . open ID
python "<mapper>" . trace ID --direction both --depth 1 --summary
```

Search by an exact discovery ID, source key, symbol, file basename or file stem
when available. Discovery IDs come first, followed by discoveries linked to
matching source identities through `describes` or `explained-by`. The
lexical index ranks linked discoveries when multiple files share a name and
fills the remaining slots. For a question in natural language,
give distinctive English terms via `--terms` and preserve source identifiers.
This option changes discovery keywords and keeps structural lookup on the
original query. Open a relevant discovery and inspect its source locators.

Use `trace --summary` with a direction, one or more `--type` filters and a
shallow depth. It returns `coverage_frontier_summary` counts by family and
status, with edge evidence, conditions, unresolved candidates, and truncation
flags. Use the full trace or `coverage --area PATH_OR_QUESTION` for gap details.
If the available evidence leaves the question open, search current source or
consult `docs/` for project context. `dimensions` lists evidenced memberships.

## Optional Python baseline

`build --commit REV`, `build --worktree` and `prepare [--agent-review]` remain available for static Python analysis of regular packages, supported imports, direct function calls and root pyproject declarations. Legacy review flags signals. Use `hints` inside an investigation to consult this extractor without replacing the graph. Older schema-compatible SQLite files remain inspectable. Static replay requires the recorded profile and a compatible interpreter.
