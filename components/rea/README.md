# REA

The `correriadev/rea` fork maintains the CLI, MCP server, investigation graphs,
and governance rules. Workbench uses the evidence bundle produced by REA to
initialize an independent suite with Journey Verifier. [REA fork](https://github.com/correriadev/rea)

## Using the integration

1. From the Workbench root, initialize the pinned commit with
   `git submodule update --init --depth 1 -- runtimes/rea`.
2. Build the fork and run the CLI at `runtimes/rea/scripts/rea.mjs`.
   For MCP, configure the client with Node and the absolute path to that
   launcher, followed by `mcp`. [Installation and configuration](../../docs/adr/guides/REA-INTEGRATION.md)
3. Generate the bundle during analysis with `--evidence_output <bundle.json>` and
   verify it with `inspect-evidence-bundle`. Pass the file to
   `python skills/journey-verifier/scripts/init_suite.py --bundle <bundle.json> <suite-directory>`.

The `test_rea_handoff.py` test verifies this flow with the built CLI and a static
test target. The generated suite still needs the journeys and assertions the
project requires.

Develop the runtime in the fork. After validating and integrating the change,
update the reference in `runtimes/rea` and repeat the evidence handoff test.
[Updating forks](../../upstreams/README.md)
