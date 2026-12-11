---
doc_type: adr
domain: architecture
stack: [python, powershell, bash, markdown]
node_id: "adr:architecture"
tags: [architecture, design-patterns, folder-structure]
edges:
  - relation: references
    target: "adr:tests"
updated: 2026-12-11
---
# Project Architecture

## OVERVIEW

Workbench owns canonical skills, engineering contracts and integration checks.
## FOLDER STRUCTURE

<folder_structure>
```
agentic-workbench/
├── docs/                # Repository memory, decisions and test protocol
│   ├── adr/             # Architecture and testing decisions
│   ├── .digest.md       # Agent orientation
│   └── .graph.json      # Document graph index
├── scripts/             # Repository automation and skill synchronization
└── skills/              # Canonical self-contained engineering skills
    └── [skill_name]/    # One folder per skill
        ├── SKILL.md     # Specification and instructions
        ├── scripts/     # Optional wrappers, validators or tooling
        └── references/  # Optional rules, templates or examples
```
</folder_structure>

## LAYERS

- **Core Engineering Skills**: Scope, TDD, evidence planning, acceptance, review, project mapping, and documentation.
- **Product & Discovery Skills**: Problem framing, experiments, backlog, prompts, and prototype parsing.
- **Navigation, Mentorship & Delegation**: Repository and AST mapping, contextual reasoning, briefs, decision sparring, and CLI wrappers.
- **Operational Infrastructure**: Cleanup and intentional skill distribution (`scripts/sync_skills.py`, `scripts/cleanup.ps1`, `scripts/cleanup.sh`).
## DEPENDENCY RULES

| Layer | May import | FORBIDDEN |
|---|---|---|
| Skills (`skills/*/`) | Python stdlib, internal scripts, internal references | Sibling skill internals, external orchestrator packages |
| Scripts (`scripts/`) | Python stdlib, OS utilities (git, rsync) | Skill-specific private modules, hardcoded agent paths |
| Docs (`docs/`) | Plain relative links to baseline docs | Spec execution slots, external private URLs |

REQUIRED: Any import violating these rules must fail CI verification via: `python skills/project-mapper/scripts/validate_ontology.py docs`

## SHARED SURFACE

| Cross-Cutting Need | Canonical Export / Symbol | Source Path | Scope & Mandatory Usage |
|---|---|---|---|
| Skill Contract | `SKILL.md` (YAML frontmatter `name`, `description`) | `skills/<skill_name>/SKILL.md` | Mandatory entrypoint for all AI engineering skills |
| Skill Synchronization | `sync_skills.py` (`sync_skills`, `mirror_directory`) | `scripts/sync_skills.py` | Distribute canonical skills to local agent environments |
| Macro Graph Index | `build_docs_graph` | `skills/project-mapper/scripts/generate_docs_graph.py` | Generate compact machine-readable `.graph.json` |
| Ontology Validation | `Validator.run` | `skills/project-mapper/scripts/validate_ontology.py` | Enforce structural compliance of repository documentation |

## MODULES

