# CLAUDE.md — Agentic Workbench

Context guide and operational instructions for Claude Code in this repository.

## Overview

**Agentic Workbench** maintains a lean collection of self-contained skills in `skills/<name>/SKILL.md` for AI-assisted software engineering, covering everything from product discovery to modular planning, TDD, evidence validation, and architectural memory.

## Repository Structure

- `skills/` — Canonical provider-independent skills (`new-scope`, `execute-scope`, `qa-scope`, `project-mapper`, `the-grumpy-tech-lead`, `brainstorming`, `pbb-design`, `prompt-generator`, `read-ui-prototype`, `codebase-memory`, `contextual-mentorship`, `ask-antigravity`, `ask-codex`, `ask-opencode`).
- `docs/` — Repository architectural memory (`README.md`, `.digest.md`, `.graph.json`, `adr/ARCHITECTURE.md`, `adr/TESTS.md`).
- `scripts/` — Cleanup and synchronization scripts (`cleanup.ps1`, `cleanup.sh`, `sync_skills.py`).

## Editing Guidelines

Start with Workbench for preparation, investigation, implementation, or resume. Continue the execution by `run_id` and choose the next action from the active obligations, exact target, and authorized effects. [Skill](skills/workbench/SKILL.md) · [Guide](docs/adr/guides/WORKBENCH.md)

Pass the `handoff` returned by `dispatch` when starting a worker. Verify shared memory across independent sessions with the [matched pilot procedure](docs/adr/guides/WORKBENCH.md#shared-run-memory-pilot).

1. **Quick orientation:** Consult the `.project-mapper/graph.sqlite` map in `--offline` mode when available; otherwise, follow `docs/README.md` and its index. Check relevant sources and patterns in all cases.
2. **Lightweight, self-contained skills:** When editing any `skills/<name>/SKILL.md`, keep instructions direct, verifiable, and decoupled from external orchestrators.
3. **Planning, build, and validation:** `new-scope` and `qa-scope plan` can initialize `SCOPE.md` and produce their plans in either order. `execute-scope` runs RED → GREEN and produces the planned evidence. `qa-scope check` judges that evidence against `qa.json`.
4. **Integrated plugins:** Follow the guidelines for **Caveman** (concise responses, zero fluff), **Ponytail** (smallest complete change, YAGNI), and **Codebase Memory MCP** (graph queries before grep).

## Useful Commands

```bash
# Synchronize skills to the four coding agents (Antigravity, Codex, OpenCode, Claude)
python scripts/sync_skills.py
python scripts/sync_skills.py --dry-run
python scripts/sync_skills.py --skill <skill-name>

# Regenerate the documentation graph in docs/.graph.json
python skills/project-mapper/scripts/generate_docs_graph.py docs

# Validate frontmatter and ontology in docs/
python skills/project-mapper/scripts/validate_ontology.py docs
```

- In direct mode, Execute Scope can implement changes, create checks, or run existing scenarios. It presents the action, target, preconditions, effects, and verification before writing or causing effects. In planned mode, it records evidence by obligation and candidate in `tasks.json`.
