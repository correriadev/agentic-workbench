# Standard Document Template

Use this template for any `docs/feature/*.md` or `docs/adr/*.md` file that is not `README.md`, `ARCHITECTURE.md`, or `TESTS.md`. Adapt all content (languages, commands, tools) to the project's actual stack.

---

## RULES BEFORE WRITING

- REQUIRED: Generate each `json` and `graph` payload on one physical line using compact JSON, without indentation or formatting line breaks. Keep the Markdown fences on separate lines.
- REQUIRED: Apply [TOTAL CONTEXT BUDGET](../SKILL.md#total-context-budget): at most 10,000 characters for the entire file, with no exclusions.
- REQUIRED: One document covers exactly **one** business domain, module, or architectural layer.
- PROHIBITED: Mixing unrelated topics in a single file.
- REQUIRED: Cross-reference complementary ADRs back to `ARCHITECTURE.md`; apply the shared total size limit.
- REQUIRED: Cross-reference section at the end listing related `docs/` files.
- REQUIRED: For consequential domain or behavior claims in feature documents only, read [ONTOLOGY-RULES.md](./ONTOLOGY-RULES.md) and include `knowledge` inside the feature `graph` as specified there. Omit the entire graph for ADRs. Keep uncertainty and evidence status explicit, including when every source is LLM-generated.
- Where a verifying test exists, connect invariant `rule` entities in `knowledge` to it using `evidence[].kind: "test_definition"` with `source` and `locator` (exact test name/symbol). Otherwise report the gap.

---

## Source routes for combined publication

Use routing arrays by role:

- `entrypoints`: public or runtime entry files agents should inspect first.
- `registration_files`: registries, factories, dependency injection, exports, or command maps changed when extending the feature.
- `reference_files`: smallest representative implementations to copy as patterns.
- `code_files`: remaining production files defining the feature.
- `test_files`: test definitions for feature behavior and integration; listing a file does not prove execution or passing results.

REQUIRED: Use project-relative paths, remove duplicates across arrays, and list only files that exist.
REQUIRED: Use empty arrays when a routing role does not apply. Populate `knowledge` following ONTOLOGY-RULES.md when consequential claims apply; otherwise omit that property. Keep all fields in this single graph block.
PROHIBITED: Copying these source paths into YAML `edges`, `.digest.md`, or `.graph.json`.
REQUIRED: For ADR documents, omit the entire embedded `graph` block; source routing belongs only to feature documents.
ALLOWED: `read` remains optional for ADR-to-ADR edges when no feature routing policy is required.

## Page outline

````markdown
---
doc_type: [feature or adr]
domain: [domain name]
stack: [list of relevant technologies]
node_id: "[type]:[slug]"
tags: [tag1, tag2]
edges:
  - relation: [implements | depends_on | tested_by | references | child_of]
    target: "[target_node_id]"
    read: [must | optional]
    when: "[required only for optional, max 300 chars]"
updated: YYYY-MM-DD
---
```graph
{"node_id":"[type]:[slug]","domain":"[domain name]","implements":["adr:architecture"],"tested_by":["adr:tests"],"entrypoints":["relative/path/to/public-entrypoint.ts"],"registration_files":["relative/path/to/registry-or-factory.ts"],"reference_files":["relative/path/to/representative-implementation.ts"],"code_files":["relative/path/to/source1.ts"],"test_files":["relative/path/to/test1.test.ts"],"knowledge":{"schema_version":1,"entities":[],"claims":[]}}
```

# [Document Title]
[One sentence stating the purpose of this document.]

## Contracts and dependencies
[Name the operations or resources, parties, payloads, errors, ownership and effective activation. Link shared inventories and document differences. Cover generated, asynchronous and maintenance paths.]

## Controls
[Show the sequence that actually runs, identities, policy exceptions and rejection effects. Link shared chains.]

## Decisions and scenarios
[Apply the decision test in ARCHITECTURE-RULES.md. Name the business promise, choice, scope, consequences and basis. Give the scenario a stable heading readers can find from an effect. Link a shared ADR instead of duplicating its rationale.]

| Starting condition and input | Decisive rule | Immediate result | Durable and deferred effects | Proof or missing evidence |
|---|---|---|---|---|
| [Actor, state and profile] | [Decision and exception] | [Return, rejection or error] | [Committed, prevented or uncertain effects] | [Test and decisive source locators] |

## Implementation and verification
[Link responsibilities to symbols and files, including registrations, infrastructure and settings. Show which checks cross the real boundary, what is simulated and what remains unknown. Omit unrelated sections. Include a folder view or procedure only when useful.]

## REFERENCES

- [Architecture](../adr/ARCHITECTURE.md) — [shared decision or boundary]
- [Tests](../adr/TESTS.md) — [relevant verification strategy]
````
