#!/usr/bin/env python3
"""Check a portable documentation handoff and its optional source inventory."""

import argparse
from collections import Counter
from hashlib import file_digest, sha256
from html import unescape
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import sys
from urllib.parse import unquote, urlsplit

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import graph_store
from document_graph import unique_object
from generate_docs_graph import graph_bytes, published_graph
from inventory_repo import Snapshot, json_bytes, remove_run, run_owner, sensitive_file, write_atomic
from investigation import combined_requirements, required_projections
from pipeline import load, safe_path
from project_mapper import (check_plan, decision_fingerprint, graph_fingerprint, graph_stamp, output_paths,
                            replace_readme, verify_local_state, write_lock, write_readme)
from publication_artifacts import publication_workspace
from scan_files import MappingError, canonical, dependency_source
from validate_ontology import Validator


REQUIRED_DOCS = {
    "README.md", ".digest.md", ".graph.json", "COVERAGE.md",
    "adr/ARCHITECTURE.md", "adr/TESTS.md",
}
LINK = re.compile(r"\[[^\]\n]+\]\(\s*(<[^>\n]+>|[^)\s]+)")
REFERENCE = re.compile(r"(?m)^ {0,3}\[[^\]\n]+\]:\s+(<[^>\n]+>|[^\s]+)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?$")
SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
ANCHOR = re.compile(r"<(?:[a-z][\w:-]*\b[^>]*?\sid|a\b[^>]*?\sname)\s*=\s*"
                    r"(?:\"([^\"]+)\"|'([^']+)'|([^\s\"'`=<>]+))", re.I)
ROOT_NAVIGATION = ("README.md", "AGENTS.md", "CLAUDE.md")
REVIEW_RECORD = "review-decision.json"
SOURCE_REVIEW = "source-review.json"


def read_markdown(path, *, limit=10000):
    text = path.read_text(encoding="utf-8")
    if len(text) > limit:
        raise ValueError(f"{path} exceeds {limit:,} characters")
    return text


def markdown_prose(text):
    prose = []
    opened = None
    for line in text.splitlines():
        fence = FENCE.match(line)
        if fence:
            marker = fence[1]
            if opened and marker.startswith(opened) and not line[fence.end():].strip():
                opened = None
            elif not opened:
                opened = marker
            continue
        if not opened:
            prose.append(line)
    return "\n".join(prose)


def local_links(text, document):
    content = markdown_prose(text)
    for expression in (LINK, REFERENCE):
        for match in expression.finditer(content):
            target = urlsplit(match[1].strip("<>"))
            if not target.scheme and not target.netloc and (target.path or target.fragment):
                path = (document.parent / unquote(target.path)).resolve() if target.path else document
                yield path, unquote(target.fragment)


def require_fragment(path, fragment, origin, cache):
    if not fragment or path.suffix.lower() != ".md" or fragment.startswith(":~:text="):
        return
    if path not in cache:
        prose = markdown_prose(path.read_text(encoding="utf-8"))
        prose = re.sub(r"<!--.*?-->", "", prose, flags=re.S)
        prose = re.sub(r"\A---\n.*?\n---[ \t]*(?:\n|$)", "", prose, count=1, flags=re.S)
        explicit = [unescape(next(value for value in match.groups() if value is not None))
                    for match in ANCHOR.finditer(re.sub(r"`[^`\n]*`", "", prose))]
        headings = set()
        lines = prose.splitlines()
        for offset, line in enumerate(lines):
            match = HEADING.match(line)
            if match:
                title = match[1]
            elif line.strip() and offset + 1 < len(lines) and SETEXT.fullmatch(lines[offset + 1]):
                title = line.strip()
            else:
                continue
            title = re.sub(r"\[([^\]]+)\]\([^)]+\)|<[^>]+>", r"\1", title)
            slug = re.sub(r"[^\w -]", "", unescape(title).lower()).replace(" ", "-")
            anchor, suffix = slug, 1
            while anchor in headings:
                anchor = f"{slug}-{suffix}"
                suffix += 1
            headings.add(anchor)
        cache[path] = Counter(explicit + list(headings))
    if cache[path][fragment] != 1:
        raise ValueError(f"Missing or ambiguous documentation anchor in {origin}: {path}#{fragment}")


