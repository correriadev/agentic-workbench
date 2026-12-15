# Project Documentation

Index of project technical documentation for **Agentic Workbench**. Start with the digest and follow the documentation graph to the relevant behavior and evidence. The [current Project Mapper](../skills/project-mapper/SKILL.md) uses Markdown, a digest and a document graph. The three research guides below describe the earlier design.

## Documentation Index

| Document | Description | Reading |
|----------|-------------|----------|
| [**.digest.md**](./.digest.md) | Fast-path machine-readable orientation digest (stack, test commands, rules). | **Mandatory** |
| [**.graph.json**](./.graph.json) | Macro relation graph index for agent topology navigation and 1-hop routing. | **Mandatory** |
| [**ARCHITECTURE.md**](./adr/ARCHITECTURE.md) | Architecture, folder organization, and code patterns for the project. | **Mandatory** |
| [**TESTS.md**](./adr/TESTS.md) | Testing strategies, patterns, and execution commands. | **Mandatory** |
| [**WORKBENCH.md**](./adr/guides/WORKBENCH.md) | Workbench run lifecycle, recovery, and pilot procedures. | Optional |
| [**PROJECT-MAPPER-RESEARCH.md**](./adr/guides/PROJECT-MAPPER-RESEARCH.md) | Reverse-engineering research and falsification plan for the proposed standalone Project Mapper skill. | Optional |
| [**PROJECT-MAPPER-METHOD.md**](./adr/guides/PROJECT-MAPPER-METHOD.md) | Comparative research and architecture recovery method. | Optional |
| [**PROJECT-MAPPER-VALIDATION.md**](./adr/guides/PROJECT-MAPPER-VALIDATION.md) | Historical proposal for a local graph prototype. | Optional |

## Recommended Reading Order

If an exact path is supplied, read it directly. Otherwise use this order:

1. **.digest.md** — fast AI orientation (architecture pattern, stack, test commands).
2. **.graph.json** — macro relation graph index for 1-hop document lookup.
3. Selected ADR or feature documents only when their design context is required.
