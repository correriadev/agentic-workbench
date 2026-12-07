![Pixel-art workshop with a glowing forge, an oscilloscope, and a circuit board on a shared bench beneath the Agentic Workbench title.](assets/cover.png)

# Agentic Workbench

**Engineering skills for OpenAI Codex, Claude Code, OpenCode, and Google Antigravity.**

I built Workbench so a fresh agent session can pick up a change from the repository. It can find the relevant code, read what we agreed to change, and see what the checks observed on the tested version.

[Try direct mode](#quickstart) · [See a handoff](#see-a-handoff) · [Explore the skills](#skills-and-integrations) · [Contribute](#contributing)

[![Workbench integration](https://github.com/correriadev/agentic-workbench/actions/workflows/integration.yml/badge.svg?branch=main)](https://github.com/correriadev/agentic-workbench/actions/workflows/integration.yml)

## Quickstart

With Git, Python 3.12 or later, and Codex, install one skill.

```bash
git clone https://github.com/correriadev/agentic-workbench.git
cd agentic-workbench
python3 scripts/sync_skills.py --target codex --skill execute-scope --no-prune
```

A skill is a folder with a `SKILL.md` that tells the agent how to do a job. The installer mirrors the selected skill and its supporting files into `~/.codex/skills/`. Add `--dry-run` to preview the destination and any replacement. Use `--target claude`, `--target opencode`, or `--target antigravity` for the other agents.

Open the Workbench checkout in your agent and ask it to run an existing check.

> Use Execute Scope in direct mode to run this repository's skill synchronization tests. Show the command and what happened.

Direct mode inspects the project, presents its plan in the session, then runs the check and reports what it observed. Use it the same way to make a focused change or run a procedure in your own project. [Execute Scope](skills/execute-scope/SKILL.md#direct-mode)

## See a handoff

The repository's handoff test uses a sample project with a saved observation of **zero dispatches**. It removes the original checkout and imports the evidence into a second copy.

| What the reviewer has | QA assessment |
| --- | --- |
| The same code, original evidence, and a matching test environment | `PASS` |
| The imported evidence with the test environment unspecified | `INCONCLUSIVE` |
| The matching environment with the saved count edited | `INCONCLUSIVE` |

Run the example from the Workbench root.

```bash
python3 -m unittest discover -s skills/qa-scope/tests \
  -p 'test_candidate_evidence.py' -k test_exported_evidence_survives_relocation -v
```

A companion test shows what happens when the agreement changes. A revised scope causes QA to reject the previous assessment. [Evidence handoff](skills/qa-scope/tests/test_candidate_evidence.py#L236) · [Scope revision](skills/new-scope/tests/test_execute_handoff.py#L164)

## How it works

**Project Mapper** links code and behavior to the sources that support them. **Project Memory** keeps a documentation index, a short orientation digest, and links to design decisions. Query a usable project map offline. When the map is unavailable or leaves a gap, follow `docs/README.md` and its index, then confirm the relevant facts in current code and tests. If the project has no docs index, start with its root README, manifests, and source. [Project Mapper](skills/project-mapper/SKILL.md) · [Project Memory](skills/project-memory/SKILL.md) · [Context lookup](skills/execute-scope/references/project-map.md)

```mermaid
flowchart TD
    Project["Open the project"] --> Map{"Usable map for this task?"}
    Map -->|Yes| Graph["Query the project graph offline"]
    Map -->|Missing or incomplete| Docs["Follow docs/README.md and its index"]
    Graph --> Source["Confirm in current code and tests"]
    Docs --> Source
    Source --> Direct["Direct work"]
    Source --> Planned["Planned change"]
```

Use a **planned change** when the next reviewer needs to recover the agreement and test evidence in a fresh session. If your issue and CI already give the reviewer that record, your existing workflow covers the handoff.

```mermaid
flowchart LR
    Scope["New Scope"] -->|Agreed behavior| Plan["QA Scope plan"]
    Plan -->|Required checks| Tasks["Published task plan"]
    Tasks --> Execute["Execute Scope"]
    Execute -->|Observations and tested version| Review["QA Scope check"]
```

New Scope publishes tasks linked to the evidence requirements in `qa.json`. Execute Scope records what it ran, what it observed, and which version it tested in `tasks.json`. QA Scope uses those records to assess the agreed behavior. The reviewer decides whether to accept the change. Install `new-scope` and `qa-scope` using the quickstart command, one `--skill` at a time. [Change contract](docs/adr/ARCHITECTURE.md#change-contract)

### What gets saved

In a project with a published map, maintained docs, and a planned change, the artifacts live alongside the code under review.

```text
your-project/
├── .project-mapper/
│   └── graph.sqlite          Searchable map with code references
└── docs/
    ├── README.md             Documentation index and fallback entry point
    ├── .digest.md            Short orientation for a new session
    ├── .graph.json           Links between documents and decisions
    └── specs/<change-id>/
        ├── context.sqlite    Structured specification for the change
        ├── SCOPE.md           Human-readable agreement
        ├── tasks.json         Task plan, observed results, and tested version
        └── qa.json            Required evidence and assessments
```

## Skills and integrations

| Need | Start with |
| --- | --- |
| Shape an idea or challenge a decision | [Brainstorming](skills/brainstorming/SKILL.md) · [Decision Sparring](skills/decision-sparring/SKILL.md) |
| Define a comparison before making a choice | [Experiment Design](skills/experiment-design/SKILL.md) |
| Brief another agent on an outcome and how to verify it | [Outcome Delegation](skills/outcome-delegation/SKILL.md) |
| Review the implementation against the agreed scope | [Review Scope](skills/review-scope/SKILL.md) |

The integration forks extend what the skills can investigate, verify, or run.

- **REA fork** adds versioned investigation graphs, rules for governing behavior, and portable evidence. Journey Verifier uses a REA evidence bundle to initialize a separate end-to-end suite. [REA integration](components/rea/README.md)
- **100x fork** packages generated copies of Project Mapper, New Scope, Execute Scope, and QA Scope in the CLI and Claude plugin. Its engineering workflow uses the same scope, task, and QA contracts. [100x integration](components/100x/README.md)
- **Phone Harness** supplies device observations for checks run through Execute Scope or Journey Verifier. QA Scope can assess the resulting evidence against the planned requirements. [Phone Harness integration](components/phone-harness/README.md)

[Browse all skills](skills/) · [Read the architecture and testing guides](docs/README.md)

## Contributing

Share a reproducible issue with the skill, agent, request, and observed result, or send a focused pull request with the checks you ran. [Open an issue](https://github.com/correriadev/agentic-workbench/issues/new) · [Contribution guide](CONTRIBUTING.md)

## Credits

Workbench maintains the canonical skills and tests the handoffs between components. The optional runtimes are pinned forks of the upstream projects. [REA](https://github.com/morluto/rea) · [100x Engineer Skill](https://github.com/DeadInternetStudios/100x-engineer-skill) · [Phone Harness](https://github.com/phone-harness/phone-harness) · [Fork maintenance](upstreams/README.md)
