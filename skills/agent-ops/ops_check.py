#!/usr/bin/env python3
"""Operational control plane compiler, validator, drift, and tripwire checker."""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from typing import Any


BYTE_CAPS = {
    "CLAUDE.md": 512,
    "AGENTS.md": 2048,
    "playbook": 2560,
    "impossible": 2048,
}

GATE_DOC_CONFLICT = "doc_conflict"
GATE_UNTESTED_SURFACE = "untested_surface"
GATE_STANDARD = "standard"
VALID_GATES = {GATE_DOC_CONFLICT, GATE_UNTESTED_SURFACE, GATE_STANDARD}
CHECK_PY_THRESHOLD_BYTES = 40 * 1024

_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("api-token-sk", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("bearer-token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{16,}")),
    ("uri-credentials", re.compile(r"://[^/\s:@]+:[^/\s:@]+@")),
    ("inline-secret", re.compile(r"(?i)\b(?:api_key|secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9+/=_-]{16,}")),
]


def _find_secret_leak(text: str) -> str | None:
    for label, rx in _SECRET_PATTERNS:
        for m in rx.finditer(text):
            snippet = m.group(0).lower()
            if "redacted" in snippet or "placeholder" in snippet or "<" in snippet:
                continue
            return label
    return None


def _count_open_impossibles(ops_dir: Path) -> int:
    imp_dir = ops_dir / "impossibles"
    if not imp_dir.is_dir():
        return 0
    count = 0
    for p in imp_dir.glob("*.md"):
        text = p.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"(?im)^-\s*Status:\s*wontfix\b", text):
            count += 1
    return count

STANDALONE_CHECK_PY = '''#!/usr/bin/env python3
"""Standalone, read-only risk-index & tripwire helper (no external dependencies)."""
from __future__ import annotations

import argparse
import fnmatch
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any


def _norm(p: str) -> str:
    p = p.replace("\\\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def _match(path: str, pat: str) -> bool:
    path, pat = _norm(path), _norm(pat)
    if fnmatch.fnmatch(path, pat):
        return True
    if pat.startswith("**/") and fnmatch.fnmatch(path, pat[3:]):
        return True
    if "/**/" in pat:
        return fnmatch.fnmatch(path, pat.replace("/**/", "/"))
    return False


def _default_ops_dir(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    for cand in (Path("docs/.ops"), Path(".agents/ops")):
        if cand.is_dir():
            return cand
    return Path("docs/.ops")


def _resolve_entry_lists(entry: dict[str, Any], nodes: dict[str, Any]) -> dict[str, list[str]]:
    node = nodes.get(entry.get("node_id", ""), {}) if isinstance(nodes, dict) else {}
    out: dict[str, list[str]] = {}
    for key in ("verified_by", "async_peers", "contradictions", "flows"):
        vals = entry.get(key)
        if vals is None:
            vals = node.get(key, [])
        out[key] = vals if isinstance(vals, list) else []
    return out


def cmd_inspect(args: argparse.Namespace) -> int:
    ops = _default_ops_dir(args.ops)
    risk_data = json.loads((ops / "risk-index.json").read_text(encoding="utf-8"))
    risk = risk_data.get("files", {})
    nodes = risk_data.get("nodes", {})
    flows_map = risk_data.get("flows", {})
    use_cases = risk_data.get("use_cases", {})
    traps = json.loads((ops / "tripwires.json").read_text(encoding="utf-8")).get("tripwires", [])
    q = _norm(args.query)
    ql = q.lower()
    flow_hits = [
        (fid, ftitle)
        for fid, ftitle in sorted(flows_map.items())
        if ql in fid.lower() or ql in ftitle.lower()
    ]
    if flow_hits:
        print("Matching Level -1 flows (docs/flows.md):")
        for fid, ftitle in flow_hits[: args.limit]:
            print(f"  {fid}: {ftitle}")
            uc = use_cases.get(fid) if isinstance(use_cases, dict) else None
            if isinstance(uc, dict):
                print(f"    rules: {uc.get('rules', '')} ({uc.get('scenarios', 0)} scenarios, {uc.get('unverified', 0)} unverified) [docs/{uc.get('doc', '')}]")
    hits = [
        (p, info)
        for p, info in sorted(risk.items())
        if ql in _norm(p).lower() or _match(p, q)
    ]
    if not hits:
        if not flow_hits:
            print(f"No high-signal mapped files matching {args.query!r} (standard files may be omitted; check docs/.digest.md).")
        return 0
    for p, info in hits[: args.limit]:
        print(f"{p} | gate={info.get('gate')} tier={info.get('tier')} fan_in={info.get('fan_in')}")
        lists = _resolve_entry_lists(info, nodes)
        for key in ("verified_by", "async_peers", "contradictions", "flows"):
            if lists[key]:
                print(f"  {key}: {lists[key]}")
        for fid in lists.get("flows", []):
            uc = use_cases.get(fid) if isinstance(use_cases, dict) else None
            if isinstance(uc, dict):
                print(f"  uc: {fid} ({uc.get('scenarios', 0)} scenarios, {uc.get('unverified', 0)} unverified) — {uc.get('rules', '')} [docs/{uc.get('doc', '')}]")
        for key in ("debt", "playbooks", "ownership"):
            if info.get(key):
                print(f"  {key}: {info[key]}")
    if len(hits) > args.limit:
        print(f"... and {len(hits) - args.limit} more")
    matched_paths = [p for p, _ in hits[: args.limit]]
    rel_traps = [
        t for t in traps
        if not t.get("target_paths")
        or any(_match(p, tp) for p in matched_paths for tp in t["target_paths"])
    ]
    if rel_traps:
        print("Tripwires:")
        for t in rel_traps[:8]:
            print(f"  [{t.get('severity', 'warn').upper()}] {t.get('trap')}: {t.get('safe_alternative')} ({t.get('evidence')})")
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    ops = _default_ops_dir(args.ops).resolve()
    risk_data = json.loads((ops / "risk-index.json").read_text(encoding="utf-8"))
    risk = risk_data.get("files", {})
    nodes = risk_data.get("nodes", {})
    r = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True, check=False)
    changed: list[str] = []
    if r.returncode == 0:
        for line in r.stdout.splitlines():
            if len(line) > 3:
                p = _norm(line[3:].split(" -> ")[-1].strip())
                if p and p not in changed:
                    changed.append(p)
    for p in changed:
        info = risk.get(p)
        if not info:
            continue
        lists = _resolve_entry_lists(info, nodes)
        if info.get("gate") != "standard" or info.get("tier") == "high" or info.get("debt") or lists["flows"]:
            print(f"RISK [{info.get('gate')}/{info.get('tier')}] {p} (fan_in={info.get('fan_in')}, verified_by={len(lists['verified_by'])})")
            if lists["flows"]:
                print(f"  flows: {lists['flows']}")
            if info.get("debt"):
                print(f"  debt: {info['debt']}")
    return cmd_tripwire(args)


def cmd_tripwire(args: argparse.Namespace) -> int:
    root, ops = Path(args.root).resolve(), _default_ops_dir(args.ops).resolve()
    traps = [
        t for t in json.loads((ops / "tripwires.json").read_text(encoding="utf-8")).get("tripwires", [])
        if t.get("pattern_regex")
    ]
    if not traps:
        print("OK: no active pattern_regex tripwires")
        return 0
    if args.diff_file:
        diff = Path(args.diff_file).read_text(encoding="utf-8", errors="replace")
    else:
        r = subprocess.run(["git", "-C", str(root), "diff", "HEAD"], capture_output=True, text=True, check=False)
        diff = r.stdout if r.returncode == 0 else subprocess.run(["git", "-C", str(root), "diff"], capture_output=True, text=True, check=False).stdout
    compiled = [(t, re.compile(t["pattern_regex"])) for t in traps]
    cur, prev, blocks, warns = "", "", [], []
    for raw in diff.splitlines():
        if raw.startswith("--- "):
            p = raw[4:].split("\\t", 1)[0].strip()
            prev = "" if p == "/dev/null" else _norm(p[2:] if p.startswith("a/") else p)
        elif raw.startswith("+++ "):
            p = raw[4:].split("\\t", 1)[0].strip()
            cur = "" if p == "/dev/null" else _norm(p[2:] if p.startswith("b/") else p)
        elif raw.startswith(("+", "-")) and not raw.startswith(("+++", "---")):
            is_add = raw.startswith("+")
            target = cur if is_add else prev
            if not target:
                continue
            line = raw[1:]
            for t, rx in compiled:
                if not is_add and not t.get("scan_removed", False):
                    continue
                tp, ip = t.get("target_paths") or [], t.get("ignore_paths") or []
                if tp and not any(_match(target, g) for g in tp):
                    continue
                if any(_match(target, g) for g in ip):
                    continue
                if rx.search(line):
                    sev = t.get("severity", "warn")
                    msg = f"TRIPWIRE [{sev.upper()}] {target}: {t.get('trap')} | Safe: {t.get('safe_alternative')} | {t.get('evidence')}"
                    (blocks if sev == "block" else warns).append(msg)
    for m in warns + blocks:
        print(m, file=sys.stderr)
    if blocks:
        print(f"FAIL: {len(blocks)} blocking tripwire(s) triggered ({len(warns)} warning(s))")
        return 1
    print(f"WARN: {len(warns)} tripwire warning(s) triggered (non-blocking)" if warns else "OK: no tripwires triggered")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Standalone docs/.ops helper")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("inspect")
    pi.add_argument("query")
    pi.add_argument("--ops", default=None)
    pi.add_argument("--limit", type=int, default=10)
    pi.set_defaults(func=cmd_inspect)
    pt = sub.add_parser("tripwire")
    pt.add_argument("--root", default=".")
    pt.add_argument("--ops", default=None)
    pt.add_argument("--diff-file")
    pt.set_defaults(func=cmd_tripwire)
    pd = sub.add_parser("diff")
    pd.add_argument("--root", default=".")
    pd.add_argument("--ops", default=None)
    pd.add_argument("--diff-file")
    pd.set_defaults(func=cmd_diff)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
'''

