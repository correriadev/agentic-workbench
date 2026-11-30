---
name: phone-harness
description: Operate and observe an Android or iPhone through the phone-harness component integrated in Agentic Workbench. Use for mobile app exploration, reproduction and journey execution that needs a phone.
---

# Phone Harness

## Runtime and source

Use this skill's `scripts/run_phone_harness.py` launcher. In the Workbench
checkout it locates `components/phone-harness`; an installed skill copy needs
`--workbench` or `AGENTIC_WORKBENCH_ROOT` pointing to that checkout. An explicit
path wins over the environment. Missing source is a setup failure, never a cue
to substitute a global package or fetch the latest upstream version.

From the Workbench root, run:

```bash
python skills/phone-harness/scripts/run_phone_harness.py -- skill
python skills/phone-harness/scripts/run_phone_harness.py -- doctor android
```

The first command prints the integrated helper reference; read only the
relevant platform section. Its upstream installation and update recipes do not
replace this Workbench runtime contract. Put all upstream arguments after `--`;
with no arguments, pass a Python script on stdin. Invoke the launcher with the
project's chosen Python or supply `--python` with its executable. It preserves
the working directory, streams and exit status.

When runtime installation is authorized, create a virtual environment outside
`components/phone-harness` and install **that local component** with its Python:
`python -m pip install ./components/phone-harness` from the Workbench root.
Python 3.12 is the tested version. Android also needs ADB; local iPhone control
needs macOS, paired iPhone Mirroring and its permissions. Dependencies must be
in the selected interpreter environment: the launcher excludes the current
directory, `PYTHONPATH` and user-site packages from module lookup.

The launcher disables telemetry and update checks before importing the
component, including when inherited settings enable them. It executes ordinary
Python with the caller's privileges; it is not a sandbox. Update the source
through the checkout's `upstreams/README.md`; CLI `update` is rejected. Keep
the upstream component and its license intact; maintain project-specific
helpers outside the component, using `PH_AGENT_WORKSPACE` when needed. The
upstream defaults use a per-user workspace, config and state directories.

## Project and device context

For project work, query an available `.project-mapper/graph.sqlite` with the
compatible mapper CLI in `--offline` mode. Check identity and coverage, then
reopen consequential sources. If unavailable or incomplete, use the project's
`docs/README.md` and relevant code/runbooks. A map does not authorize actions.

Identify the intended device, app, build, initial state and permitted effects
from the request and runbook. Use explicit `ANDROID_SERIAL` for Android or
`--session SID` after the launcher's `--` for cloud sessions. Keep one device
per process and one acting agent per device. A cloud phone is a separate
device and account context; do not start one as an implicit fallback.
Pairing, unlocking and account sign-in require the user's authorized setup.
Apply existing task authorization before acting; ask only for missing authority
or a physical step that blocks the requested task.

## Execute and verify

1. Establish the expected observable change and inspect supported operations
   before using a platform-specific helper.
2. Prefer Android package IDs and accessible controls (`ui`, `tap_ui`) over
   ambiguous app names or coordinates. Read a fresh screen before acting.
3. Execute an action, then check the result of `wait_for_text`, `wait_for_app`
   or a scenario-specific predicate. A false/empty return or stable image is
   not a successful business outcome. Batch only proven sequences.
4. Record device/build identity, scenario, actions, observations and failures.
   Correlate UI outcomes with APIs, persistence or events when the scenario
   requires them. Reuse the project's test runner and evidence format; this
   executor does not create E2E coverage or issue a QA verdict by itself.

## Current capability limits

- On Linux/Windows, `screen_info`, `image_point` and `tap_image_point` import
  Apple frameworks and fail in the imported baseline. Use direct Android
  screenshot pixels with `tap` where suitable; do not claim those helpers work.
- Android text entry is ASCII; accented text and emoji need another validated
  input method. An unavailable accessibility tree has automatic Vision OCR
  fallback only on macOS; elsewhere inspect a screenshot with a capable model.
- iPhone Mirroring exposes pixels, not the app's accessibility tree, app
  inventory or current app ID. Check `supports()`; API names do not establish
  equivalent capabilities across devices. Camera, Face ID and multi-touch
  flows are outside the baseline's documented support.

Read `docs/adr/guides/PHONE-HARNESS.md` and `components/phone-harness/setup/`
under the selected Workbench checkout for installation or platform details.
