---
doc_type: adr
domain: testing
stack: [python, powershell, bash, unittest]
node_id: "adr:tests"
tags: [testing, unit-tests, validation, scripts]
edges:
  - relation: references
    target: "adr:architecture"
updated: 2026-11-30
---
# Testing Protocol

## OVERVIEW

Repository verification strategy combining structural ontology validation, graph generation checks, dry-run agent distribution testing, and offline CLI wrapper assertion suites.

## COMMANDS

| Type | Command | Description |
|------|---------|-------------|
| Unit | `powershell -File skills/ask-antigravity/scripts/Test-Invoke-Antigravity.ps1` | Runs offline contract tests for the Antigravity delegation wrapper |
| Unit | `python -m unittest discover -s tests -p 'test_phone_harness_*.py'` | Checks source selection, privacy, root/interpreter resolution, stdio, temporary-checkout runner and failure paths |
| Component | `python scripts/test_phone_harness.py` | With the prepared runtime interpreter, runs unchanged upstream Python tests in a temporary Git checkout |
| Integration | `python skills/project-memory/scripts/generate_docs_graph.py docs` | Generates and verifies integrity of the documentation relation graph |
| E2E | `python scripts/sync_skills.py --dry-run` | Validates skill mirroring plans across all 4 coding agent targets |
| Coverage | `python skills/project-memory/scripts/validate_ontology.py docs` | Validates document frontmatter, node references, and structural schemas |

## MINIMUM COVERAGE

REQUIRED: Maintain the following minimum coverage levels:

| Layer | Coverage | Description |
|-------|----------|-------------|
| Documentation Graph | 100% | Zero unresolved node references or broken edges in docs/.graph.json |
| Skill Specifications | 100% | Valid frontmatter and self-contained structure for all canonical skills |
| CLI Delegation Wrappers | 100% | All offline argument parsing, mode switching, and error paths verified |
| Repository Synchronization | 100% | Clean dry-run execution across Antigravity, Codex, OpenCode, and Claude |

For integrated components, run the affected component's focused checks plus
cross-component workflows. `python scripts/check_upstreams.py` verifies recorded
subtree baselines, and `python scripts/sync_100x_skills.py --check` detects drift
from canonical skills. Report skipped browser, provider, platform and environment
checks explicitly; simulated dependencies do not prove a real provider.

For REA, build the integrated source with its pinned Node/npm requirements.
Run `npm run check:fast`, `npm run metadata:check`, `npm run build:cached` and
the affected `test:local`/`test:focused` files from `components/rea/`.
The [REA guide](guides/REA-INTEGRATION.md) defines the 7.0.0 compatibility scope:
local investigation/governance, analysis-view failures, client registration,
artifact bounds and offline Kubernetes audit parsing. Run
`python -m unittest discover -s tests -p 'test_rea_handoff.py' -v` from the root
after building; a missing runtime skips that test and does not verify handoff.
Use isolated client homes for setup tests. PROHIBITED: Treating a source build
or fixture suite as proof of real native-provider, client-account or platform
operation. Record actual commands, results and unverified environments on the PR.

Phone Harness's upstream tests expect a standalone Git checkout. The component
runner exports the committed subtree to a temporary checkout, excludes untracked
files and rejects tracked uncommitted changes; commit the component candidate first.
Workbench adapter tests separately exercise the real subtree layout, including
installed-skill relocation and refusal of missing source or bare updater use.
See the [mobile guide](guides/PHONE-HARNESS.md) for setup, Node module tests and
platform limits. Upstream's opt-in reservation fixture uses local phone-cloud,
Postgres and fake Stripe, not a real provider/device. Physical-device/cloud
journeys require separate evidence from an identified target.

## MOCK MATRIX

| Dependency Type | Unit Tests | Integration Tests | NEVER Mock |
|---|---|---|---|
| CLI Executables (`agy`, `codex`, `opencode`) | In-memory function stub (`global:agy`) | Headless dry-run CLI invocation | Direct production execution in test suites |
| Filesystem Paths | Temporary test directories (`tempfile`) | Real workspace paths with validation | Arbitrary external directories |
| Documentation State | Isolated temporary Markdown fixtures | Real `docs/` repository tree | Uncommitted candidate files during validation |
| Phone Harness | Temporary source trees, fake ADB/transport and subprocess fixtures | Committed upstream source in a temporary Git checkout; real Workbench launcher layout | Physical-device/cloud evidence claimed from simulated results |

