"""Read candidates from one pinned scope. Keep reconciliation state in memory or an external temp file."""

import json
from pathlib import Path
import posixpath
import re


_GAP = re.compile(
    r"\b(pending|uninspected|untraced|unresolved|unverified|unmapped|"
    r"remain[s]? open|not (?:yet )?(?:inspected|traced|established|verified)|"
    r"have not been traced|TODO|FIXME)\b", re.I)
_TEST_COUNT_SUMMARY = re.compile(
    r"(?:\b[A-Za-z_]\w*(?:Tests?|Specs?)\b|\b(?:test|spec)_[A-Za-z0-9_]+\.py|"
    r"\b[A-Za-z0-9_-]+\.(?:test|spec)\.[jt]sx?|\b[A-Za-z0-9_]+_test\.go)"
    r"\s*\(\d+(?:\s+(?:tests?|cases?))?\)",
    re.I,
)

_HEADING = re.compile(r"^\s{0,3}#{1,6}[ \t]+(.+?)[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_ROUTING_BLOCK = re.compile(r"```mapper-routing[ \t]*\r?\n(.*?)\r?\n```", re.S)
_ROLES = {"entrypoint", "enforcement", "writer", "observer", "test"}
_RELATIONS = {
    "requires", "governed_by", "publishes", "consumes",
    "implemented_by", "verified_by", "contradicts", "references",
    "realized_by", "enforced_by", "triggers",
}


def _slugify(heading):
    text = _MD_LINK.sub(r"\1", heading.strip())
    text = re.sub(r"[`*~]", "", text)
    text = re.sub(r"(?<!\w)_|_(?!\w)", "", text).lower()
    text = re.sub(r"[^\w\s-]", "", text)
    return text.replace(" ", "-")


def _heading_anchors(text):
    counts = {}
    anchors = set()
    fence = None
    for line in text.splitlines():
        fence_match = _FENCE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            rest = line[fence_match.end():].strip()
            if fence is None:
                fence = (marker[0], len(marker))
            elif fence[0] == marker[0] and len(marker) >= fence[1] and not rest:
                fence = None
            continue
        if fence is not None:
            continue
        match = _HEADING.match(line)
        if not match:
            continue
        base = _slugify(match.group(1))
        if not base:
            continue
        index = counts.get(base, 0)
        slug = base if index == 0 else f"{base}-{index}"
        while slug in anchors:
            index += 1
            slug = f"{base}-{index}"
        anchors.add(slug)
        counts[base] = index + 1
def _heading_anchor_list(text):
    counts = {}
    anchors = set()
    ordered = []
    fence = None
    for line in text.splitlines():
        fence_match = _FENCE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            rest = line[fence_match.end():].strip()
            if fence is None:
                fence = (marker[0], len(marker))
            elif fence[0] == marker[0] and len(marker) >= fence[1] and not rest:
                fence = None
            continue
        if fence is not None:
            continue
        match = _HEADING.match(line)
        if not match:
            continue
        base = _slugify(match.group(1))
        if not base:
            continue
        index = counts.get(base, 0)
        slug = base if index == 0 else f"{base}-{index}"
        while slug in anchors:
            index += 1
            slug = f"{base}-{index}"
        anchors.add(slug)
        level = len(line.lstrip()) - len(line.lstrip().lstrip('#'))
        ordered.append((level, slug))
        counts[base] = index + 1
    return anchors, ordered


def _heading_anchors(text):
    return _heading_anchor_list(text)[0]


def _first_heading_anchor(text):
    _, ordered = _heading_anchor_list(text)
    if not ordered:
        return None
    for level, slug in ordered:
        if level == 1:
            return slug
    return ordered[0][1]


_INLINE_CODE = re.compile(r"`[^`]+`")
_IGNORED_DIRS = {
    '.git', '.hg', '.svn', '.venv', 'venv', 'node_modules', '__pycache__',
    '.pytest_cache', '.mypy_cache', '.tox', '.nox', '.ruff_cache', '.gradle',
    '.turbo', '__snapshots__', '.cache', 'coverage', 'obj', 'dist', 'build',
    'target', 'CMakeFiles', 'htmlcov', '.idea', '.vs', '.next', '.workbench',
    '.project-mapper', '.project-agent',
}
_DOTNET_BIN_SUBDIRS = {'Debug', 'Release', 'x64', 'x86'}
_IGNORED_EXTS = {
    '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.webp', '.pdf', '.zip',
    '.tar', '.gz', '.7z', '.woff', '.woff2', '.ttf', '.eot', '.mp4', '.mp3',
    '.wav', '.exe', '.dll', '.so', '.dylib', '.bin', '.o', '.a', '.lib',
    '.elf', '.hex', '.s19', '.uf2', '.img', '.iso', '.wasm', '.pdb', '.su',
    '.pyc', '.pyo', '.lock', '.sqlite', '.db', '.snap',
}
_IGNORED_SUFFIXES = ('.js.map', '.css.map', '.min.js', '.min.css')
_IGNORED_NAMES = {
    'package-lock.json', 'yarn.lock', 'pnpm-lock.yaml', 'Cargo.lock',
    'poetry.lock', 'uv.lock', 'bun.lockb', 'composer.lock', 'Gemfile.lock',
    'mix.lock', 'flake.lock', 'LICENSE', 'LICENSE.md', 'LICENSE.txt',
    'CHANGELOG.md', 'Thumbs.db',
}
_BUILD_NAMES = {'Kconfig', 'Makefile', 'Dockerfile', 'Jenkinsfile', 'Procfile'}
_CAMEL_WORD = re.compile(r'[A-Z]+(?=[A-Z][a-z0-9]|$)|[A-Z][a-z0-9]*')
_LEADING_CAMEL = re.compile(r'^[a-z][a-z0-9]*(?=[A-Z])')


def _name_family(rel_path, multi_dir_names=None):
    p = Path(rel_path)
    name = p.name
    if multi_dir_names and name in multi_dir_names:
        return f'**/{name}'
    suffixes = p.suffixes
    if len(suffixes) >= 2 and suffixes[-2] != '.d':
        role = suffixes[-2].lstrip('.')
        if re.fullmatch(r'[A-Za-z]+(?:-[A-Za-z]+)*', role) and len(role) >= 3:
            return f'*{suffixes[-2]}{suffixes[-1]}'
    ext = p.suffix
    stem = p.stem
    if not ext or not stem:
        return None
    lower = stem.lower()
    for prefix in ('test_', 'spec_'):
        if lower.startswith(prefix) and len(stem) > len(prefix):
            return f'{prefix}*{ext}'
    if stem.startswith('use') and len(stem) > 3 and stem[3].isupper():
        return f'use*{ext}'
    for sep in ('_', '-'):
        if sep in stem:
            tail = stem.rsplit(sep, 1)[-1]
            if tail.isalpha() and len(tail) >= 3:
                return f'*{sep}{tail}{ext}'
    camel_tail = _LEADING_CAMEL.sub('', stem)
    words = _CAMEL_WORD.findall(camel_tail if camel_tail != stem else stem)
    if len(words) >= 2 or (camel_tail != stem and len(words) >= 1):
        tail = words[-1]
        if tail.isalpha() and len(tail) >= 3:
            return f'*{tail}{ext}'
    return None


def _text(*values):
    if not all(isinstance(value, str) and value.strip() for value in values):
        raise ValueError("Supply nonempty identifiers and evidence.")


class Coverage:
    """One coordinator owns the ledger. Reviewers judge the actual evidence."""

    def __init__(self):
        self._items = {}
        self._source = None
        self._docs = None
        self._findings = {}
        self._decisions = {}
        self._scanned = set()

    def _flag(self, location, text):
        if self._findings.get(location) != text:
            self._findings[location] = text
            self._decisions.pop(location, None)

    def inventory(self, root, rules, *, per_file=False):
        """Add candidates from relative file globs and line patterns, independently of owner keys."""
        root = Path(root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError(f"Expected a directory: {root}")
        if self._source not in (None, root):
            raise ValueError("Start a new ledger for a different source snapshot.")
        for pattern, expression in rules.items():
            if '..' in Path(pattern).parts:
                raise ValueError("Keep inventory globs inside the pinned source.")
            match = re.compile(expression)
            for path in sorted(root.glob(pattern)):
                if not path.is_file() or not path.resolve().is_relative_to(root):
                    continue
                name = path.relative_to(root).as_posix()
                self._scanned.add(name)
                raw_head = path.read_bytes()[:8192]
                if b'\x00' in raw_head:
                    self._flag(f'source:{name}', 'Binary file')
                    continue
                matches = []
                with path.open(encoding='utf-8-sig', errors='replace') as lines:
                    for number, line in enumerate(lines, 1):
                        if match.search(line):
                            matches.append((number, line.strip()))
                if matches:
                    if self._findings.get(f'source:{name}') == 'Inspect file: no pattern match':
                        self._findings.pop(f'source:{name}', None)
                        self._decisions.pop(f'source:{name}', None)
                    if per_file:
                        first_num, first_txt = matches[0]
                        if len(matches) == 1:
                            self._flag(f'source:{name}:{first_num}', first_txt)
                        else:
                            sample = ','.join(f'L{n}' for n, _ in matches[:4])
                            if len(matches) > 4:
                                sample += ',...'
                            self._flag(f'source:{name}:{first_num}', f'[{len(matches)} matches @ {sample}] {first_txt}')
                    else:
                        for number, txt in matches:
                            self._flag(f'source:{name}:{number}', txt)
                else:
                    self._flag(f'source:{name}', 'Inspect file: no pattern match')
        self._source = root

    def scan_map(self, root):
        """Surface possible gaps for review, including limitations that may be legitimate."""
        root = Path(root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError(f"Expected a directory: {root}")
        if self._docs not in (None, root):
            raise ValueError("Use one working map throughout the run.")
        self._docs = root
        self._refresh()

    def _refresh(self):
        page_anchors = {}
        active_map = {}
        if self._docs:
            for path in self._docs.rglob('*.md'):
                if '.ops' in path.relative_to(self._docs).parts:
                    continue
                if not path.is_file() or not path.resolve().is_relative_to(self._docs):
                    continue
                name = path.relative_to(self._docs).as_posix()
                content = path.read_text(encoding='utf-8-sig')
                page_anchors[name] = _heading_anchors(content)
                fence = None
                for number, line in enumerate(content.splitlines(), 1):
                    fence_match = _FENCE.match(line)
                    if fence_match:
                        marker = fence_match.group(1)
                        rest = line[fence_match.end():].strip()
                        if fence is None:
                            fence = (marker[0], len(marker))
                        elif fence[0] == marker[0] and len(marker) >= fence[1] and not rest:
                            fence = None
                        continue
                    if fence is not None:
                        continue
                    plain_line = _INLINE_CODE.sub('', line)
                    if _GAP.search(plain_line) or _TEST_COUNT_SUMMARY.search(line):
                        active_map[f'map:{name}:{number}'] = line.strip()
            for loc in [k for k in self._findings if k.startswith('map:') and k not in active_map]:
                self._findings.pop(loc, None)
                self._decisions.pop(loc, None)
            for loc, text in active_map.items():
                self._flag(loc, text)
            for key, item in self._items.items():
                if 'claim' not in item:
                    continue
                page, _, section = item['claim'][1].partition('#')
                if page not in page_anchors:
                    self.reopen(key, 'Restore missing owning page ' + item['claim'][1])
                elif section and section not in page_anchors[page]:
                    self.reopen(key, 'Restore missing section anchor ' + item['claim'][1])
        if self._source:
            self._audit_source_tree()

    def _audit_source_tree(self):
        import os

        source_files = []
        scanned_exts = {Path(p).suffix.lower() for p in self._scanned if Path(p).suffix}
        docs_rel = None
        same_root = self._docs == self._source
        if self._docs and self._docs.is_relative_to(self._source) and not same_root:
            docs_rel = self._docs.relative_to(self._source).as_posix()

        for dirpath, dirnames, filenames in os.walk(self._source):
            rel_dir = Path(dirpath).relative_to(self._source).as_posix()
            kept_dirs = []
            has_csproj = any(f.endswith(('.csproj', '.fsproj', '.vbproj', '.sln')) for f in filenames)
            for d in sorted(dirnames):
                if d in _IGNORED_DIRS or (d.startswith('.') and d != '.github'):
                    continue
                if d == 'bin' and (has_csproj or (Path(dirpath) / 'bin' / 'Debug').is_dir() or (Path(dirpath) / 'bin' / 'Release').is_dir()):
                    continue
                if Path(dirpath).name == 'bin' and d in _DOTNET_BIN_SUBDIRS:
                    continue
                child_rel = d if rel_dir == '.' else f'{rel_dir}/{d}'
                if docs_rel and (child_rel == docs_rel or child_rel.startswith(docs_rel + '/')):
                    continue
                kept_dirs.append(d)
            dirnames[:] = kept_dirs
            for fname in sorted(filenames):
                if fname in _IGNORED_NAMES or (fname.startswith('.') and not rel_dir.startswith('.github')):
                    continue
                if fname.lower().endswith(_IGNORED_SUFFIXES):
                    continue
                if same_root and (fname == '.graph.json' or fname.endswith('.md')):
                    continue
                if Path(fname).suffix.lower() in _IGNORED_EXTS:
                    continue
                fpath = Path(dirpath) / fname
                if not fpath.is_file() or not fpath.resolve().is_relative_to(self._source):
                    continue
                rel = fname if rel_dir == '.' else f'{rel_dir}/{fname}'
                source_files.append(rel)

        active = {}
        name_dirs = {}
        for rel in source_files:
            name_dirs.setdefault(Path(rel).name, set()).add(Path(rel).parent.as_posix())
        multi_dir_names = {name for name, dirs in name_dirs.items() if len(dirs) >= 2}

        families = {}
        ext_files = {}
        build_files = {}
        for rel in source_files:
            fam = _name_family(rel, multi_dir_names)
            if fam:
                families.setdefault(fam, []).append(rel)
            ext = Path(rel).suffix.lower()
            if ext:
                ext_files.setdefault(ext, []).append(rel)
            elif Path(rel).name in _BUILD_NAMES:
                build_files.setdefault(Path(rel).name, []).append(rel)

        for fam, files in sorted(families.items()):
            unscanned = [f for f in files if f not in self._scanned]
            if not unscanned:
                continue
            matched = len(files) - len(unscanned)
            dirs = {Path(f).parent.as_posix() for f in files}
            if matched >= 1 or (len(files) >= 3 and len(dirs) >= 2) or len(files) >= 5 or fam.startswith('**/'):
                active[f'inventory:family:{fam}'] = (
                    f'Unscanned {fam} files ({len(unscanned)}/{len(files)}): e.g. {unscanned[0]}'
                )

        if self._scanned:
            for ext, files in sorted(ext_files.items()):
                if ext not in scanned_exts:
                    active[f'inventory:ext:*{ext}'] = (
                        f'Unscanned *{ext} files ({len(files)}): e.g. {files[0]}'
                    )
            for bname, files in sorted(build_files.items()):
                if any(f not in self._scanned for f in files):
                    active[f'inventory:build:{bname}'] = (
                        f'Unscanned build file {bname} ({len(files)}): e.g. {files[0]}'
                    )

        scanned_dirs = {'.'} if self._scanned else set()
        for rel in self._scanned:
            cur = Path(rel).parent
            while True:
                scanned_dirs.add(cur.as_posix())
                if cur.as_posix() == '.':
                    break
                cur = cur.parent

        if not self._scanned and source_files:
            active['inventory:dir:.'] = f'No source files scanned ({len(source_files)} files in tree)'
        elif self._scanned:
            dir_files = {}
            for rel in source_files:
                if rel in self._scanned:
                    continue
                cur = Path(rel).parent
                while True:
                    dstr = cur.as_posix()
                    dir_files.setdefault(dstr, []).append(rel)
                    if dstr == '.':
                        break
                    cur = cur.parent
            flagged_roots = []
            for dstr in sorted(dir_files):
                if dstr == '.' or dstr in scanned_dirs:
                    continue
                if any(dstr.startswith(r + '/') for r in flagged_roots):
                    continue
                parent = Path(dstr).parent.as_posix()
                if parent not in scanned_dirs:
                    continue
                sub_files = dir_files[dstr]
                flagged_roots.append(dstr)
                active[f'inventory:dir:{dstr}'] = (
                    f'Unscanned directory {dstr} ({len(sub_files)} files): e.g. {sub_files[0]}'
                )

        for loc in [k for k in self._findings if k.startswith('inventory:') and k not in active]:
            self._findings.pop(loc, None)
            self._decisions.pop(loc, None)
        for loc, text in active.items():
            self._flag(loc, text)

    def candidates(self):
        """Unmatched findings survive edits until explicitly assigned or explained."""
        self._refresh()
        return {k: v for k, v in self._findings.items() if k not in self._decisions}

    def assign(self, location, key, owner):
        """Link a candidate to a behavior. A map omission needs a fresh answer."""
        if location.startswith('inventory:'):
            raise ValueError("Expand inventory(root, rules) to scan or dismiss() out-of-scope inventory leads.")
        text = self._findings[location]
        if location.startswith('source:'):
            self.discover('source', key, owner, location[len('source:'):])
            self._items[key]['linked'] = True
        else:
            if self._items[key]['owner'] != owner:
                raise ValueError("Return the question to the owning investigator.")
            self.reopen(key, f'{location} {text}')
        self._decisions[location] = ('assigned', key)

    def dismiss(self, location, reason):
        """Record why a candidate adds no material obligation in this scope."""
        _text(reason)
        if location not in self._findings or location in self._decisions:
            raise ValueError("Expected an outstanding candidate.")
        self._decisions[location] = ('dismissed', reason)

    def assign_many(self, locations, key, owner):
        """Link multiple candidates to one capability key."""
        for location in locations:
            self.assign(location, key, owner)

    def dismiss_many(self, locations, reason):
        """Dismiss multiple out-of-scope or non-behavioral candidates with one reason."""
        _text(reason)
        for location in locations:
            self.dismiss(location, reason)

    def ingest_map(self, docs=None, *, strict=True):
        """Sync mapper-routing evidence into owner inventory and open claims for independent verify()."""
        if docs is not None:
            self.scan_map(docs)
        if not self._docs:
            raise ValueError("Run scan_map(docs) before ingest_map().")
        if strict:
            errors = validate_map(self._docs, self._source)
            if errors:
                raise ValueError("Fix map validation errors before ingest_map(): " + errors[0])
        self._refresh()
        for path in sorted(self._docs.rglob('*.md')):
            if '.ops' in path.relative_to(self._docs).parts:
                continue
            if not path.is_file() or not path.resolve().is_relative_to(self._docs):
                continue
            rel = path.relative_to(self._docs).as_posix()
            text = path.read_text(encoding='utf-8-sig')
            blocks = _ROUTING_BLOCK.findall(text)
            if not blocks:
                continue
            try:
                data = json.loads(blocks[0])
            except json.JSONDecodeError:
                if strict:
                    raise
                continue
            if not isinstance(data, dict) or not isinstance(data.get('id'), str) or not data['id'].strip():
                continue
            page_id = data['id']
            existing = self._items.get(page_id)
            owner = existing['owner'] if existing else (page_id.partition(':')[0] or page_id)
            anchor = _first_heading_anchor(text)
            if not anchor:
                continue
            sources = data.get('sources', [])
            if not isinstance(sources, list) or not sources:
                continue
            ev_parts = []
            cited_locators = set()
            for s in sources:
                if not isinstance(s, dict) or not s.get('path') or not s.get('locator'):
                    continue
                self.discover('owner', page_id, owner, f"{s['path']}:{s['locator']}")
                ev_parts.append(f"{s['path']}:{s['locator']}")
                cited_locators.add((s['path'], s['locator']))
            if not ev_parts:
                continue
            source_paths = {p for p, _ in cited_locators}
            by_file = {}
            for loc in list(self._findings):
                if loc.startswith('source:') and loc not in self._decisions:
                    rest = loc[len('source:'):]
                    head, sep, tail = rest.rpartition(':')
                    fpath = head if sep and tail.isdigit() else rest
                    by_file.setdefault(fpath, []).append(loc)
            for fpath, locs in by_file.items():
                if fpath not in source_paths:
                    continue
                if len(locs) == 1 and not self._findings[locs[0]].startswith('['):
                    self.assign(locs[0], page_id, owner)
                    continue
                for loc in locs:
                    line_txt = self._findings[loc]
                    rest = loc[len('source:'):]
                    head, sep, tail = rest.rpartition(':')
                    line_no = int(tail) if sep and tail.isdigit() else None
                    matched = False
                    for p, loc_str in cited_locators:
                        if p != fpath:
                            continue
                        loc_s = loc_str.strip()
                        l_match = re.fullmatch(r'#?L?(\d+)(?:-L?(\d+))?', loc_s)
                        if l_match and line_no is not None:
                            s_l = int(l_match.group(1))
                            e_l = int(l_match.group(2) or s_l)
                            if s_l <= line_no <= e_l:
                                matched = True
                                break
                        else:
                            leaf = _locator_leaf(loc_s)
                            if loc_s in line_txt or (leaf and re.search(rf'\b{re.escape(leaf)}\b', line_txt)):
                                matched = True
                                break
                    if matched:
                        self.assign(loc, page_id, owner)
            if (rel.startswith('patterns/') or page_id.startswith('patterns:')) and (source_paths & self._scanned):
                for p, loc_str in sorted(cited_locators):
                    if p in self._scanned:
                        self.discover('source', page_id, owner, f'{p}:{loc_str}')
                        self._items[page_id]['linked'] = True
            claim_anchor = f'{rel}#{anchor}'
            claim_ev = '; '.join(ev_parts)
            item = self._items.get(page_id, {})
            if item.get('claim') and item['claim'][1:] == (claim_anchor, claim_ev) and not item.get('next'):
                continue
            self.submit(page_id, 'explained', claim_anchor, claim_ev)

    def discover(self, origin, key, owner, location):
        """Merge owner and independent source findings by behavior, not file."""
        _text(key, owner, location)
        if origin not in ('owner', 'source'):
            raise ValueError("Expected owner or source inventory.")
        item = self._items.setdefault(key, {'owner': owner, 'inventory': {}})
        if item['owner'] != owner:
            raise ValueError("Resolve the ownership conflict before merging findings.")
        locations = item['inventory'].setdefault(origin, set())
        if location not in locations:
            locations.add(location)
            item.pop('review', None)

    def submit(self, key, kind, anchor, evidence):
        _text(anchor, evidence)
        page, _, section = anchor.partition('#')
        if kind not in ('explained', 'shared', 'boundary') or not page.strip() or not section.strip():
            raise ValueError("Supply a supported disposition and a page#section.")
        item = self._items[key]
        item['claim'] = (kind, anchor, evidence)
        item.pop('next', None)
        item.pop('review', None)

    def verify(self, key, reviewer, finding):
        _text(reviewer, finding)
        item = self._items[key]
        if len(item['inventory']) != 2:
            raise ValueError("Match the owner and independent source inventories first.")
        if self._source and not item.get('linked'):
            raise ValueError("Link a scanned source candidate before verification.")
        if reviewer.strip() == item['owner'].strip() or 'claim' not in item:
            raise ValueError("An independent reviewer must check a current claim.")
        item['review'] = (reviewer, finding)

    def reopen(self, key, question):
        _text(question)
        item = self._items[key]
        item.pop('claim', None)
        item.pop('review', None)
        item.setdefault('next', {})[question] = None

    def pending(self):
        """Return outstanding assignments without exposing mutable ledger state."""
        self._refresh()
        return {key: (item['owner'], '\n'.join(item.get('next', ())) or self._next(item),
                      sorted(set.union(*item['inventory'].values())))
                for key, item in self._items.items()
                if len(item['inventory']) < 2 or 'review' not in item
                or (self._source and not item.get('linked'))}

    def _next(self, item):
        for origin in ('owner', 'source'):
            if origin not in item['inventory']:
                return 'Reconcile ' + origin + ' inventory'
        if self._source and not item.get('linked'):
            return 'Match a scanned source candidate'
        if 'claim' in item:
            return 'Verify ' + item['claim'][1]
        return 'Inspect and document'

    def status(self, *, reader, limit=None):
        """A limit permits a partial result only. Reader success must be explicit."""
        if (self._source and self._docs and self._items and not self.candidates()
                and not self.pending() and reader is True):
            return 'complete'
        if limit is None:
            return 'continue'
        _text(limit)
        return 'partial'

    def save(self, path):
        """Persist temporary ledger state outside the pinned source and working map."""
        raw = Path(path)
        for candidate in (raw.absolute(), raw.parent.resolve() / raw.name, raw.resolve()):
            for root in (self._source, self._docs):
                if root and candidate.is_relative_to(root):
                    raise ValueError("Keep temporary ledger outside the source and map.")
        target = raw.resolve()
        items = {}
        for key, item in self._items.items():
            entry = {
                'owner': item['owner'],
                'inventory': {k: sorted(v) for k, v in item['inventory'].items()},
            }
            if item.get('linked'):
                entry['linked'] = True
            if 'claim' in item:
                entry['claim'] = list(item['claim'])
            if 'review' in item:
                entry['review'] = list(item['review'])
            if 'next' in item:
                entry['next'] = list(item['next'])
            items[key] = entry
        payload = {
            'source': str(self._source) if self._source else None,
            'docs': str(self._docs) if self._docs else None,
            'findings': self._findings,
            'decisions': {k: list(v) for k, v in self._decisions.items()},
            'scanned': sorted(self._scanned),
            'items': items,
        }
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(payload, indent=2), encoding='utf-8')

    @classmethod
    def load(cls, path):
        """Restore a temporary ledger saved by save()."""
        raw = Path(path)
        payload = json.loads(raw.read_text(encoding='utf-8'))
        if not isinstance(payload, dict):
            raise ValueError("Invalid ledger payload.")
        ledger = cls()
        for attr, key in (('_source', 'source'), ('_docs', 'docs')):
            val = payload.get(key)
            if val is not None:
                if not isinstance(val, str) or not val.strip():
                    raise ValueError(f"Invalid {key} path in ledger.")
                resolved = Path(val).resolve(strict=True)
                if not resolved.is_dir():
                    raise ValueError(f"Ledger {key} is not a directory.")
                setattr(ledger, attr, resolved)
        for check_path in (raw.absolute(), raw.parent.resolve() / raw.name, raw.resolve()):
            for root in (ledger._source, ledger._docs):
                if root and check_path.is_relative_to(root):
                    raise ValueError("Keep temporary ledger outside the source and map.")
        findings = payload.get('findings', {})
        decisions = payload.get('decisions', {})
        items = payload.get('items', {})
        if not isinstance(findings, dict) or not isinstance(decisions, dict) or not isinstance(items, dict):
            raise ValueError("Invalid ledger collections.")
        ledger._findings = {str(k): str(v) for k, v in findings.items()}
        scanned = payload.get('scanned', [])
        if not isinstance(scanned, list) or any(not isinstance(s, str) or not s.strip() for s in scanned):
            raise ValueError("Invalid ledger scanned list.")
        ledger._scanned = set(scanned)
        for k, v in decisions.items():
            if not isinstance(v, list) or len(v) != 2 or not all(isinstance(x, str) for x in v):
                raise ValueError("Invalid ledger decision entry.")
            ledger._decisions[k] = tuple(v)
        for key, item in items.items():
            if not isinstance(item, dict) or not isinstance(item.get('owner'), str):
                raise ValueError("Invalid ledger item.")
            inv = item.get('inventory')
            if not isinstance(inv, dict) or any(
                k not in ('owner', 'source') or not isinstance(v, list)
                or any(not isinstance(loc, str) or not loc.strip() for loc in v)
                for k, v in inv.items()
            ):
                raise ValueError("Invalid ledger inventory.")
            restored = {
                'owner': item['owner'],
                'inventory': {k: set(v) for k, v in inv.items()},
            }
            if item.get('linked'):
                restored['linked'] = True
            if 'claim' in item:
                claim = item['claim']
                c_page, _, c_sec = claim[1].partition('#')
                if (not isinstance(claim, list) or len(claim) != 3
                        or claim[0] not in ('explained', 'shared', 'boundary')
                        or not all(isinstance(x, str) and x.strip() for x in claim)
                        or not c_page.strip() or not c_sec.strip()):
                    raise ValueError("Invalid ledger claim.")
                restored['claim'] = tuple(claim)
            if 'review' in item:
                review = item['review']
                if (not isinstance(review, list) or len(review) != 2
                        or not all(isinstance(x, str) and x.strip() for x in review)
                        or review[0].strip() == item['owner'].strip()
                        or 'claim' not in restored or len(restored['inventory']) != 2):
                    raise ValueError("Invalid ledger review.")
                restored['review'] = tuple(review)
            if 'next' in item:
                nxt = item['next']
                if not isinstance(nxt, list) or any(not isinstance(x, str) for x in nxt):
                    raise ValueError("Invalid ledger next queue.")
                restored['next'] = dict.fromkeys(nxt)
            ledger._items[key] = restored
        return ledger


def _is_clean_rel(rel_path):
    if not isinstance(rel_path, str) or not rel_path.strip() or '\\' in rel_path:
        return False
    p = Path(rel_path)
    return not p.is_absolute() and '..' not in p.parts


def _locator_leaf(loc):
    head = loc.split('(', 1)[0] if not loc.startswith('(') else loc
    parts = [p for p in re.split(r'::|->|[.)\s:#/]+|\(\*', head) if p]
    return parts[-1] if parts else ''


def _resolve_in(root, rel_path):
    if not _is_clean_rel(rel_path):
        return None
    candidate = (root / rel_path).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


_PATTERN_FILES = {
    'code-patterns.md', 'feature-wiring.md', 'testing-patterns.md',
    'data-and-migrations.md', 'anti-patterns.md',
}


def _has_do_not_copy_table(text):
    in_traps = False
    table_rows = 0
    for raw in text.splitlines():
        s = raw.strip()
        if re.match(r'^##\s+Do-Not-Copy\s+Traps\b', s, re.IGNORECASE):
            in_traps = True
            table_rows = 0
            continue
        if in_traps and re.match(r'^##\s+', s):
            break
        if not in_traps or not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if all(re.fullmatch(r':?-{2,}:?', c.replace(' ', '')) for c in cells if c):
            continue
        if len(cells) >= 2 and any(cells):
            table_rows += 1
    return table_rows >= 2


def _check_pattern_code_blocks(rel, text, src_paths):
    errors = []
    section_has_cite = False
    fence = None
    block_lines = 0
    block_start = 0
    block_lang = ''
    for idx, line in enumerate(text.splitlines(), 1):
        fm = _FENCE.match(line)
        if fm:
            marker = fm.group(1)
            rest = line[fm.end():].strip()
            if fence is None:
                fence = (marker[0], len(marker))
                block_lines = 0
                block_start = idx
                block_lang = rest
            elif fence[0] == marker[0] and len(marker) >= fence[1] and not rest:
                if block_lang != 'mapper-routing':
                    if block_lines > 45:
                        errors.append(f'{rel}:{block_start}: code block exceeds 45 lines ({block_lines})')
                    if not section_has_cite:
                        errors.append(f'{rel}:{block_start}: code block in section without #L citation or source path')
                fence = None
            continue
        if fence is not None:
            block_lines += 1
            continue
        if _HEADING.match(line):
            section_has_cite = False
        if re.search(r'#L\d+', line) or any(sp in line for sp in src_paths):
            section_has_cite = True
    return errors


_SYMBOL_BULLET_RE = re.compile(r'(?:\(L\d+\)|\]\([^)]*#L\d+\)|:\s*L\d+\s+`?expect\()')
_SECTION_SIGN_RE = re.compile(r'§[^§\n]+§')


def _check_page_synthesis(rel, prose, is_test_only_page, non_test_source_count=0):
    errors = []
    if _SECTION_SIGN_RE.search(prose):
        errors.append(f'{rel}: invalid §...§ delimiter; use standard Markdown backticks (`code`)')

    lines = prose.splitlines()
    in_fence = False
    fenced_lines = 0
    non_empty_lines = 0
    prose_lines = 0
    symbol_bullets = 0
    for raw in lines:
        s = raw.strip()
        if s.startswith('```'):
            in_fence = not in_fence
            continue
        if s:
            non_empty_lines += 1
        if in_fence:
            if s:
                fenced_lines += 1
            continue
        if not s or s.startswith('#') or s.startswith('|') or s.startswith('<'):
            continue
        if re.match(r'^(?:[-*+]|\d+\.)\s+', s):
            if _SYMBOL_BULLET_RE.search(s):
                symbol_bullets += 1
            continue
        if re.match(r'^See the \[test specifications\]', s, re.IGNORECASE):
            continue
        prose_lines += 1

    if is_test_only_page:
        raw_details = len(re.findall(r'<details>[\s\S]*?(?:\bit\(|\btest\(|def test_|\[(?:Fact|Theory)\])', prose))
        if len(lines) > 250 and ((fenced_lines / max(1, non_empty_lines)) > 0.40 or raw_details >= 5):
            errors.append(
                f'{rel}: verbatim test-code dump detected ({len(lines)} lines, {fenced_lines} fenced); '
                'synthesize rules, setup, assertions, and boundary gaps instead of pasting raw test blocks'
            )
    elif rel.startswith('domains/'):
        if non_test_source_count > 6:
            errors.append(
                f'{rel}: {non_test_source_count} non-test sources exceed per-page cap (6); '
                'split catch-all page into cohesive capability pages so each file gets behavioral prose'
            )
        if symbol_bullets >= 1 and prose_lines < max(3, symbol_bullets // 2):
            errors.append(
                f'{rel}: symbol-index stub ({symbol_bullets} symbol bullets vs {prose_lines} prose lines); '
                'explain rules, guards, error codes, and caller/callee effects in prose'
            )
    return errors


def validate_map(docs_root, source_root=None, *, require_patterns=False, facts_path=None):
    """Validate mapper-routing blocks, .graph.json structure, and #section anchors."""
    docs = Path(docs_root).resolve(strict=True)
    if not docs.is_dir():
        raise ValueError(f'Not a directory: {docs_root}')
    source = Path(source_root).resolve(strict=True) if source_root is not None else None
    if source is not None and not source.is_dir():
        raise ValueError(f'Not a directory: {source_root}')
    errors = []
    page_anchors = {}
    page_texts = {}
    page_source_paths = {}
    routing_pages = {}
    routing_meta = {}
    pages_with_test_sources = {}
    pending_related = []

    for path in sorted(docs.rglob('*.md')):
        if '.ops' in path.relative_to(docs).parts:
            continue
        if not path.is_file() or not path.resolve().is_relative_to(docs):
            continue
        rel = path.relative_to(docs).as_posix()
        text = path.read_text(encoding='utf-8-sig')
        page_texts[rel] = text
        page_anchors[rel] = _heading_anchors(text)
        blocks = _ROUTING_BLOCK.findall(text)
        if len(blocks) > 1:
            errors.append(f'{rel}: multiple mapper-routing blocks')
        if not blocks:
            continue
        try:
            data = json.loads(blocks[0])
        except json.JSONDecodeError as exc:
            errors.append(f'{rel}: invalid mapper-routing JSON ({exc.msg})')
            continue
        if not isinstance(data, dict):
            errors.append(f'{rel}: mapper-routing must be a JSON object')
            continue
        page_id = data.get('id')
        if not isinstance(page_id, str) or not page_id.strip():
            errors.append(f'{rel}: mapper-routing missing id')
        elif page_id in routing_pages:
            errors.append(f'{rel}: duplicate mapper-routing id {page_id}')
        else:
            routing_pages[page_id] = rel
            routing_meta[page_id] = data
        aliases = data.get('aliases', [])
        if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
            errors.append(f'{rel}: aliases must be a list of nonempty strings')
        prose = _ROUTING_BLOCK.sub('', text)
        sources = data.get('sources', [])
        src_list = sources if isinstance(sources, list) else []
        non_test_sources = [
            e.get('path') for e in src_list
            if isinstance(e, dict) and e.get('role') != 'test' and _is_clean_rel(e.get('path'))
        ]
        is_test_only_page = (
            rel.endswith('-tests.md')
            or rel.endswith('/tests.md')
            or (bool(src_list) and all(isinstance(e, dict) and e.get('role') == 'test' for e in src_list))
        )
        errors.extend(_check_page_synthesis(rel, prose, is_test_only_page, len(set(non_test_sources))))
        if not isinstance(sources, list):
            errors.append(f'{rel}: sources must be a list')
        else:
            for entry in sources:
                if not isinstance(entry, dict):
                    errors.append(f'{rel}: source entry must be an object')
                    continue
                if entry.get('role') not in _ROLES:
                    errors.append(f'{rel}: invalid source role {entry.get("role")!r}')
                src_path = entry.get('path')
                locator = entry.get('locator')
                if not isinstance(locator, str) or not locator.strip():
                    errors.append(f'{rel}: source entry missing locator')
                if not _is_clean_rel(src_path):
                    errors.append(f'{rel}: invalid source path {src_path!r}')
                else:
                    page_source_paths.setdefault(rel, set()).add(src_path)
                    if entry.get('role') == 'test':
                        pages_with_test_sources.setdefault(rel, []).append(src_path)
                    if src_path not in prose:
                        errors.append(f'{rel}: source path {src_path} not cited in page prose')
                    if source is not None:
                        resolved_src = _resolve_in(source, src_path)
                        if resolved_src is None:
                            errors.append(f'{rel}: missing source path {src_path}')
                        elif isinstance(locator, str) and locator.strip():
                            loc = locator.strip()
                            src_text = resolved_src.read_text(encoding='utf-8-sig', errors='replace')
                            line_match = re.fullmatch(r'#?L?(\d+)(?:-L?(\d+))?', loc)
                            if line_match:
                                max_line = len(src_text.splitlines()) or 1
                                start_l = int(line_match.group(1))
                                end_l = int(line_match.group(2) or start_l)
                                if start_l < 1 or end_l < start_l or end_l > max_line:
                                    errors.append(f'{rel}: locator {loc!r} out of range for {src_path}')
                            else:
                                leaf = _locator_leaf(loc)
                                if loc not in src_text and (not leaf or leaf not in src_text):
                                    errors.append(f'{rel}: locator {loc!r} not found in {src_path}')
        related = data.get('related', [])
        if not isinstance(related, list):
            errors.append(f'{rel}: related must be a list')
        else:
            for rel_entry in related:
                if not isinstance(rel_entry, dict):
                    errors.append(f'{rel}: related entry must be an object')
                    continue
                target = rel_entry.get('target')
                cond = rel_entry.get('when') if 'when' in rel_entry else rel_entry.get('condition')
                if not isinstance(target, str) or not target.strip() or not isinstance(cond, str) or not cond.strip():
                    errors.append(f'{rel}: related entry requires target and when')
                else:
                    pending_related.append((rel, target))

    graph_path = docs / '.graph.json'
    node_ids = set()
    node_paths = {}
    node_pages = {}
    verified_pages = set()
    verified_targets = set()
    semantic_pages = set()
    if not graph_path.is_file():
        errors.append('.graph.json: missing file')
    else:
        try:
            graph = json.loads(graph_path.read_text(encoding='utf-8-sig'))
        except json.JSONDecodeError as exc:
            errors.append(f'.graph.json: invalid JSON ({exc.msg})')
            graph = None
        if graph is not None and not isinstance(graph, dict):
            errors.append('.graph.json: root must be a JSON object')
            graph = None
        if graph is not None:
            nodes = graph.get('nodes', [])
            if not isinstance(nodes, list):
                errors.append('.graph.json: nodes must be an array')
                nodes = []
            for node in nodes:
                if not isinstance(node, dict):
                    errors.append('.graph.json: node must be an object')
                    continue
                nid = node.get('id')
                npath = node.get('path', '')
                if not isinstance(nid, str) or not nid.strip():
                    errors.append('.graph.json: node missing id')
                    continue
                if nid in node_ids:
                    errors.append(f'.graph.json: duplicate node id {nid}')
                node_ids.add(nid)
                if not isinstance(npath, str) or not npath.strip():
                    errors.append(f'.graph.json: node {nid} missing path')
                    continue
                node_paths[nid] = npath
                page_part, _, anchor = npath.partition('#')
                node_pages[nid] = page_part
                resolved = _resolve_in(docs, page_part) or (source and _resolve_in(source, page_part))
                if resolved is None:
                    errors.append(f'.graph.json: node {nid} path not found: {npath}')
                elif anchor:
                    anchors = page_anchors.get(page_part)
                    if anchors is None:
                        anchors = _heading_anchors(resolved.read_text(encoding='utf-8-sig', errors='replace'))
                    if anchor not in anchors:
                        errors.append(f'.graph.json: node {nid} missing anchor #{anchor}')
            edges = graph.get('edges', [])
            cross_domain_edges = []
            if not isinstance(edges, list):
                errors.append('.graph.json: edges must be an array')
                edges = []
            for edge in edges:
                if not isinstance(edge, dict):
                    errors.append('.graph.json: edge must be an object')
                    continue
                src_id = edge.get('source')
                tgt_id = edge.get('target')
                rel_kind = edge.get('relation')
                if src_id not in node_ids or tgt_id not in node_ids:
                    errors.append(f'.graph.json: edge endpoint missing ({src_id} -> {tgt_id})')
                if rel_kind not in _RELATIONS:
                    errors.append(f'.graph.json: invalid edge relation {rel_kind!r}')
                elif rel_kind != 'references':
                    if src_id in node_pages:
                        semantic_pages.add(node_pages[src_id])
                    if tgt_id in node_pages:
                        semantic_pages.add(node_pages[tgt_id])
                    cross_domain_edges.append((src_id, tgt_id))
                if rel_kind == 'verified_by':
                    cond = edge.get('condition') if 'condition' in edge else edge.get('when')
                    if not isinstance(cond, str) or not cond.strip():
                        errors.append(f'.graph.json: verified_by edge ({src_id} -> {tgt_id}) requires condition')
                    if src_id in node_paths and tgt_id in node_paths and node_paths[src_id] == node_paths[tgt_id]:
                        errors.append(f'.graph.json: verified_by edge ({src_id} -> {tgt_id}) cannot target identical path#anchor')
                    if src_id in node_pages:
                        verified_pages.add(node_pages[src_id])
                    if tgt_id in node_pages:
                        verified_pages.add(node_pages[tgt_id])
                        verified_targets.add(node_pages[tgt_id])
            if 'documents' in graph:
                docs_list = graph['documents']
                if not isinstance(docs_list, list):
                    errors.append('.graph.json: documents must be an array')
                else:
                    doc_ids = []
                    for doc in docs_list:
                        if not isinstance(doc, dict):
                            errors.append('.graph.json: document entry must be an object')
                            continue
                        did = doc.get('id')
                        dpath = doc.get('path')
                        dtitle = doc.get('title')
                        if not isinstance(did, str) or not did.strip():
                            errors.append('.graph.json: document missing id')
                            continue
                        if did in doc_ids:
                            errors.append(f'.graph.json: duplicate document id {did!r}')
                        doc_ids.append(did)
                        if not isinstance(dtitle, str) or not dtitle.strip():
                            errors.append(f'.graph.json: document {did!r} missing title')
                        if did not in routing_pages:
                            errors.append(f'.graph.json: document {did!r} has no mapper-routing page')
                        elif routing_pages[did] != dpath:
                            errors.append(f'.graph.json: document {did!r} path {dpath!r} != {routing_pages[did]!r}')
                        aliases = doc.get('aliases', [])
                        if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
                            errors.append(f'.graph.json: document {did!r} aliases must be nonempty strings')
                        elif aliases != sorted(aliases):
                            errors.append(f'.graph.json: document {did!r} aliases not sorted')
                        elif did in routing_meta and aliases != sorted(routing_meta[did].get('aliases', [])):
                            errors.append(f'.graph.json: document {did!r} aliases do not match mapper-routing')
                        rel_list = doc.get('related', [])
                        if not isinstance(rel_list, list) or any(not isinstance(r, dict) for r in rel_list):
                            errors.append(f'.graph.json: document {did!r} related must be objects')
                        else:
                            rel_keys = []
                            bad_rel = False
                            for r in rel_list:
                                t = r.get('target')
                                c = r.get('when') if 'when' in r else r.get('condition')
                                if not isinstance(t, str) or not t.strip() or not isinstance(c, str) or not c.strip():
                                    errors.append(f'.graph.json: document {did!r} related entry requires nonempty target and when')
                                    bad_rel = True
                                    break
                                if t not in routing_pages:
                                    errors.append(f'.graph.json: document {did!r} related target {t!r} not found')
                                rel_keys.append((t, c))
                            if not bad_rel:
                                if rel_keys != sorted(rel_keys):
                                    errors.append(f'.graph.json: document {did!r} related entries not sorted')
                                elif did in routing_meta:
                                    page_rels = sorted(
                                        (r['target'], r.get('when') if 'when' in r else r.get('condition', ''))
                                        for r in routing_meta[did].get('related', [])
                                        if isinstance(r, dict) and isinstance(r.get('target'), str)
                                    )
                                    if rel_keys != page_rels:
                                        errors.append(f'.graph.json: document {did!r} related entries do not match mapper-routing')
                    if doc_ids != sorted(doc_ids):
                        errors.append('.graph.json: documents must be sorted by id')
                    for missing_id in sorted(set(routing_pages) - set(doc_ids)):
                        errors.append(f'.graph.json: documents missing mapper-routing page {missing_id!r}')
            elif routing_pages:
                errors.append('.graph.json: missing documents array for mapper-routing pages')

    for rel, target in pending_related:
        if target not in routing_pages:
            errors.append(f'{rel}: related target {target!r} not found')

    def _domain_of(rel_path):
        if not rel_path or not rel_path.startswith('domains/'):
            return None
        parts = rel_path.split('/')
        return parts[1] if len(parts) >= 3 and parts[1] else None

    page_related_targets = {
        pid: {
            r['target']
            for r in meta.get('related', [])
            if isinstance(r, dict) and isinstance(r.get('target'), str) and r.get('target')
        }
        for pid, meta in routing_meta.items()
    }
    for src_pid, src_rel in sorted(routing_pages.items()):
        d1 = _domain_of(src_rel)
        if not d1:
            continue
        for tgt_pid in sorted(page_related_targets.get(src_pid, set())):
            tgt_rel = routing_pages.get(tgt_pid)
            d2 = _domain_of(tgt_rel)
            if d2 and d2 != d1 and src_pid not in page_related_targets.get(tgt_pid, set()):
                errors.append(
                    f'{src_rel}: cross-domain related target {tgt_pid!r} lacks reciprocal related link on {tgt_rel}'
                )

    rel_to_page_id = {rel_p: pid for pid, rel_p in routing_pages.items()}
    if (docs / '.graph.json').is_file():
        for src_node, tgt_node in locals().get('cross_domain_edges', []):
            src_rel = node_pages.get(src_node)
            tgt_rel = node_pages.get(tgt_node)
            d1, d2 = _domain_of(src_rel), _domain_of(tgt_rel)
            if d1 and d2 and d1 != d2:
                src_pid, tgt_pid = rel_to_page_id.get(src_rel), rel_to_page_id.get(tgt_rel)
                if src_pid and tgt_pid:
                    if tgt_pid not in page_related_targets.get(src_pid, set()):
                        errors.append(
                            f'.graph.json: cross-domain edge ({src_node} -> {tgt_node}) missing related target {tgt_pid!r} on {src_rel}'
                        )
                    if src_pid not in page_related_targets.get(tgt_pid, set()):
                        errors.append(
                            f'.graph.json: cross-domain edge ({src_node} -> {tgt_node}) missing reciprocal related target {src_pid!r} on {tgt_rel}'
                        )

    for rel, test_paths in sorted(pages_with_test_sources.items()):
        if rel not in verified_pages and not any(tp in verified_targets for tp in test_paths):
            errors.append(f'{rel}: mapper-routing declares test sources without any verified_by edge in .graph.json')

    patterns_active = require_patterns or (docs / 'patterns').is_dir() or (docs / 'domains').is_dir()
    if patterns_active:
        if require_patterns or (docs / 'domains').is_dir():
            for req in ('patterns/code-patterns.md', 'patterns/feature-wiring.md', 'patterns/testing-patterns.md'):
                if req not in page_texts:
                    errors.append(f'{req}: missing required pattern page')
        pattern_pages = [r for r in sorted(page_texts) if r.startswith('patterns/')]
        for rel in pattern_pages:
            parts = rel.split('/')
            if len(parts) not in (2, 3) or parts[-1] not in _PATTERN_FILES:
                errors.append(f'{rel}: unexpected pattern filename (expected canonical 4-file set)')
            if 'do-not-copy-traps' not in page_anchors.get(rel, set()):
                errors.append(f'{rel}: missing required ## Do-Not-Copy Traps section')
            elif not _has_do_not_copy_table(page_texts[rel]):
                errors.append(
                    f'{rel}: ## Do-Not-Copy Traps requires a Markdown table '
                    '(Trap | Anti-Pattern | Safe Alternative | Evidence | Regex)'
                )
            errors.extend(_check_pattern_code_blocks(rel, page_texts[rel], page_source_paths.get(rel, set())))
            if rel not in semantic_pages:
                errors.append(f'{rel}: pattern page requires at least one non-references edge in .graph.json')
        if pattern_pages:
            for root_doc in ('.digest.md', 'README.md'):
                if root_doc in page_texts and 'patterns/' not in page_texts[root_doc]:
                    errors.append(f'{root_doc}: missing link to patterns/')

    if (docs / 'flows.md').is_file():
        flows_path = docs / 'flows.md'
        flows_text = flows_path.read_text(encoding='utf-8-sig')
        if flows_path.stat().st_size > 4096:
            errors.append(f'flows.md: exceeds 4096 B cap ({flows_path.stat().st_size} B)')
        if re.search(r'(?:^|[\s`(/])(?:src|server/src|client/src|libs)/[^\s)`]+(?:#L\d+)?', flows_text):
            errors.append('flows.md: Level -1 flows must link Level 0 docs/nodes, not source files (src/...#Lx-Ly)')
        parsed_flows = _parse_flows_table(flows_text)
        if not parsed_flows:
            errors.append('flows.md: requires a Markdown table with | Flow | Level 0 Hops | E2E / Integration Spec |')
        elif len(parsed_flows) > 15:
            errors.append(f'flows.md: {len(parsed_flows)} flows exceed cap (15)')
        else:
            known_node_ids = set(node_pages.keys())
            if (docs / '.graph.json').is_file():
                try:
                    g_obj = json.loads((docs / '.graph.json').read_text(encoding='utf-8-sig'))
                    for n in g_obj.get('nodes', []):
                        if isinstance(n, dict) and n.get('id'):
                            known_node_ids.add(n['id'])
                except json.JSONDecodeError:
                    pass
            for flow_name, hops, spec_ref in parsed_flows:
                if len(hops) < 2:
                    errors.append(f'flows.md: flow {flow_name!r} needs >= 2 Level 0 hops')
                    continue
                layers = set()
                for hop in hops:
                    resolved_id = _resolve_flow_ref(hop, known_node_ids, node_paths, routing_pages)
                    if not resolved_id:
                        errors.append(f'flows.md: flow {flow_name!r} unresolved Level 0 hop {hop!r}')
                        continue
                    rel_p = node_pages.get(resolved_id) or routing_pages.get(resolved_id, '')
                    layer = _domain_of(rel_p) or (resolved_id.split(':', 1)[0] if ':' in resolved_id else '')
                    if layer:
                        layers.add(layer)
                if len(layers) < 2:
                    errors.append(
                        f'flows.md: flow {flow_name!r} must span >= 2 distinct layers/domains (found {sorted(layers)})'
                    )
                if spec_ref and spec_ref.lower() not in {'unit-only', '-', '—', 'none', 'n/a'}:
                    if not _resolve_flow_ref(spec_ref, known_node_ids, node_paths, routing_pages):
                        errors.append(f'flows.md: flow {flow_name!r} unresolved E2E spec {spec_ref!r}')

    if (docs / 'use-cases').is_dir():
        uc_root = docs / 'use-cases'
        for d in sorted(uc_root.rglob('*')):
            if d.is_dir():
                if d.name in {'automated-tests', 'evidences'}:
                    errors.append(
                        f'{d.relative_to(docs).as_posix()}: do not store automated-tests/ or evidences/ inside docs/use-cases/; link Level 0 tests or qa-scope runs instead'
                    )
                elif not any(d.iterdir()):
                    errors.append(f'{d.relative_to(docs).as_posix()}: empty directory under use-cases/')
        uc_pages = [r for r in sorted(page_texts) if r.startswith('use-cases/') and r.endswith('.md')]
        if not uc_pages:
            errors.append('use-cases/: directory exists without any .md pages')
        for rel in uc_pages:
            uc_text = page_texts[rel]
            uc_prose = _ROUTING_BLOCK.sub('', uc_text)
            if re.search(r'(?:^|[\s`(/])(?:src|server/src|client/src|libs)/[^\s)`]+(?:#L\d+)?', uc_prose):
                errors.append(f'{rel}: Level -1 use-cases must link Level 0 docs/, not source files (src/...#Lx-Ly)')
            if not any(tok in uc_text for tok in ('domains/', 'patterns/', 'architecture/', 'contracts/', 'infrastructure/', 'cross-cutting/', 'configuration/')):
                errors.append(f'{rel}: Level -1 use-case page must link at least one Level 0 docs/ page')
            is_primary_uc = (len(Path(rel).parts) == 2 and rel != 'use-cases/README.md') or rel.endswith('/use-case.md')
            # Resolve Level 0 markdown links & #anchors
            for _, link_target in re.findall(r'\[([^\]]+)\]\(([^)]+)\)', uc_prose):
                lt = link_target.strip()
                if lt.startswith(('http://', 'https://', 'mailto:', '#')):
                    continue
                target_path, _, anchor = lt.partition('#')
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(rel), target_path))
                if resolved.startswith(('domains/', 'patterns/', 'architecture/', 'contracts/', 'infrastructure/', 'cross-cutting/', 'configuration/', 'use-cases/')) or resolved in {'README.md', '.digest.md', 'flows.md'}:
                    if resolved not in page_texts:
                        errors.append(f'{rel}: broken docs link {link_target!r} -> {resolved}')
                    elif anchor:
                        norm_anchor = re.sub(r'-+', '-', anchor.lower())
                        norm_anchors = {re.sub(r'-+', '-', a) for a in page_anchors.get(resolved, set())}
                        if norm_anchor not in norm_anchors:
                            errors.append(f'{rel}: missing anchor #{anchor} in {resolved}')
            if is_primary_uc:
                if len(Path(rel).parts) == 2 and len(uc_text.splitlines()) > 200:
                    errors.append(f'{rel}: exceeds 200 lines ({len(uc_text.splitlines())}); split into use-cases/<uc>/use-case.md + scenarios/*.md')
                uc_blocks = _ROUTING_BLOCK.findall(uc_text)
                if uc_blocks:
                    try:
                        uc_meta = json.loads(uc_blocks[0])
                        if isinstance(uc_meta, dict) and not uc_meta.get('related'):
                            errors.append(f'{rel}: primary uc:* page must declare non-empty mapper-routing.related targets pointing to Level 0 docs')
                    except json.JSONDecodeError:
                        pass
                anchors = {re.sub(r'-+', '-', a) for a in page_anchors.get(rel, set())}
                if not any(a in anchors for a in ('goal', 'goal-actors', 'goal-and-actors', 'actors-and-goal')):
                    errors.append(f'{rel}: missing required ## Goal & Actors section')
                else:
                    ga_lines = []
                    in_ga = False
                    for raw_l in uc_prose.splitlines():
                        sl = raw_l.strip()
                        if re.match(r'^##\s+(?:Goal|Actors)\b', sl, re.I):
                            in_ga = True
                            continue
                        if in_ga and re.match(r'^##\s+', sl):
                            break
                        if in_ga and sl:
                            ga_lines.append(sl)
                    if sum(len(l.split()) for l in ga_lines) < 10:
                        errors.append(f'{rel}: ## Goal & Actors requires >= 10 words (actor, trigger, and business outcome)')
                if 'business-rules' not in anchors:
                    errors.append(f'{rel}: missing required ## Business Rules section')
                else:
                    br_lines = []
                    in_br = False
                    for raw_l in uc_prose.splitlines():
                        sl = raw_l.strip()
                        if re.match(r'^##\s+Business\s+Rules\b', sl, re.I):
                            in_br = True
                            continue
                        if in_br and re.match(r'^##\s+', sl):
                            break
                        if in_br and sl:
                            br_lines.append(sl)
                    br_text = ' '.join(br_lines)
                    if len(br_lines) < 2 or len(br_text.split()) < 30:
                        errors.append(f'{rel}: ## Business Rules requires >= 2 lines and >= 30 words (concrete invariants, side effects, and failure/support impact)')
                    elif not re.search(r'\b(?:fail\w*|retry\w*|partial|uncompensated|compensat\w*|atomic\w*|support|investigat\w*|rollback|no state|no mutation)\b', br_text, re.I):
                        errors.append(f'{rel}: ## Business Rules must state failure/support impact or atomic no-partial-state behavior')
                if not any(a in anchors for a in ('scenarios', 'scenarios-test-matrix', 'scenarios-and-test-matrix', 'scenarios-verification-matrix', 'scenarios-and-verification-matrix')):
                    errors.append(f'{rel}: missing required ## Scenarios & Test Matrix section')
                else:
                    matrix_rows = _parse_uc_matrix(uc_prose)
                    if not matrix_rows:
                        errors.append(f'{rel}: ## Scenarios & Test Matrix requires a Markdown table with >= 1 scenario row')
                    else:
                        bad_placeholders = {'', '-', '—', 'tbd', 'n/a', 'none'}
                        _obs_rx = re.compile(
                            r'(?:\b[245]\d\d\b|["\'`]|sav\w+|mark\w*|schedul\w*|issu\w*|rotat\w*|revok\w*|sen[dt]\w*|creat\w*|delet\w*|block\w*|skips?|without\s+\w+|no\s+(?:email|mutation|write|record|state)|read\s+model|error|not\s+found|required)',
                            re.I,
                        )
                        for r_idx, row in enumerate(matrix_rows, 1):
                            if len(row) < 6:
                                errors.append(f'{rel}: scenario row {r_idx} has < 6 columns (expected Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence)')
                                break
                            if row[2].strip('` ').lower() in bad_placeholders:
                                errors.append(f'{rel}: scenario row {r_idx} has placeholder Preconditions & Test Data ({row[2]!r})')
                            elif len(row[2].split()) < 3 and not re.search(r'[=<>0-9]', row[2]):
                                errors.append(f'{rel}: scenario row {r_idx} Preconditions & Test Data too vague ({row[2]!r}); state concrete preconditions/values (>= 3 words)')
                            if row[3].strip('` ').lower() in bad_placeholders or len(row[3].split()) < 2:
                                errors.append(f'{rel}: scenario row {r_idx} Stimulus too vague ({row[3]!r}); state actor + action (>= 2 words)')
                            if row[4].strip('` ').lower() in bad_placeholders or len(row[4].split()) < 4 or not _obs_rx.search(row[4]):
                                errors.append(f'{rel}: scenario row {r_idx} Expected Outcome too vague ({row[4]!r}); state >= 4 words with observable status/message/state effect')
                            if row[5].strip('` ').lower() in bad_placeholders:
                                errors.append(f'{rel}: scenario row {r_idx} has placeholder Automated Test ({row[5]!r})')
                            elif not re.search(r'\[[^\]]+\]\([^)]+\)', row[5]) and not re.match(r'^(?:no automated spec|unverified)\b', row[5].strip('` '), re.I):
                                errors.append(
                                    f'{rel}: scenario row {r_idx} Automated Test must link a Level 0 test doc ([name](path#anchor)) or state "No automated spec..." ({row[5]!r})'
                                )

    if facts_path is not None:
        facts_file = Path(facts_path)
        if not facts_file.is_file():
            raise ValueError(f'Not a file: {facts_path}')
        facts_data = json.loads(facts_file.read_text(encoding='utf-8'))
        file_facts = facts_data.get('file_facts', {}) if isinstance(facts_data, dict) else {}
        if isinstance(file_facts, dict):
            for rel, src_set in sorted(page_source_paths.items()):
                if not rel.startswith('domains/') or rel.endswith('-tests.md') or rel.endswith('/tests.md'):
                    continue
                prose = _ROUTING_BLOCK.sub('', page_texts.get(rel, ''))
                for sp in sorted(src_set):
                    ff = file_facts.get(sp)
                    if not isinstance(ff, dict):
                        continue
                    err_lits = [e for e in ff.get('error_literals', []) if isinstance(e, str)][:6]
                    missing_errs = [e for e in err_lits if e not in prose]
                    if missing_errs:
                        errors.append(
                            f'{rel}: omits error literal(s) from {sp}: {", ".join(missing_errs)}'
                        )
                    env_lits = [k for k in ff.get('env_keys', []) if isinstance(k, str)][:6]
                    missing_envs = [k for k in env_lits if k not in prose]
                    if missing_envs:
                        errors.append(
                            f'{rel}: omits env key(s) from {sp}: {", ".join(missing_envs)}'
                        )
                    consts = ff.get('constants', {})
                    if isinstance(consts, dict) and consts:
                        if not any(cname in prose for cname in consts):
                            sample = ', '.join(list(consts.keys())[:4])
                            errors.append(
                                f'{rel}: omits exported constant(s) from {sp} (e.g. {sample})'
                            )

        # Completeness gates for docs/use-cases/ against facts.json (flow_seeds + error_literals)
        if (docs / 'use-cases').is_dir():
            uc_pages = [r for r in sorted(page_texts) if r.startswith('use-cases/') and r.endswith('.md')]
            all_uc_text = '\n'.join(page_texts[r] for r in uc_pages)
            # Map each uc page to its linked Level 0 pages
            uc_linked_docs = {}
            all_linked_by_uc = set()
            for rel in uc_pages:
                linked = set()
                uc_prose = _ROUTING_BLOCK.sub('', page_texts[rel])
                for _, link_target in re.findall(r'\[([^\]]+)\]\(([^)]+)\)', uc_prose):
                    tp = link_target.strip().partition('#')[0]
                    if tp:
                        res_p = posixpath.normpath(posixpath.join(posixpath.dirname(rel), tp))
                        linked.add(res_p)
                        all_linked_by_uc.add(res_p)
                uc_linked_docs[rel] = linked
                # Check error_literals scenario parity for primary use-case pages
                is_primary_uc = (len(Path(rel).parts) == 2 and rel != 'use-cases/README.md') or rel.endswith('/use-case.md')
                if is_primary_uc and linked:
                    distinct_errs = set()
                    for lp in linked:
                        for sp in page_source_paths.get(lp, set()):
                            ff = file_facts.get(sp)
                            if isinstance(ff, dict) and ff.get('error_literals'):
                                distinct_errs.update(e for e in ff['error_literals'] if isinstance(e, str))
                    if distinct_errs:
                        min_rows = min(max(2, len(distinct_errs)), 6)
                        m_rows = _parse_uc_matrix(uc_prose)
                        if len(m_rows) < min_rows:
                            errors.append(
                                f'{rel}: linked Level 0 docs have {len(distinct_errs)} error_literals; ## Scenarios & Test Matrix requires >= {min_rows} rows (happy + failure/rejection)'
                            )

            flow_seeds = facts_data.get('flow_seeds', {})
            if isinstance(flow_seeds, dict):
                for msg, seed in sorted(flow_seeds.items()):
                    if not isinstance(seed, dict):
                        continue
                    if msg in all_uc_text:
                        continue
                    handlers = set(seed.get('handlers', []))
                    covered_via_handler_doc = any(
                        bool(handlers & page_source_paths.get(lp, set()))
                        for lp in all_linked_by_uc
                    )
                    if not covered_via_handler_doc:
                        errors.append(
                            f'use-cases/: wired flow_seed {msg!r} ({", ".join(sorted(handlers))}) is not covered by any use-case page'
                        )

    # Per-domain-folder micro-stub fragmentation check
    domain_stats = {}
    for rel, text in sorted(page_texts.items()):
        dom = _domain_of(rel)
        if not dom or rel in pages_with_test_sources:
            continue
        body = _ROUTING_BLOCK.sub('', text)
        prose_lines = 0
        prose_chars = 0
        fence = None
        for raw in body.splitlines():
            s = raw.strip()
            if fence:
                if s.startswith(fence):
                    fence = None
                continue
            if s.startswith('```') or s.startswith('~~~'):
                fence = '```' if s.startswith('```') else '~~~'
                continue
            if not s or s.startswith('#') or re.fullmatch(r'\|?[\s:\-|]+\|?', s):
                continue
            prose_lines += 1
            prose_chars += len(s)
        domain_stats.setdefault(dom, []).append((rel, prose_lines, prose_chars))

    for dom, items in sorted(domain_stats.items()):
        if len(items) < 3:
            continue
        micro = [rel for rel, pl, pc in items if pl < 15 or pc < 450]
        if len(micro) >= 2 or len(micro) > len(items) / 2:
            sample = ', '.join(micro[:3])
            errors.append(
                f'domains/{dom}/: fragmented micro-pages ({len(micro)}/{len(items)} have <15 prose lines or <450 prose chars, e.g. {sample}); merge into cohesive capability docs'
            )

    return errors


def _parse_uc_matrix(prose: str):
    in_sec = False
    headers = []
    rows = []
    for raw in prose.splitlines():
        s = raw.strip()
        if re.match(r'^##\s+Scenarios\b', s, re.IGNORECASE):
            in_sec = True
            headers = []
            continue
        if in_sec and re.match(r'^##\s+', s):
            break
        if not in_sec or not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if all(re.fullmatch(r':?-{2,}:?', c.replace(' ', '')) for c in cells if c):
            continue
        if not headers:
            headers = [c.lower() for c in cells]
            continue
        if any(cells):
            rows.append(cells)
    return rows


def _clean_flow_token(raw: str) -> str:
    s = raw.strip()
    m = re.search(r'\[[^\]]+\]\(([^)]+)\)', s)
    if m:
        s = m.group(1).strip()
    return s.strip('` ').lstrip('./')


def _parse_flows_table(text: str):
    rows = []
    headers = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if all(re.fullmatch(r':?-{2,}:?', c.replace(' ', '')) for c in cells if c):
            continue
        if not headers:
            headers = [c.lower() for c in cells]
            continue
        if len(cells) < 2 or not any(cells):
            continue
        flow_name = cells[0]
        hops_raw = cells[1] if len(cells) > 1 else ''
        spec_raw = cells[2] if len(cells) > 2 else ''
        hops = [_clean_flow_token(p) for p in re.split(r'\s*(?:->|→|,)\s*', hops_raw) if _clean_flow_token(p)]
        spec_ref = _clean_flow_token(spec_raw)
        if flow_name:
            rows.append((flow_name, hops, spec_ref))
    return rows


def _resolve_flow_ref(ref: str, node_ids: set, node_paths: dict, routing_pages: dict):
    tok = _clean_flow_token(ref)
    if not tok:
        return None
    if tok in node_ids:
        return tok
    if tok in routing_pages:
        for nid in sorted(node_ids):
            if nid == tok or nid.startswith(tok + '#'):
                return nid
        return tok
    for nid, npath in sorted(node_paths.items()):
        if npath == tok or npath.split('#', 1)[0] == tok:
            return nid
    for pid, rpath in sorted(routing_pages.items()):
        if rpath == tok or rpath == tok.split('#', 1)[0]:
            for nid in sorted(node_ids):
                if nid == pid or nid.startswith(pid + '#'):
                    return nid
            return pid
    return None


def _extract_title(text, fallback):
    fence = None
    for line in text.splitlines():
        fm = _FENCE.match(line)
        if fm:
            marker = fm.group(1)
            rest = line[fm.end():].strip()
            if fence is None:
                fence = (marker[0], len(marker))
            elif fence[0] == marker[0] and len(marker) >= fence[1] and not rest:
                fence = None
            continue
        if fence is not None:
            continue
        m = _HEADING.match(line)
        if m:
            return m.group(1).strip()
    return fallback


def sync_documents(docs_root):
    """Derive and write sorted .graph.json['documents'] from mapper-routing blocks."""
    docs = Path(docs_root).resolve(strict=True)
    if not docs.is_dir():
        raise ValueError(f'Not a directory: {docs_root}')
    entries = []
    for path in sorted(docs.rglob('*.md')):
        if '.ops' in path.relative_to(docs).parts:
            continue
        if not path.is_file() or not path.resolve().is_relative_to(docs):
            continue
        rel = path.relative_to(docs).as_posix()
        text = path.read_text(encoding='utf-8-sig')
        blocks = _ROUTING_BLOCK.findall(text)
        if not blocks:
            continue
        data = json.loads(blocks[0])
        if not isinstance(data, dict) or not isinstance(data.get('id'), str) or not data['id'].strip():
            raise ValueError(f'{rel}: mapper-routing missing valid id')
        related = []
        for r in data.get('related', []):
            if isinstance(r, dict):
                when_val = r.get('when') if 'when' in r else r.get('condition', '')
                related.append({'target': r.get('target', ''), 'when': when_val})
        related.sort(key=lambda r: (r['target'], r['when']))
        entries.append({
            'id': data['id'],
            'path': rel,
            'title': _extract_title(text, data['id']),
            'aliases': sorted(data.get('aliases', [])),
            'related': related,
        })
    entries.sort(key=lambda d: d['id'])
    graph_path = docs / '.graph.json'
    if graph_path.is_file():
        graph = json.loads(graph_path.read_text(encoding='utf-8-sig'))
        if not isinstance(graph, dict):
            raise ValueError('.graph.json: root must be a JSON object')
    else:
        graph = {'nodes': [], 'edges': []}
    graph['documents'] = entries

    # Compile optional Level -1 docs/flows.md into business-layer nodes & edges
    flows_path = docs / 'flows.md'
    existing_nodes = [
        n for n in graph.get('nodes', [])
        if isinstance(n, dict) and n.get('layer') != 'business' and not str(n.get('id', '')).startswith(('scenario:', 'uc:'))
    ]
    existing_edges = [
        e for e in graph.get('edges', [])
        if isinstance(e, dict) and not str(e.get('source', '')).startswith(('scenario:', 'uc:'))
    ]
    node_ids_set = {n.get('id') for n in existing_nodes if n.get('id')}
    node_paths_map = {n.get('id'): n.get('path', '') for n in existing_nodes if n.get('id')}
    routing_map = {d['id']: d['path'] for d in entries}

    # Compile optional Level -1 use-cases/ pages into business-layer uc:* nodes & realized_by edges
    for doc in entries:
        if doc['path'].startswith('use-cases/') and doc['id'].startswith('uc:'):
            uid = doc['id']
            existing_nodes.append({'id': uid, 'path': doc['path'], 'layer': 'business', 'title': doc['title']})
            for rel_item in doc.get('related', []):
                tgt = _resolve_flow_ref(rel_item.get('target', ''), node_ids_set, node_paths_map, routing_map)
                if tgt and tgt in node_ids_set:
                    existing_edges.append({'source': uid, 'target': tgt, 'relation': 'realized_by'})

    if flows_path.is_file():
        seen_sids = set()
        for flow_name, hops, spec_ref in _parse_flows_table(flows_path.read_text(encoding='utf-8-sig')):
            base_sid = f"scenario:{_slugify(flow_name)}"
            sid = base_sid
            idx = 2
            while sid in seen_sids:
                sid = f"{base_sid}-{idx}"
                idx += 1
            seen_sids.add(sid)
            existing_nodes.append({'id': sid, 'path': 'flows.md', 'layer': 'business', 'title': flow_name})
            for hop in hops:
                tgt = _resolve_flow_ref(hop, node_ids_set, node_paths_map, routing_map)
                if tgt and tgt in node_ids_set:
                    existing_edges.append({'source': sid, 'target': tgt, 'relation': 'realized_by'})
            if spec_ref and spec_ref.lower() not in {'unit-only', '-', '—', 'none', 'n/a'}:
                spec_tgt = _resolve_flow_ref(spec_ref, node_ids_set, node_paths_map, routing_map)
                if spec_tgt and spec_tgt in node_ids_set:
                    existing_edges.append({
                        'source': sid,
                        'target': spec_tgt,
                        'relation': 'verified_by',
                        'condition': f'Verifies flow: {flow_name}',
                    })
    graph['nodes'] = existing_nodes
    graph['edges'] = existing_edges
    graph_path.write_text(json.dumps(graph, separators=(',', ':'), ensure_ascii=False), encoding='utf-8')
    return len(entries)


def _load_or_new(ledger_path):
    p = Path(ledger_path)
    return Coverage.load(p) if p.is_file() else Coverage()


def _select_locations(ledger, locs, prefix, glob_pat):
    cands = ledger.candidates()
    selected = list(locs or [])
    if prefix:
        selected.extend(k for k in sorted(cands) if k.startswith(prefix))
    if glob_pat:
        from fnmatch import fnmatch
        selected.extend(k for k in sorted(cands) if fnmatch(k, glob_pat))
    return list(dict.fromkeys(selected))


_FACTS_SKIP_DIRS = {
    '.git', '.hg', '.svn', '.venv', 'venv', 'node_modules', '__pycache__',
    '.pytest_cache', '.mypy_cache', '.ruff_cache', 'dist', 'build', 'target',
    'obj', 'bin', 'coverage', '.next', '.turbo', '.cache', '.work', '.agents', '.workbench',
}
_FACTS_CODE_EXTS = {'.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs', '.py', '.cs', '.go', '.rs'}
_FACTS_TEST_RE = re.compile(r'(?:\.spec\.|\.test\.|_test\.|^test_|Tests?\.cs$)', re.IGNORECASE)
_ENV_PATTERNS = [
    re.compile(r"""process\.env(?:\.([A-Z0-9_]+)|\[['"]([A-Z0-9_]+)['"]\])"""),
    re.compile(r"""import\.meta\.env\.([A-Z0-9_]+)"""),
    re.compile(r"""os\.(?:getenv|environ\.get)\(\s*['"]([A-Z0-9_]+)['"]"""),
    re.compile(r"""os\.environ\[\s*['"]([A-Z0-9_]+)['"]\s*\]"""),
    re.compile(r"""Environment\.GetEnvironmentVariable\(\s*['"]([A-Z0-9_]+)['"]"""),
    re.compile(r"""(?:os\.Getenv|std::env::var)\(\s*['"]([A-Z0-9_]+)['"]"""),
]
_JS_IMPORT_RE = re.compile(r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]|require\(\s*['"]([^'"]+)['"]\s*\)""")


_CONST_LITERAL_RE = re.compile(
    r"""^\s*(?:export\s+(?:const|let)|public\s+const|const)\s+([A-Z][A-Z0-9_]{2,})\s*(?::[^=]+)?=\s*([^\s;,#]+(?:\s*[^\s;,#]+)?)""",
    re.MULTILINE,
)
_ERROR_LITERAL_RE = re.compile(
    r"""(?:\berror\s*[:=]\s*['"]([a-zA-Z0-9_:-]{3,40})['"]|throw\s+new\s+\w*Error\(\s*['"]([^'"]{3,50})['"]|\.status\(\s*(4\d\d|5\d\d)\s*\)|throw\s+new\s+([A-Z]\w*Exception)\(|errors\.New\(\s*"([^"]{3,50})"\s*\)|raise\s+([A-Z]\w*(?:Error|Exception))\()"""
)


def _extract_facts(source_root: Path):
    import os

    root = source_root.resolve()
    scripts = {}
    workspace_pkgs = {}
    env_keys = {}
    code_files = []
    test_files = []

    for cur_root, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in _FACTS_SKIP_DIRS)
        cur_path = Path(cur_root)
        for fname in sorted(files):
            fpath = cur_path / fname
            rel = fpath.relative_to(root).as_posix()
            if fname == 'package.json':
                try:
                    pkg = json.loads(fpath.read_text(encoding='utf-8'))
                    if isinstance(pkg.get('scripts'), dict) and pkg['scripts']:
                        scripts[rel] = pkg['scripts']
                    pkg_name = pkg.get('name')
                    if isinstance(pkg_name, str) and pkg_name:
                        entry = None
                        for cand in ('src/index.ts', 'src/index.js', 'index.ts', 'index.js'):
                            if (cur_path / cand).is_file():
                                entry = (cur_path / cand).relative_to(root).as_posix()
                                break
                        if entry:
                            workspace_pkgs[pkg_name] = entry
                except (OSError, json.JSONDecodeError):
                    pass
            if Path(fname).suffix.lower() in _FACTS_CODE_EXTS:
                if _FACTS_TEST_RE.search(fname):
                    test_files.append(rel)
                else:
                    code_files.append(rel)

    code_set = set(code_files)
    by_stem = {}
    for tf in test_files:
        name = Path(tf).name
        stem = name
        for sfx in ('.spec.ts', '.spec.tsx', '.spec.js', '.test.ts', '.test.tsx', '.test.js', '_test.py', '_test.go', 'Tests.cs', 'Test.cs'):
            if stem.endswith(sfx):
                stem = stem[:-len(sfx)]
                break
        else:
            stem = stem[5:-3] if stem.startswith('test_') and stem.endswith('.py') else Path(name).stem
        if stem:
            by_stem.setdefault(stem.lower(), []).append(tf)

    test_pairing = {}
    for cf in code_files:
        matches = by_stem.get(Path(cf).stem.lower(), [])
        if matches:
            test_pairing[cf] = sorted(matches)

    def _resolve_js(importer_rel: str, spec: str):
        if spec in workspace_pkgs:
            return workspace_pkgs[spec]
        if not spec.startswith('.'):
            return None
        base = (root / importer_rel).parent / spec
        for cand in (
            base,
            base.with_suffix('.ts'),
            base.with_suffix('.tsx'),
            base.with_suffix('.js'),
            base.with_suffix('.mjs'),
            base / 'index.ts',
            base / 'index.js',
        ):
            try:
                rel_c = cand.resolve().relative_to(root).as_posix()
                if rel_c in code_set:
                    return rel_c
            except ValueError:
                continue
        return None

    fan_in = {}
    file_facts = {}
    flow_senders = {}
    flow_handlers = {}
    _send_re = re.compile(r"""\.send\(\s*['"]([a-zA-Z0-9_:-]{2,40})['"]""")
    _recv_re = re.compile(r"""\.onMessage\(\s*['"]([a-zA-Z0-9_:-]{2,40})['"]""")
    _cs_send_re = re.compile(
        r"""(?:\.Publish(?:Async)?\(\s*(?:new\s+MessageEnvelope<\s*([A-Z]\w+)\s*>|new\s+([A-Z]\w+)\s*\()|\.(?:Publish|Send)<\s*([A-Z]\w+)\s*>\s*\(|\bnew\s+(?:[A-Za-z_]\w*\.)*([A-Z]\w*(?:Created|Updated|Deleted|Replenished|Registered|Completed|Failed|Cancelled|Event))\s*\()"""
    )
    _cs_recv_re = re.compile(r""":\s*(?:[A-Za-z_]\w*\.)*(?:IConsumer|IRequestHandler|INotificationHandler)<\s*([A-Z]\w+)\b""")
    _go_send_re = re.compile(r"""\.(?:Publish|Send)\(\s*["']([a-zA-Z0-9_.:-]{2,60})["']|\bpb\.New([A-Z]\w+)Client\(""")
    _go_recv_re = re.compile(r"""\.Subscribe\(\s*["']([a-zA-Z0-9_.:-]{2,60})["']|\bpb\.Register([A-Z]\w+)Server\(""")
    _go_topic_re = re.compile(r"""\bTopic\s*:\s*["']([a-zA-Z0-9_.:-]{2,60})["']""")
    _py_send_re = re.compile(r"""\.(?:send_task|apply_async)\(\s*['"]([a-zA-Z0-9_.:-]{2,60})['"]|\b([a-zA-Z0-9_]+)\.delay\(""")
    _py_recv_re = re.compile(r"""@[a-zA-Z0-9_.]*\.task(?:\([^)]*\))?\s*\n\s*(?:async\s+)?def\s+([a-zA-Z0-9_]+)\(""")
    for rel in [*code_files, *test_files]:
        is_test = rel in set(test_files)
        ext = Path(rel).suffix.lower()
        try:
            text = (root / rel).read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        file_envs = set()
        for rx in _ENV_PATTERNS:
            for m in rx.finditer(text):
                key = next((g for g in m.groups() if g), None)
                if key:
                    env_keys.setdefault(key, set()).add(rel)
                    file_envs.add(key)
        if not is_test:
            consts = {}
            for m in _CONST_LITERAL_RE.finditer(text):
                cname, cval = m.group(1), m.group(2).strip()
                if cval and not cval.startswith(('{', '[', 'new ', 'function', '(')) and len(cval) <= 32:
                    consts[cname] = cval
                if len(consts) >= 10:
                    break
            err_lits = []
            for m in _ERROR_LITERAL_RE.finditer(text):
                lit = next((g for g in m.groups() if g), None)
                if lit and lit not in err_lits:
                    err_lits.append(lit)
                if len(err_lits) >= 10:
                    break
            if consts or err_lits or file_envs:
                file_facts[rel] = {
                    'constants': consts,
                    'error_literals': err_lits,
                    'env_keys': sorted(file_envs),
                }
            if ext in {'.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs'}:
                for m in _send_re.finditer(text):
                    flow_senders.setdefault(m.group(1), set()).add(rel)
                for m in _recv_re.finditer(text):
                    flow_handlers.setdefault(m.group(1), set()).add(rel)
            elif ext == '.cs':
                for m in _cs_send_re.finditer(text):
                    tok = next((g for g in m.groups() if g), None)
                    if tok:
                        flow_senders.setdefault(tok, set()).add(rel)
                for m in _cs_recv_re.finditer(text):
                    flow_handlers.setdefault(m.group(1), set()).add(rel)
            elif ext == '.go':
                for m in _go_send_re.finditer(text):
                    tok = next((g for g in m.groups() if g), None)
                    if tok:
                        flow_senders.setdefault(tok, set()).add(rel)
                for m in _go_recv_re.finditer(text):
                    tok = next((g for g in m.groups() if g), None)
                    if tok:
                        flow_handlers.setdefault(tok, set()).add(rel)
                for m in _go_topic_re.finditer(text):
                    if re.search(r'\b(?:NewWriter|WriteMessages|Publish|Produce)\b', text):
                        flow_senders.setdefault(m.group(1), set()).add(rel)
                    if re.search(r'\b(?:NewReader|ReadMessage|Consume|Subscribe)\b', text):
                        flow_handlers.setdefault(m.group(1), set()).add(rel)
            elif ext == '.py':
                for m in _py_send_re.finditer(text):
                    tok = next((g for g in m.groups() if g), None)
                    if tok:
                        flow_senders.setdefault(tok, set()).add(rel)
                for m in _py_recv_re.finditer(text):
                    flow_handlers.setdefault(m.group(1), set()).add(rel)
        if Path(rel).suffix.lower() in {'.ts', '.tsx', '.js', '.jsx', '.mjs', '.cjs'}:
            for m in _JS_IMPORT_RE.finditer(text):
                spec = m.group(1) or m.group(2)
                target = _resolve_js(rel, spec) if spec else None
                if not target or target == rel:
                    continue
                if is_test:
                    test_pairing.setdefault(target, [])
                    if rel not in test_pairing[target]:
                        test_pairing[target].append(rel)
                        test_pairing[target].sort()
                else:
                    fan_in[target] = fan_in.get(target, 0) + 1

    flow_seeds = {
        msg: {
            'senders': sorted(flow_senders[msg]),
            'handlers': sorted(flow_handlers[msg]),
        }
        for msg in sorted(set(flow_senders) & set(flow_handlers))
    }
    return {
        'scripts': scripts,
        'env_keys': {k: sorted(v) for k, v in sorted(env_keys.items())},
        'test_pairing': dict(sorted(test_pairing.items())),
        'fan_in': dict(sorted(fan_in.items())),
        'file_facts': dict(sorted(file_facts.items())),
        'flow_seeds': flow_seeds,
    }


def main(argv=None):
    import argparse
    import os
    import sys

    subcommands = {
        'tree', 'facts', 'inventory', 'scan-map', 'candidates', 'assign', 'dismiss',
        'sync-documents', 'ingest', 'pending', 'verify', 'reopen', 'status', 'validate',
    }
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] not in subcommands and not raw_args[0].startswith('-'):
        raw_args = ['validate'] + raw_args

    parser = argparse.ArgumentParser(description='Project Mapper coverage ledger and validator.')
    sub = parser.add_subparsers(dest='cmd', required=True)

    p_val = sub.add_parser('validate', help='Validate docs and .graph.json')
    p_val.add_argument('docs')
    p_val.add_argument('--source')
    p_val.add_argument('--facts', help='Optional facts.json for deterministic constant/error/env grounding')
    p_val.add_argument('--require-patterns', action='store_true')

    p_tree = sub.add_parser('tree', help='Summarize source directories, extensions, and build files')
    p_tree.add_argument('--source', required=True)
    p_tree.add_argument('--docs')

    p_facts = sub.add_parser('facts', help='Extract deterministic scripts, env keys, test pairing, and JS/TS fan_in')
    p_facts.add_argument('--source', required=True)
    p_facts.add_argument('--out', help='Optional output JSON path (defaults to stdout)')

    p_inv = sub.add_parser('inventory', help='Scan source globs into temp ledger')
    p_inv.add_argument('--ledger', required=True)
    p_inv.add_argument('--source', required=True)
    p_inv.add_argument('--docs')
    p_inv.add_argument('--rule', action='append', required=True, help='GLOB=REGEX')
    p_inv.add_argument('--per-file', action='store_true')

    p_scan = sub.add_parser('scan-map', help='Scan docs for gap markers and test-count summaries')
    p_scan.add_argument('--ledger', required=True)
    p_scan.add_argument('--docs', required=True)

    p_cand = sub.add_parser('candidates', help='List outstanding candidates')
    p_cand.add_argument('--ledger', required=True)
    p_cand.add_argument('--summary', action='store_true')
    p_cand.add_argument('--kind', choices=['inventory', 'map', 'source'])
    p_cand.add_argument('--prefix')

    p_assign = sub.add_parser('assign', help='Assign candidates to a capability key')
    p_assign.add_argument('--ledger', required=True)
    p_assign.add_argument('--key', required=True)
    p_assign.add_argument('--owner', required=True)
    p_assign.add_argument('--loc', action='append')
    p_assign.add_argument('--prefix')
    p_assign.add_argument('--glob')

    p_dis = sub.add_parser('dismiss', help='Dismiss out-of-scope candidates')
    p_dis.add_argument('--ledger', required=True)
    p_dis.add_argument('--reason', required=True)
    p_dis.add_argument('--loc', action='append')
    p_dis.add_argument('--prefix')
    p_dis.add_argument('--glob')

    p_sync = sub.add_parser('sync-documents', help='Derive .graph.json documents from mapper-routing')
    p_sync.add_argument('docs')

    p_ing = sub.add_parser('ingest', help='Sync mapper-routing evidence into ledger')
    p_ing.add_argument('--ledger', required=True)
    p_ing.add_argument('--docs')
    p_ing.add_argument('--draft', action='store_true')

    p_pend = sub.add_parser('pending', help='Show pending verification items')
    p_pend.add_argument('--ledger', required=True)

    p_ver = sub.add_parser('verify', help='Record independent verification')
    p_ver.add_argument('--ledger', required=True)
    p_ver.add_argument('--key', required=True)
    p_ver.add_argument('--reviewer', required=True)
    p_ver.add_argument('--finding', required=True)

    p_reopen = sub.add_parser('reopen', help='Reopen a capability key')
    p_reopen.add_argument('--ledger', required=True)
    p_reopen.add_argument('--key', required=True)
    p_reopen.add_argument('--question', required=True)

    p_st = sub.add_parser('status', help='Evaluate completion status')
    p_st.add_argument('--ledger', required=True)
    grp = p_st.add_mutually_exclusive_group(required=True)
    grp.add_argument('--reader-passed', action='store_true')
    grp.add_argument('--no-reader', action='store_true')
    p_st.add_argument('--limit')

    args = parser.parse_args(raw_args)
    try:
        if args.cmd == 'validate':
            errors = validate_map(
                args.docs,
                args.source,
                require_patterns=args.require_patterns,
                facts_path=args.facts,
            )
            for err in errors:
                print(err, file=sys.stderr)
            return 1 if errors else 0
        if args.cmd == 'sync-documents':
            count = sync_documents(args.docs)
            print(json.dumps({'documents': count}))
            return 0
        if args.cmd == 'tree':
            src = Path(args.source).resolve(strict=True)
            docs_rel = None
            if args.docs:
                d = Path(args.docs).resolve(strict=True)
                if d.is_relative_to(src) and d != src:
                    docs_rel = d.relative_to(src).as_posix()
            exts = {}
            top_dirs = {}
            builds = []
            for dirpath, dirnames, filenames in os.walk(src):
                rel_dir = Path(dirpath).relative_to(src).as_posix()
                has_csproj = any(f.endswith(('.csproj', '.fsproj', '.vbproj', '.sln')) for f in filenames)
                kept = []
                for d in sorted(dirnames):
                    if d in _IGNORED_DIRS or (d.startswith('.') and d != '.github'):
                        continue
                    if d == 'bin' and (has_csproj or (Path(dirpath) / 'bin' / 'Debug').is_dir() or (Path(dirpath) / 'bin' / 'Release').is_dir()):
                        continue
                    if Path(dirpath).name == 'bin' and d in _DOTNET_BIN_SUBDIRS:
                        continue
                    cr = d if rel_dir == '.' else f'{rel_dir}/{d}'
                    if docs_rel and (cr == docs_rel or cr.startswith(docs_rel + '/')):
                        continue
                    kept.append(d)
                dirnames[:] = kept
                for f in filenames:
                    if f in _IGNORED_NAMES or (f.startswith('.') and not rel_dir.startswith('.github')) or f.lower().endswith(_IGNORED_SUFFIXES):
                        continue
                    ext = Path(f).suffix.lower()
                    if ext in _IGNORED_EXTS:
                        continue
                    if ext:
                        exts[ext] = exts.get(ext, 0) + 1
                    elif f in _BUILD_NAMES:
                        builds.append(f if rel_dir == '.' else f'{rel_dir}/{f}')
                    top = rel_dir.split('/', 1)[0]
                    top_dirs[top] = top_dirs.get(top, 0) + 1
            print(json.dumps({'top_dirs': top_dirs, 'extensions': dict(sorted(exts.items())), 'build_files': sorted(builds)}, indent=2))
            return 0
        if args.cmd == 'facts':
            facts_data = _extract_facts(Path(args.source))
            payload = json.dumps(facts_data, indent=2)
            if args.out:
                Path(args.out).write_text(payload + '\n', encoding='utf-8')
            else:
                print(payload)
            return 0

        ledger = _load_or_new(args.ledger)
        if args.cmd == 'inventory':
            if args.docs:
                ledger.scan_map(args.docs)
            rules = {}
            for item in args.rule:
                if '=' not in item:
                    raise ValueError(f'Expected GLOB=REGEX, got: {item}')
                g, rx = item.split('=', 1)
                rules[g] = rx
            ledger.inventory(args.source, rules, per_file=args.per_file)
            ledger.save(args.ledger)
            print(json.dumps({'candidates': len(ledger.candidates())}))
            return 0
        if args.cmd == 'scan-map':
            ledger.scan_map(args.docs)
            ledger.save(args.ledger)
            print(json.dumps({'candidates': len(ledger.candidates())}))
            return 0
        if args.cmd == 'candidates':
            cands = ledger.candidates()
            if args.kind:
                cands = {k: v for k, v in cands.items() if k.startswith(args.kind + ':')}
            if args.prefix:
                cands = {k: v for k, v in cands.items() if k.startswith(args.prefix)}
            if args.summary:
                counts = {}
                for k in cands:
                    bucket = k.split(':', 2)[:2]
                    bkey = ':'.join(bucket)
                    counts[bkey] = counts.get(bkey, 0) + 1
                print(json.dumps({'total': len(cands), 'buckets': counts}, indent=2))
            else:
                print(json.dumps(cands, indent=2))
            return 0
        if args.cmd == 'assign':
            locs = _select_locations(ledger, args.loc, args.prefix, args.glob)
            ledger.assign_many(locs, args.key, args.owner)
            ledger.save(args.ledger)
            print(json.dumps({'assigned': len(locs)}))
            return 0
        if args.cmd == 'dismiss':
            locs = _select_locations(ledger, args.loc, args.prefix, args.glob)
            ledger.dismiss_many(locs, args.reason)
            ledger.save(args.ledger)
            print(json.dumps({'dismissed': len(locs)}))
            return 0
        if args.cmd == 'ingest':
            ledger.ingest_map(args.docs, strict=not args.draft)
            ledger.save(args.ledger)
            print(json.dumps({'candidates': len(ledger.candidates()), 'pending': len(ledger.pending())}))
            return 0
        if args.cmd == 'pending':
            print(json.dumps(ledger.pending(), indent=2))
            return 0
        if args.cmd == 'verify':
            ledger.verify(args.key, args.reviewer, args.finding)
            ledger.save(args.ledger)
            print(json.dumps({'verified': args.key, 'pending': len(ledger.pending())}))
            return 0
        if args.cmd == 'reopen':
            ledger.reopen(args.key, args.question)
            ledger.save(args.ledger)
            print(json.dumps({'reopened': args.key}))
            return 0
        if args.cmd == 'status':
            st = ledger.status(reader=bool(args.reader_passed), limit=args.limit)
            print(st)
            return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
