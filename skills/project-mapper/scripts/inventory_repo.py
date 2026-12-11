#!/usr/bin/env python3
"""Enumerate a repository and read selected sources from the same inventory."""

import argparse
import codecs
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
from tempfile import NamedTemporaryFile
from uuid import uuid4

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from package_metadata import manifest_kind
from scan_files import (DEPENDENCY_DIRECTORIES, MappingError, dependency_source,
                        digest, documentation_output, inventory, inventory_for_snapshot, linked, repository, row,
                        snapshot_reader, source_inventory, work_entry)


DIRECTORY_EXCLUDES = DEPENDENCY_DIRECTORIES | {
    ".git", ".hg", ".svn", ".project-mapper", ".project-agent", "__pycache__",
}
LFS_POINTER = b"version https://git-lfs.github.com/spec/v1"
RUN_MARKER = ".project-mapper-docs-run.json"
LAYER_SIGNALS = {
    "infrastructure": {"infra", "infrastructure", "deploy", "helm", "k8s", "kubernetes",
                       "terraform", ".github", ".gitlab", "pipelines", "docker"},
    "configuration": {"config", "configuration", "settings", "profiles", "flags", "feature-flags",
                      "overlays", "environments"},
    "boundaries": {"api", "apis", "routes", "controllers", "contracts", "protocols", "cli",
                   "commands", "workers", "jobs", "handlers", "entrypoints", "consumers",
                   "producers", "subscriptions", "schedulers", "listeners", "callbacks"},
    "cross-cutting": {"auth", "identity", "authorization", "authentication", "middleware",
                      "policies", "permissions", "validators", "gateway", "gateways", "observability", "telemetry", "interceptors"},
    "data": {"data", "db", "database", "migrations", "schema", "cache", "events",
             "queues", "messaging", "models", "seeds"},
    "integrations": {"integrations", "adapters", "clients", "providers", "webhooks"},
    "ui": {"ui", "components", "stories", "themes", "tokens", "design-system",
           "assets", "screens", "layouts"},
    "verification": {"tests", "test", "specs", "fixtures", "e2e", "integration-tests"},
}
STACK_SUFFIXES = {
    "node": (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"),
    "dotnet": (".cs", ".fs", ".vb", ".csproj", ".fsproj", ".vbproj", ".sln", ".slnx"),
    "jvm": (".java", ".kt", ".groovy", ".gradle", ".gradle.kts", ".scala"),
    "python": (".py", ".pyi"),
    "go": (".go",),
    "rust": (".rs",),
    "native": (".c", ".h", ".cpp", ".hpp", ".cmake", ".dts", ".dtsi"),
    "apple": (".swift", ".m", ".mm", ".xcodeproj", ".xcconfig"),
    "data": (".sql", ".ipynb"),
}
STACK_MARKERS = {
    "node": {"package.json", "pnpm-workspace.yaml", "package-lock.json",
             "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb"},
    "dotnet": {"global.json", "directory.packages.props", "directory.build.props",
               "directory.build.targets", "packages.lock.json", "nuget.config"},
    "jvm": {"pom.xml", "settings.gradle", "settings.gradle.kts", "build.gradle", "build.gradle.kts",
            "gradle.lockfile", "libs.versions.toml"},
    "python": {"pyproject.toml", "requirements.txt", "uv.lock", "poetry.lock"},
    "go": {"go.mod", "go.work", "go.sum"},
    "rust": {"cargo.toml", "cargo.lock"},
    "native": {"cmakelists.txt", "makefile", "kconfig", "west.yml", "prj.conf"},
    "apple": {"package.swift", "package.resolved", "podfile", "podfile.lock", "project.pbxproj"},
    "data": {"dbt_project.yml", "packages.yml"},
}


def json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")


@contextmanager
def atomic_output(path):
    stream = NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            yield stream
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def write_atomic(path, content):
    with atomic_output(path) as stream:
        stream.write(content)


def write_rows(path, rows):
    digest = sha256()
    with atomic_output(path) as stream:
        for row in rows:
            line = json_bytes(row) + b"\n"
            stream.write(line)
            digest.update(line)
    return digest.hexdigest()


def run_location(directory, repository):
    if directory.is_relative_to(repository) or repository.is_relative_to(directory):
        raise ValueError("Use a dedicated working directory outside the repository and its ancestors")
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("The working directory must be a real directory")
    return {
        "directory": str(directory), "repository": str(repository),
        "device": info.st_dev, "inode": info.st_ino,
    }


def start_run(directory, repository):
    directory.mkdir(mode=0o700, exist_ok=True)
    if any(directory.iterdir()):
        raise ValueError("Use an empty working directory for a new inventory")
    owner = {"location": run_location(directory, repository), "run_id": uuid4().hex}
    with (directory / RUN_MARKER).open("xb") as marker:
        marker.write(json_bytes(owner))
    return owner


def run_owner(directory, repository):
    location = run_location(directory, repository)
    marker = directory / RUN_MARKER
    if marker.is_symlink() or not marker.is_file():
        raise ValueError(f"Missing Project Mapper documentation ownership marker in {directory}")
    owner = json.loads(marker.read_bytes())
    if not isinstance(owner, dict) or owner.get("location") != location or not owner.get("run_id"):
        raise ValueError(f"Project Mapper documentation ownership does not match {directory}")
    return owner


def remove_run(directory, repository, owner):
    def confirm_owner():
        if run_owner(directory, repository) != owner:
            raise ValueError("The working directory belongs to a different run")

    confirm_owner()
    marker = directory / RUN_MARKER
    for child in list(directory.iterdir()):
        if child == marker:
            continue
        confirm_owner()
        if not child.is_symlink() and child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    confirm_owner()
    marker.unlink()
    try:
        directory.rmdir()
    except OSError:
        if run_location(directory, repository) == owner["location"]:
            with marker.open("xb") as stream:
                stream.write(json_bytes(owner))
        raise


def directory_inventory(root):
    """Use the Mapper's local byte identities for documentation without Git."""
    def raise_walk_error(error):
        raise error

    entries = []
    for directory, children, files in os.walk(root, followlinks=False, onerror=raise_walk_error):
        for name in sorted(children):
            child = Path(directory) / name
            relative = child.relative_to(root).as_posix()
            if linked(child.lstat()):
                children.remove(name)
                entries.append(row(relative, 'symlink', status='unsupported', reason='link boundary'))
            elif name.casefold() in DIRECTORY_EXCLUDES or (child / '.git').exists():
                children.remove(name)
                entries.append(row(relative, 'pruned-directory', status='excluded', reason='directory boundary'))
        for name in sorted(files):
            relative = (Path(directory) / name).relative_to(root).as_posix()
            entries.append(work_entry(root, relative, ()))
    entries.sort(key=lambda item: item['path'])
    policy = ['Filesystem walk with explicit dependency and repository boundaries.']
    snapshot = {'mode': 'directory', 'revision': None}
    snapshot['identity'] = digest([snapshot, policy, entries])
    return {'snapshot': snapshot, 'entries': entries, 'ignore_policy': policy}


def classify(path):
    names = PurePosixPath(path.casefold()).parts
    name = names[-1]
    compact_name = re.sub(r"[-_.]", "", name)
    kind = manifest_kind(path)
    layers = {layer for layer, markers in LAYER_SIGNALS.items() if markers.intersection(names)}
    if name in {"makefile", "cmakelists.txt", "kconfig", "build.gradle", "build.gradle.kts",
                "directory.build.props", "directory.build.targets", "jenkinsfile", "project.pbxproj",
                ".gitlab-ci.yml", "release.yml", "release.yaml", "chart.yaml", "kustomization.yaml"}:
        layers.add("infrastructure")
    if name.startswith(("dockerfile", "compose.", "docker-compose.", "terragrunt.")) or name.endswith(
        (".tf", ".tfvars", ".bicep")
    ):
        layers.add("infrastructure")
    if name.startswith((".env", "appsettings", "application.")) or compact_name.startswith(
        ("featureflag", "featuretoggle")
    ) or name.endswith(
        (".config", ".xcconfig", ".overlay", ".properties")
    ):
        layers.add("configuration")
    if any(term in compact_name for term in ("middleware", "authentication", "authorization", "gateway")):
        layers.add("cross-cutting")
    if name.endswith((".proto", ".graphql", ".graphqls", ".avsc", ".wsdl")) or name.startswith(
        ("openapi.", "asyncapi.")
    ):
        layers.add("boundaries")
    if name.endswith((".sql", ".parquet", ".ipynb")) or name == "dbt_project.yml":
        layers.add("data")
    if name.endswith((".test.ts", ".test.tsx", ".spec.ts", ".stories.tsx")) or name.startswith("test_"):
        layers.add("verification")
    if name.endswith((".jsx", ".tsx", ".vue", ".svelte", ".css", ".scss")):
        layers.add("ui")
    if name.startswith(("requirements-", "requirements.")) and name.endswith((".txt", ".in")):
        layers.add("packages")
    if kind or any(name in markers for markers in STACK_MARKERS.values()):
        layers.add("packages")
    stacks = {stack for stack, suffixes in STACK_SUFFIXES.items()
              if name.endswith(suffixes) or name in STACK_MARKERS[stack]}
    if kind in {"npm", "npm-lock"}:
        stacks.add("node")
    if kind in {"msbuild", "nuget-lock"}:
        stacks.add("dotnet")
    return sorted(layers), sorted(stacks)


def sensitive_file(path):
    name = PurePosixPath(path).name.casefold()
    if name.startswith(".env"):
        return not name.endswith((".example", ".sample", ".template"))
    return (".tfstate" in name or name.endswith((".pem", ".key", ".p12", ".pfx", ".tfplan"))
            or name.startswith(("id_rsa", "id_ed25519", "credentials.")) or name == "auth.json")


def source_text(content, path):
    encoding = "utf-8-sig"
    if content.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        encoding = "utf-32"
    elif content.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    text = content.decode(encoding)
    if "\0" in text:
        raise ValueError(f"Use an artifact-aware reader for binary content: {path}")
    return text


def source_basis(manifest):
    if manifest["snapshot"]["mode"] == "directory":
        entries = [item for item in manifest["entries"] if not documentation_output(item["path"])]
        policy = manifest["ignore_policy"] + ["Managed documentation outputs are tracked separately."]
        snapshot = {"mode": "directory", "revision": None, "scope": "source"}
        snapshot["identity"] = digest([snapshot, policy, entries])
        return snapshot
    return source_inventory(manifest)["snapshot"]


class Snapshot:
    def __init__(self, root, manifest, *, requires_graph=False):
        self.root = root
        self.manifest = manifest
        self.basis = source_basis(manifest)
        self.mode = self.basis["mode"]
        self.revision = self.basis["revision"]
        self.requires_graph = requires_graph
        self.entries = {row["path"]: row for row in manifest["entries"]}

    @classmethod
    def open(cls, output):
        state = json.loads((output / "discovery.json").read_bytes())["snapshot"]
        inventory = (output / "inventory.jsonl").read_bytes()
        manifest = json.loads((output / "source-inventory.json").read_bytes())
        if sha256(inventory).hexdigest() != state["inventory_sha256"]:
            raise ValueError("Documentation inventory changed after capture")
        if digest(manifest) != state["manifest_sha256"]:
            raise ValueError("Mapper manifest changed after capture")
        if (manifest["snapshot"]["mode"] not in {"commit", "worktree", "directory"}
                or source_basis(manifest) != state["basis"]):
            raise ValueError("Invalid documentation snapshot binding")
        return cls(Path(state["root"]), manifest, requires_graph=state["requires_graph"])

    def has_path(self, path):
        entry = self.entries.get(path)
        return bool(entry and entry["kind"] == "file" and entry["eligible"])

    def read_from(self, reader, path):
        if not self.has_path(path) or dependency_source(path) or sensitive_file(path):
            raise ValueError(f"Source content is unavailable in the readable snapshot: {path}")
        content = reader.read(path)
        if content.startswith(LFS_POINTER):
            raise ValueError(f"Git LFS content is unavailable for {path}")
        return content

    def read(self, path):
        with snapshot_reader(self.root, self.manifest) as reader:
            return self.read_from(reader, path)

    def record_read(self, output, path, content):
        reads = output / "reads"
        if reads.is_symlink():
            raise ValueError("The working reads directory must be local to the run")
        reads.mkdir(exist_ok=True)
        key = sha256(path.encode("utf-8")).hexdigest()
        content_hash = sha256(content).hexdigest()
        write_atomic(reads / f"{key}.json", json_bytes({
            "path": path, "snapshot": self.revision if self.mode == "commit" else content_hash,
            "sha256": content_hash,
        }))

    def check_fresh(self, output):
        if self.mode == "directory":
            current = source_basis(directory_inventory(self.root))
        elif self.mode == "worktree":
            current = inventory_for_snapshot(self.root, self.basis)["snapshot"]
        else:
            current = self.basis
        if current != self.basis:
            raise ValueError("Source scope changed after inventory")
        with snapshot_reader(self.root, self.manifest) as reader:
            for record in sorted((output / "reads").glob("*.json")):
                observed = json.loads(record.read_bytes())
                path = observed["path"]
                if self.mode != "commit" and documentation_output(path):
                    continue
                if sha256(self.read_from(reader, path)).hexdigest() != observed["sha256"]:
                    raise ValueError(f"Evidence bytes changed after reading: {path}")


def make_inventory(root, output, manifest, *, requires_graph=False):
    snapshot = Snapshot(root, manifest, requires_graph=requires_graph)
    rows = []
    directories = Counter({".": 0})
    counts = Counter()
    stacks = Counter()
    for path, entry in sorted(snapshot.entries.items()):
        directories.update(parent.as_posix() for parent in PurePosixPath(path).parents)
        layers, technologies = classify(path)
        counts.update(layers)
        stacks.update(technologies)
        rows.append(dict(entry, layers=layers, stacks=technologies, third_party=dependency_source(path)))
    fingerprint = write_rows(output / "inventory.jsonl", rows)
    write_rows(output / "directories.jsonl", (
        {"path": directory, "entries": count} for directory, count in sorted(directories.items())
    ))
    write_atomic(output / "source-inventory.json", json_bytes(manifest))

    summary = {
        "snapshot": {"root": str(root), "mode": snapshot.mode, "revision": snapshot.revision,
                     "basis": snapshot.basis, "inventory_sha256": fingerprint,
                     "manifest_sha256": digest(manifest), "requires_graph": requires_graph},
        "enumeration": manifest["ignore_policy"],
        "paths": len(rows), "directories": len(directories),
        "availability": dict(Counter(row["status"] for row in rows)),
        "layers": dict(counts), "stack_signals": dict(stacks),
        "unclassified": sum(not row["layers"] for row in rows),
        "metadata_for_manual_review": [row["path"] for row in rows
                                       if "packages" in row["layers"] and not row["third_party"]],
    }
    write_atomic(output / "discovery.json", json_bytes(summary))
    return summary


def prepare_documentation(root, output, manifest, *, requires_graph=False):
    if output.is_symlink() or output.is_relative_to(root) or root.is_relative_to(output):
        raise ValueError("Use a dedicated working directory outside the repository and its ancestors")
    owner = start_run(output, root)
    try:
        summary = make_inventory(root, output, manifest, requires_graph=requires_graph)
    except BaseException:
        remove_run(output, root, owner)
        raise
    return owner, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--commit", help="Read an immutable Git revision")
    mode.add_argument("--worktree", action="store_true", help="Inventory the current worktree (default)")
    mode.add_argument("--read", metavar="PATH", help="Print a selected source from an inventory as UTF-8")
    mode.add_argument("--discard", action="store_true", help="Remove an owned working directory")
    parser.add_argument("--output", type=Path, required=True, help="Working directory outside the repository")
    args = parser.parse_args()
    root, output = args.repository.resolve(), args.output.absolute()
    try:
        if not root.is_dir():
            raise ValueError("Expected a repository directory")
        if output.is_symlink():
            raise ValueError("The working directory must not be a symbolic link")
        output = output.resolve()
        if output.is_relative_to(root) or root.is_relative_to(output):
            raise ValueError("Use a dedicated working directory outside the repository and its ancestors")
        if args.discard:
            remove_run(output, root, run_owner(output, root))
            print(json.dumps({"working_directory_removed": True}))
            return
        if args.read is not None:
            snapshot = Snapshot.open(output)
            if root != snapshot.root:
                raise ValueError("Inventory belongs to a different repository")
            content = snapshot.read(args.read)
            display = source_text(content, args.read)
            snapshot.record_read(output, args.read, content)
            sys.stdout.buffer.write(display.encode("utf-8"))
            return
        if args.commit is not None or (root / ".git").exists():
            manifest = inventory(repository(root), args.commit, skip_dependencies=True)
        else:
            manifest = directory_inventory(root)
        _, summary = prepare_documentation(root, output, manifest)
        print(json.dumps({key: summary[key] for key in
                          ("paths", "directories", "unclassified")}
                         | {"metadata_candidates": len(summary["metadata_for_manual_review"])}))
    except (MappingError, ValueError, KeyError, OSError) as error:
        parser.exit(1, f"Inventory error: {error}\n")


if __name__ == "__main__":
    main()