def validate_navigation(docs, graph, workdir=None):
    root = docs.parent
    index = docs / "README.md"
    anchors = {}
    for filename in ROOT_NAVIGATION:
        entry = root / filename
        text = entry.read_text(encoding="utf-8")
        links = list(local_links(text, entry))
        check_working_references(entry, text, links, workdir)
        if not any(path == index for path, _ in links) and "`docs/README.md`" not in text:
            raise ValueError(f"{filename} needs a route to docs/README.md")
        for path, fragment in links:
            if fragment and path.is_relative_to(docs) and path.is_file():
                require_fragment(path, fragment, entry, anchors)

    visited = set()
    pending = [index]
    reachable = {index}
    while pending:
        owner = pending.pop()
        if owner in visited:
            continue
        visited.add(owner)
        text = read_markdown(owner, limit=3000 if owner == docs / ".digest.md" else 10000)
        links = list(local_links(text, owner))
        check_working_references(owner, text, links, workdir)
        for destination, fragment in links:
            if not destination.is_relative_to(docs):
                continue
            if not destination.exists():
                raise ValueError(f"Missing documentation link in {owner}: {destination}")
            require_fragment(destination, fragment, owner, anchors)
            reachable.add(destination)
            if destination.is_file() and destination.suffix == ".md":
                pending.append(destination)

    required = {docs / item for item in REQUIRED_DOCS}
    required.update(root / node["path"] for node in graph["nodes"])
    missing = sorted(required - reachable)
    if missing:
        paths = ", ".join(path.relative_to(root).as_posix() for path in missing[:8])
        raise ValueError(f"Unreachable from docs/README.md: {paths}")
    return reachable


def check_working_references(document, text, links, workdir):
    if workdir is None:
        return
    if document.resolve().is_relative_to(workdir):
        raise ValueError(f"Save the official document outside the working directory: {document}")
    literal = re.escape(str(workdir))
    if re.search(literal + r"(?![\w.-])", unquote(text)) or any(
        path.is_relative_to(workdir) for path, _ in links
    ):
        raise ValueError(f"Replace temporary references with durable evidence in {document}")


def validate_coverage(docs, run_dir, snapshot):
    rows = json.loads((run_dir / "coverage.json").read_text(encoding="utf-8"),
                      object_pairs_hook=unique_object)
    if not isinstance(rows, list):
        raise ValueError("coverage.json must be an array")
    directories = {json.loads(line)["path"] for line in
                   (run_dir / "directories.jsonl").read_text(encoding="utf-8").splitlines()}
    rules = {"path": {}, "directory": {}}
    anchors = {}
    for row in rows:
        if not isinstance(row, dict) or len({"path", "directory"} & row.keys()) != 1:
            raise ValueError("Each coverage row needs one path or directory")
        field = "path" if "path" in row else "directory"
        scope = row[field]
        allowed = snapshot.entries if field == "path" else directories
        if not isinstance(scope, str) or scope not in allowed or scope in rules[field]:
            raise ValueError(f"Unknown or duplicate coverage {field}: {scope}")
        status = row.get("status")
        reference = row.get("document", "")
        if status not in ("documented", "grouped", "gap") or not isinstance(reference, str):
            raise ValueError(f"Invalid coverage disposition for {scope}")
        if (status in {"grouped", "gap"} or field == "directory") and (
            not isinstance(row.get("reason"), str) or not row["reason"].strip()
        ):
            raise ValueError(f"Coverage disposition needs a reason for {scope}")
        path, _, fragment = reference.partition("#")
        target = (docs.parent / path).resolve()
        if not target.is_relative_to(docs) or target.suffix != ".md" or not target.is_file():
            raise ValueError(f"Unresolved documentation owner for {scope}")
        require_fragment(target, unquote(fragment), scope, anchors)
        rules[field][scope] = status

    counts, missing = Counter(), []
    for path in snapshot.entries:
        status = rules["path"].get(path)
        if status is None:
            for parent in PurePosixPath(path).parents:
                status = rules["directory"].get(parent.as_posix())
                if status is not None:
                    break
        if status is None:
            missing.append(path)
        else:
            counts[status] += 1
    if missing:
        raise ValueError(f"Inventory paths without a disposition ({len(missing)}): {', '.join(missing[:8])}")
    source_id = snapshot.revision if snapshot.mode == "commit" else snapshot.basis["identity"]
    if source_id not in read_markdown(docs / "COVERAGE.md"):
        raise ValueError("COVERAGE.md needs the inventoried commit or source fingerprint")
    return dict(counts)