MANIFEST_FILENAMES = {
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "pyproject.toml",
    "requirements.txt",
    "setup.py",
    "setup.cfg",
    "uv.lock",
    "Cargo.toml",
    "Cargo.lock",
    "go.mod",
    "go.sum",
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "Makefile",
    "CMakeLists.txt",
    "meson.build",
    "Kconfig",
    "*.ld",
    "*.csproj",
    "*.sln",
    "tsconfig*.json",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
}

_IGNORED_MANIFEST_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    ".gradle",
    ".turbo",
    ".next",
    ".cache",
    "coverage",
    "obj",
    "bin",
    "dist",
    "build",
    "target",
    "CMakeFiles",
    ".idea",
    ".vs",
    ".agents",
    ".workbench",
}

MAPPER_ROUTING_RE = re.compile(
    r"```mapper-routing\s*\n(.*?)\n```",
    re.DOTALL,
)
RULE_BULLET_RE = re.compile(
    r"^\s*(?:[-*+]|\d+\.)\s+.*\b(MUST NOT DO|MUST NOT|MUST DO)\b",
)
OPEN_UNMATCHED_ROW_RE = re.compile(
    r"^\|\s*open\s*/\s*unmatched\b.*\.digest\.md",
    re.IGNORECASE,
)
RECEIPT_RE = re.compile(r"\[(ev|cmd):\s*([^\]]+?)\]")
LINE_LOCATOR_RE = re.compile(r"^L(\d+)(?:-L(\d+))?$")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*$")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _rel_posix(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return os.path.relpath(path.resolve(), root.resolve()).replace(os.sep, "/")


def _infer_repo_root(*paths: Path) -> Path:
    resolved = [p.resolve() for p in paths]
    if len(resolved) == 1:
        p = resolved[0]
        if (p.name == "ops" and p.parent.name == ".agents") or (p.name == ".ops" and p.parent.name == "docs"):
            return p.parent.parent
        return p.parent
    common = Path(os.path.commonpath([str(p) for p in resolved]))
    return common if common.is_dir() else common.parent


def _parse_mapper_routing(md_path: Path) -> dict[str, Any] | None:
    text = md_path.read_text(encoding="utf-8")
    match = MAPPER_ROUTING_RE.search(text)
    if not match:
        return None
    try:
        data = json.loads(match.group(1).strip())
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "trap"


def _github_anchor(heading: str) -> str:
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading.strip())
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = re.sub(r"[*~]", "", cleaned)
    cleaned = re.sub(r"[^\w\s-]", "", cleaned.lower())
    return cleaned.strip().replace(" ", "-")


def _extract_heading_anchors(md_path: Path) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for line in md_path.read_text(encoding="utf-8").splitlines():
        m = HEADING_RE.match(line)
        if not m:
            continue
        base = _github_anchor(m.group(1))
        if not base:
            continue
        idx = counts.get(base, 0)
        anchors.add(base if idx == 0 else f"{base}-{idx}")
        counts[base] = idx + 1
    return anchors


def _parse_traps_from_pattern(md_path: Path, docs_dir: Path) -> tuple[list[dict[str, Any]], bool]:
    text = md_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    in_traps = False
    has_prose = False
    headers: list[str] = []
    traps: list[dict[str, Any]] = []
    rel_doc = _rel_posix(md_path, docs_dir)

    for line in lines:
        stripped = line.strip()
        if re.match(r"^##\s+Do-Not-Copy\s+Traps\b", stripped, re.IGNORECASE):
            in_traps = True
            headers = []
            continue
        if in_traps and re.match(r"^##\s+", stripped):
            break
        if not in_traps:
            continue
        if not stripped.startswith("|"):
            if stripped:
                has_prose = True
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
            continue
        if not headers:
            headers = [h.lower() for h in cells]
            continue
        if len(cells) < 2 or not any(cells):
            continue

        row_map = {
            headers[i]: cells[i] if i < len(cells) else ""
            for i in range(len(headers))
        }
        trap_name = cells[0]
        anti_pattern = cells[1] if len(cells) > 1 else ""
        safe_alt = ""
        evidence = ""
        pattern_regex = ""
        for h, val in row_map.items():
            if "safe" in h or "alternative" in h or "instead" in h:
                safe_alt = val
            elif "evidence" in h or "receipt" in h or "source" in h:
                evidence = val
            elif "regex" in h or "pattern_regex" in h:
                pattern_regex = val.strip("` ")
        if not safe_alt and len(cells) >= 3:
            safe_alt = cells[2]

        trap_id = f"{md_path.stem}:{_slugify(trap_name)}"
        ev_paths = [
            _norm_rel(m)
            for m in re.findall(r"([A-Za-z0-9_.\-/]+\.[A-Za-z0-9]+)", evidence)
            if not _norm_rel(m).startswith("docs/")
        ]
        derived_targets: list[str] = []
        if ev_paths:
            exts = sorted({Path(ep).suffix for ep in ev_paths if Path(ep).suffix})
            all_tests = all(_is_test_or_non_code_file(ep) for ep in ev_paths)
            for ext in exts:
                derived_targets.append(f"tests/**/*{ext}" if all_tests else f"**/*{ext}")
        entry: dict[str, Any] = {
            "id": trap_id,
            "source_doc": rel_doc,
            "trap": trap_name,
            "anti_pattern": anti_pattern,
            "safe_alternative": safe_alt,
            "evidence": evidence,
            "severity": "warn",
            "target_paths": derived_targets,
            "ignore_paths": [],
            "scan_removed": False,
        }
        if pattern_regex and pattern_regex not in {"-", "—", "none", "n/a"}:
            entry["pattern_regex"] = pattern_regex
        traps.append(entry)
    prose_only = has_prose and not traps
    return traps, prose_only


_NON_CODE_EXTS = {
    ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".lock", ".bak",
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".ico",
    ".mp3", ".wav", ".ogg", ".glb", ".gltf", ".bin", ".html", ".css",
    ".csv", ".tsv", ".xml", ".ini", ".cfg", ".env",
}
_TEST_DIR_PARTS = {"tests", "__tests__", "test", "spec", "__mocks__"}
_TEST_FILE_RE = re.compile(
    r"(?:\.spec\.|\.test\.|_test\.|^test_|Tests?\.cs$)",
    re.IGNORECASE,
)


def _is_test_or_non_code_file(path_str: str) -> bool:
    norm = _norm_rel(path_str)
    p = Path(norm)
    if p.suffix.lower() in _NON_CODE_EXTS:
        return True
    if any(part.lower() in _TEST_DIR_PARTS for part in p.parts[:-1]):
        return True
    if _TEST_FILE_RE.search(p.name):
        return True
    return False


def _collect_local_test_pairing(source_dir: Path) -> dict[str, list[str]]:
    """Map source stem/path -> matching test files by naming convention."""
    if not source_dir.is_dir():
        return {}
    by_stem: dict[str, list[str]] = {}
    for root, dirs, files in os.walk(source_dir):
        dirs[:] = [d for d in dirs if d not in _IGNORED_MANIFEST_DIRS]
        for fname in files:
            fpath = Path(root) / fname
            rel = _rel_posix(fpath, source_dir)
            if not _TEST_FILE_RE.search(fname):
                continue
            stem = fname
            for suffix in (".spec.ts", ".spec.tsx", ".spec.js", ".test.ts", ".test.tsx", ".test.js", "_test.py", "_test.go", "Tests.cs", "Test.cs"):
                if stem.endswith(suffix):
                    stem = stem[: -len(suffix)]
                    break
            else:
                if stem.startswith("test_") and stem.endswith(".py"):
                    stem = stem[5:-3]
                else:
                    stem = Path(fname).stem
            if stem:
                by_stem.setdefault(stem.lower(), []).append(rel)
    return by_stem


def _norm_rel(path_str: str) -> str:
    norm = path_str.replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _match_glob(path: str, pattern: str) -> bool:
    norm_path = _norm_rel(path)
    norm_pat = _norm_rel(pattern)
    candidates = {norm_pat}
    if "/**/" in norm_pat:
        candidates.add(norm_pat.replace("/**/", "/"))
    if norm_pat.startswith("**/"):
        candidates.add(norm_pat[3:])
    return any(fnmatch.fnmatch(norm_path, pat) for pat in candidates)