## NEGATIVE ORACLES & ANTI-PATTERNS

| Smell / Anti-Pattern | WRONG Example | Why it fails | Correct Fix |
|---|---|---|---|
| Direct CLI invocation in unit test | `& agy -Prompt 'Test'` | Requires authentication, network, and live model tokens | Mock CLI via test function stub |
| Missing dry-run flag in sync test | `python scripts/sync_skills.py` | Mutates local agent skill directories unexpectedly | Pass `--dry-run` to test synchronization safely |
| Skipping graph regeneration | Manual edit of `docs/.graph.json` | Causes drift, indentation discrepancies, and stale edges | Rebuild via `generate_docs_graph.py` |

## PATTERNS & BEST PRACTICES

- REQUIRED: Run `python skills/project-memory/scripts/validate_ontology.py docs` after updating any documentation.
- REQUIRED: Test CLI delegation wrappers offline without network access or live tokens.
- PROHIBITED: Hardcoding target machine paths in verification scripts.
- PROHIBITED: Bypassing `--dry-run` when validating agent synchronization logic.

## FAILURE PROTOCOL (RED-GREEN-REFACTOR)

- REQUIRED: In RED phase, a test must fail strictly due to an unmet invariant or schema mismatch — never due to unhandled syntax errors or script crashes.
- PROHIBITED: Modifying test assertions or ignoring validation exit codes to force green verification status.

## CONSTRUCTION AND QA EVIDENCE

- `new-scope` records focused unit files, runner source, command and RED/GREEN outcomes in `context.sqlite`; its Execute Scope projection maps them to `unit_tests` and `files_allowed` in `tasks.json`.
- `execute-scope` consults the project map when available, otherwise starts with `docs/README.md`, creates or updates only mapped test files in RED and verifies a failure caused by missing acceptance behavior (not by syntax, imports or environment).
- GREEN edits only allowed production files; the mapped tests remain frozen. The same unit-test command must exit 0 before the task is completed. Build/typecheck smoke checks are supplementary.
- Missing test mappings and pre-existing unrelated test failures block execution; do not bypass or weaken the tests to reach GREEN. Neither git nor worktrees are used.

- `qa-scope plan` specifies exact observations, conditions, assertions and provenance for material risks in `qa.json`. `execute-scope` executes the planned checks and captures evidence on the final candidate. `qa-scope check` judges sufficiency and provenance independently.

## DIRECT EXECUTE SCOPE VERIFICATION

Before a write or an execution with side effects, publish a session plan with the action, target, prerequisites, permitted effects and verification. Defer runners that may write caches until after the plan. Use focused RED → GREEN for changes to production behavior. For check authoring or run-only requests, report the observations obtained without manufacturing a RED result.

For E2E, reuse the project runner and runbook. Verify the running candidate and required dependencies, correlate observations to the scenario, and record actual results and blockers. In planned mode, link each evidence record to its QA obligation and candidate. A successful runner alone does not establish that every required observation was collected.

## TOOLING

- **Framework:** Python `unittest`, PowerShell native assertion scripts
- **Assertions:** Built-in PowerShell `Assert`, Python `self.assertEqual` / custom validators
- **Mocks/Stubs:** In-memory PowerShell function mock (`global:agy`), Python `tempfile.TemporaryDirectory`
- **Coverage:** Deterministic validation scripts (`validate_ontology.py`, `generate_docs_graph.py`)
- **CI Integration:** [Workbench workflow](../../.github/workflows/integration.yml) plus local verification; Phone Harness uses Linux/Python 3.12/Node 24.22.3, simulated backends and standalone OpenClaw module tests.

## TROUBLESHOOTING

- **Flaky tests:** Verify environment PATH contains Python 3.12+ and PowerShell 5.1/7+.
- **Debug mode:** Run PowerShell scripts with `$VerbosePreference = 'Continue'` or inspect validation stdout.

<!-- DOCUMENT MAP: omitted — this baseline ADR has exactly 1 edge. The ## REFERENCES section below carries the relation. Add a DOCUMENT MAP only when it explains relationships beyond existing references. -->

## REFERENCES

- [**README.md**](../README.md): Main documentation index.
- [**ARCHITECTURE.md**](./ARCHITECTURE.md): System architecture and patterns.
- [**REA-INTEGRATION.md**](guides/REA-INTEGRATION.md): REA compatibility checks and provider evidence limits.
- [**PHONE-HARNESS.md**](guides/PHONE-HARNESS.md): Mobile setup, component checks and evidence boundaries.
