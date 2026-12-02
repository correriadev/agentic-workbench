# 100x Engineer Skill

Workbench is the canonical source of Project Mapper, New Scope, Execute Scope,
and QA Scope. The `correriadev/100x-engineer-skill` fork packages generated
copies of these four skills in the CLI and the Claude plugin. [100x fork](https://github.com/correriadev/100x-engineer-skill)

## Using the integration

Run from the Workbench root.

```bash
git submodule update --init --depth 1 -- runtimes/100x
python scripts/sync_100x_skills.py --check
node runtimes/100x/bin/100x.mjs help workbench
```

The `100x workbench` command exposes the engineering tools through the
`mapper`, `scope`, `execute`, and `qa` subcommands. When the fork is initialized,
`sync_skills.py` also distributes the 100x-specific skills. The
`test_packaged_100x.py` test verifies the candidate's identity through the packaged CLI,
including when the project changes directories.

Edit the four skills in `skills/` and run `sync_100x_skills.py --checkout`
pointing to a separate clone of the fork. Regenerate the plugin, integrate the
fork's PR, and update the reference in `runtimes/100x`. [Publishing the copies](../../upstreams/README.md#publish-changes-to-the-shared-100x-skills)
