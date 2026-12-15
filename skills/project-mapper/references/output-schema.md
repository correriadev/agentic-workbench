# Output Layout, `mapper-routing`, and `.graph.json` Schema

Preserve existing target documentation. Only `README.md`, `.digest.md`, and `.graph.json` belong at the map root. Place all generated topic pages under these responsibility folders (adapt names below them and omit empty branches):

```text
docs/
  README.md
  .digest.md
  .graph.json
  architecture/
    boundaries.md
    communication.md
    decisions/
  contracts/
    inbound/
    outbound/
  infrastructure/
    persistence/
    messaging/
    deployment/
  configuration/
    environments/
    features/
    dependencies/
  cross-cutting/
    identity/
    authorization/
    consistency/
  domains/
    {domain}/
      {capability}/
        lifecycle.md
```

## Root Files
- **`README.md`**: Introduces owners, domain vocabulary, and entry points; indexes ambiguous topics locally.
- **`.digest.md`**: Routes symptoms, aliases, and contract families to decisive sections; marks `Complete within scope` or `Partial` with linked open questions.

## `mapper-routing` Block
Place one fenced `mapper-routing` JSON block directly after each topic page's H1 title:

```mapper-routing
{"id":"accounts:access","aliases":["account access","access denied"],"sources":[{"role":"enforcement","path":"src/access.py","locator":"can_access_account"}],"related":[{"target":"identity:sessions","when":"Checking session validity"}]}
```

- **`id`**: Unique stable page ID (keep on rename; retain established `#section` anchors).
- **`aliases`**: Sorted list of search terms a reader would actually query.
- **`sources`**: Only routes that answer a real question. `role` is one of `entrypoint`, `enforcement`, `writer`, `observer`, or `test`; `path` is repository-relative (must also be cited inline in the page's Markdown prose); `locator` names a decisive symbol, assertion, or `#Lx-Ly` line range present in `path`.
- **`related`**: Target page IDs and a short `when` condition.

## `.graph.json` Schema
Write `.graph.json` as compact single-line JSON (no indentation/whitespace) to minimize file size. Use `python3 <skill_dir>/coverage_check.py sync-documents <docs>` to derive and sort `documents` deterministically from `mapper-routing` blocks and compact the file, while maintaining `nodes` and `edges` (shown indented here for readability only):

```json
{
  "nodes": [
    {"id": "accounts:access#rules", "path": "domains/accounts/access/lifecycle.md#rules"},
    {"id": "accounts:access#verification", "path": "domains/accounts/access/lifecycle.md#verification"}
  ],
  "edges": [
    {
      "source": "accounts:access#rules",
      "target": "accounts:access#verification",
      "relation": "verified_by",
      "condition": "test_denied_when_inactive asserts false for inactive accounts"
    }
  ],
  "documents": [
    {
      "id": "accounts:access",
      "path": "domains/accounts/access/lifecycle.md",
      "title": "Account Access",
      "aliases": ["access denied", "account access"],
      "related": [{"target": "identity:sessions", "when": "Checking session validity"}]
    }
  ]
}
```

- **Allowed edge `relation` values:** `requires`, `governed_by`, `publishes`, `consumes`, `implemented_by`, `verified_by`, `contradicts`, `references` (reserve `references` for navigation).
- **`verified_by` rule:** Every page declaring `"role": "test"` in `mapper-routing` requires at least one incident `verified_by` edge with a nonempty `condition` and distinct source/target `path#anchor` endpoints.
- Validate with `python3 <skill_dir>/coverage_check.py <docs> --source <source>`.