def _detect_manifests(
    scan_root: Path,
    *,
    skip_dirs: tuple[Path, ...] = (),
) -> dict[str, str]:
    found: dict[str, str] = {}
    if not scan_root.is_dir():
        return found
    skip_resolved = {d.resolve() for d in skip_dirs}
    workflows_resolved = (scan_root / ".github" / "workflows").resolve()

    for root_str, dirs, files in os.walk(scan_root):
        cur = Path(root_str)
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in _IGNORED_MANIFEST_DIRS and (cur / d).resolve() not in skip_resolved
        )
        is_workflows = cur.resolve() == workflows_resolved
        for filename in sorted(files):
            matched = any(fnmatch.fnmatch(filename, pat) for pat in MANIFEST_FILENAMES)
            if not matched and is_workflows:
                matched = filename.endswith((".yml", ".yaml"))
            if not matched:
                continue
            candidate = cur / filename
            if candidate.is_file():
                found[_rel_posix(candidate, scan_root)] = _sha256_file(candidate)
    return found


def _load_codeowners(repo_root: Path) -> list[tuple[str, list[str]]]:
    for rel in ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS"):
        co_path = repo_root / rel
        if not co_path.is_file():
            continue
        rules: list[tuple[str, list[str]]] = []
        for raw in co_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            rules.append((parts[0], parts[1:]))
        return rules
    return []


def _match_codeowners(rel_path: str, rules: list[tuple[str, list[str]]]) -> str | list[str] | None:
    matched_owners: list[str] | None = None
    norm_path = _norm_rel(rel_path)
    basename = Path(norm_path).name
    for pattern, owners in rules:
        pat = pattern[1:] if pattern.startswith("/") else pattern
        if pat.endswith("/"):
            if norm_path.startswith(pat) or (not pattern.startswith("/") and f"/{pat}" in f"/{norm_path}"):
                matched_owners = owners
        elif "/" not in pat:
            if fnmatch.fnmatch(basename, pat) or _match_glob(norm_path, pat):
                matched_owners = owners
        elif _match_glob(norm_path, pat):
            matched_owners = owners
    if not matched_owners:
        return None
    return matched_owners[0] if len(matched_owners) == 1 else matched_owners


def _normalize_ownership(val: Any) -> str | list[str] | None:
    if isinstance(val, str):
        cleaned = val.strip()
        return cleaned or None
    if isinstance(val, list):
        cleaned_list = [str(x).strip() for x in val if isinstance(x, str) and x.strip()]
        if not cleaned_list:
            return None
        return cleaned_list[0] if len(cleaned_list) == 1 else cleaned_list
    return None


def _normalize_playbooks(val: Any) -> list[str]:
    if not isinstance(val, list):
        return []
    out: list[str] = []
    for item in val:
        if not isinstance(item, str):
            continue
        name = item.strip()
        if name.endswith(".md"):
            name = name[:-3]
        if name and name not in out:
            out.append(name)
    return out


def _parse_tech_debt(docs_dir: Path) -> dict[str, list[dict[str, str]]]:
    """Parse optional docs/architecture/tech-debt.md and return open debt grouped by file path."""
    debt_md = docs_dir / "architecture" / "tech-debt.md"
    if not debt_md.is_file():
        return {}
    by_file: dict[str, list[dict[str, str]]] = {}
    in_fence = False
    for raw in debt_md.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("```") or line.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or not line.startswith("|") or re.match(r"^\|\s*[-:]+", line):
            continue
        cells = [c.strip().strip("`") for c in line.strip("|").split("|")]
        if len(cells) < 7:
            continue
        debt_id, file_scope, cat, sev, _ev, rule, status = [c.strip() for c in cells[:7]]
        if debt_id.lower() in {"id", "---"} or not debt_id or not file_scope:
            continue
        if status.lower() != "open":
            continue
        sev_norm = sev.lower() if sev.lower() in {"high", "medium", "low"} else "medium"
        norm_file = _norm_rel(file_scope)
        if " " in norm_file or ("/" not in norm_file and "." not in norm_file):
            m_ev = re.search(r"([A-Za-z0-9_.\-/]+\.[A-Za-z0-9_]+)(?:#[^\s\)]+)?", _ev)
            if m_ev:
                norm_file = _norm_rel(m_ev.group(1))
        by_file.setdefault(norm_file, []).append(
            {"id": debt_id, "cat": cat, "sev": sev_norm, "rule": rule}
        )
    return by_file


def _extract_use_case_meta(md_file: Path, docs_dir: Path) -> tuple[str, dict[str, Any]] | None:
    routing = _parse_mapper_routing(md_file)
    if not routing:
        return None
    doc_id = routing.get("id", "")
    if not isinstance(doc_id, str) or not doc_id.startswith("uc:"):
        return None
    text = MAPPER_ROUTING_RE.sub("", md_file.read_text(encoding="utf-8"))
    rules_lines: list[str] = []
    in_rules = False
    in_scenarios = False
    headers: list[str] = []
    scenarios = 0
    unverified = 0
    for raw in text.splitlines():
        s = raw.strip()
        if re.match(r"^##\s+Business\s+Rules\b", s, re.IGNORECASE):
            in_rules = True
            in_scenarios = False
            continue
        if re.match(r"^##\s+Scenarios\b", s, re.IGNORECASE):
            in_scenarios = True
            in_rules = False
            headers = []
            continue
        if re.match(r"^##\s+", s):
            in_rules = False
            in_scenarios = False
            continue
        if in_rules and s and len(rules_lines) < 3:
            cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s).lstrip("-* ").strip()
            if cleaned:
                rules_lines.append(cleaned)
        elif in_scenarios and s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
                continue
            if not headers:
                headers = cells
                continue
            if any(cells):
                scenarios += 1
                if len(cells) > 5 and re.match(r"^(?:no automated spec|unverified)\b", cells[5].strip("` "), re.IGNORECASE):
                    unverified += 1
    return doc_id, {
        "doc": _rel_posix(md_file, docs_dir),
        "rules": "; ".join(rules_lines)[:240],
        "scenarios": scenarios,
        "unverified": unverified,
    }


def _collect_outputs_hashes(ops_dir: Path, repo_root: Path) -> dict[str, str]:
    outputs: dict[str, str] = {}
    for name in ("risk-index.json", "tripwires.json", "check.py"):
        p = ops_dir / name
        if p.is_file():
            outputs[_rel_posix(p, repo_root)] = _sha256_file(p)
    for root_doc in ("CLAUDE.md", "AGENTS.md"):
        p = repo_root / root_doc
        if p.is_file():
            outputs[_rel_posix(p, repo_root)] = _sha256_file(p)
    playbooks_dir = ops_dir / "playbooks"
    if playbooks_dir.is_dir():
        for pb in sorted(playbooks_dir.glob("*.md")):
            if pb.is_file():
                outputs[_rel_posix(pb, repo_root)] = _sha256_file(pb)
    return outputs


