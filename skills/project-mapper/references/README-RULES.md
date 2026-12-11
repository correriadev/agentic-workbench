# Rules for docs/README.md

Defines strict rules for generating and maintaining `docs/README.md`.

> **Core principle:** `docs/README.md` is **exclusively a navigation index**. It does NOT contain technical explanations, architecture decisions, code examples, component descriptions, or any content that belongs in specialized documents. All technical content lives in the other files inside `docs/`.

---

## EXPECTED OUTPUT

| Field | Value |
|---|---|
| Target file | `docs/README.md` (root of the `docs/` folder) |
| Max size | 10,000 total characters maximum, including all content; see [TOTAL CONTEXT BUDGET](../SKILL.md#total-context-budget) |
| Agent action | Create or update affected sections of `docs/README.md` using the MANDATORY TEMPLATE exactly as specified. |
| When to update | REQUIRED: Every time a document is added, removed, or renamed in `docs/`, update `docs/README.md` in the same operation. |

---

## PROHIBITED CONTENT

REQUIRED: Reject any attempt to include the following content in this file.

| Prohibited content | Where it belongs |
|---|---|
| Architecture diagrams or design decisions | `docs/adr/ARCHITECTURE.md` |
| Code examples, snippets, or commands | The document specific to that topic |
| Explanations of layers, modules, or components | `docs/adr/ARCHITECTURE.md` |
| Test strategies or configurations | `docs/adr/TESTS.md` |
| Installation or environment setup guides | `docs/adr/SETUP.md` (if explicitly approved and it exists) |
| Business rules or domain flows | The document specific to that domain |
| More than 2 sentences per document description | — (exceeds the table limit) |

---

## STRUCTURE RULES

1. **Fixed sections:** REQUIRED: The document contains exactly three sections — introductory header, index table (`## Documentation Index`), and recommended reading order (`## Recommended Reading Order`). PROHIBITED: Any additional section.

2. **Introductory header:** Maximum 2 sentences. State only that this is a navigation index for the project documentation. PROHIBITED: Technical details.

3. **Index table:** Three fixed columns:
   - `Document`: filename with a relative link to the page or relevant anchor.
   - `Description`: maximum **2 sentences**, purely objective — states *what the document is*, not *what it contains in detail*.
   - `Reading`: **`Mandatory`** (bold) for structural and architectural documents; `Optional` for specific guides.

4. **Recommended reading order:** Numbered list suggesting logical sequence:
   - **Exact path supplied**: Read that target directly; use indexes later only for synchronization or related-document discovery.
   - **.digest.md** first for fast AI agent orientation (stack, commands, constraints).
   - **.graph.json** second for macro document topology and 1-hop relation routing.
   - Follow the relevant contract, integration, policy, decision or symptom to its section. Use the architecture and test ADRs for shared context.

5. **Lookup terms:** Use actual operations, flags, counterpart names and outcomes in descriptions or linked section indexes. Link decision owners and scenario variants without copying their content.

6. **Index updates:** REQUIRED: Keep every indexed ADR or feature reachable from this index. Link small sets directly. For larger sets, link to a domain index or overview that routes to its pages. Update affected index links for additions, moves, or deletions and preserve unrelated navigation. Link `COVERAGE.md` in a full repository handoff.

---

## MANDATORY TEMPLATE

REQUIRED: Use the structure below when creating; preserve unaffected content when updating `docs/README.md`. Replace every `[placeholder]` with actual project content.

```markdown
# Project Documentation

Index of project technical documentation for **[Project/Service Name]**. Use the links below to navigate the available documents and graph map topology.

## Documentation Index

| Document | Description | Reading |
|----------|-------------|----------|
| [**.digest.md**](./.digest.md) | Fast-path machine-readable orientation digest (stack, test commands, rules). | **Mandatory** |
| [**.graph.json**](./.graph.json) | Macro relation graph index for agent topology navigation and 1-hop routing. | **Mandatory** |
| [**COVERAGE.md**](./COVERAGE.md) | Repository scope, evidence coverage, and outstanding gaps. | **Mandatory** |
| [**ARCHITECTURE.md**](./adr/ARCHITECTURE.md) | Contracts, dependencies, shared controls, business decisions and their implementation. | **Mandatory** |
| [**TESTS.md**](./adr/TESTS.md) | Testing strategies, patterns, and execution commands. | **Mandatory** |

## Recommended Reading Order

If an exact path is supplied, read it directly. Otherwise use this order:

1. **.digest.md** — fast AI orientation (architecture pattern, stack, test commands).
2. **.graph.json** — macro relation graph index for 1-hop document lookup.
3. Selected ADR or feature documents only when their design context is required.
```

> **Note:** The template shows the minimum for a full handoff. Add rows for domain indexes or individual pages according to the project's organization.
