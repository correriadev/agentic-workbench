![Pixel-art workshop with a glowing forge, an oscilloscope, and a circuit board on a shared bench beneath the Agentic Workbench title.](assets/cover.png)

# Agentic Workbench

**Engineering skills for OpenAI Codex, Claude Code, OpenCode, and Google Antigravity.**

I built Workbench so a fresh agent session can pick up a change from the repository. It can find the relevant code, read what we agreed to change, and see what the checks observed on the tested version.

[Try direct mode](#quickstart) · [See a handoff](#see-a-handoff) · [Explore the skills](#skills) · [Contribute](#contributing)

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

### Use the Workbench entry

Inspect a repository and open a Workbench run:

```bash
python skills/workbench/cli.py --root . --intent prepare --request "Inspect repository patterns" --effect read
```

The result identifies representative files, suggested checks, and a `run_id`. Use that identifier to continue the same execution across CLI calls. The active run journal lives outside the checkout. When assigning an action to a worker, send the `handoff` returned by `dispatch`. [Workbench guide](docs/adr/guides/WORKBENCH.md)

Compare independent session handoffs with the [shared run memory pilot](docs/adr/guides/WORKBENCH.md#shared-run-memory-pilot).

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

[Project Mapper V2](skills/project-mapper-v2/SKILL.md) reconstructs scenarios from external contracts and internal decisions. It links the Markdown explanations through a documentation graph and a digest. Use the [MyMeetings benchmark](benchmarks/project_mapper_v2/README.md) to compare new maps with the fourth run.

**Project Mapper** traces contracts, external dependencies and shared controls to business decisions, scenarios, source files and tests. It can also publish a source graph and portable documentation from the same snapshot. Query a usable SQLite map offline or follow the digest, graph, and guides in a clone. Reopen decisive sources when answering questions about behavior. [Project Mapper](skills/project-mapper/SKILL.md) · [Documentation index](docs/README.md) · [Context lookup](skills/execute-scope/references/project-map.md)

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

## Skills

| Need | Start with |
| --- | --- |
| Shape an idea or challenge a decision | [Brainstorming](skills/brainstorming/SKILL.md) · [Decision Sparring](skills/decision-sparring/SKILL.md) |
| Define a comparison before making a choice | [Experiment Design](skills/experiment-design/SKILL.md) |
| Brief another agent on an outcome and how to verify it | [Outcome Delegation](skills/outcome-delegation/SKILL.md) |
| Review the implementation against the agreed scope | [Review Scope](skills/review-scope/SKILL.md) |
| Verify end-to-end behavior from a checkout or evidence bundle | [Journey Verifier](skills/journey-verifier/SKILL.md) |

[Browse all skills](skills/) · [Read the architecture and testing guides](docs/README.md)

## Contributing

Share a reproducible issue with the skill, agent, request, and observed result, or send a focused pull request with the checks you ran. [Open an issue](https://github.com/correriadev/agentic-workbench/issues/new) · [Contribution guide](CONTRIBUTING.md)
