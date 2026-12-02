# Phone Harness

The `correriadev/phone-harness` fork maintains the runtime, skill, and launcher
that operate Android and iPhone. In Workbench, Execute Scope and Journey Verifier
use device observations to validate journeys. QA Scope evaluates that evidence
against the QA contract. [Phone Harness fork](https://github.com/correriadev/phone-harness)

## Using the integration

From the Workbench root, initialize the fork and check skill distribution.

```bash
git submodule update --init --depth 1 -- runtimes/phone-harness
python scripts/sync_skills.py --skill phone-harness --target codex --dry-run --no-prune
```

Prepare the Python environment and install the skill for the chosen agent. When
using an installed copy, pass `--checkout` or set `PHONE_HARNESS_CHECKOUT` to
the path of `runtimes/phone-harness`. Select the Android device or authorized
session before running the journey. [Installation and target selection](../../docs/adr/guides/PHONE-HARNESS.md)

The `test_phone_harness_adapter.py` test confirms that the copied skill can
open the operations reference in the pinned checkout. Collect the functional
result separately on the device and build for the journey.

Develop the launcher and backends in the fork. Update the reference in
`runtimes/phone-harness` after validating the new revision. [Updating forks](../../upstreams/README.md)
