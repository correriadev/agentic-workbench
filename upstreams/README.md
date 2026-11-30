# Component updates

Workbench owns the canonical skills, engineering contracts, skill distribution,
and tests at the boundaries between tools. The REA, 100x, and Phone Harness forks
own their runtimes, component-specific skills, and runtime test suites.

The Git entry at each `runtimes/<id>` path pins a specific fork commit.
[`sources.json`](sources.json) records the original project, corresponding fork,
and branch used for comparison. [`.gitmodules`](../.gitmodules) supplies the
fork URLs for checkout. The default clone has the canonical skills and the
three Git references. Each `components/<id>/README.md` explains its integration.
Initialize a component only for the workflow that uses it.

| Component | Fork | Workbench integration |
|---|---|---|
| REA | [correriadev/rea](https://github.com/correriadev/rea) | REA evidence bundle → Journey Verifier |
| 100x | [correriadev/100x-engineer-skill](https://github.com/correriadev/100x-engineer-skill) | Generated engineering skills and the packed QA command |
| Phone Harness | [correriadev/phone-harness](https://github.com/correriadev/phone-harness) | Skill distribution and the mobile launcher |

Run from the Workbench root.

```bash
# Check the references even with a fresh shallow checkout.
python scripts/check_upstreams.py
# Compare the references with current fork heads when online.
python scripts/check_upstreams.py --online
# Materialize just the selected fork at its recorded commit.
git submodule update --init --depth 1 -- runtimes/rea
```

`changed` in the online check means the fork head differs from the pin.
An initialized component must match the pin and have clean tracked files.
REA's optional provider dependencies are registered and initialized in the
REA checkout. Select them by path only when the provider needs them.

If an older clone has populated component directories, use a fresh shallow
Workbench clone in a separate directory. Move any local changes, builds,
helpers, or state to their intended locations before retiring the older clone.
The previous integration commits remain available in the repository history.

## Update one component

1. Work in a separate checkout of the corresponding fork. Compare the existing
   fork with the selected official release or commit. Preserve user adaptations,
   upstream fixes, licenses, and notices. Record the selected revision and
   reconcile any conflicts in the fork.
2. Run the fork's relevant checks and integrate its PR. Record the tested commit
   that is now available in the fork. Use the exact revision when updating the
   Workbench pointer.
3. Initialize the affected Workbench component and stage its new Git reference.
   The example below uses REA. Replace `<fork-commit>` with the verified SHA.

   ```bash
   git submodule update --init --depth 1 -- runtimes/rea
   git -C runtimes/rea fetch --depth 1 origin <fork-commit>
   git -C runtimes/rea checkout --detach <fork-commit>
   git add -- runtimes/rea
   python scripts/check_upstreams.py
   ```

4. Run the matching [integration checks](../docs/adr/TESTS.md). Report the fork
   checks and the Workbench boundary evidence on the PR. Advance each pointer
   through its own reviewed change when the components evolve independently.

## Publish changes to the shared 100x skills

Edit Project Mapper, New Scope, Execute Scope, and QA Scope under `skills/`.
Generate their counterparts and the Claude plugin in a separate 100x checkout.

```bash
python scripts/sync_100x_skills.py --checkout ../100x-engineer-skill
node ../100x-engineer-skill/scripts/build-claude-plugin.mjs
python scripts/sync_100x_skills.py --check --checkout ../100x-engineer-skill
```

Validate and integrate the generated files in the fork, then pin that commit in
the Workbench change and check parity with `python scripts/sync_100x_skills.py --check`.
Skill synchronization to agent profiles is a separate, explicit operation.
