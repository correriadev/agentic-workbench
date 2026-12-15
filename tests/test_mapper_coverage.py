"""The coordinator must account for both inventories before closing a map."""
from pathlib import Path
import runpy
import tempfile
import unittest


HELPER = Path(__file__).resolve().parents[1] / 'skills/project-mapper/coverage_check.py'


class CoverageCheck(unittest.TestCase):
    def setUp(self):
        self.assertTrue(HELPER.is_file(), 'Missing in-memory coverage check')
        self.ledger = runpy.run_path(str(HELPER))['Coverage']()
        self.ledger.discover('owner', 'list', 'catalog', 'query:4')
        self.ledger.discover('source', 'list', 'catalog', 'view:2')

    def submit(self, key='list', kind='explained'):
        self.ledger.submit(key, kind, 'catalog.md#visibility', 'view.sql:2')

    def scan(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.page = self.root / 'catalog.md'
        self.page.write_text('# Visibility\nActive rows only.\n')
        (self.root / 'view.sql').write_text('SELECT active\n')
        self.ledger.inventory(self.root, {'*.sql': r'SELECT'})
        self.ledger.scan_map(self.root)
        self.ledger.assign('source:view.sql:1', 'list', 'catalog')

    def test_unscanned_inventory_cannot_pass_even_with_review(self):
        self.submit()
        self.ledger.verify('list', 'reviewer', 'verified active predicate')
        self.assertEqual(self.ledger.status(reader=True), 'continue')

    def test_omitted_operation_and_test_in_same_file_block_completion(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'verified active predicate')
        (self.root / 'extra.sql').write_text('SELECT hidden\nSELECT fixture\n')
        self.ledger.inventory(self.root, {'*.sql': 'SELECT'})
        self.assertEqual(set(self.ledger.candidates()), {'source:extra.sql:1', 'source:extra.sql:2'})
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        with self.assertRaises(ValueError):
            self.ledger.dismiss('source:extra.sql:2', ' ')
        self.ledger.dismiss('source:extra.sql:2', 'Fixture seed only, no production caller')
        self.ledger.assign('source:extra.sql:1', 'hidden', 'catalog')
        self.assertEqual(set(self.ledger.pending()), {'hidden'})
        self.assertEqual(self.ledger.status(reader=True), 'continue')

    def test_each_claim_needs_scanned_source_and_a_real_page(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'checked predicate')
        self.ledger.discover('owner', 'detail', 'catalog', 'query:9')
        self.ledger.discover('source', 'detail', 'catalog', 'view:2')
        self.submit('detail')
        self.assertIn('detail', self.ledger.pending())
        with self.assertRaises(ValueError):
            self.ledger.verify('detail', 'reviewer', 'no scanned location')
        self.ledger.assign('source:view.sql:1', 'detail', 'catalog')
        self.ledger.verify('detail', 'reviewer', 'checked shared filter')
        self.assertEqual(self.ledger.status(reader=True), 'complete')
        self.page.unlink()
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        self.assertIn('detail', self.ledger.pending())

    def test_unknown_file_shape_is_not_silently_skipped(self):
        self.scan()
        (self.root / 'other.sql').write_text('CALL refresh()')
        self.ledger.inventory(self.root, {'*.sql': 'SELECT'})
        self.assertIn('source:other.sql', self.ledger.candidates())
        with self.assertRaises(ValueError):
            self.ledger.inventory(self.root, {'../*.sql': 'SELECT'})

    def test_new_gap_reopens_review_and_removing_words_does_not_resolve_it(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'checked filter')
        self.page.write_text('# Visibility\nFilter remains uninspected.\n')
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        self.ledger.assign('map:catalog.md:2', 'list', 'catalog')
        self.page.write_text('# Visibility\nActive rows only.\n')
        self.assertIn('list', self.ledger.pending())
        self.assertEqual(self.ledger.status(reader=True), 'continue')

    def test_caveat_can_be_bounded_and_changed_caveat_requires_review(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'verified predicate')
        self.page.write_text('# Visibility\nDeployment unverified.\n')
        self.assertIn('map:catalog.md:2', self.ledger.candidates())
        self.ledger.dismiss('map:catalog.md:2', 'Deployment outside static scope')
        self.assertEqual(self.ledger.status(reader=True), 'complete')
        self.page.write_text('# Visibility\nGuard order remains open.\n')
        self.assertEqual(self.ledger.status(reader=True), 'continue')

    def test_multiple_questions_survive_one_assignment(self):
        self.scan()
        self.page.write_text('# Visibility\nFilter pending.\nTests uninspected.\n')
        for location in self.ledger.candidates():
            self.ledger.assign(location, 'list', 'catalog')
        question = self.ledger.pending()['list'][1]
        self.assertIn('Filter pending', question)
        self.assertIn('Tests uninspected', question)

    def test_reader_success_cannot_hide_unmatched_or_unchecked_work(self):
        self.ledger.discover('source', 'expiry', 'catalog', 'clock:7')
        self.ledger.discover('owner', 'details', 'catalog', 'read:9')
        self.submit()
        self.assertEqual(set(self.ledger.pending()), {'list', 'expiry', 'details'})
        self.ledger.verify('list', 'reviewer', 'verified active predicate')
        self.assertEqual(set(self.ledger.pending()), {'expiry', 'details'})
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        self.assertEqual(self.ledger.status(reader=True, limit='snapshot missing clock implementation'), 'partial')

    def test_proven_stop_and_reader_are_separate(self):
        self.scan()
        self.submit(kind='boundary')
        self.ledger.verify('list', 'reviewer', 'missing registration prevents activation')
        self.assertEqual(self.ledger.status(reader=False), 'continue')
        self.assertEqual(self.ledger.status(reader=False, limit='no independent reader available'), 'partial')
        self.assertEqual(self.ledger.status(reader=True), 'complete')

    def test_corrections_reopen_and_retain_prior_findings(self):
        self.submit(kind='shared')
        self.ledger.verify('list', 'reviewer', 'same predicate and outcome')
        self.ledger.reopen('list', 'inspect alternate client')
        self.ledger.discover('source', 'new', 'catalog', 'job:3')
        self.assertIn('inspect alternate client', str(self.ledger.pending()['list']))
        with self.assertRaises(ValueError):
            self.ledger.verify('list', 'reviewer', 'stale review')
        self.submit()
        self.ledger.verify('list', 'reviewer', 'checked alternate client')
        self.assertEqual(set(self.ledger.pending()), {'new'})
        self.submit()
        self.assertIn('list', self.ledger.pending())

    def test_reject_empty_evidence_and_self_review(self):
        with self.assertRaises(ValueError):
            self.ledger.submit('list', 'explained', 'catalog.md#visibility', ' ')
        with self.assertRaises(ValueError):
            self.submit(kind='pending')
        self.submit()
        with self.assertRaises(ValueError):
            self.ledger.verify('list', 'catalog', 'self review')
        with self.assertRaises(ValueError):
            self.ledger.verify('list', 'reviewer', '')

    def test_missing_independent_inventory_cannot_pass(self):
        fresh = type(self.ledger)()
        self.assertEqual(fresh.status(reader=True), 'continue')
        fresh.discover('owner', 'list', 'catalog', 'view:2')
        fresh.submit('list', 'explained', 'page.md#list', 'view:2')
        with self.assertRaises(ValueError):
            fresh.verify('list', 'reviewer', 'verified filter')
        self.assertEqual(fresh.status(reader=True), 'continue')

    def test_new_evidence_invalidates_review_but_duplicate_does_not(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'checked selection')
        self.ledger.discover('source', 'list', 'catalog', 'view:2')
        self.assertEqual(self.ledger.status(reader=True), 'complete')
        self.ledger.discover('source', 'list', 'catalog', 'filter:8')
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        self.assertIn('filter:8', str(self.ledger.pending()['list']))
        with self.assertRaises(ValueError):
            self.ledger.discover('source', 'list', 'other owner', 'view:2')
        with self.assertRaises(ValueError):
            self.ledger.status(reader=True, limit=' ')
