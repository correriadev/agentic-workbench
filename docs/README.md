# Project Documentation

Index of project technical documentation for **Agentic Workbench**. Consult a published project map when available; use this index for the relevant architecture, conventions and testing context.

## Documentation Index

| Document | Description | Reading |
|----------|-------------|----------|
| [**.digest.md**](./.digest.md) | Fast-path machine-readable orientation digest (stack, test commands, rules). | **Mandatory** |
| [**.graph.json**](./.graph.json) | Macro relation graph index for agent topology navigation and 1-hop routing. | **Mandatory** |
| [**ARCHITECTURE.md**](./adr/ARCHITECTURE.md) | Architecture, folder organization, and code patterns for the project. | **Mandatory** |
| [**TESTS.md**](./adr/TESTS.md) | Testing strategies, patterns, and execution commands. | **Mandatory** |
| [**REA-INTEGRATION.md**](./adr/guides/REA-INTEGRATION.md) | REA integration, release updates, runtime selection and compatibility guide. | Optional |
| [**PHONE-HARNESS.md**](./adr/guides/PHONE-HARNESS.md) | Mobile integration, runtime setup, ownership and validation guide. | Optional |
| [**PROJECT-MAPPER-RESEARCH.md**](./adr/guides/PROJECT-MAPPER-RESEARCH.md) | Reverse-engineering research and falsification plan for the proposed standalone Project Mapper skill. | Optional |
| [**PROJECT-MAPPER-REA.md**](./adr/guides/PROJECT-MAPPER-REA.md) | REA source, evidence, traversal and version comparison deep dive. | Optional |
| [**PROJECT-MAPPER-METHOD.md**](./adr/guides/PROJECT-MAPPER-METHOD.md) | Comparative research and architecture recovery method. | Optional |
| [**PROJECT-MAPPER-VALIDATION.md**](./adr/guides/PROJECT-MAPPER-VALIDATION.md) | Local graph contract, refresh and experimental acceptance criteria. | Optional |

## Recommended Reading Order

If an exact path is supplied, read it directly. Otherwise use this order:

1. **.digest.md** — fast AI orientation (architecture pattern, stack, test commands).
2. **.graph.json** — macro relation graph index for 1-hop document lookup.
3. Selected ADR or feature documents only when their design context is required.
