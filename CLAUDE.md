# CLAUDE.md — Agentic Workbench

Context guide and operational instructions for Claude Code in this repository.

## Overview

**Agentic Workbench** maintains a lean collection of self-contained skills in `skills/<name>/SKILL.md` for AI-assisted software engineering, covering everything from product discovery to modular planning, TDD, evidence validation, and architectural memory.

## Repository Structure

- `skills/` — Canonical provider-independent skills (`new-scope`, `execute-scope`, `qa-scope`, `project-memory`, `the-grumpy-tech-lead`, `brainstorming`, `pbb-design`, `prompt-generator`, `read-ui-prototype`, `codebase-memory`, `contextual-mentorship`, `ask-antigravity`, `ask-codex`, `ask-opencode`).
- `docs/` — Repository architectural memory (`README.md`, `.digest.md`, `.graph.json`, `adr/ARCHITECTURE.md`, `adr/TESTS.md`).
- `scripts/` — Cleanup and synchronization scripts (`cleanup.ps1`, `cleanup.sh`, `sync_skills.py`).
- `components/` — One integration README per fork.
- `runtimes/` — Optional submodules with pinned commits for REA, 100x, and Phone Harness.
- `upstreams/` — Registry of upstreams and forks, with the update procedure.

## Editing Guidelines

1. **Quick orientation:** Consult the `.project-mapper/graph.sqlite` map in `--offline` mode when available; otherwise, follow `docs/README.md` and its index. Check relevant sources and patterns in all cases.
2. **Lightweight, self-contained skills:** When editing any `skills/<name>/SKILL.md`, keep instructions direct, verifiable, and decoupled from external orchestrators.
3. **Planning, build, and validation:** `new-scope` and `qa-scope plan` can initialize `SCOPE.md` and produce their plans in either order. `execute-scope` runs RED → GREEN and produces the planned evidence. `qa-scope check` judges that evidence against `qa.json`.
4. **Integrated plugins:** Follow the guidelines for **Caveman** (concise responses, zero fluff), **Ponytail** (smallest complete change, YAGNI), and **Codebase Memory MCP** (graph queries before grep).
5. **Updates.** Edit shared skills in `skills/` and generate the 100x copies in a separate clone with `python scripts/sync_100x_skills.py --checkout <100x-fork-clone>`. Use the update process for the forks and their references. [Procedure](upstreams/README.md)
6. **Mobile.** Use the skill and launcher from the Phone Harness checkout. Point the installed copy to that checkout and confirm the device or session. [Mobile guide](docs/adr/guides/PHONE-HARNESS.md)

## Useful Commands

```bash
# Synchronize skills to the four coding agents (Antigravity, Codex, OpenCode, Claude)
python scripts/sync_skills.py
python scripts/sync_skills.py --dry-run
python scripts/sync_skills.py --skill <skill-name>

# Regenerate the documentation graph in docs/.graph.json
python skills/project-memory/scripts/generate_docs_graph.py docs

# Validate frontmatter and ontology in docs/
python skills/project-memory/scripts/validate_ontology.py docs
```

- In direct mode, Execute Scope can implement changes, create checks, or run existing scenarios. It presents the action, target, preconditions, effects, and verification before writing or causing effects. In planned mode, it records evidence by obligation and candidate in `tasks.json`.
