#!/usr/bin/env python3
"""
generate_docs_graph.py
----------------------
Extracts the relationship graph from Markdown files in `docs/`
and creates or updates `docs/.graph.json` in a compact, token-optimized format.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from document_graph import graph_block, unique_object
from inventory_repo import Snapshot, write_atomic
from scan_files import MappingError

ROUTING_FIELDS = (
    "entrypoints",
    "registration_files",
    "reference_files",
    "code_files",
    "test_files",
)
MICROGRAPH_FIELDS = ("node_id", "domain", "implements", "tested_by", *ROUTING_FIELDS)
PROJECT_RELATIONS = {"depends_on", "provides_to"}


def validate_feature_micrograph(data, node_id: str, file_path: Path, base_dir: Path, source_exists=None):
    for field in MICROGRAPH_FIELDS:
        if field not in data:
            raise ValueError(f"Missing micrograph field '{field}' in {file_path}")

    if data["node_id"] != node_id:
        raise ValueError(
            f"Micrograph node_id '{data['node_id']}' does not match '{node_id}' in {file_path}"
        )

    for field in ("implements", "tested_by", *ROUTING_FIELDS):
        if not isinstance(data[field], list):
            raise ValueError(f"Micrograph field '{field}' must be an array in {file_path}")

    seen_paths = set()
    project_root = base_dir.resolve()
    routes = []
    for field in ROUTING_FIELDS:
        for route in data[field]:
            if not isinstance(route, str) or not route:
                raise ValueError(f"Invalid routing path in '{field}' in {file_path}")
            if route in seen_paths:
                raise ValueError(f"Duplicate routing path '{route}' in {file_path}")
            seen_paths.add(route)
            routes.append(route)

    for route in routes:
        if source_exists is not None:
            if not source_exists(route):
                raise ValueError(f"Unresolved routing path '{route}' in the selected snapshot for {file_path}")
            continue
        target = (project_root / route).resolve()
        if not target.is_relative_to(project_root) or not target.is_file():
            raise ValueError(f"Unresolved routing path '{route}' in {file_path}")

def parse_markdown_file(file_path: Path, base_dir: Path, source_exists=None):
    rel_path = file_path.relative_to(base_dir).as_posix()
    content = file_path.read_text(encoding="utf-8")

    frontmatter = {}
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if fm_match:
        fm_text = fm_match.group(1)
        try:
            frontmatter = json.loads(fm_text, object_pairs_hook=unique_object)
        except json.JSONDecodeError:
            try:
                import yaml
            except ImportError as error:
                raise ValueError(
                    f"PyYAML is needed for legacy YAML frontmatter in {file_path}; "
                    "JSON-object frontmatter works with the standard library"
                ) from error
            try:
                frontmatter = yaml.safe_load(fm_text)
            except yaml.YAMLError as error:
                raise ValueError(f"Invalid YAML frontmatter in {file_path}: {error}") from error
        if frontmatter is None:
            frontmatter = {}
        if not isinstance(frontmatter, dict):
            raise ValueError(f"YAML frontmatter must be an object in {file_path}")

    # Extract the main title (# Title)
    title = file_path.stem.replace("_", " ").replace("-", " ").title()
    title_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if title_match:
        title = title_match.group(1).strip()
    elif "title" in frontmatter:
        title = frontmatter["title"]

    doc_type = frontmatter.get("doc_type")
    if "feature/" in rel_path:
        doc_type = "feature"
    elif not doc_type:
        if "adr/" in rel_path:
            doc_type = "adr"
        elif "specs/" in rel_path:
            doc_type = "spec"
        else:
            doc_type = "doc"

    node_id = frontmatter.get("node_id")
    if not node_id:
        slug = file_path.stem.lower().replace("_", "-")
        node_id = f"{doc_type}:{slug}"

    tags = frontmatter.get("tags", [])
    if not isinstance(tags, list):
        tags = []

    node = {
        "id": node_id,
        "type": doc_type,
        "title": title,
        "path": rel_path,
        "tags": tags
    }

    edges = []
    # 1. Process edges from YAML frontmatter
    fm_edges = frontmatter.get("edges", [])

    if doc_type == "feature":
        must_read = []
        optional_docs = []
        seen_routing_targets = {}

        if not isinstance(fm_edges, list):
            raise ValueError(f"Feature frontmatter 'edges' must be an array in {file_path}")

        for edge in fm_edges:
            if not isinstance(edge, dict) or "target" not in edge:
                raise ValueError(f"Invalid feature frontmatter edge in {file_path}")

            target = edge["target"]
            if not isinstance(target, str) or not target.strip():
                raise ValueError(f"Invalid edge target in {file_path}")

            relation = edge.get("relation", "references")
            edges.append({
                "source": node_id,
                "target": target,
                "relation": relation
            })

            has_read = "read" in edge
            has_when = "when" in edge
            read_val = edge.get("read")
            when_val = edge.get("when")

            if has_read and read_val not in ("must", "optional"):
                raise ValueError(
                    f"Invalid read value '{read_val}' for target '{target}' in {file_path}. Must be 'must' or 'optional'."
                )

            if has_read and target in seen_routing_targets:
                if seen_routing_targets[target] != read_val:
                    raise ValueError(
                        f"Target '{target}' cannot be classified as both must and optional in {file_path}"
                    )
                raise ValueError(
                    f"Duplicate routing target '{target}' in {file_path}"
                )

            if read_val == "must":
                if has_when:
                    raise ValueError(
                        f"Target '{target}' with 'read: must' cannot include 'when' in {file_path}"
                    )
                seen_routing_targets[target] = "must"
                must_read.append(target)

            elif read_val == "optional":
                if not has_when or when_val is None or not isinstance(when_val, str) or not when_val.strip():
                    raise ValueError(
                        f"Missing required 'when' for optional read target '{target}' in {file_path}"
                    )
                when_clean = when_val.strip()
                if len(when_clean) > 300:
                    raise ValueError(
                        f"'when' exceeds 300 characters ({len(when_clean)} chars) for optional target '{target}' in {file_path}"
                    )
                seen_routing_targets[target] = "optional"
                optional_docs.append({
                    "target": target,
                    "description": when_clean
                })
            elif has_when:
                raise ValueError(
                    f"Target '{target}' in {file_path} specifies 'when' without 'read: optional'"
                )

        node["related_docs"] = {
            "must_read": must_read,
            "optional": optional_docs
        }
    else:
        # Non-feature nodes: omit related_docs
        if isinstance(fm_edges, list):
            for edge in fm_edges:
                if isinstance(edge, dict) and "target" in edge:
                    edges.append({
                        "source": node_id,
                        "target": edge["target"],
                        "relation": edge.get("relation", "references")
                    })

    # Read the same fenced graph used by the ontology validator.
    try:
        gb_data = graph_block(content)
    except ValueError as error:
        raise ValueError(f"Invalid micrograph in {file_path}: {error}") from error
    if doc_type == "feature":
        if gb_data is None:
            raise ValueError(f"Missing required feature micrograph in {file_path}")
        validate_feature_micrograph(gb_data, node_id, file_path, base_dir, source_exists)
    if gb_data is not None:
        for relation in ("implements", "depends_on", "tested_by"):
            targets = gb_data.get(relation, [])
            if not isinstance(targets, list):
                targets = [targets]
            for target in targets:
                if target:
                    edges.append({"source": node_id, "target": target, "relation": relation})

    return node, edges

def build_docs_graph(docs_dir: Path, *, source_exists=None):
    nodes = []
    edges = []
    node_ids = set()
    node_paths = {}

    for allowed_dir in (docs_dir / "adr", docs_dir / "feature"):
        if not allowed_dir.exists():
            continue
        for root, _, files in os.walk(allowed_dir):
            for file in files:
                if not file.endswith(".md") or file.startswith("."):
                    continue

                file_path = Path(root) / file
                node, file_edges = parse_markdown_file(file_path, docs_dir.parent, source_exists)

                if node["id"] in node_ids:
                    raise ValueError(
                        f"Duplicate node_id '{node['id']}' in {node_paths[node['id']]} and {node['path']}"
                    )
                nodes.append(node)
                node_ids.add(node["id"])
                node_paths[node["id"]] = node["path"]
                edges.extend(file_edges)

    unique_edges = []
    seen_edges = set()
    for edge in edges:
        edge_key = (edge["source"], edge["target"], edge["relation"])
        if edge_key not in seen_edges:
            seen_edges.add(edge_key)
            unique_edges.append(edge)

    # Validate routing targets for feature nodes
    for node in sorted(nodes, key=lambda n: n["id"]):
        if "related_docs" in node:
            for target in sorted(node["related_docs"].get("must_read", [])):
                if target not in node_ids:
                    raise ValueError(
                        f"Unresolved routing target '{target}' in '{node['id']}'"
                    )
            for item in sorted(node["related_docs"].get("optional", []), key=lambda x: x["target"]):
                if item["target"] not in node_ids:
                    raise ValueError(
                        f"Unresolved routing target '{item['target']}' in '{node['id']}'"
                    )

    unresolved = sorted(
        (edge for edge in unique_edges if edge["target"] not in node_ids),
        key=lambda edge: (edge["source"], edge["relation"], edge["target"]),
    )
    if unresolved:
        edge = unresolved[0]
        raise ValueError(
            f"Unresolved edge target '{edge['target']}' from '{edge['source']}' ({edge['relation']})"
        )

    nodes.sort(key=lambda node: node["id"])
    unique_edges.sort(key=lambda edge: (edge["source"], edge["relation"], edge["target"]))

    return {
        "nodes": nodes,
        "edges": unique_edges
    }


def load_related_projects(graph_path: Path):
    if not graph_path.exists():
        return []

    existing_graph = json.loads(graph_path.read_text(encoding="utf-8"))
    if not isinstance(existing_graph, dict):
        raise ValueError(f"Invalid graph object in {graph_path}")

    related_projects = existing_graph.get("related_projects", [])
    if not isinstance(related_projects, list):
        raise ValueError(f"related_projects must be an array in {graph_path}")

    seen = set()
    normalized = []
    for entry in related_projects:
        if not isinstance(entry, dict) or set(entry) != {"key", "relation"}:
            raise ValueError(f"Invalid related project entry in {graph_path}")
        key = entry["key"]
        relation = entry["relation"]
        if not isinstance(key, str) or not key.strip() or not isinstance(relation, str) or relation not in PROJECT_RELATIONS:
            raise ValueError(f"Invalid related project key or relation in {graph_path}")
        normalized_key = key.strip()
        pair = (normalized_key, relation)
        if pair in seen:
            raise ValueError(f"Duplicate related project entry in {graph_path}: {pair}")
        seen.add(pair)
        normalized.append({"key": normalized_key, "relation": relation})

    return sorted(normalized, key=lambda entry: (entry["key"], entry["relation"]))

def published_graph(docs_dir, *, source_exists=None):
    graph = build_docs_graph(docs_dir, source_exists=source_exists)
    graph["related_projects"] = load_related_projects(docs_dir / ".graph.json")
    return graph


def graph_bytes(graph):
    return json.dumps(graph, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docs", type=Path, nargs="?", default=Path("docs"))
    parser.add_argument("--check", action="store_true", help="Compare the saved graph without writing")
    parser.add_argument("--run-dir", type=Path, help="Bind source routes to an inventory")
    args = parser.parse_args()
    try:
        if not args.docs.is_dir():
            raise ValueError(f"Directory not found: {args.docs}")
        snapshot = Snapshot.open(args.run_dir.resolve()) if args.run_dir else None
        if snapshot and snapshot.root != args.docs.resolve().parent:
            raise ValueError("Inventory belongs to a different repository")
        output = args.docs / ".graph.json"
        before = output.read_bytes() if output.exists() else None
        graph = published_graph(args.docs, source_exists=snapshot.has_path if snapshot else None)
        encoded = graph_bytes(graph)
        if snapshot:
            snapshot.check_fresh(args.run_dir.resolve())
        if args.check:
            if before != encoded:
                raise ValueError("Saved document graph is out of date")
            print(f"Graph is current at {output}")
            return
        if before != (output.read_bytes() if output.exists() else None):
            raise ValueError("Saved graph changed during generation")
        if before != encoded:
            write_atomic(output, encoded)
        print(f"Graph generated at {output} ({len(graph['nodes'])} nodes, {len(graph['edges'])} edges)")
    except (OSError, ValueError, KeyError, MappingError) as error:
        parser.exit(1, f"Graph generation failed: {error}\n")

if __name__ == "__main__":
    main()
