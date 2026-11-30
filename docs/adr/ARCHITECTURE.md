---
doc_type: adr
domain: architecture
stack: [python, powershell, bash, markdown]
node_id: "adr:architecture"
tags: [architecture, design-patterns, folder-structure]
edges:
  - relation: references
    target: "adr:tests"
  - relation: references
    target: "adr:phone-harness"
  - relation: references
    target: "adr:rea-integration"
updated: 2026-11-30
---
# Project Architecture

## OVERVIEW

Workbench owns its canonical skills, engineering contracts, and integration
checks. REA, 100x, and Phone Harness own their runtimes and tests in independent
forks. Each folder in `components/` has one README on how its tool integrates
with Workbench. Each path in `runtimes/` pins a fork revision. Initialize the
runtime required by the task.

## FOLDER STRUCTURE

<folder_structure>
```
agentic-workbench/
├── components/                   # One integration README per fork
├── runtimes/                     # Optional Git references to REA, 100x and Phone Harness
├── upstreams/                    # Upstream origins, forks, and update procedure
├── docs/                         # Repository memory, architecture decisions, and test protocol
│   ├── adr/                      # Architectural Decision Records (ARCHITECTURE.md, TESTS.md)
│   ├── .digest.md                # Rapid orientation digest for AI agents
│   └── .graph.json               # Compact macro document graph index
├── scripts/                      # Operational repository automation and skill synchronization
└── skills/                       # Canonical self-contained AI engineering skills
    └── [skill_name]/             # Skill domain folder (one folder per skill)
        ├── SKILL.md              # Canonical specification and operational instructions
        ├── scripts/              # Optional execution wrappers, validators, or tooling
        └── references/           # Optional domain rules, templates, and exemplars
```
</folder_structure>

## LAYERS

- **Core Engineering Skills**: Scope, TDD, evidence planning, acceptance and architecture review (`new-scope`, `execute-scope`, `qa-scope`, `the-grumpy-tech-lead`, `project-memory`).
- **Product & Discovery Skills**: Problem framing, experiment design, backlog refinement, meta-prompt generation, and UI prototype parsing (`brainstorming`, `experiment-design`, `pbb-design`, `prompt-generator`, `read-ui-prototype`).
- **Navigation, Mentorship & Delegation**: Repository mapping, AST graph discovery, contextual reasoning, outcome briefs, decision sparring, and CLI delegation wrappers (`project-mapper`, `codebase-memory`, `contextual-mentorship`, `outcome-delegation`, `decision-sparring`, `ask-antigravity`, `ask-codex`, `ask-opencode`).
- **Operational Infrastructure**: Cleanup and intentional skill distribution (`scripts/sync_skills.py`, `scripts/cleanup.ps1`, `scripts/cleanup.sh`).
- **Component integration.** Workbench verifies REA evidence export to Journey
  Verifier, the 100x distribution of the canonical skills, and the Phone
  Harness launcher used by agent installations. The forks run their own
  runtime checks. Skill distribution copies instructions and bundled
  resources from initialized forks.

## DEPENDENCY RULES

| Layer | May import | FORBIDDEN |
|---|---|---|
| Skills (`skills/*/`) | Python stdlib, internal scripts, internal references | Sibling skill internals, external orchestrator packages |
| Scripts (`scripts/`) | Python stdlib, OS utilities (git, rsync) | Skill-specific private modules, hardcoded agent paths |
| Docs (`docs/`) | Plain relative links to baseline docs | Spec execution slots, external private URLs |

REQUIRED: Any import violating these rules must fail CI verification via: `python skills/project-memory/scripts/validate_ontology.py docs`

## SHARED SURFACE

| Cross-Cutting Need | Canonical Export / Symbol | Source Path | Scope & Mandatory Usage |
|---|---|---|---|
| Skill Contract | `SKILL.md` (YAML frontmatter `name`, `description`) | `skills/<skill_name>/SKILL.md` | Mandatory entrypoint for all AI engineering skills |
| Skill Synchronization | `sync_skills.py` (`sync_skills`, `mirror_directory`) | `scripts/sync_skills.py` | Distribute canonical skills to local agent environments |
| Macro Graph Index | `build_docs_graph` | `skills/project-memory/scripts/generate_docs_graph.py` | Generate compact machine-readable `.graph.json` |
| Ontology Validation | `Validator.run` | `skills/project-memory/scripts/validate_ontology.py` | Enforce structural compliance of repository documentation |

## MODULES

| Module | Responsibility | Location |
|--------|-----------------|-------------|
| `new-scope` | Shared scope and construction planning | `skills/new-scope/` |
| `execute-scope` | Map-aware RED-GREEN executor and candidate evidence producer | `skills/execute-scope/` |
| `qa-scope` | Evidence planning (`plan`) and candidate assessment (`check`) | `skills/qa-scope/` |
| `phone-harness` | Source-bound mobile launcher; [setup, target selection and limits](guides/PHONE-HARNESS.md) | `runtimes/phone-harness/skills/phone-harness/` when initialized |
| `the-grumpy-tech-lead` | Socratic architectural review and systemic risk detection | `skills/the-grumpy-tech-lead/` |
| `project-memory` | Architecture, test protocols, and graph index maintenance | `skills/project-memory/` |
| `brainstorming` | Collaborative discovery and architectural trade-off analysis | `skills/brainstorming/` |
| `experiment-design` | Decision-focused experiments and evidence interpretation | `skills/experiment-design/` |
| `pbb-design` | Product backlog building and scope slicing | `skills/pbb-design/` |
| `prompt-generator` | System prompt and persona engineering | `skills/prompt-generator/` |
| `skill-creator` | Self-contained skill creation, token economy, and prompt-cache optimization | `skills/skill-creator/` |
| `read-ui-prototype` | Semantic interface specification extraction | `skills/read-ui-prototype/` |
| `codebase-memory` | AST knowledge graph querying and impact analysis | `skills/codebase-memory/` |
| `project-mapper` | Publishes reviewed Git-snapshot findings as open JSON with source ranges and links; SQLite supplies search, exact reads and traversal. | `skills/project-mapper/` |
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
- Planned execution resolves `evidence_checks[].qa_ids` against `qa.json.contract`, runs on the identified candidate and records observations, including failures, in `tasks.json`. Missing observations/prerequisites remain gaps/blockers. `qa-scope check` judges sufficiency and provenance, recording assessments without changing the contract.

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
| Phone Harness | Optional mobile actions and observations | Local ADB, macOS iPhone Mirroring or explicitly selected cloud account/session; [guide](guides/PHONE-HARNESS.md) |

## REFERENCES

- [**README.md**](../README.md): Main documentation index.
- [**TESTS.md**](./TESTS.md): Testing strategies and commands.
- [**REA-INTEGRATION.md**](guides/REA-INTEGRATION.md): Release baseline, source selection and evidence contracts.
- [**PHONE-HARNESS.md**](guides/PHONE-HARNESS.md): Mobile runtime, adapter ownership and validation limits.
