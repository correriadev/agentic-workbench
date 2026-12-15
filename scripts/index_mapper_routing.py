"""Build or check the document projection of a Project Mapper graph."""

import argparse
import json
import re
from pathlib import Path

from document_graph import unique_object
from generate_docs_graph import write_atomic


TOPIC_FOLDERS = {"architecture", "contracts", "infrastructure", "configuration", "cross-cutting", "domains"}
ROLES = {"entrypoint", "enforcement", "writer", "observer", "test"}
BLOCK = re.compile(r"^ {0,3}```mapper-routing[ \t]*\n(.*?)^ {0,3}```[ \t]*$", re.M | re.S)
TITLE = re.compile(r"^# (.+)$", re.M)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def is_text(value):
    return isinstance(value, str) and bool(value.strip())


def source_file(root, path):
    if not is_text(path) or Path(path).is_absolute() or ".." in Path(path).parts:
        return False
    target = (root / path).resolve()
    return target.is_relative_to(root) and target.is_file()


def build_documents(docs, target):
    """Project generated topic metadata while leaving section edges untouched."""
    documents = {}
    for folder in sorted(TOPIC_FOLDERS):
        for page in sorted((docs / folder).rglob("*.md")):
            content = page.read_text(encoding="utf-8-sig")
            blocks = BLOCK.findall(content)
            if not blocks:
                continue
            location = page.relative_to(docs).as_posix()
            require(len(blocks) == 1, f"{location}: expected one mapper-routing block")
            data = json.loads(blocks[0], object_pairs_hook=unique_object)
            require(isinstance(data, dict), f"{location}: metadata must be an object")
            doc_id, aliases = data.get("id"), data.get("aliases")
            require(is_text(doc_id) and doc_id not in documents, f"{location}: invalid or duplicate page ID")
            require(isinstance(aliases, list) and all(map(is_text, aliases)), f"{location}: invalid aliases")
            sources, related = data.get("sources", []), data.get("related", [])
            require(isinstance(sources, list) and isinstance(related, list), f"{location}: invalid routes")
            for source in sources:
                require(isinstance(source, dict), f"{location}: invalid source route")
                role = source.get("role")
                require(is_text(role) and role in ROLES, f"{location}: invalid source role")
                require(source_file(target, source.get("path")) and is_text(source.get("locator")),
                        f"{location}: unresolved source path or missing locator: {source}")
            for edge in related:
                require(isinstance(edge, dict) and set(edge) == {"target", "when"}
                        and all(map(is_text, edge.values())), f"{location}: invalid related route")
            title = TITLE.search(content)
            require(title, f"{location}: missing page title")
            document = {"id": doc_id, "path": location, "title": title[1], "aliases": sorted(aliases)}
            if related:
                document["related"] = sorted(related, key=lambda edge: (edge["target"], edge["when"]))
            documents[doc_id] = document
    require(documents, "No Project Mapper topic metadata found")
    for document in documents.values():
        for edge in document.get("related", []):
            require(edge["target"] in documents, f"{document['id']}: unresolved related page {edge['target']}")
    return [documents[key] for key in sorted(documents)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docs", type=Path)
    parser.add_argument("--target", type=Path, required=True, help="Root of the mapped source snapshot")
    parser.add_argument("--write", action="store_true", help="Update only the document projection")
    args = parser.parse_args()
    path = args.docs / ".graph.json"
    try:
        graph = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
        require(isinstance(graph, dict) and all(isinstance(graph.get(key), list) for key in ("nodes", "edges")),
                "Expected a section graph with nodes and edges")
        documents = build_documents(args.docs.resolve(), args.target.resolve())
        if args.write and graph.get("documents") != documents:
            graph["documents"] = documents
            write_atomic(path, (json.dumps(graph, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        else:
            require(graph.get("documents") == documents, "Document projection differs from topic metadata")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Validated {len(documents)} Project Mapper document routes.")


if __name__ == "__main__":
    main()
