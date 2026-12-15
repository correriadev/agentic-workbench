# Consult the project map

Follow any supplied paths first. Use `docs/.digest.md` to find a goal or
symptom and `docs/.graph.json` to trace dependencies and callers between
Markdown sections. Check the decisive code and tests at the intended revision.
Keep the map read-only. For stale or missing links consult `docs/README.md`,
the root README, manifests and source. Report material gaps.

Use [source-ref](graph-cli.md#current-source-references) to bind the inspected
source range. Include an expected content ID when available. Attach the
document path, section, conditions and gaps to `details.project_mapper`.
Use `node_sources` to link current evidence. Distinguish existing behavior,
proposals and hypotheses. Resolve gaps that block the acceptance criteria.
