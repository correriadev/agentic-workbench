---
doc_type: adr
domain: mobile-automation
stack: [python, adb, macos]
node_id: "adr:phone-harness"
tags: [phone-harness, mobile, integration, upstream]
edges:
  - relation: child_of
    target: "adr:architecture"
  - relation: references
    target: "adr:tests"
updated: 2026-11-29
---
# Phone Harness Integration

## OVERVIEW

Phone Harness adds optional Android/iPhone control. The agent supplies reasoning; the harness supplies operations and observations for Execute Scope or Journey Verifier. QA Scope assesses the QA contract.

## OWNERSHIP AND BASELINE

| Surface | Ownership and purpose |
|---|---|
| `components/phone-harness/` | Full, initially unchanged MIT-licensed source, tests, setup notes and integrations. |
| `skills/phone-harness/` | Workbench-owned canonical instructions and `scripts/run_phone_harness.py` launcher. |
| `components/phone-harness/SKILL.md` | Upstream API reference; not an independently distributed Workbench skill. |
| `upstreams/sources.json` | Official update source, exact integrated commit and requested fork provenance. |

The fork `correriadev/phone-harness` and official `phone-harness/phone-harness` coincide at `f5096606b10eb757d03467944bccd82f8aba385f`. The source declares version `0.3.3`; the commit identifies the actual baseline. `reviewed: null` means no complete upstream-change audit is recorded.

`sync_skills.py` discovers the canonical adapter without copying the component, installing its runtime, connecting phones or creating a cloud account.

## RUNTIME SETUP

Use Python 3.12 as in CI; the [package](../../../components/phone-harness/pyproject.toml) requires 3.10+. Install the integrated source in a virtual environment. Its source is pinned; pip dependency resolution is not frozen.

CORRECT: From the Workbench root, on Bash:

```bash
python3.12 -m venv .work/phone-harness-venv
.work/phone-harness-venv/bin/python -m pip install ./components/phone-harness
.work/phone-harness-venv/bin/python skills/phone-harness/scripts/run_phone_harness.py -- skill
```

CORRECT: From the Workbench root, on Windows PowerShell:

```powershell
py -3.12 -m venv .work/phone-harness-venv
.\.work\phone-harness-venv\Scripts\python.exe -m pip install .\components\phone-harness
.\.work\phone-harness-venv\Scripts\python.exe .\skills\phone-harness\scripts\run_phone_harness.py -- skill
```

`.work/` is ignored; `skill` prints guidance without starting a session. Install ADB separately. Python's macOS dependencies are host-conditional.

| Target | Upstream requirements at the baseline |
|---|---|
| Local Android | macOS/Linux/Windows, ADB, authorized USB debugging or Wireless debugging on Android 11+. |
| Personal iPhone | macOS 15+, iOS 18+, paired iPhone Mirroring; Accessibility and Screen Recording for the Python host app. |
| Cloud Android | Signed-in account, HTTPS, ADB and outbound TCP to the device's ADB port. |
| Cloud iPhone | Signed-in account and HTTPS; no local Mac or ADB. |

See [setup notes](../../../components/phone-harness/setup/) for platform preparation. Cloud has separate account/service requirements; use it only for the requested or already authorized target, never as an automatic fallback for a personal phone.

## LAUNCHER AND TARGET SELECTION

Run `skills/phone-harness/scripts/run_phone_harness.py` with the prepared Python. Launcher options precede `--`; upstream arguments follow it. With no following arguments, upstream executes Python from stdin, including pipelines/heredocs.

| Option or variable | Behavior |
|---|---|
| `--workbench` | Checkout path; overrides `AGENTIC_WORKBENCH_ROOT`. |
| `AGENTIC_WORKBENCH_ROOT` | Checkout path; otherwise derived from the canonical script's location. Installed copies need either root setting. |
| `--python` | Child executable; defaults to the launcher's interpreter. |
| `ANDROID_SERIAL` | Local Android target; obtain the authorized serial from `adb devices -l`. |
| `PHONE_HARNESS_PLATFORM` | Per-call platform, such as `android`. |
| `--session` after `--`, or `PHONE_HARNESS_SESSION` | Pin an existing cloud session ID; does not create one. |

Child Python uses `-I -B` with integrated `src/` first, preventing global/cwd/`PYTHONPATH` source substitution. Missing source/interpreter fails explicitly. Install dependencies in the selected interpreter; isolated mode excludes user-site and `PYTHONPATH`. Cwd, stdio and exit status are preserved. Supplied Python is not sandboxed.

The child always receives `DO_NOT_TRACK=1`, `PHONE_HARNESS_TELEMETRY=0` and `PHONE_HARNESS_NO_UPDATE_CHECK=1`. This applies **only through the Workbench launcher**; bare CLI/direct module use retains upstream behavior. Requested actions can still access the network, write state or operate a phone.

CORRECT: For an authorized local Android target, using the Bash environment above:

