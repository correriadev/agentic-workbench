# Inventory

## Read

Use the exact repository root and requested revision. Start with names, path types, parent directories, and inventory counts. Read existing docs as leads once the scope is enumerated. For a fixed release, select the commit that owns the source. Reconcile the existing documentation against changes in that scope during a refresh.

## Run

Use a uniquely named, empty working directory outside the checkout. Choose a path whose parent already exists. Mapper creates the run directory if needed and records its ownership. Place all drafts, findings, coverage ledgers, staging files and any submodule work directories inside it. `skill_dir`, `repo`, and `run_dir` are absolute paths for this run.

```sh
python -B "$skill_dir/scripts/project_mapper.py" "$repo" map --commit HEAD --docs-run "$run_dir"
python -B "$skill_dir/scripts/project_mapper.py" "$repo" map --worktree --docs-run "$run_dir"
python -B "$skill_dir/scripts/project_mapper.py" "$repo" refresh --commit HEAD --docs-run "$run_dir"
```

Choose one invocation. It returns a pending investigation with an absolute `run` path and an editable `plan` inside `run_dir`. Pass that exact path as `graph_run` to the investigation commands and use the same state root throughout. A refresh uses the prior graph and docs as leads for changed areas. Both invocations keep the candidate inside the run until [approved promotion](publish.md#reconcile-and-finalize). The combined workflow uses no target-language, manifest, or lockfile extraction profiles.

By default the approved source graph goes to `.project-mapper/`. For an
explicitly prepared local state directory, pass `--state-root local` before the subcommand. Verify the checkout identity and report tracked local-state conflicts.

The worktree lists indexed and eligible untracked paths. It keeps managed documentation paths in the documentation inventory and outside the worktree source graph fingerprint. Commit mode pins the resolved Git tree. Count tracked generated and vendored paths when present. Keep pointers, ignored trees, links, and unavailable contents visible in the scope description. For an in-scope submodule with local objects at the pinned revision, create its working directory under the main run directory.

Use `inventory_repo.py "$repo" --worktree --output "$run_dir"` for documentation-only work, including a directory without Git. Directory mode walks the filesystem and records dependency and nested repository boundaries. This route prepares documentation without publishing a new SQLite graph.

| Working file | Use |
|---|---|
| `inventory.jsonl` | All enumerated paths with types, availability, and candidate layer and stack signals. |
| `directories.jsonl` | Directories with descendant-entry counts derived from the same path set. |
| `discovery.json` | Snapshot identity, orientation counts, and candidate metadata paths. |
| `source-inventory.json` | Pinned inventory shared by both outputs. |
| `run-*/` | Source investigation plan, checked shards and supervisor decisions for a combined run. |
| `published-graph.json` | Binding to the staged source graph inside the owned run. |
| `reads/` | Content fingerprints of selected files read against this inventory. |

Open the summary first. Use text search or a JSON reader on the relevant inventory rows and parents. Inspect the metadata paths listed for manual review. Treat matching names and extensions as leads with exact path identities. Retain unclassified rows and reconcile them against unit roots and framework entrypoints during discovery. For a submodule investigated separately, cite its pinned source and document the boundary from the parent map.

Read relevant manifest and lockfile sections as source text. Start with workspace declarations, project references, package manifests, and shared or inherited declarations. List confirmed first-party units and dependencies with the consuming unit, conditions, scope, requested version, available resolved version, and source locator. Keep global lock entries without a verified consumer qualified. Resolve workspace membership from the applicable declarations, aliases, and references. Track findings and unresolved inputs in the working directory. Record opaque values or external metadata as gaps.

Use the snapshot reader for first-party source inspection so a commit inventory can never silently read a different checkout's bytes:

```sh
python -B "$skill_dir/scripts/inventory_repo.py" "$repo" --read path/to/selected-source --output "$run_dir"
```

Use the recorded Git revision or the worktree content hash in decisive locators. For historical pointers, give a commit-qualified path and a pinned permalink where available. Compare mutable source bytes with the recorded basis when validating. Inventory-only pointers and failed reads establish availability gaps. Keep builds, dependency restores, remote fetches, secret stores, and third-party source outside ordinary discovery. Use human-supplied artifacts the scope authorizes and cite precisely what they establish.

## Finish

Confirm enumeration completed, record exclusions and unreadable subtrees, and report gaps when the source view is partial. If the script host is unavailable, apply the same enumeration and source-read contract using local file and Git tools. Keep an explicit ledger and report which checks used manual inspection.
