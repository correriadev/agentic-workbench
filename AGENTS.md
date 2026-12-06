# Agentic Workbench — Agent Instructions (`AGENTS.md`)

Use US English for repository documentation, skill instructions, examples, and CLI messages. Keep intentional multilingual test inputs and external protocol identifiers intact.

This repository maintains the canonical skills in `skills/`, the contracts in `docs/`, and the integration checks. Each directory in `components/` has a README about its fork integration. The submodules in `runtimes/` point to revisions of the forks that maintain the code and its tests.

## 1. Operating Principles

- **Skill self-sufficiency:** Each skill in `skills/<name>/SKILL.md` must be self-contained, lightweight, focused, and provider-independent. Do not add dependencies on removed external orchestrators or proprietary metadata.
- **Single source of truth.** Edit the four shared skills in `skills/`. Generate the copies with `python scripts/sync_100x_skills.py --checkout <100x-fork-clone>`, regenerate the plugin in the same clone, and validate with `--check`.
- **Scope and evidence:** The tooling must support projects for any type of electronic device. Each project must have an E2E suite appropriate to its boundary, without claiming coverage that has not been demonstrated. Legacy analysis, migration, and parity are independent goals; do not assume they are necessarily linked stages.
- **External updates.** Reconcile official changes in the corresponding fork. In Workbench, update the reference to the validated commit and test the integration flow. See the [update procedure](upstreams/README.md).
- **REA dependencies.** The fork itself maintains references to optional dependencies. Initialize only those required by the selected provider in the REA checkout.
- **Component instructions.** Consult the corresponding fork's instructions before changing the runtime or running its suite. Test the boundaries between tools in Workbench.
- **Phone Harness.** Use the fork's skill and launcher. Keep state and helpers in directories outside the checkout, and identify one phone or session per process. The [mobile guide](docs/adr/guides/PHONE-HARNESS.md) covers target selection and validation conditions.
- **Project context:** Consult `.project-mapper/graph.sqlite` with the compatible CLI in `--offline` mode when available. If the map or CLI is missing, unreadable, or incomplete, follow `docs/README.md` and its index; consult relevant sources and patterns in all cases.
- **Style and posture (third-party plugins):**
  - **Caveman:** Direct responses without ceremony or fluff, preserving all technical substance.
  - **Ponytail:** The smallest functional diff that solves the whole problem (strict YAGNI).
  - **Codebase Memory MCP:** Prefer graph tools (`search_graph`, `trace_path`, `get_code_snippet`, `check_index_coverage`) over `grep` or raw search.

## 2. Core Engineering Pipeline

When performing software development tasks using the skills in this repository:

1. **Discovery (optional):** Use `skills/brainstorming/SKILL.md` or `skills/pbb-design/SKILL.md` to clarify an open scope.
2. **Planning:** Use `skills/new-scope/SKILL.md` to record the specification and `skills/qa-scope/SKILL.md` in `plan` mode for acceptance evidence. New Scope generates `SCOPE.md` from `context.sqlite`; without that database, QA Scope can create a standalone scope. Reconcile the revisions and publish the task projection for Execute Scope.
3. **Build:** Use `skills/execute-scope/SKILL.md` to consult project context, verify RED before GREEN, and run the planned evidence checks.
4. **Validation:** Use `skills/qa-scope/SKILL.md` in `check` mode to judge the candidate's evidence against `qa.json`. Use `skills/review-scope/SKILL.md` for an independent code and scope review. Use `skills/the-grumpy-tech-lead/SKILL.md` for Socratic architectural review.
5. **Project memory:** Use `skills/project-memory/SKILL.md` to synchronize `docs/` (`.digest.md`, `.graph.json`, ADRs).

## 3. Repository Verification Commands

```powershell
# Regenerate the documentation graph (project-memory)
python skills/project-memory/scripts/generate_docs_graph.py docs

# Validate the ontology and documents in docs/
python skills/project-memory/scripts/validate_ontology.py docs

# Validate Git references and, when 100x is initialized, its skills
python scripts/check_upstreams.py
python scripts/sync_100x_skills.py --check

# Verify the mobile adapter without a device or cloud account
python -m unittest discover -s tests -p 'test_phone_harness_adapter.py'
```

## 4. Skill Synchronization for Coding Agents

When the user asks to install, update, or propagate skills to their local environments (Antigravity, Codex, OpenCode, or Claude), use the dedicated script:

```powershell
# Preview changes without modifying the disk
python scripts/sync_skills.py --dry-run

# Synchronize all canonical skills to all four environments
python scripts/sync_skills.py

# Synchronize only one specific skill
python scripts/sync_skills.py --skill <skill-name>

# Synchronize to a specific agent (e.g., antigravity, codex, opencode, claude)
python scripts/sync_skills.py --target <agent>
```

Do not use automatic Git hooks to deploy skills; synchronization must always be an intentional action.

- Execute Scope can implement changes, create checks, or run existing procedures. In direct mode, it presents the plan before writing or causing effects in the environment. In planned mode, it maps `evidence_checks` to the obligations in `qa.json.contract` and records observations and failures in `tasks.json`.
