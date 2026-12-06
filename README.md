# Agentic Workbench

[![Workbench integration](https://github.com/correriadev/agentic-workbench/actions/workflows/integration.yml/badge.svg?branch=main)](https://github.com/correriadev/agentic-workbench/actions/workflows/integration.yml)

Agentic Workbench is a collection of engineering skills for **OpenAI Codex, Claude Code, OpenCode, and Google Antigravity**. Use a single skill to investigate a codebase or fix a defect. For changes that span several services, use the planning and QA skills together to record what should happen, which candidate was tested, and what actually happened at each boundary.

[Quick start](#quick-start) · [Engineering workflow](#engineering-workflow) · [Skill catalog](#skill-catalog) · [Integrations](#optional-integrations)

## Quick start

From a machine with Git, Python, and your coding agent installed, preview a single skill installation. The integration workflow runs on Python 3.12.

```bash
git clone https://github.com/correriadev/agentic-workbench.git
cd agentic-workbench
python scripts/sync_skills.py --target codex --skill project-mapper --dry-run --no-prune
```

Check the destination in the output, then run the same command without `--dry-run`. Replace `codex` with `claude`, `opencode`, or `antigravity` to use another agent. Syncing mirrors the selected skill directory, including removal of stale files inside that copy. Keeping `--no-prune` preserves obsolete sibling skill directories.

Open the project you want to study in your agent and try:

> Use project-mapper to trace how an incoming request reaches storage. Show the files that support each step and identify any external effects that need runtime evidence.

To install all available skills for one agent, omit `--skill`. Omitting `--target` selects all four agents. For an existing installation, preview `--prune-renamed` before using it to remove the old `blueprint`, `quality-gate`, and `forge` directories. See the [sync script](scripts/sync_skills.py) for the full set of options.

## Engineering workflow

For a focused fix, ask [execute-scope](skills/execute-scope/SKILL.md) to reproduce the defect, make the change, and rerun the check. Direct execution can start from the request alone. When design decisions or acceptance evidence need to survive across sessions, the skills share artifacts under `docs/specs/<change_id>/`.

| Step | Skill | What you get |
| --- | --- | --- |
| Understand the system | [project-mapper](skills/project-mapper/SKILL.md) | A queryable project map with source references and recorded gaps. |
| Define the change | [new-scope](skills/new-scope/SKILL.md) | A specification in `context.sqlite` and its readable `SCOPE.md` summary. |
| Plan verification | [qa-scope](skills/qa-scope/SKILL.md) in `plan` mode | Acceptance obligations in `qa.json`, including the observations needed to detect a failure. |
| Implement and verify | [execute-scope](skills/execute-scope/SKILL.md) | A revision-bound `tasks.json` with execution state, observed results, and blockers. |
| Assess the candidate | [qa-scope](skills/qa-scope/SKILL.md) in `check` mode | An assessment of whether evidence from the tested candidate satisfies each obligation. |
| Review the code | [review-scope](skills/review-scope/SKILL.md) | An independent review of the candidate diff against scope, architecture, and engineering practices. |

For example, when a worker retries after losing an acknowledgment, a test can trace the same message ID through redelivery and count the records written by the consumer. The [change contract](docs/adr/ARCHITECTURE.md#change-contract) explains how scope, tasks, and QA evidence stay linked across revisions.

## Skill catalog

Each link opens the instructions the agent receives. The optional runtimes below have their own release cycles.

| Task | Canonical skills |
| --- | --- |
| Explore a repository and retain context | [Project Mapper](skills/project-mapper/SKILL.md), [Codebase Memory](skills/codebase-memory/SKILL.md), [Project Memory](skills/project-memory/SKILL.md) |
| Plan, implement, review, and test | [New Scope](skills/new-scope/SKILL.md), [Execute Scope](skills/execute-scope/SKILL.md), [QA Scope](skills/qa-scope/SKILL.md), [Review Scope](skills/review-scope/SKILL.md), [Journey Verifier](skills/journey-verifier/SKILL.md), [The Grumpy Tech Lead](skills/the-grumpy-tech-lead/SKILL.md) |
| Investigate a product or design decision | [Brainstorming](skills/brainstorming/SKILL.md), [Decision Sparring](skills/decision-sparring/SKILL.md), [Experiment Design](skills/experiment-design/SKILL.md), [PBB Design](skills/pbb-design/SKILL.md), [Read UI Prototype](skills/read-ui-prototype/SKILL.md), [Researcher](skills/researcher/SKILL.md) |
| Design prompts and skills | [Prompt Generator](skills/prompt-generator/SKILL.md), [Skill Creator](skills/skill-creator/SKILL.md) |
| Mentor or delegate work | [Contextual Mentorship](skills/contextual-mentorship/SKILL.md), [Outcome Delegation](skills/outcome-delegation/SKILL.md), [Ask Antigravity](skills/ask-antigravity/SKILL.md), [Ask Claude](skills/ask-claude/SKILL.md), [Ask Codex](skills/ask-codex/SKILL.md), [Ask OpenCode](skills/ask-opencode/SKILL.md) |

## Optional integrations

| Component | When to initialize it |
| --- | --- |
| [REA](components/rea/README.md) | Inspect compiled artifacts and pass an evidence bundle to Journey Verifier. |
| [100x](components/100x/README.md) | Use the packaged CLI and Claude plugin distribution of the shared engineering skills. |
| [Phone Harness](components/phone-harness/README.md) | Run a mobile journey against an identified device or session. |

To fetch one runtime at the commit recorded by Workbench, run `git submodule update --init --depth 1 -- runtimes/rea`, substituting `100x` or `phone-harness` as needed. Then follow its component guide. The [upstream maintenance guide](upstreams/README.md) explains how to update a pin and verify the handoff.

## Development

Edit skills in [skills/](skills/). For a change to a shared 100x skill, follow the [distribution guide](components/100x/README.md) so the fork and its packaged plugin receive the same revision. Start local verification from the repository root:

```bash
python scripts/check_upstreams.py
python -m unittest discover -s scripts -p 'test_sync_skills.py'
python skills/project-memory/scripts/validate_ontology.py docs
```

See the [testing guide](docs/adr/TESTS.md) for the full suite and runtime prerequisites. The [documentation index](docs/README.md), [engineering principles](laws-of-software-engineering/), and [contributor instructions](AGENTS.md) cover architecture, design trade-offs, and repository conventions.