def cmd_compile(args: argparse.Namespace) -> int:
    docs_dir = Path(args.docs).resolve()
    source_dir = Path(args.source).resolve()
    ops_dir = Path(args.out).resolve()
    repo_root = Path(args.root).resolve() if args.root else _infer_repo_root(docs_dir, source_dir, ops_dir)

    graph_path = docs_dir / ".graph.json"
    if not graph_path.is_file():
        print(f"ERROR: Missing graph file: {graph_path}", file=sys.stderr)
        return 1

    graph = json.loads(graph_path.read_text(encoding="utf-8"))
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    documents = graph.get("documents", [])

    # Index Level -1 business flows (scenario:* nodes -> realized_by/enforced_by -> Level 0 nodes)
    flow_titles: dict[str, str] = {}
    for node in nodes:
        nid = node.get("id", "")
        if node.get("layer") == "business" or nid.startswith(("scenario:", "uc:")):
            flow_titles[nid] = node.get("title") or nid

    doc_to_flows: dict[str, set[str]] = {}
    for edge in edges:
        src_node = edge.get("source", "")
        tgt_node = edge.get("target", "")
        rel = edge.get("relation", "")
        if src_node in flow_titles and rel in {"realized_by", "enforced_by", "governed_by"}:
            tgt_doc = tgt_node.split("#", 1)[0]
            doc_to_flows.setdefault(tgt_doc, set()).add(src_node)
            doc_to_flows.setdefault(tgt_node, set()).add(src_node)

    # Index nodes by doc prefix (before '#')
    doc_to_nodes: dict[str, list[str]] = {}
    for node in nodes:
        nid = node.get("id", "")
        if not nid:
            continue
        doc_id = nid.split("#", 1)[0]
        doc_to_nodes.setdefault(doc_id, []).append(nid)

    # Index mapper-routing blocks across docs/**/*.md
    doc_routings: dict[str, dict[str, Any]] = {}
    source_entries: dict[str, dict[str, Any]] = {}
    doc_test_sources: dict[str, list[str]] = {}

    for md_file in sorted(docs_dir.rglob("*.md")):
        if ".ops" in md_file.relative_to(docs_dir).parts:
            continue
        routing = _parse_mapper_routing(md_file)
        if not routing:
            continue
        doc_id = routing.get("id", "")
        if not doc_id:
            continue
        doc_routings[doc_id] = routing
        doc_playbooks = _normalize_playbooks(routing.get("playbooks"))
        doc_ownership = _normalize_ownership(routing.get("ownership") or routing.get("owner"))
        for src in routing.get("sources", []):
            src_path = src.get("path", "")
            role = src.get("role", "")
            if not src_path:
                continue
            if role == "test":
                doc_test_sources.setdefault(doc_id, []).append(src_path)
            entry = source_entries.setdefault(
                src_path,
                {
                    "doc_ids": [],
                    "roles": [],
                    "playbooks": [],
                    "ownership": None,
                },
            )
            if doc_id not in entry["doc_ids"]:
                entry["doc_ids"].append(doc_id)
            if role and role not in entry["roles"]:
                entry["roles"].append(role)
            src_pbs = _normalize_playbooks(src.get("playbooks"))
            for pb in [*src_pbs, *doc_playbooks]:
                if pb not in entry["playbooks"]:
                    entry["playbooks"].append(pb)
            src_own = _normalize_ownership(src.get("ownership") or src.get("owner")) or doc_ownership
            if src_own and not entry["ownership"]:
                entry["ownership"] = src_own

    # Also ensure documents in .graph.json are known
    for doc in documents:
        doc_id = doc.get("id", "")
        if doc_id and doc_id not in doc_to_nodes:
            doc_to_nodes.setdefault(doc_id, [doc_id])

    # Load prior risk-index.json entries and CODEOWNERS for preservation/enrichment
    risk_index_path = ops_dir / "risk-index.json"
    prior_risk_files: dict[str, dict[str, Any]] = {}
    if risk_index_path.is_file():
        try:
            old_risk = json.loads(risk_index_path.read_text(encoding="utf-8"))
            if isinstance(old_risk.get("files"), dict):
                prior_risk_files = old_risk["files"]
        except json.JSONDecodeError:
            pass
    codeowners_rules = _load_codeowners(repo_root)
    playbooks_dir = ops_dir / "playbooks"
    debt_by_file = _parse_tech_debt(docs_dir)

    # Load optional facts.json (fan_in, test_pairing) or compute local test_pairing
    facts_fan_in: dict[str, int] = {}
    facts_test_pairing: dict[str, list[str]] = {}
    facts_path_arg = getattr(args, "facts", None)
    if facts_path_arg and Path(facts_path_arg).is_file():
        try:
            facts_data = json.loads(Path(facts_path_arg).read_text(encoding="utf-8"))
            if isinstance(facts_data.get("fan_in"), dict):
                facts_fan_in = {str(k): int(v) for k, v in facts_data["fan_in"].items()}
            if isinstance(facts_data.get("test_pairing"), dict):
                facts_test_pairing = {
                    str(k): list(v) for k, v in facts_data["test_pairing"].items() if isinstance(v, list)
                }
        except (json.JSONDecodeError, ValueError):
            pass
    local_test_by_stem = _collect_local_test_pairing(source_dir)

    # Compute risk-index.json per source file (normalized by node_id + sparse standard omission)
    risk_files: dict[str, dict[str, Any]] = {}
    risk_nodes: dict[str, dict[str, list[str]]] = {}
    total_code_files = 0
    full_index = bool(getattr(args, "full_index", False))

    for src_path in sorted(source_entries):
        if _is_test_or_non_code_file(src_path):
            continue
        total_code_files += 1
        info = source_entries[src_path]
        doc_ids = info["doc_ids"]
        roles = info["roles"]
        prior_entry = prior_risk_files.get(src_path) if isinstance(prior_risk_files.get(src_path), dict) else {}

        candidate_nodes: set[str] = set()
        for did in doc_ids:
            candidate_nodes.add(did)
            candidate_nodes.update(doc_to_nodes.get(did, []))

        graph_fan_in = 0
        verified_by: list[str] = []
        async_peers: list[str] = []
        contradictions: list[str] = []

        for edge in edges:
            src_node = edge.get("source", "")
            tgt_node = edge.get("target", "")
            rel = edge.get("relation", "")
            src_doc = src_node.split("#", 1)[0]
            tgt_doc = tgt_node.split("#", 1)[0]

            touches_src = src_node in candidate_nodes or src_doc in doc_ids
            touches_tgt = tgt_node in candidate_nodes or tgt_doc in doc_ids

            if touches_tgt and rel != "references":
                graph_fan_in += 1

            if rel == "verified_by" and (touches_src or touches_tgt):
                label = tgt_node if touches_src else src_node
                if label and label not in verified_by:
                    verified_by.append(label)
            elif rel in {"publishes", "consumes"} and (touches_src or touches_tgt):
                peer = tgt_node if touches_src else src_node
                if peer and peer not in async_peers:
                    async_peers.append(peer)
            elif rel == "contradicts" and (touches_src or touches_tgt):
                peer = tgt_node if touches_src else src_node
                if peer and peer not in contradictions:
                    contradictions.append(peer)

        for did in doc_ids:
            for test_src in doc_test_sources.get(did, []):
                if test_src not in verified_by:
                    verified_by.append(test_src)

        norm_src = _norm_rel(src_path)
        for paired_test in facts_test_pairing.get(norm_src, []):
            if paired_test not in verified_by:
                verified_by.append(paired_test)
        stem_key = Path(norm_src).stem.lower()
        for paired_test in local_test_by_stem.get(stem_key, []):
            if paired_test not in verified_by:
                verified_by.append(paired_test)

        fan_in = max(graph_fan_in, facts_fan_in.get(norm_src, 0))
        primary_node = doc_to_nodes.get(doc_ids[0], [doc_ids[0]])[0] if doc_ids else ""

        is_tooling_script = (
            "scripts" in Path(norm_src).parts[:-1]
            or (Path(norm_src).suffix.lower() == ".mjs" and "src" not in Path(norm_src).parts)
        )
        effective_roles = [] if is_tooling_script else roles

        if contradictions:
            gate = GATE_DOC_CONFLICT
        elif not verified_by and (
            fan_in >= 2
            or any(r in {"writer", "enforcement", "entrypoint"} for r in effective_roles)
            or bool(async_peers)
        ):
            gate = GATE_UNTESTED_SURFACE
        else:
            gate = GATE_STANDARD

        debt_items = debt_by_file.get(norm_src, [])
        if (
            contradictions
            or fan_in >= 3
            or any(r in {"writer", "enforcement"} for r in effective_roles)
            or any(d.get("sev") == "high" for d in debt_items)
        ):
            tier = "high"
        elif fan_in >= 1 or async_peers:
            tier = "medium"
        else:
            tier = "standard"

        sorted_verified = sorted(verified_by)
        sorted_async = sorted(async_peers)
        sorted_contra = sorted(contradictions)
        file_flows: set[str] = set()
        for did in doc_ids:
            file_flows.update(doc_to_flows.get(did, set()))
        for cn in candidate_nodes:
            file_flows.update(doc_to_flows.get(cn, set()))
        sorted_flows = sorted(file_flows)
        if primary_node and (sorted_verified or sorted_async or sorted_contra or sorted_flows):
            node_obj = risk_nodes.setdefault(primary_node, {})
            if sorted_verified:
                node_obj["verified_by"] = sorted(set(node_obj.get("verified_by", [])) | set(sorted_verified))
            if sorted_async:
                node_obj["async_peers"] = sorted(set(node_obj.get("async_peers", [])) | set(sorted_async))
            if sorted_contra:
                node_obj["contradictions"] = sorted(set(node_obj.get("contradictions", [])) | set(sorted_contra))
            if sorted_flows:
                node_obj["flows"] = sorted(set(node_obj.get("flows", [])) | set(sorted_flows))

        risk_entry: dict[str, Any] = {
            "node_id": primary_node,
            "tier": tier,
            "fan_in": fan_in,
            "gate": gate,
        }
        if debt_items:
            risk_entry["debt"] = debt_items

        # Optional playbooks (derived + mapper-routing + prior), filtered to existing ops/playbooks/<name>.md
        candidate_pbs: list[str] = []
        derived_pbs: list[str] = []
        if async_peers:
            derived_pbs.append("debug-async")
        if fan_in >= 2 or "shared" in roles:
            derived_pbs.append("refactor-shared")
        if any(r in {"writer", "entrypoint", "handler"} for r in roles):
            derived_pbs.append("add-slice")
        if contradictions or gate == GATE_UNTESTED_SURFACE:
            derived_pbs.append("fix-bug")
        if any(r in {"schema", "migration", "model"} for r in roles):
            derived_pbs.append("change-schema")
        if any(r in {"config", "release", "deploy"} for r in roles):
            derived_pbs.append("release-config")

        for pb in [*info["playbooks"], *_normalize_playbooks(prior_entry.get("playbooks")), *derived_pbs]:
            if pb not in candidate_pbs and (playbooks_dir / f"{pb}.md").is_file():
                candidate_pbs.append(pb)
        if candidate_pbs:
            risk_entry["playbooks"] = candidate_pbs

        # Optional ownership (mapper-routing > CODEOWNERS > prior)
        ownership = (
            info["ownership"]
            or (_match_codeowners(src_path, codeowners_rules) if codeowners_rules else None)
            or _normalize_ownership(prior_entry.get("ownership"))
        )
        if ownership:
            risk_entry["ownership"] = ownership

        # Sparse omission: omit low-signal standard entries unless --full-index
        is_low_signal = (
            tier == "standard"
            and gate == GATE_STANDARD
            and fan_in < 2
            and not debt_items
            and not sorted_async
            and not sorted_contra
            and not candidate_pbs
            and not ownership
        )
        if full_index or not is_low_signal:
            risk_files[src_path] = risk_entry

    ops_dir.mkdir(parents=True, exist_ok=True)
    (ops_dir / "impossibles").mkdir(parents=True, exist_ok=True)
    risk_payload: dict[str, Any] = {
        "version": 2,
        "nodes": risk_nodes,
        "files": risk_files,
        "summary": {
            "total_mapped_files": total_code_files,
            "indexed_files": len(risk_files),
            "omitted_standard": total_code_files - len(risk_files),
        },
    }
    if flow_titles:
        risk_payload["flows"] = flow_titles
    use_cases_meta: dict[str, dict[str, Any]] = {}
    uc_dir = docs_dir / "use-cases"
    if uc_dir.is_dir():
        for uc_md in sorted(uc_dir.rglob("*.md")):
            parsed_uc = _extract_use_case_meta(uc_md, docs_dir)
            if parsed_uc:
                use_cases_meta[parsed_uc[0]] = parsed_uc[1]
    if use_cases_meta:
        risk_payload["use_cases"] = use_cases_meta
    risk_index_path.write_text(
        json.dumps(risk_payload, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    # Parse Do-Not-Copy Traps and preserve existing pattern_regex / severity / target_paths / ignore_paths / scan_removed
    tripwires_path = ops_dir / "tripwires.json"
    existing_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    if tripwires_path.is_file():
        try:
            old_data = json.loads(tripwires_path.read_text(encoding="utf-8"))
            for item in old_data.get("tripwires", []):
                if isinstance(item, dict):
                    key = (item.get("source_doc", ""), item.get("trap", ""))
                    existing_by_key[key] = item
        except json.JSONDecodeError:
            pass

    traps: list[dict[str, Any]] = []
    prose_only_docs: list[str] = []
    patterns_dir = docs_dir / "patterns"
    if patterns_dir.is_dir():
        for pat_md in sorted(patterns_dir.glob("*.md")):
            parsed, prose_only = _parse_traps_from_pattern(pat_md, docs_dir)
            if prose_only:
                prose_only_docs.append(_rel_posix(pat_md, docs_dir))
            for trap in parsed:
                prev = existing_by_key.get((trap["source_doc"], trap["trap"]))
                if prev:
                    if "pattern_regex" in prev and "pattern_regex" not in trap:
                        trap["pattern_regex"] = prev["pattern_regex"]
                    if prev.get("severity") in {"warn", "block"}:
                        trap["severity"] = prev["severity"]
                    if isinstance(prev.get("target_paths"), list):
                        trap["target_paths"] = prev["target_paths"]
                    if isinstance(prev.get("ignore_paths"), list):
                        trap["ignore_paths"] = prev["ignore_paths"]
                    if isinstance(prev.get("scan_removed"), bool):
                        trap["scan_removed"] = prev["scan_removed"]
                traps.append(trap)
    if prose_only_docs:
        print(
            "FAIL: ## Do-Not-Copy Traps must be a Markdown table (found prose-only in: "
            + ", ".join(prose_only_docs)
            + ")",
            file=sys.stderr,
        )
        return 1

    tripwires_path.write_text(
        json.dumps({"version": 1, "tripwires": traps}, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    # Emit standalone .agents/ops/check.py only when risk-index is large or regex tripwires exist
    check_py_path = ops_dir / "check.py"
    needs_check_py = (
        risk_index_path.stat().st_size > CHECK_PY_THRESHOLD_BYTES
        or any(bool(t.get("pattern_regex")) for t in traps)
        or bool(getattr(args, "emit_check", False))
    )
    if needs_check_py:
        check_py_path.write_text(STANDALONE_CHECK_PY, encoding="utf-8")
    elif check_py_path.is_file():
        check_py_path.unlink()

    # Build manifest.json
    doc_hashes: dict[str, str] = {
        _rel_posix(graph_path, repo_root): _sha256_file(graph_path),
    }
    if patterns_dir.is_dir():
        for pat_md in sorted(patterns_dir.glob("*.md")):
            doc_hashes[_rel_posix(pat_md, repo_root)] = _sha256_file(pat_md)
    for md_file in sorted(docs_dir.rglob("*.md")):
        if ".ops" in md_file.relative_to(docs_dir).parts:
            continue
        rel = _rel_posix(md_file, repo_root)
        if rel not in doc_hashes:
            doc_hashes[rel] = _sha256_file(md_file)

    manifests = _detect_manifests(repo_root, skip_dirs=(docs_dir, ops_dir))
    if source_dir.resolve() != repo_root.resolve() and not source_dir.resolve().is_relative_to(repo_root.resolve()):
        for k, v in _detect_manifests(source_dir, skip_dirs=(docs_dir, ops_dir)).items():
            manifests.setdefault(k, v)

    source_hashes: dict[str, str] = {}
    for src_path in sorted(source_entries):
        if _is_test_or_non_code_file(src_path):
            continue
        candidate = source_dir / src_path
        if candidate.is_file():
            source_hashes[_rel_posix(candidate, source_dir)] = _sha256_file(candidate)
        else:
            candidate = repo_root / src_path
            if candidate.is_file():
                source_hashes[_rel_posix(candidate, repo_root)] = _sha256_file(candidate)

    manifest = {
        "version": 1,
        "inputs": {
            "docs": doc_hashes,
            "manifests": manifests,
            "sources": source_hashes,
        },
        "outputs": _collect_outputs_hashes(ops_dir, repo_root),
    }
    manifest_path = ops_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, separators=(",", ":")) + "\n", encoding="utf-8")

    print(
        f"Compiled ops artifacts: {len(risk_files)} risk entries, "
        f"{len(traps)} tripwires -> {ops_dir}"
    )
    if traps and not any(t.get("pattern_regex") for t in traps):
        print(
            f"NOTE: 0/{len(traps)} tripwires define pattern_regex (advisory only)",
            file=sys.stderr,
        )
    open_imp = _count_open_impossibles(ops_dir)
    if open_imp:
        print(f"NOTE: {open_imp} open impossible(s) in {ops_dir / 'impossibles'}", file=sys.stderr)
    return 0


def _resolve_citation_path(
    rel_path: str,
    repo_root: Path,
    docs_dir: Path,
    source_dir: Path | None = None,
) -> tuple[Path | None, str | None]:
    if rel_path.startswith("/") or Path(rel_path).is_absolute():
        return None, f"Citation path must be relative, not absolute: '{rel_path}'"

    has_trailing_slash = rel_path.endswith("/")
    stripped = rel_path.rstrip("/")
    if not stripped:
        return None, f"Empty citation path: '{rel_path}'"

    bases = [repo_root, docs_dir]
    if source_dir is not None and source_dir not in bases:
        bases.append(source_dir)
    for base in bases:
        candidate = base / stripped
        if candidate.is_file():
            if has_trailing_slash:
                return None, f"Citation path '{rel_path}' has trailing '/' but points to a file"
            return candidate, None
        if candidate.is_dir():
            return candidate, None
    return None, None


def _validate_citation(
    citation: str,
    repo_root: Path,
    docs_dir: Path,
    source_dir: Path | None = None,
) -> str | None:
    if "#" in citation:
        rel_path, locator = citation.split("#", 1)
    else:
        rel_path, locator = citation, ""

    rel_path = rel_path.strip()
    locator = locator.strip()
    if not rel_path:
        return f"Empty citation path in '{citation}'"

    target, resolve_err = _resolve_citation_path(rel_path, repo_root, docs_dir, source_dir)
    if resolve_err:
        return resolve_err
    if target is None:
        return f"Broken citation path: '{rel_path}' not found in repo or docs"

    if target.is_dir():
        if locator:
            return f"Directory citation '{rel_path}' cannot use locator '#{locator}'"
        if not any(target.iterdir()):
            return f"Directory citation '{rel_path}' points to an empty directory"
        return None

    if not locator:
        return None

    line_match = LINE_LOCATOR_RE.match(locator)
    if line_match:
        start = int(line_match.group(1))
        end = int(line_match.group(2)) if line_match.group(2) else start
        total_lines = len(target.read_text(encoding="utf-8").splitlines())
        if start < 1 or end < start or end > total_lines:
            return (
                f"Invalid line range #{locator} in '{rel_path}' "
                f"(file has {total_lines} lines)"
            )
        return None

    if target.suffix.lower() == ".md":
        anchors = _extract_heading_anchors(target)
        if locator.lower() not in anchors:
            return f"Missing markdown anchor #{locator} in '{rel_path}'"
        return None

    content = target.read_text(encoding="utf-8")
    if locator not in content:
        return f"Symbol/locator #{locator} not found in '{rel_path}'"
    return None


def _iter_active_markdown_lines(md_path: Path):
    """Yield (lineno, line) outside human-rules blocks and fenced code blocks."""
    in_human_rules = False
    fence_char: str | None = None
    lines = md_path.read_text(encoding="utf-8").splitlines()
    for lineno, line in enumerate(lines, start=1):
        if "<!-- human-rules:start -->" in line:
            in_human_rules = True
            continue
        if "<!-- human-rules:end -->" in line:
            in_human_rules = False
            continue
        if in_human_rules:
            continue

        stripped = line.strip()
        if fence_char is None:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                fence_char = stripped[:3]
                continue
        else:
            if stripped.startswith(fence_char):
                fence_char = None
            continue

        yield lineno, line


def _validate_rule_file(
    md_path: Path,
    repo_root: Path,
    docs_dir: Path,
    source_dir: Path | None = None,
    *,
    require_open_unmatched: bool = False,
) -> list[str]:
    errors: list[str] = []
    found_open_unmatched = False
    for lineno, line in _iter_active_markdown_lines(md_path):
        if require_open_unmatched and OPEN_UNMATCHED_ROW_RE.match(line.strip()):
            found_open_unmatched = True
        if RULE_BULLET_RE.match(line):
            receipts = RECEIPT_RE.findall(line)
            if not receipts:
                errors.append(
                    f"{md_path.name}:{lineno}: rule bullet missing [ev: ...] or [cmd: ...] receipt"
                )
        for _kind, citation in RECEIPT_RE.findall(line):
            err = _validate_citation(citation, repo_root, docs_dir, source_dir)
            if err:
                errors.append(f"{md_path.name}:{lineno}: {err}")
    if require_open_unmatched and not found_open_unmatched:
        errors.append(
            f"{md_path.name}: missing required 'Open / Unmatched' intent router row pointing to docs/.digest.md"
        )
    return errors


def _validate_ops_json(ops_dir: Path) -> list[str]:
    errors: list[str] = []
    risk_path = ops_dir / "risk-index.json"
    if not risk_path.is_file():
        errors.append("Missing risk-index.json")
    else:
        try:
            risk = json.loads(risk_path.read_text(encoding="utf-8"))
            if not isinstance(risk, dict) or not isinstance(risk.get("files"), dict):
                errors.append("risk-index.json must be an object with 'files' dict")
            else:
                is_v2 = risk.get("version", 1) >= 2
                required = (
                    {"node_id", "tier", "fan_in", "gate"}
                    if is_v2
                    else {
                        "node_id",
                        "tier",
                        "fan_in",
                        "verified_by",
                        "async_peers",
                        "contradictions",
                        "gate",
                    }
                )
                for fpath, entry in risk["files"].items():
                    if not isinstance(entry, dict) or not required.issubset(entry.keys()):
                        errors.append(f"risk-index.json entry '{fpath}' missing required keys")
                        continue
                    if entry.get("gate") not in VALID_GATES:
                        errors.append(f"risk-index.json entry '{fpath}' has invalid gate '{entry.get('gate')}'")
                    if "playbooks" in entry:
                        pbs = entry["playbooks"]
                        if not isinstance(pbs, list) or not all(isinstance(p, str) and p for p in pbs):
                            errors.append(f"risk-index.json entry '{fpath}' has invalid 'playbooks' (expected list[str])")
                    if "ownership" in entry:
                        own = entry["ownership"]
                        if not (
                            isinstance(own, str)
                            or (isinstance(own, list) and all(isinstance(o, str) for o in own))
                        ):
                            errors.append(
                                f"risk-index.json entry '{fpath}' has invalid 'ownership' (expected str or list[str])"
                            )
                    if "debt" in entry:
                        debts = entry["debt"]
                        if not isinstance(debts, list) or not all(
                            isinstance(d, dict)
                            and all(isinstance(d.get(k), str) and d.get(k) for k in ("id", "cat", "sev", "rule"))
                            and d.get("sev") in {"high", "medium", "low"}
                            for d in debts
                        ):
                            errors.append(
                                f"risk-index.json entry '{fpath}' has invalid 'debt' (expected list of {{id, cat, sev, rule}})"
                            )
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in risk-index.json: {exc}")

    trip_path = ops_dir / "tripwires.json"
    if not trip_path.is_file():
        errors.append("Missing tripwires.json")
    else:
        try:
            trip = json.loads(trip_path.read_text(encoding="utf-8"))
            if not isinstance(trip, dict) or not isinstance(trip.get("tripwires"), list):
                errors.append("tripwires.json must be an object with 'tripwires' list")
            else:
                for idx, item in enumerate(trip["tripwires"]):
                    if not isinstance(item, dict):
                        errors.append(f"tripwires.json entry [{idx}] must be an object")
                        continue
                    if "severity" in item and item["severity"] not in {"warn", "block"}:
                        errors.append(
                            f"tripwires.json entry [{idx}] has invalid severity '{item['severity']}' (expected 'warn' or 'block')"
                        )
                    for path_key in ("target_paths", "ignore_paths"):
                        if path_key in item:
                            vals = item[path_key]
                            if not isinstance(vals, list) or not all(isinstance(p, str) for p in vals):
                                errors.append(
                                    f"tripwires.json entry [{idx}] has invalid '{path_key}' (expected list[str])"
                                )
                    if "scan_removed" in item and not isinstance(item["scan_removed"], bool):
                        errors.append(f"tripwires.json entry [{idx}] 'scan_removed' must be a boolean")
                    if "pattern_regex" in item and item["pattern_regex"] is not None:
                        if not isinstance(item["pattern_regex"], str):
                            errors.append(f"tripwires.json entry [{idx}] 'pattern_regex' must be a string")
                        else:
                            try:
                                re.compile(item["pattern_regex"])
                            except re.error as exc:
                                errors.append(
                                    f"tripwires.json entry [{idx}] has invalid pattern_regex: {exc}"
                                )
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in tripwires.json: {exc}")

    manifest_path = ops_dir / "manifest.json"
    if not manifest_path.is_file():
        errors.append("Missing manifest.json")
    else:
        try:
            man = json.loads(manifest_path.read_text(encoding="utf-8"))
            if (
                not isinstance(man, dict)
                or not isinstance(man.get("inputs"), dict)
                or not isinstance(man.get("outputs"), dict)
            ):
                errors.append("manifest.json must be an object with 'inputs' and 'outputs' dicts")
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in manifest.json: {exc}")

    return errors


def cmd_validate(args: argparse.Namespace) -> int:
    repo_root = Path(args.root).resolve()
    docs_dir = Path(args.docs).resolve()
    ops_dir = Path(args.ops).resolve()
    source_dir = Path(args.source).resolve() if getattr(args, "source", None) else repo_root
    errors: list[str] = []

    errors.extend(_validate_ops_json(ops_dir))

    claude_path = repo_root / "CLAUDE.md"
    if not claude_path.is_file():
        errors.append("Missing CLAUDE.md")
    else:
        size = claude_path.stat().st_size
        if size > BYTE_CAPS["CLAUDE.md"]:
            errors.append(f"CLAUDE.md exceeds {BYTE_CAPS['CLAUDE.md']} B cap ({size} B)")
        if "<skill_dir>" in claude_path.read_text(encoding="utf-8"):
            errors.append("CLAUDE.md contains unresolved <skill_dir> placeholder")

    agents_path = repo_root / "AGENTS.md"
    if not agents_path.is_file():
        errors.append("Missing AGENTS.md")
    else:
        size = agents_path.stat().st_size
        if size > BYTE_CAPS["AGENTS.md"]:
            errors.append(f"AGENTS.md exceeds {BYTE_CAPS['AGENTS.md']} B cap ({size} B)")
        if "<skill_dir>" in agents_path.read_text(encoding="utf-8"):
            errors.append("AGENTS.md contains unresolved <skill_dir> placeholder")
        errors.extend(
            _validate_rule_file(
                agents_path,
                repo_root,
                docs_dir,
                source_dir,
                require_open_unmatched=True,
            )
        )

    playbooks_dir = ops_dir / "playbooks"
    if playbooks_dir.is_dir():
        for pb in sorted(playbooks_dir.glob("*.md")):
            size = pb.stat().st_size
            if size > BYTE_CAPS["playbook"]:
                errors.append(
                    f"playbooks/{pb.name} exceeds {BYTE_CAPS['playbook']} B cap ({size} B)"
                )
            errors.extend(_validate_rule_file(pb, repo_root, docs_dir, source_dir))

    impossibles_dir = ops_dir / "impossibles"
    if impossibles_dir.is_dir():
        for imp in sorted(impossibles_dir.glob("*.md")):
            size = imp.stat().st_size
            if size == 0:
                errors.append(f"impossibles/{imp.name} is empty")
            elif size > BYTE_CAPS["impossible"]:
                errors.append(
                    f"impossibles/{imp.name} exceeds {BYTE_CAPS['impossible']} B cap ({size} B)"
                )
            else:
                leak = _find_secret_leak(imp.read_text(encoding="utf-8", errors="replace"))
                if leak:
                    errors.append(
                        f"impossibles/{imp.name} contains potential secret ({leak}); redact before committing"
                    )

    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1

    print("OK: ops validation passed")
    return 0


def cmd_drift(args: argparse.Namespace) -> int:
    repo_root = Path(args.root).resolve()
    ops_dir = Path(args.ops).resolve()
    source_dir = Path(args.source).resolve() if getattr(args, "source", None) else repo_root
    manifest_path = ops_dir / "manifest.json"
    if not manifest_path.is_file():
        print("OPS_STALE: missing manifest.json")
        return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    inputs = manifest.get("inputs", {})

    docs_changed: list[str] = []
    for rel, expected_hash in inputs.get("docs", {}).items():
        p = repo_root / rel
        if not p.is_file() or _sha256_file(p) != expected_hash:
            docs_changed.append(rel)

    if docs_changed:
        print(f"OPS_STALE: docs changed ({', '.join(docs_changed)})")
        return 1

    code_changed: list[str] = []
    for section in ("manifests", "sources"):
        for rel, expected_hash in inputs.get(section, {}).items():
            p = source_dir / rel
            if not p.is_file():
                p = repo_root / rel
            if not p.is_file() or _sha256_file(p) != expected_hash:
                code_changed.append(rel)

    open_imp = _count_open_impossibles(ops_dir)
    if open_imp:
        print(f"NOTE: {open_imp} open impossible(s) in {ops_dir / 'impossibles'}", file=sys.stderr)

    if code_changed:
        print(f"MAP_DRIFT: manifests/sources changed ({', '.join(code_changed)})")
        return 1

    print("OK")
    return 0


def _read_git_diff(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return res.stdout
    res = subprocess.run(
        ["git", "-C", str(repo_root), "diff"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.stdout


def cmd_tripwire(args: argparse.Namespace) -> int:
    repo_root = Path(args.root).resolve()
    ops_dir = Path(args.ops).resolve()
    trip_path = ops_dir / "tripwires.json"
    if not trip_path.is_file():
        print(f"ERROR: Missing tripwires.json at {trip_path}", file=sys.stderr)
        return 1

    data = json.loads(trip_path.read_text(encoding="utf-8"))
    active = [
        t for t in data.get("tripwires", [])
        if isinstance(t, dict) and t.get("pattern_regex")
    ]
    if not active:
        print("OK: no active pattern_regex tripwires")
        return 0

    if args.diff_file:
        diff_text = Path(args.diff_file).read_text(encoding="utf-8")
    else:
        diff_text = _read_git_diff(repo_root)

    prev_file = ""
    next_file = ""
    hits: list[str] = []
    warn_count = 0
    block_count = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("--- "):
            source = raw_line[4:].split("\t", 1)[0].strip()
            if source.startswith("a/"):
                source = source[2:]
            prev_file = "" if source == "/dev/null" else source
            continue
        if raw_line.startswith("+++ "):
            target = raw_line[4:].split("\t", 1)[0].strip()
            if target.startswith("b/"):
                target = target[2:]
            next_file = "" if target == "/dev/null" else target
            continue

        is_added = raw_line.startswith("+") and not raw_line.startswith("+++")
        is_removed = raw_line.startswith("-") and not raw_line.startswith("---")
        if not is_added and not is_removed:
            continue

        line_text = raw_line[1:]
        current_file = (next_file or prev_file) if is_added else (prev_file or next_file)

        for tw in active:
            if is_removed and not tw.get("scan_removed", False):
                continue
            targets = tw.get("target_paths") or []
            if targets and (not current_file or not any(_match_glob(current_file, pat) for pat in targets)):
                continue
            ignores = tw.get("ignore_paths") or []
            if current_file and any(_match_glob(current_file, pat) for pat in ignores):
                continue
            if re.search(tw["pattern_regex"], line_text):
                sev = str(tw.get("severity", "warn")).lower()
                if sev == "block":
                    block_count += 1
                    sev_label = "BLOCK"
                else:
                    warn_count += 1
                    sev_label = "WARN"
                hits.append(
                    f"TRIPWIRE [{sev_label}] [{tw.get('id', tw.get('trap', 'unknown'))}] "
                    f"in {current_file or '<diff>'}: {line_text.strip()}\n"
                    f"  Safe Alternative: {tw.get('safe_alternative', '')}"
                )

    if hits:
        for hit in hits:
            print(hit, file=sys.stderr)
        if block_count > 0:
            return 1
        print(f"WARN: {warn_count} tripwire warning(s) triggered (non-blocking)")
        return 0

    print("OK: no tripwires triggered")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    ops_dir = Path(args.ops).resolve()
    risk_data = json.loads((ops_dir / "risk-index.json").read_text(encoding="utf-8"))
    risk_files = risk_data.get("files", {})
    risk_nodes = risk_data.get("nodes", {})
    flows_map = risk_data.get("flows", {})
    use_cases = risk_data.get("use_cases", {})
    traps = json.loads((ops_dir / "tripwires.json").read_text(encoding="utf-8")).get("tripwires", [])
    q = _norm_rel(args.query)
    ql = q.lower()
    flow_hits = [
        (fid, ftitle)
        for fid, ftitle in sorted(flows_map.items())
        if ql in fid.lower() or ql in ftitle.lower()
    ]
    if flow_hits:
        print("Matching Level -1 flows (docs/flows.md):")
        for fid, ftitle in flow_hits[: args.limit]:
            print(f"  {fid}: {ftitle}")
            uc = use_cases.get(fid) if isinstance(use_cases, dict) else None
            if isinstance(uc, dict):
                print(f"    rules: {uc.get('rules', '')} ({uc.get('scenarios', 0)} scenarios, {uc.get('unverified', 0)} unverified) [docs/{uc.get('doc', '')}]")
    hits = [
        (p, info)
        for p, info in sorted(risk_files.items())
        if ql in _norm_rel(p).lower() or _match_glob(p, q)
    ]
    if not hits:
        if not flow_hits:
            print(f"No mapped files matching {args.query!r} (check docs/.digest.md).")
        return 0
    for p, info in hits[: args.limit]:
        print(f"{p} | gate={info.get('gate')} tier={info.get('tier')} fan_in={info.get('fan_in')}")
        node_info = risk_nodes.get(info.get("node_id", ""), {}) if isinstance(risk_nodes, dict) else {}
        flow_vals = info.get("flows") if info.get("flows") is not None else node_info.get("flows", [])
        for key in ("verified_by", "async_peers", "contradictions", "flows"):
            vals = info.get(key) if info.get(key) is not None else node_info.get(key, [])
            if vals:
                print(f"  {key}: {vals}")
        for fid in (flow_vals if isinstance(flow_vals, list) else []):
            uc = use_cases.get(fid) if isinstance(use_cases, dict) else None
            if isinstance(uc, dict):
                print(f"  uc: {fid} ({uc.get('scenarios', 0)} scenarios, {uc.get('unverified', 0)} unverified) — {uc.get('rules', '')} [docs/{uc.get('doc', '')}]")
        for key in ("debt", "playbooks", "ownership"):
            if info.get(key):
                print(f"  {key}: {info[key]}")
    if len(hits) > args.limit:
        print(f"... and {len(hits) - args.limit} more")
    matched_paths = [p for p, _ in hits[: args.limit]]
    rel_traps = [
        t
        for t in traps
        if not t.get("target_paths")
        or any(_match_glob(p, tp) for p in matched_paths for tp in t["target_paths"])
    ]
    if rel_traps:
        print("Tripwires:")
        for t in rel_traps[:8]:
            print(
                f"  [{t.get('severity', 'warn').upper()}] {t.get('trap')}: "
                f"{t.get('safe_alternative')} ({t.get('evidence')})"
            )
    return 0


def cmd_diff(args: argparse.Namespace) -> int:
    repo_root = Path(args.root).resolve()
    ops_dir = Path(args.ops).resolve()
    risk_data = json.loads((ops_dir / "risk-index.json").read_text(encoding="utf-8"))
    risk_files = risk_data.get("files", {})
    risk_nodes = risk_data.get("nodes", {})
    r = subprocess.run(["git", "-C", str(repo_root), "status", "--porcelain"], capture_output=True, text=True, check=False)
    changed: list[str] = []
    if r.returncode == 0:
        for line in r.stdout.splitlines():
            if len(line) > 3:
                p = _norm_rel(line[3:].split(" -> ")[-1].strip())
                if p and p not in changed:
                    changed.append(p)
    for p in changed:
        info = risk_files.get(p)
        if not info:
            continue
        node_info = risk_nodes.get(info.get("node_id", ""), {}) if isinstance(risk_nodes, dict) else {}
        vby = info.get("verified_by") if info.get("verified_by") is not None else node_info.get("verified_by", [])
        fls = info.get("flows") if info.get("flows") is not None else node_info.get("flows", [])
        if info.get("gate") != GATE_STANDARD or info.get("tier") == "high" or info.get("debt") or fls:
            print(f"RISK [{info.get('gate')}/{info.get('tier')}] {p} (fan_in={info.get('fan_in')}, verified_by={len(vby)})")
            if fls:
                print(f"  flows: {fls}")
            if info.get("debt"):
                print(f"  debt: {info['debt']}")
    return cmd_tripwire(args)


def _resolve_impossibles_dir(ops_dir: Path, state_dir_arg: str | None) -> Path:
    import tempfile

    if state_dir_arg:
        return Path(state_dir_arg).resolve() / "impossibles"
    env_state = os.environ.get("AGENT_OPS_STATE_DIR", "").strip()
    if env_state:
        return Path(env_state).resolve() / "impossibles"
    candidates: list[Path] = []
    if ".agents" not in ops_dir.parts:
        candidates.append(ops_dir / "impossibles")
    repo_root = _infer_repo_root(ops_dir)
    candidates.append(repo_root / ".workbench" / "impossibles")
    if ".agents" in ops_dir.parts:
        candidates.append(ops_dir / "impossibles")
    repo_slug = _slugify(repo_root.name) or "repo"
    candidates.append(Path(tempfile.gettempdir()) / "agent-ops" / repo_slug / "impossibles")
    for cand in candidates:
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / ".write_probe"
            probe.write_text("", encoding="utf-8")
            probe.unlink()
            return cand
        except OSError:
            continue
    return ops_dir / "impossibles"


def cmd_log_impossible(args: argparse.Namespace) -> int:
    from datetime import date

    ops_dir = Path(args.ops).resolve()
    imp_dir = _resolve_impossibles_dir(ops_dir, getattr(args, "state_dir", None))
    imp_dir.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()
    slug = _slugify(args.slug or args.title) or "request"
    out_path = imp_dir / f"{slug}.md"

    first_seen = today
    occurrences = 1
    status = getattr(args, "status", None) or "open"
    if out_path.is_file():
        existing = out_path.read_text(encoding="utf-8", errors="replace")
        m_first = re.search(r"(?im)^-\s*First-Seen:\s*(\S+)", existing)
        if m_first:
            first_seen = m_first.group(1)
        m_occ = re.search(r"(?im)^-\s*Occurrences:\s*(\d+)", existing)
        if m_occ:
            occurrences = int(m_occ.group(1)) + 1
        else:
            occurrences = 2
        if not getattr(args, "status", None):
            m_status = re.search(r"(?im)^-\s*Status:\s*(open|wontfix)\b", existing)
            if m_status:
                status = m_status.group(1).lower()

    body = (
        f"# Impossible: {args.title.strip()}\n\n"
        f"- Status: {status}\n"
        f"- Category: {args.category}\n"
        f"- First-Seen: {first_seen}\n"
        f"- Last-Seen: {today}\n"
        f"- Occurrences: {occurrences}\n\n"
        f"## Request\n{args.request.strip()}\n\n"
        f"## Blocker & Probes\n{args.blocker.strip()}\n\n"
        f"## Suggested Fix\n{(args.suggestion or 'TBD').strip()}\n"
    )
    leak = _find_secret_leak(body)
    if leak:
        print(f"FAIL: impossible note contains potential secret ({leak}); redact values first", file=sys.stderr)
        return 1
    size = len(body.encode("utf-8"))
    if size > BYTE_CAPS["impossible"]:
        print(
            f"FAIL: impossible note exceeds {BYTE_CAPS['impossible']} B cap ({size} B)",
            file=sys.stderr,
        )
        return 1
    out_path.write_text(body, encoding="utf-8")
    print(f"Logged impossible request -> {out_path} (occurrences={occurrences})")
    print(f"IMPOSSIBLE_REPORT slug={slug} status={status} category={args.category} occurrences={occurrences}")
    return 0


def cmd_sync_manifest(args: argparse.Namespace) -> int:
    repo_root = Path(args.root).resolve()
    ops_dir = Path(args.ops).resolve()
    manifest_path = ops_dir / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    else:
        manifest = {"version": 1, "inputs": {"docs": {}, "manifests": {}, "sources": {}}, "outputs": {}}

    manifest["outputs"] = _collect_outputs_hashes(ops_dir, repo_root)
    manifest_path.write_text(json.dumps(manifest, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Synced manifest outputs ({len(manifest['outputs'])} files)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Agent Ops operational control plane")
    sub = parser.add_subparsers(dest="command", required=True)

    p_compile = sub.add_parser("compile", help="Compile risk-index, tripwires, and manifest")
    p_compile.add_argument("--docs", required=True, help="Path to docs directory")
    p_compile.add_argument("--source", required=True, help="Path to source root")
    p_compile.add_argument("--out", required=True, help="Path to docs/.ops output directory")
    p_compile.add_argument("--root", help="Optional repository root override")
    p_compile.add_argument("--facts", help="Optional facts.json path from project-mapper facts")
    p_compile.add_argument(
        "--full-index",
        action="store_true",
        help="Include low-signal standard files in risk-index.json",
    )
    p_compile.add_argument(
        "--emit-check",
        action="store_true",
        help="Force emitting standalone docs/.ops/check.py regardless of size/regex thresholds",
    )
    p_compile.set_defaults(func=cmd_compile)

    p_inspect = sub.add_parser("inspect", help="Query risk-index.json and tripwires.json")
    p_inspect.add_argument("query", help="Path, substring, or glob pattern to inspect")
    p_inspect.add_argument("--ops", default="docs/.ops", help="Path to docs/.ops directory")
    p_inspect.add_argument("--limit", type=int, default=10, help="Max matching files to print")
    p_inspect.set_defaults(func=cmd_inspect)

    p_diff = sub.add_parser("diff", help="Check changed git files against risk-index and tripwires")
    p_diff.add_argument("--root", default=".", help="Path to repository root")
    p_diff.add_argument("--ops", default="docs/.ops", help="Path to docs/.ops directory")
    p_diff.add_argument("--diff-file", help="Optional unified diff file instead of git diff")
    p_diff.set_defaults(func=cmd_diff)

    p_val = sub.add_parser("validate", help="Validate byte caps, receipts, and JSON artifacts")
    p_val.add_argument("--root", required=True, help="Path to repository root")
    p_val.add_argument("--docs", required=True, help="Path to docs directory")
    p_val.add_argument("--ops", required=True, help="Path to .agents/ops directory")
    p_val.add_argument("--source", help="Optional source root override (defaults to --root)")
    p_val.set_defaults(func=cmd_validate)

    p_drift = sub.add_parser("drift", help="Check docs/manifest/source drift against manifest.json")
    p_drift.add_argument("--root", required=True, help="Path to repository root")
    p_drift.add_argument("--ops", required=True, help="Path to .agents/ops directory")
    p_drift.add_argument("--source", help="Optional source root override (defaults to --root)")
    p_drift.set_defaults(func=cmd_drift)

    p_tw = sub.add_parser("tripwire", help="Scan added diff lines against tripwires.json")
    p_tw.add_argument("--root", required=True, help="Path to repository root")
    p_tw.add_argument("--ops", required=True, help="Path to .agents/ops directory")
    p_tw.add_argument("--diff-file", help="Optional unified diff file instead of git diff")
    p_tw.set_defaults(func=cmd_tripwire)

    p_sync = sub.add_parser("sync-manifest", help="Refresh manifest.json output hashes")
    p_sync.add_argument("--root", required=True, help="Path to repository root")
    p_sync.add_argument("--docs", required=True, help="Path to docs directory")
    p_sync.add_argument("--ops", required=True, help="Path to .agents/ops directory")
    p_sync.add_argument("--source", help="Optional source root override (defaults to --root)")
    p_sync.set_defaults(func=cmd_sync_manifest)

    p_imp = sub.add_parser("log-impossible", help="Record an unhandleable request under impossibles/")
    p_imp.add_argument("--ops", default="docs/.ops", help="Path to docs/.ops directory")
    p_imp.add_argument("--state-dir", help="Optional writable state directory override")
    p_imp.add_argument("--title", required=True, help="Short title of the unreachable request")
    p_imp.add_argument(
        "--category",
        default="other",
        choices=["missing-capability", "missing-context", "blocked-environment", "contradiction", "other"],
        help="Blocker category",
    )
    p_imp.add_argument("--request", required=True, help="Summary of the user request")
    p_imp.add_argument("--blocker", required=True, help="Why the request could not be completed")
    p_imp.add_argument("--suggestion", help="What doc, rule, or tool change would unblock this")
    p_imp.add_argument("--slug", help="Optional filename slug override")
    p_imp.add_argument("--status", choices=["open", "wontfix"], help="Status override (defaults to open or existing)")
    p_imp.set_defaults(func=cmd_log_impossible)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