def validate_source_graph(run_dir, snapshot):
    binding = load(safe_path(run_dir, "published-graph.json"))
    path = Path(binding["path"])
    expected = {snapshot.root / ".project-mapper/graph.sqlite", snapshot.root / ".project-agent/map/graph.sqlite"}
    owner = run_owner(run_dir, snapshot.root)
    stage = safe_path(run_dir, "run-" + owner["run_id"], directory=True)
    refresh_target = None
    if stage.is_dir():
        target = load(safe_path(stage, "graph-target.json"))
        if target.get("defer_promotion") is True:
            if Path(target["path"]) not in expected:
                raise ValueError("Invalid destination for the staged refresh")
            expected = {safe_path(stage, "candidate.sqlite")}
            refresh_target = (stage, target)
    if path not in expected or path.resolve() != path or binding["snapshot"] != snapshot.basis:
        raise ValueError("Source graph binding does not match the documentation snapshot")
    before = path.stat()
    with graph_store.database(path) as connection:
        graph_store.check_integrity(connection)
        info = graph_store.metadata(connection, "snapshot", "plan", "accepted_shards", "investigation_run")
        if info.get("investigation_run") != stage.name or "sha256" not in binding:
            raise ValueError("Source candidate does not belong to this combined run")
        accepted = info["accepted_shards"]
        requirements = required_projections(info["plan"], accepted)
        validate_graph_projections(connection, requirements)
    graph_sha256 = graph_fingerprint(path)["sha256"]
    if graph_sha256 != binding["sha256"]:
        raise ValueError("Source candidate differs from the combined publication")
    check_candidate_plan(stage, info["plan"], accepted)
    after = path.stat()
    if (info["snapshot"] != snapshot.basis or not os.path.samestat(before, after)
            or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
        raise ValueError("Published source graph changed or belongs to a different snapshot")
    return graph_sha256, requirements, refresh_target


def check_candidate_plan(stage, plan, accepted):
    if load(safe_path(stage, "plan.json")) != plan:
        raise ValueError("Source plan changed since staging. Review the affected questions and rebuild the candidate")
    decisions = load(safe_path(stage, "decisions.json"))
    shards = safe_path(stage, "shards", directory=True)
    for item in plan["questions"]:
        key = item["id"]
        decision = decision_fingerprint(plan["output_language"], item, accepted[key], decisions)
        if decisions.get(key) != decision or load(safe_path(shards, key + ".json")) != accepted[key]:
            raise ValueError(f"Source decision changed for {key}. Review it and rebuild the candidate")


def validate_graph_projections(connection, requirements):
    for (question, requirement_id), requirement in requirements.items():
        if "edge" in requirement:
            edge = requirement["edge"]
            conditions = canonical([edge["condition"]] if edge["condition"] else [])
            evidence_paths = connection.execute("""
                SELECT DISTINCT occurrence.path FROM relationships AS r
                JOIN relationship_observations AS ro ON ro.relationship = r.id
                JOIN observations AS o ON o.id = ro.observation
                JOIN occurrences AS occurrence ON occurrence.id = o.occurrence
                WHERE r.source = ? AND r.type = ? AND r.target = ? AND r.conditions = ?
                    AND r.state = 'resolved' AND r.family = 'semantic'
                    AND o.authority = 'source' AND occurrence.symbol = ?
            """, (edge["source"], edge["relation"], edge["target"], conditions, question)).fetchall()
            if any(sensitive_file(path) or dependency_source(path) for (path,) in evidence_paths):
                raise ValueError(f"Source graph projection cites an unavailable first-party path: {question}/{requirement_id}")
            matched = bool(evidence_paths)
        else:
            task = connection.execute("SELECT status, report FROM tasks WHERE id = ?", (question,)).fetchone()
            matched = (task and task["status"] in {"partial", "blocked"} and
                       requirement["gap"] in json.loads(task["report"])["gap"])
        if not matched:
            raise ValueError(f"Missing source graph projection for {question}/{requirement_id}")


def review_passage(docs, projection, reachable, cache):
    root = docs.parent
    path = safe_path(root, projection["path"])
    excerpt = projection["text"]
    if not path.is_relative_to(docs) or path.suffix != ".md":
        raise ValueError("Projection must name a Markdown file in the handoff")
    if path not in reachable:
        raise ValueError(f"Reviewed documentation must be reachable from docs/README.md: {projection['path']}")
    if path.resolve() != path or not path.is_file():
        raise ValueError("Projection must name a regular handoff file")
    if not isinstance(excerpt, str) or not excerpt.strip():
        raise ValueError("Projection needs the exact reviewed passage")
    if path not in cache:
        cache[path] = path.read_text(encoding="utf-8")
    excerpt = excerpt.strip("\n")
    matching_passages = re.findall(rf"^{re.escape(excerpt)}$", cache[path], re.M)
    if len(matching_passages) != 1:
        raise ValueError(f"Reviewed passage changed, disappeared, or is ambiguous in {projection['path']}")


def validate_source_review(docs, run_dir, snapshot, requirements, reachable):
    content = safe_path(run_dir, SOURCE_REVIEW).read_bytes()
    review = json.loads(content, object_pairs_hook=unique_object)
    if set(review) != {"snapshot", "checks"} or review["snapshot"] != snapshot.basis["identity"]:
        raise ValueError("Source review belongs to a different snapshot")
    checks = review["checks"]
    if not isinstance(checks, list):
        raise ValueError("Source review checks must be an array")
    pending, passages = set(requirements), {}
    for check in checks:
        if not isinstance(check, dict) or set(check) != {"question", "id", "mode", "docs"}:
            raise ValueError("Each source review check needs question, id, mode and docs")
        key = (check["question"], check["id"])
        if not all(isinstance(part, str) for part in key) or key not in pending:
            raise ValueError(f"Unexpected or duplicate source review check: {key}")
        pending.remove(key)
        try:
            projections = check["docs"]
            if check["mode"] not in ("independent", "local") or not isinstance(projections, list) or not projections:
                raise ValueError("Expected a verification mode and at least one reviewed passage")
            for projection in projections:
                if not isinstance(projection, dict) or set(projection) != {"path", "text"}:
                    raise ValueError("Each reviewed passage needs path and text")
                review_passage(docs, projection, reachable, passages)
            gap = requirements[key].get("gap")
            if gap and not any(gap in projection["text"] for projection in projections):
                raise ValueError("Reviewed passages must preserve the planned evidence limit")
        except (KeyError, TypeError, ValueError, MappingError) as error:
            raise ValueError(f"Source review {key[0]}/{key[1]}: {error}") from error
    if pending:
        missing = ", ".join(f"{question}/{requirement}" for question, requirement in sorted(pending)[:8])
        raise ValueError(f"Missing source review checks ({len(pending)}): {missing}")
    return sha256(content).hexdigest(), len(checks)


def candidate_fingerprint(docs, graph_sha256=None):
    paths = [docs.parent / name for name in ROOT_NAVIGATION]
    if any(path.is_symlink() for path in paths):
        raise ValueError("Review candidate root navigation must use regular files")
    paths.extend(docs.rglob("*"))
    files = []
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            files.append([path.relative_to(docs.parent).as_posix(), file_digest(stream, "sha256").hexdigest()])
    docs_sha256 = sha256(json_bytes(files)).hexdigest()
    if graph_sha256 is not None:
        return sha256(json_bytes([docs_sha256, graph_sha256])).hexdigest()
    return docs_sha256


def validate_documents(docs, run_dir, snapshot):
    for relative in sorted(REQUIRED_DOCS):
        if not (docs / relative).is_file():
            raise ValueError(f"Missing required documentation: {relative}")
    digest = read_markdown(docs / ".digest.md", limit=3000)
    if len(digest.splitlines()) >= 60 or any(path not in digest for path in (
        "docs/.graph.json", "docs/adr/ARCHITECTURE.md", "docs/adr/TESTS.md",
    )):
        raise ValueError("Digest needs fewer than 60 lines and routes to the graph and both ADRs")
    graph = published_graph(docs, source_exists=snapshot.has_path if snapshot else None)
    if (docs / ".graph.json").read_bytes() != graph_bytes(graph):
        raise ValueError("Saved document graph is out of date")
    reachable = validate_navigation(docs, graph, run_dir)
    summary = Validator(docs).validate()
    if snapshot:
        summary["inventory_dispositions"] = validate_coverage(docs, run_dir, snapshot)
    return summary, reachable


def review_decision(docs, run_dir, snapshot, owner, candidate, requirements, reachable):
    decision = {"run_id": owner["run_id"], "decision": "approved", "candidate_sha256": candidate}
    checks = None
    if requirements is not None:
        review_sha256, checks = validate_source_review(docs, run_dir, snapshot, requirements, reachable)
        decision["source_review_sha256"] = review_sha256
    return decision, checks


def run_status(docs, run_dir, snapshot, owner):
    """Locate the next incomplete stage without changing the run or either graph."""
    report = {"snapshot": snapshot.basis, "run_dir": str(run_dir), "candidate": None}
    validator = [sys.executable, "-B", str(Path(__file__).resolve()), str(docs), "--run-dir", str(run_dir)]

    def resume(stage, action, blocker=None, command=None):
        return dict(report, stage=stage, next_action=action, blocker=blocker, next_command=command)

    try:
        snapshot.check_fresh(run_dir)
    except (OSError, ValueError, MappingError) as error:
        return resume("inventory", "Start a new inventory for the intended snapshot.", str(error))

    graph_sha256 = None
    requirements = None
    if snapshot.requires_graph:
        root = snapshot.root
        graph_run = safe_path(run_dir, "run-" + owner["run_id"], directory=True)
        target = load(safe_path(graph_run, "graph-target.json"))
        graph_path = Path(target["path"])
        expected = {root / ".project-mapper/graph.sqlite", root / ".project-agent/map/graph.sqlite"}
        if graph_path not in expected or graph_path.resolve() != graph_path:
            raise ValueError("Invalid source graph destination for this run")
        deferred = target.get("defer_promotion") is True
        state = ["--state-root", "local"] if graph_path == root / ".project-agent/map/graph.sqlite" else []
        mapper = [sys.executable, "-B", str(Path(__file__).with_name("project_mapper.py").resolve()),
                  str(root), *state]
        report.update(graph_run=str(graph_run), candidate=str(
            graph_run / "candidate.sqlite" if deferred else graph_path
        ))
        current_stamp = graph_stamp(graph_path) if graph_path.is_file() else None
        if deferred and current_stamp != target["stamp"]:
            binding = safe_path(run_dir, "published-graph.json")
            already_promoted = (current_stamp is not None and binding.is_file() and
                                graph_fingerprint(graph_path)["sha256"] == load(binding)["sha256"])
            if not already_promoted:
                return resume("inventory", "Open a new combined refresh from the current active graph.",
                              "The active graph changed after this run started.")
        inspect_plan = [*mapper, "check-plan", str(graph_run)]
        try:
            plan_summary = check_plan(root, str(graph_run), summary=True)
            plan = load(safe_path(graph_run, "plan.json"))
            combined_requirements(plan)
        except (OSError, ValueError, KeyError, TypeError, MappingError) as error:
            return resume("discover", "Establish the missing source obligations in the pinned inventory.",
                          str(error), inspect_plan)
        count = sum(total for state, total in plan_summary["progress"].items() if state.startswith("accepted-"))
        if count != plan_summary["questions"]:
            return resume("discover", "Complete or recheck the outstanding source assignments.",
                          f"{plan_summary['questions'] - count} source answers await current acceptance.",
                          [*inspect_plan, "--list"])

        shard_dir = safe_path(graph_run, "shards", directory=True)
        accepted = {item["id"]: load(safe_path(shard_dir, item["id"] + ".json")) for item in plan["questions"]}
        try:
            required_projections(plan, accepted)
        except MappingError as error:
            return resume("discover", "Repair the affected source answer and renew its acceptance.", str(error),
                          [*inspect_plan, "--list"])

        stage_command = [*mapper, "publish", str(graph_run), "--reviewed-english-plan", plan_summary["fingerprint"]]
        try:
            graph_sha256, requirements, _ = validate_source_graph(run_dir, snapshot)
        except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, MappingError) as error:
            blocker = str(error) if (run_dir / "published-graph.json").exists() else "No source candidate has been staged."
            return resume("stage", "After reviewing the current plan, build the source candidate.", blocker, stage_command)
        report["source_graph_sha256"] = graph_sha256
        verify = [*mapper, "verify"]
        if deferred:
            verify.extend(["--run", str(graph_run)])
        report["verify_command"] = verify

    try:
        _, reachable = validate_documents(docs, run_dir, snapshot)
    except (OSError, ValueError, KeyError, TypeError, MappingError) as error:
        return resume("document", "Complete the handoff and regenerate its document graph.", str(error))

    candidate = candidate_fingerprint(docs, graph_sha256)
    report["review_candidate_sha256"] = candidate
    try:
        decision, _ = review_decision(docs, run_dir, snapshot, owner, candidate, requirements, reachable)
    except (OSError, ValueError, KeyError, TypeError, MappingError) as error:
        blocker = str(error) if (run_dir / SOURCE_REVIEW).exists() else f"Missing {SOURCE_REVIEW}."
        return resume("review", "Reconcile the source obligations with the portable handoff.", blocker)
    record_path = safe_path(run_dir, REVIEW_RECORD)
    record = load(record_path) if record_path.is_file() else None
    if record != decision:
        return resume("review", "Complete the documentation-only review before recording approval.",
                      "The exact candidate still needs approval.", [*validator, "--record-review", candidate])
    return resume("finalize", "Promote the approved source candidate and clean up the owned run.",
                  command=[*validator, "--finalize"])


