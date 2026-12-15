"""Read candidates from one pinned scope. Keep all reconciliation state in memory."""

from pathlib import Path
import re


_GAP = re.compile(
    r"\b(pending|uninspected|untraced|unresolved|unverified|unmapped|"
    r"remain[s]? open|not (?:yet )?(?:inspected|traced|established|verified)|"
    r"have not been traced|TODO|FIXME)\b", re.I)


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

    def _flag(self, location, text):
        if self._findings.get(location) != text:
            self._findings[location] = text
            self._decisions.pop(location, None)

    def inventory(self, root, rules):
        """Add candidates from relative file globs and line patterns, independently of owner keys."""
        root = Path(root).resolve(strict=True)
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
                found = False
                with path.open(encoding='utf-8-sig') as lines:
                    for number, line in enumerate(lines, 1):
                        if match.search(line):
                            self._flag(f'source:{name}:{number}', line.strip())
                            found = True
                if not found:
                    self._flag(f'source:{name}', 'Inspect file: no pattern match')
        self._source = root

    def scan_map(self, root):
        """Surface possible gaps for review, including limitations that may be legitimate."""
        root = Path(root).resolve(strict=True)
        if self._docs not in (None, root):
            raise ValueError("Use one working map throughout the run.")
        self._docs = root
        self._refresh()

    def _refresh(self):
        pages = set()
        if self._docs:
            for path in self._docs.rglob('*.md'):
                if not path.is_file() or not path.resolve().is_relative_to(self._docs):
                    continue
                name = path.relative_to(self._docs).as_posix()
                pages.add(name)
                for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
                    if _GAP.search(line):
                        self._flag(f'map:{name}:{number}', line.strip())
            for key, item in self._items.items():
                if 'claim' in item and item['claim'][1].partition('#')[0] not in pages:
                    self.reopen(key, 'Restore missing owning page ' + item['claim'][1])

    def candidates(self):
        """Unmatched findings survive edits until explicitly assigned or explained."""
        self._refresh()
        return {k: v for k, v in self._findings.items() if k not in self._decisions}

    def assign(self, location, key, owner):
        """Link a candidate to a behavior. A map omission needs a fresh answer."""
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
