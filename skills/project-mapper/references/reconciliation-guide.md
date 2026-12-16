# Reconciliation & `coverage_check.py` CLI Guide

Use `coverage_check.py` via its CLI subcommands (or Python `Coverage` API in a persistent session) with an external temporary ledger path outside both `--source` and `--docs` (delete the temp file when finished).

## CLI Workflow
1. **Inspect tree & seed inventory:**
   - `python3 <skill_dir>/coverage_check.py tree --source <src> --docs <docs>`
   - `python3 <skill_dir>/coverage_check.py inventory --ledger <tmp> --source <src> --docs <docs> --rule 'src/**/*.py=def |class ' --per-file`
   - Use `--per-file` for bulk/read-model/boilerplate globs so large files produce 1 summary lead instead of hundreds of lines; scan core handlers/tests without `--per-file` when line-level tracking is helpful.
2. **Triage `inventory:` & `map:` candidates:**
   - `python3 <skill_dir>/coverage_check.py candidates --ledger <tmp> --summary`
   - Expand `inventory` for in-scope `inventory:dir:`, `inventory:family:`, `inventory:ext:`, and `inventory:build:` leads; dismiss non-behavioral/out-of-scope families in batches with `dismiss --ledger <tmp> --prefix inventory:family:*Dto --reason "Passive DTOs without behavior"`.
3. **Sync `.graph.json` `documents`, validate, and ingest:**
   - `python3 <skill_dir>/coverage_check.py sync-documents <docs>`
   - `python3 <skill_dir>/coverage_check.py validate <docs> --source <src> [--require-patterns]`
   - `python3 <skill_dir>/coverage_check.py ingest --ledger <tmp> --docs <docs>` (pass `--draft` on intermediate waves before `.graph.json` is finalized).
4. **Independent verification & batched fresh-reader check:**
   - `python3 <skill_dir>/coverage_check.py pending --ledger <tmp>`
   - A reviewer other than the page owner verifies prose against cited source/tests: `verify --ledger <tmp> --key <id> --reviewer <name> --finding "<evidence>"` (or `reopen --ledger <tmp> --key <id> --question "<gap>"`).
   - Run **one batched fresh-reader pass** (source-excluded) across all applicable modules and boundary types: (1) write rules + sibling contrasts, (2) scoped query predicates + parameter sources, (3) test assertions + equality/boundary gaps, (4) config/activation/compile-time/linker/feature-flag overrides, (5) async/client-server/concurrency-ISR handoffs + failure windows, (6) external error mappings or internal-only operations, and (7) new-feature construction (slice skeleton, wiring touchpoints, test harness/assertions, persistence/migration parity, do-not-copy traps).
   - Consolidate any reader failures by capability, repair them together, re-sync/re-validate, and retry only failed questions.
5. **Close:**
   - `python3 <skill_dir>/coverage_check.py status --ledger <tmp> --reader-passed` (must print `complete`; otherwise pass `--no-reader --limit "<reason>"` and mark the map **Partial** in `.digest.md`).
   - Delete `<tmp>`.

## Dispositions & Manual Fallback
- **Explained / Shared / Boundary / Pending:** Cite decisive source (`Explained`), link equivalent behavior (`Shared`), cite the last proven step and limit (`Boundary`), or name the missing evidence (`Pending`).
- If manual Python API is used instead of CLI: `Coverage.save(tmp)` / `Coverage.load(tmp)`, `assign_many()`, `dismiss_many()`, `ingest_map(docs, strict=True)`, `discover()`, `submit()`, `verify()`, `reopen()`, `status(reader=...)`.