```bash
.work/phone-harness-venv/bin/python skills/phone-harness/scripts/run_phone_harness.py -- doctor android
.work/phone-harness-venv/bin/python skills/phone-harness/scripts/run_phone_harness.py -- config set platform android
```

`doctor` checks prerequisites; `config set` persists the platform. Pin `ANDROID_SERIAL` when devices/cloud attachments could be ambiguous. Use one phone/session and one Android instance per process, with separate processes and explicit targets for parallel workers. Avoid changing their shared `cloud use` fallback. Translate upstream CLI examples into arguments after `--`.

CORRECT: Inspect installation to a single agent without changing its files:

```bash
python scripts/sync_skills.py --skill phone-harness --target codex --dry-run --no-prune
```

For requested distribution, omit `--dry-run`.

## STATE AND EVIDENCE

The subtree has no nested `.git`, so the [workspace resolver](../../../components/phone-harness/src/phone_harness/workspace.py) defaults to `~/.phone-harness/agent-workspace`. If `~/.phone-harness` is a Git checkout, it uses `$XDG_DATA_HOME/phone-harness/agent-workspace` or `~/.local/share/phone-harness/agent-workspace`. `PH_AGENT_WORKSPACE` overrides this. `PHONE_HARNESS_HOME` relocates config/state/cache, **not** the workspace.

REQUIRED: Keep state, credentials, custom helpers, screenshots and run artifacts outside `components/phone-harness/`; its workspace files are upstream defaults. Preserved workspace overrides must also point outside the component.

Record target, candidate/app version, scenario, observations and failures. Verify business outcomes through the relevant UI/API/state assertions; report unavailable channels as gaps. This incorporation establishes no physical-device or live-cloud validation.

## KNOWN LIMITATIONS AT THE BASELINE

Runtime fixes below remain deferred at this baseline:

| Behavior | Operational consequence |
|---|---|
| `screen_info()`, `image_point()` and `tap_image_point()` depend on macOS OCR. | Quartz import can fail off macOS, including Android/cloud. Use supported capture/tree operations with verified coordinates. See [helpers](../../../components/phone-harness/src/phone_harness/helpers.py), [PR #189](https://github.com/phone-harness/phone-harness/pull/189). |
| Android instances share process-global `ANDROID_SERIAL`. | Multiple instances can redirect each other's ADB target; isolate phones by process. See [Android backend](../../../components/phone-harness/src/phone_harness/android.py) and upstream [PR #63](https://github.com/phone-harness/phone-harness/pull/63). |
| Android `type_text` uses ADB `input text`. | Treat it as ASCII input; accents, emoji and other Unicode need a separately verified input path. |
| Android app names use partial package matching; accessibility trees can omit rendered content. | Use verified package IDs, especially on Samsung; inspect screenshots when tree evidence is incomplete. Automatic Vision OCR fallback requires macOS. |
| Personal iPhone uses Mirroring. | Shared helpers do not imply parity: Android-style tree, app listing/current-app and Back are unavailable. Check backend capabilities. |

## UPDATES AND VALIDATION

Use the official subtree update process, preserve history and reconcile the adapter/guide before updating the registry. The launcher rejects upstream `update`; installing newer PyPI code does not update this integration.

CORRECT: Run adapter, runner and distribution checks from the Workbench root:

```bash
python -m unittest discover -s tests -p 'test_phone_harness_*.py'
python -m unittest discover -s scripts -p 'test_sync_skills.py'
python scripts/check_upstreams.py
```

Adapter tests cover the subtree layout, source precedence, privacy, root resolution, stdio and failures. `scripts/test_phone_harness.py` exports the committed component into a temporary Git checkout because upstream tests require `.git`. It rejects tracked uncommitted edits and excludes untracked files; commit the intended candidate first. CI also tests standalone OpenClaw modules without installing a plugin.

CORRECT: After setup, from the Workbench root on Linux/macOS with Node 24.22.3:

```bash
.work/phone-harness-venv/bin/python scripts/test_phone_harness.py
node --test components/phone-harness/integrations/openclaw/src/approval.test.ts components/phone-harness/integrations/openclaw/src/phone-exec.test.ts
```

POSIX fake-ADB fixtures limit cross-platform execution; macOS-only paths and optional dependencies may be skipped. `test_cloud_reserve_live.py` opts into a local phone-cloud/Postgres fixture with fake Stripe, not a real provider/device. Report outcomes and skips separately from real journeys.

## REFERENCES

- [ARCHITECTURE.md](../ARCHITECTURE.md): component boundaries.
- [TESTS.md](../TESTS.md): verification protocol.
- [Upstream integration](../../../upstreams/README.md): update procedure.
- [Canonical skill](../../../skills/phone-harness/SKILL.md): operational routing.
- [Upstream API reference](../../../components/phone-harness/SKILL.md): helpers and platform workflows.
