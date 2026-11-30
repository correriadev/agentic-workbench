---
doc_type: adr
domain: mobile-automation
stack: [python, adb, ios, android]
node_id: "adr:phone-harness"
tags: [mobile, phone-harness, integration, e2e]
edges:
  - relation: child_of
    target: "adr:architecture"
  - relation: references
    target: "adr:tests"
updated: 2026-11-30
---
# Phone Harness Integration

## OVERVIEW

Phone Harness supplies Android and iPhone actions and observations for Execute
Scope or Journey Verifier. The scenario defines the expected outcome and
evidence channels. QA Scope assesses the evidence against the QA contract.

## SETUP

Initialize the selected commit of the Phone Harness fork from the Workbench
root. Use Python 3.12 for the virtual environment.

```bash
git submodule update --init --depth 1 -- components/phone-harness
python3.12 -m venv .work/phone-harness-venv
.work/phone-harness-venv/bin/python -m pip install ./components/phone-harness
.work/phone-harness-venv/bin/python components/phone-harness/skills/phone-harness/scripts/run_phone_harness.py -- skill
```

```powershell
py -3.12 -m venv .work/phone-harness-venv
.\.work\phone-harness-venv\Scripts\python.exe -m pip install .\components\phone-harness
.\.work\phone-harness-venv\Scripts\python.exe .\components\phone-harness\skills\phone-harness\scripts\run_phone_harness.py -- skill
```

The first Git command applies to both shells. An independent clone of the fork
can also be selected with `--checkout`. The launcher uses that checkout's
source and the chosen interpreter. It disables telemetry and update checks in
its child process. Keep helpers, device state, and captures outside the source
checkout. Set `PH_AGENT_WORKSPACE` when the scenario needs a dedicated workspace.
[Setup options in the fork](https://github.com/correriadev/phone-harness/tree/main/setup)

Preview distribution of the fork's skill and launcher to an agent.

```bash
python scripts/sync_skills.py --skill phone-harness --target codex --dry-run --no-prune
```

Use the same command without `--dry-run` to install the skill intentionally.
For a copied skill, pass `--checkout` before `--`, or set
`PHONE_HARNESS_CHECKOUT` to the fork directory. Pass Phone Harness commands,
such as `doctor android`, after `--`. Older skill copies that used
`AGENTIC_WORKBENCH_ROOT` should be refreshed before using the new launcher.

## TARGET AND EVIDENCE

| Target | Preparation and selection |
|---|---|
| Local Android | Install ADB and authorize debugging. Use `ANDROID_SERIAL` to select the intended device. |
| Personal iPhone | Use macOS 15+, paired iPhone Mirroring with an iOS 18+ device, and the host app's Accessibility and Screen Recording permissions. |
| Cloud Android | Use the authorized account and select the requested session with `--session SID` after the launcher's `--`. Android also needs ADB connectivity. |
| Cloud iPhone | Use the authorized account, HTTPS and the requested session. |

Use one explicit phone or session per acting process. Confirm app, candidate
build, and starting state before recording observations. Capture relevant UI,
API, persistence, or event evidence as specified by the scenario. Read the
fork's capability notes before relying on OCR, Unicode input, coordinate
helpers, or accessibility trees on a particular platform. [Fork skill](https://github.com/correriadev/phone-harness/blob/main/skills/phone-harness/SKILL.md)

## VALIDATION

```bash
.work/phone-harness-venv/bin/python -m unittest discover -s tests -p 'test_phone_harness_adapter.py' -v
```

This check copies the skill to a separate directory and verifies that its
launcher can read the helper reference from the pinned fork. The fork maintains
the launcher, simulator, and OpenClaw suites. Physical-device or live-cloud
journeys require observations from the selected target.

## REFERENCES

- [Architecture](../ARCHITECTURE.md)
- [Testing protocol](../TESTS.md)
- [Component updates](../../../upstreams/README.md)