| Module | Responsibility | Location |
|--------|-----------------|-------------|
| `workbench` | Orchestrates shared runs, QA closure, and recovery | `skills/workbench/` |
| `new-scope` | Shared scope and construction planning | `skills/new-scope/` |
| `execute-scope` | Map-aware RED-GREEN executor and candidate evidence producer | `skills/execute-scope/` |
| `qa-scope` | Evidence planning (`plan`) and candidate assessment (`check`) | `skills/qa-scope/` |
| `review-scope` | Independent review of candidate code, diff, scope, and engineering constraints | `skills/review-scope/` |
| `the-grumpy-tech-lead` | Socratic architectural review and systemic risk detection | `skills/the-grumpy-tech-lead/` |
| `brainstorming` | Collaborative discovery and architectural trade-off analysis | `skills/brainstorming/` |
| `experiment-design` | Decision-focused experiments and evidence interpretation | `skills/experiment-design/` |
| `pbb-design` | Product backlog building and scope slicing | `skills/pbb-design/` |
| `prompt-generator` | System prompt and persona engineering | `skills/prompt-generator/` |
| `skill-creator` | Self-contained skill creation, token economy, and prompt-cache optimization | `skills/skill-creator/` |
| `read-ui-prototype` | Semantic interface specification extraction | `skills/read-ui-prototype/` |
| `codebase-memory` | AST knowledge graph querying and impact analysis | `skills/codebase-memory/` |
| `project-mapper` | Maps external contracts, controls, business decisions, scenarios and source evidence. | `skills/project-mapper/` |
| `project-mapper-v2` | Traces business outcomes, dispatch, controls and assertions in Markdown, a section graph and a digest. | `skills/project-mapper-v2/` |
| `contextual-mentorship` | Context-aware decision reasoning and mentorship | `skills/contextual-mentorship/` |
| `outcome-delegation` | Self-contained outcome briefs and evidence-based result review | `skills/outcome-delegation/` |
| `decision-sparring` | Evidence-focused challenge of a concrete decision | `skills/decision-sparring/` |
| `ask-antigravity` | Local Antigravity CLI delegation wrapper | `skills/ask-antigravity/` |
| `ask-codex` | Local OpenAI Codex CLI delegation wrapper | `skills/ask-codex/` |
| `ask-opencode` | Local OpenCode CLI delegation wrapper | `skills/ask-opencode/` |
| `sync_skills` | Intentional skill distribution across coding agents | `scripts/sync_skills.py` |
| `cleanup` | Repository hygiene and cache purging scripts | `scripts/cleanup.ps1` |

## CHANGE CONTRACT

- In `docs/specs/<change_id>/`, `new-scope` owns specification `context.sqlite` and rendered `SCOPE.md`. Execute Scope publishes `tasks.json` bound to its revision/hash, storing execution state and evidence. QA Scope owns `qa.json` obligations/assessments and can create standalone scope without the database. Reconcile plans after scope changes or new QA evidence work.
- Bundled `contract.py` scripts validate task/QA writes under a shared lock. The QA revision hashes the normative contract independently of assessments; recording a verdict preserves it. Attempts record starts/results; replanning resets affected state while preserving history. Reconcile uncertain external effects by operation key before retrying.
- Direct Execute Scope starts from the request and repo: implement, author a check or run an existing procedure. After read-only inspection, present action, target, prerequisites, permitted effects and verification before writes or side effects. Implementation uses unit-first RED → GREEN in the working tree.
- Planned execution binds checks to QA obligations and the candidate. Destination-sensitive writes use a trusted adapter on one bound resource and read after commit. QA checks identity, expected values and artifact provenance; acceptance needs blocking coverage. `summary --require-pass` gates validated delivery; reviewers verify both.
- `review-scope` reviews candidate code against scope independently of QA; it does not change execution or QA contracts.

Workbench keeps each active run journal outside the checkout. Prepared
`.project-agent/` holds the rebuildable map and durable work. External dispatch
consumes its authorization in the durable store before the worker can act.
Imported contracts retain legacy authority until a verified transfer. [Workbench guide](guides/WORKBENCH.md)

## PATTERNS

<code_patterns>
# REQUIRED: Self-contained skill directory structure
skills/example-skill/
├── SKILL.md              # Canonical markdown with frontmatter
├── scripts/              # Optional isolated helper scripts
└── references/           # Optional standalone rule files

# PROHIBITED: Hardcoded coupling between sibling skills
from skills.another_skill.scripts import helper  # FORBIDDEN: skills must be isolated
import external_orchestrator                     # FORBIDDEN: provider-agnostic core
</code_patterns>

## INTEGRATIONS

| External Service / Component | Purpose | Connection / Authentication Method |
|------------------------------|---------|-------------------------------------|
| Google Antigravity | Agent runtime environment | Local directory `~/.gemini/config/skills/` via `sync_skills.py` |
| OpenAI Codex | Agent runtime environment | Local directory `~/.codex/skills/` via `sync_skills.py` |
| OpenCode AI | Agent runtime environment | Local directory `~/.config/opencode/skills/` via `sync_skills.py` |
| Claude Code | Agent runtime environment | Local directory `~/.claude/skills/` via `sync_skills.py` |
| Codebase Memory MCP | Structural AST code graph queries | Local stdio JSON-RPC MCP server |
| Open Graph MCP | Workspace change governance | Local stdio JSON-RPC MCP server |

## REFERENCES

- [**README.md**](../README.md): Main documentation index.
- [**TESTS.md**](./TESTS.md): Testing strategies and commands.