def promote_candidate(docs, stage, target, graph_sha256, decision, owner):
    root = docs.parent
    output = Path(target["path"]).parent.relative_to(root).as_posix()
    if output == ".project-agent/map":
        verify_local_state(root)
    directory, graph, readme = output_paths(root, create=True, output=output)
    run_dir = stage.parent
    with write_lock(directory):
        with write_lock(stage), publication_workspace(directory) as workspace:
            if run_owner(run_dir, root) != owner:
                raise ValueError("The working directory belongs to a different run")
            output_paths(root, output=output)
            current_stamp = graph_stamp(graph) if graph.exists() else None
            already_promoted = False
            if current_stamp != target["stamp"]:
                # Resume an interrupted finalization of these exact approved bytes.
                already_promoted = current_stamp is not None and graph_fingerprint(graph)["sha256"] == graph_sha256
                if not already_promoted:
                    raise ValueError("Active graph changed during mapping; start a new combined refresh")

            # Copy onto the destination filesystem so promotion is a single atomic replace.
            copy = workspace / "candidate.sqlite"
            shutil.copyfile(safe_path(stage, "candidate.sqlite"), copy)
            if graph_fingerprint(copy)["sha256"] != graph_sha256:
                raise ValueError("Staged graph changed after approval")
            readme_copy = workspace / "README.md"
            with graph_store.database(copy) as connection:
                info = graph_store.metadata(connection)
                check_candidate_plan(stage, info["plan"], info["accepted_shards"])
                write_readme(readme_copy, info, connection, Path(__file__).with_name("project_mapper.py").resolve())
            source_review = safe_path(run_dir, SOURCE_REVIEW).read_bytes()
            approval = json.loads(safe_path(run_dir, REVIEW_RECORD).read_bytes(), object_pairs_hook=unique_object)
            if (candidate_fingerprint(docs, graph_sha256) != decision["candidate_sha256"]
                    or sha256(source_review).hexdigest() != decision["source_review_sha256"]
                    or approval != decision):
                raise ValueError("Reviewed candidate changed before promotion; review the current candidate")
            if (graph_stamp(graph) if graph.exists() else None) != current_stamp:
                raise ValueError("Active graph changed during mapping; start a new combined refresh")
            if not already_promoted:
                os.replace(copy, graph)
            if not replace_readme(readme_copy, readme):
                raise ValueError("Approved graph promoted, but the graph README could not be updated; retry finalization")
        remove_run(run_dir, root, owner)
    return graph


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("docs", type=Path)
    parser.add_argument("--run-dir", type=Path, help="Check inventoried paths, evidence and coverage")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--status", action="store_true", help="Show the next action for an existing documentation run")
    actions.add_argument("--record-review", metavar="SHA256", help="Approve the reviewed candidate fingerprint")
    actions.add_argument("--finalize", action="store_true", help="Promote the approved candidate and remove the owned run")
    args = parser.parse_args()
    alters_run = args.finalize or args.record_review is not None
    if (alters_run or args.status) and args.run_dir is None:
        parser.error("--status, --record-review and --finalize require --run-dir")
    docs = args.docs.resolve()
    try:
        if (alters_run or args.status) and (args.docs.is_symlink() or args.run_dir.is_symlink()):
            raise ValueError("Use real documentation and working directories for a combined run")
        run_dir = args.run_dir.resolve() if args.run_dir else None
        snapshot = Snapshot.open(run_dir) if run_dir else None
        if snapshot and snapshot.root != docs.parent:
            raise ValueError("Inventory belongs to a different repository")
        owner = None
        if alters_run or args.status:
            if docs != snapshot.root / "docs":
                raise ValueError("Use the repository's docs/ directory for run status, approval and finalization")
            owner = run_owner(run_dir, snapshot.root)
        if args.status:
            print(json.dumps(run_status(docs, run_dir, snapshot, owner), ensure_ascii=False))
            return

        summary, reachable = validate_documents(docs, run_dir, snapshot)
        graph_sha256 = None
        requirements = None
        promotion = None
        if snapshot:
            snapshot.check_fresh(run_dir)
            if snapshot.requires_graph:
                graph_sha256, requirements, promotion = validate_source_graph(run_dir, snapshot)
                summary["source_snapshot"] = snapshot.basis
                summary["source_graph_sha256"] = graph_sha256
                summary["source_requirements"] = len(requirements)
            summary["review_candidate_sha256"] = candidate_fingerprint(docs, graph_sha256)
        if alters_run:
            candidate = summary["review_candidate_sha256"]
            decision, checks = review_decision(docs, run_dir, snapshot, owner, candidate, requirements, reachable)
            if checks is not None:
                summary["source_review_checks"] = checks
            record = safe_path(run_dir, REVIEW_RECORD)
            if args.record_review is not None:
                if args.record_review != candidate:
                    raise ValueError("Review approval fingerprint does not match the current candidate")
                if run_owner(run_dir, snapshot.root) != owner:
                    raise ValueError("The working directory belongs to a different run")
                write_atomic(record, json_bytes(decision))
                summary["review_recorded"] = True
            elif not record.is_file() or load(record) != decision:
                raise ValueError("Finalization requires review approval for this run and candidate")
        elif requirements is not None and (run_dir / SOURCE_REVIEW).exists():
            _, checks = validate_source_review(docs, run_dir, snapshot, requirements, reachable)
            summary["source_review_checks"] = checks
        if args.finalize:
            if promotion is not None:
                stage, target = promotion
                active_graph = promote_candidate(docs, stage, target, graph_sha256, decision, owner)
                summary["source_graph_promoted"] = True
                summary["source_graph_path"] = str(active_graph)
            else:
                remove_run(run_dir, snapshot.root, owner)
            summary["working_directory_removed"] = True
        print(json.dumps(summary, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, MappingError) as error:
        parser.exit(1, f"Memory validation failed: {error}\n")


if __name__ == "__main__":
    main()
