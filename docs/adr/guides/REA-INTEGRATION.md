---
doc_type: adr
domain: reverse-engineering
stack: [nodejs, typescript, mcp]
node_id: "adr:rea-integration"
tags: [rea, integration, upstream, evidence]
edges:
  - relation: child_of
    target: "adr:architecture"
  - relation: references
    target: "adr:tests"
updated: 2026-11-30
---
# REA Integration

## OVERVIEW

Run the pinned REA fork from `components/rea/` for Workbench investigation,
governance, and evidence handoff. The fork maintains its source and test suites.
The Workbench validates the bundle passed to Journey Verifier.

## BASELINE AND OWNERSHIP

| Item | Recorded value |
|---|---|
| Official source | `morluto/rea` |
| Release | `rea-agents-7.0.0` |
| Official release commit | `fc6867c5145d81031fe7637a56b75e4b720f20c9` |
| Previous official baseline | `21cfc809bc9465b4c39d0f14874bdbbd58159f44` |
| Forward delta | 66 commits from the previous official baseline |
| Workbench source | [`correriadev/rea`](https://github.com/correriadev/rea) at the Git reference in `components/rea` |

The [release](https://github.com/morluto/rea/releases/tag/rea-agents-7.0.0) summarizes 1,900 commits since published 6.10.1; much was already integrated. The [actual delta](https://github.com/morluto/rea/compare/21cfc809bc9465b4c39d0f14874bdbbd58159f44...rea-agents-7.0.0) changes 319 files, with most added lines in the contribution manifest. Distinguish this delta from the full release and a complete audit.

The fork carries the 28-file local layer for investigation and governance. Upstream changed `analysisViewPageTooLarge` from `remediationAction` to `narrowing`; the local investigation view already uses `fixedCeilingConstraint` with `narrowing` and needed no migration. A refused page must preserve completed parent Evidence.

Land official updates and adaptations in the REA fork. Update the Workbench
Git reference after validating the fork revision and evidence handoff.
[Component update procedure](../../../upstreams/README.md)

## BUILD AND SELECT THE RUNTIME

Use the Node.js version in the fork's `.nvmrc` and the npm version in
`package.json`. The REA 7.0.0 pin uses Node.js 24.22.1 and npm 11.21.3.

From the Workbench root, initialize the REA fork and build it.

```bash
git submodule update --init --depth 1 -- components/rea
cd components/rea
npm exec --yes --package=npm@11.21.3 -- npm ci --ignore-scripts --no-audit --no-fund
npm exec --yes --package=npm@11.21.3 -- npm run build:cached
node scripts/rea.mjs --version
node scripts/rea.mjs --help
```

The launcher uses compiled artifacts. If a provider needs a dependency under
`third_party/`, initialize it by path inside the REA checkout. The fork manages
its optional Git dependencies.

From the Workbench root, invoke `node components/rea/scripts/rea.mjs`; append `mcp` for MCP stdio. Client registrations require absolute paths to the supported Node executable and this checkout's launcher, using the client's configuration schema. A bare `rea` on `PATH` may select another installation; a matching version does not prove source identity. Bind agent wrappers to this checkout.

## AGENT CONFIGURATION

With the submodule initialized, `scripts/sync_skills.py` distributes the fork's
`reverse-engineer-anything` skill. The skill selects the built fork for
investigation and governance. Preview its distribution before changing agent profiles.

```bash
# CORRECT: From the Workbench root
python scripts/sync_skills.py --skill reverse-engineer-anything --target codex --dry-run --no-prune
```

Configure client registrations as an explicit setup step. The delta improves Codex tool-policy preservation, Claude managed MCP policy, Antigravity project `.agents/mcp_config.json`, client precedence and registration ownership. Registrations pointing to another `rea-agents` install can be refreshed when ownership is identified; unresolved ownership remains unknown. Preserve user policy and the selected REA launcher.

For Copilot in VS Code, select `copilot_cli` or `github-copilot`. The `vscode` and `vscode_local` choices identify the deprecated Local harness. Consult the component's [client configuration](https://github.com/correriadev/rea/blob/main/docs/getting-started/client-configuration.md) before changing a registration; fixture coverage is not proof of an authenticated client session.

## DELIVERY CONTRACTS

These are major-release migration concerns for consumers coming from published 6.10.1. They were already mostly present in the previous Workbench baseline; preserve them when adapting local integrations.

| Surface | Consumer requirement |
|---|---|
| Retained summaries | Large results can return a summary above the default 32 KiB delivery budget. Follow `delivery.next`, or request `detail: "complete"` / CLI `--detail complete` where supported. A compact response does not imply incomplete analysis. |
| CLI retention | Complete overbudget Evidence may be retained in the private cache. `--no-retain` or `REA_CLI_RETAINED_EVIDENCE_BYTES=0` opts out; preserve the returned recovery instructions. |
| Paging | Follow the tool's returned `next_offset`, row count and `has_more` contract. Missing inline rows do not prove that no corresponding evidence exists. |
| Failures | Read `details.failure_kind`, top-level `retry` and limit/remediation metadata. `details.partial_observation_delivery` can locate retained partial observations; do not reinterpret a failure as complete success. |
| Analysis views | Distinguish completeness of the parent Evidence from completeness of a selected page/view. A page refusal can leave a complete parent available for narrower inspection. |
| CLI spelling | Preserve documented spellings, including unchanged `--evidence_output`. Use kebab-case where specified; do not mechanically convert underscores or derive flags from JSON keys. |

See [limits and recovery](https://github.com/correriadev/rea/blob/main/docs/reference/limits-and-recovery.md), the [CLI reference](https://github.com/correriadev/rea/blob/main/docs/getting-started/cli.md) and [view errors](https://github.com/correriadev/rea/blob/main/src/domain/analysisView/analysisViewErrors.ts) for operation-specific behavior.

## CHANGES IN THIS DELTA

| Area | Integration consequence and boundary |
|---|---|
| ZIP and XML | Bounded ZIP central-directory retention and broader `artifact.member_count` enforcement reduce unbounded work. XML refuses nesting above 1,024 levels; this is a fixed ceiling, not a runtime override. Preserve distinctions between adjustable limits, fixed ceilings and partial observations. Older saved Evidence can omit the new optional limit groups. |
| Kubernetes audit | The new reader inventories acquired Kubernetes audit-event JSON, groups events by audit ID and preserves observed stages. It uses bounded reads and checks source identity. This is offline artifact analysis; it does not establish live AKS access or generic application-log querying. |
| Ghidra raw 8051 | Classic 8051 uses `8051:BE:16:default` for one image of at most 64 KiB in CODE space. Banked images, overlays and family variants are outside that contract. Windows Ghidra P0 does not admit 8051; there is no dedicated `verify:ghidra:8051` lane. |
| Kuna | x86-64 PE/COFF input is admitted on Linux/macOS hosts. PE support does not add a Windows host. The selected `KUNA_SPECS`/`SLEIGHHOME` tree participates in profile/cache identity; changing it can require reopening analysis or rebuilding exports. Preserve prior artifacts. REA does not install Kuna. |

See the [Kubernetes reader](https://github.com/correriadev/rea/blob/main/src/artifacts/KubernetesAuditLogArtifactReader.ts), [raw binaries](https://github.com/correriadev/rea/blob/main/docs/providers/raw-binary.md), [Kuna provider](https://github.com/correriadev/rea/blob/main/docs/kuna-provider.md). Upstream reports real Kuna 1.1000 verification on macOS arm64; that does not validate the Workbench candidate or other platforms.

## VERIFICATION AND LIMITS

The Workbench workflow builds the pinned fork and checks its evidence handoff.
Run investigation, governance, registration, and artifact-reader checks in the
fork when changing the component. Use isolated client homes and set
`TURBO_TELEMETRY_DISABLED=1` and `DO_NOT_TRACK=1` for unattended checks.
[Workbench workflow](../../../.github/workflows/integration.yml)

Verify the built CLI's evidence handoff from the Workbench root.

```bash
test -f components/rea/dist/cli-runtime/cli.js
python -m unittest discover -s tests -p 'test_rea_handoff.py' -v
python -m unittest discover -s scripts -p 'test_sync_skills.py'
python scripts/check_upstreams.py
```

The handoff fixture checks authenticated Evidence and a separate Journey Verifier suite without executing its static target. A missing build skips the fixture. Record the exact candidate and observed
result when running it.

Native Ghidra/Kuna execution, macOS/Windows behavior, authenticated agent clients, browser/device sessions and live cloud targets remain unvalidated by source inspection and isolated fixtures. Run their specific checks only in an identified suitable environment; report gaps explicitly.

## REFERENCES

- [**ARCHITECTURE.md**](../ARCHITECTURE.md): Component ownership and architectural boundaries.
- [**TESTS.md**](../TESTS.md): Verification and evidence rules.
- [**PHONE-HARNESS.md**](PHONE-HARNESS.md): Complementary mobile runtime and target-selection guide.
