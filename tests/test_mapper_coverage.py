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

    def test_missing_section_anchor_reopens_claim(self):
        self.scan()
        self.ledger.submit('list', 'explained', 'catalog.md#missing-section', 'view.sql:1')
        self.ledger.verify('list', 'reviewer', 'checked')
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        self.assertIn('missing-section', self.ledger.pending()['list'][1])

    def test_save_and_load_round_trip_and_reject_repo_paths(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'verified active predicate')
        with self.assertRaises(ValueError):
            self.ledger.save(self.root / 'ledger.json')
        with tempfile.TemporaryDirectory() as external:
            ledger_file = Path(external) / 'ledger.json'
            self.ledger.save(ledger_file)
            restored = type(self.ledger).load(ledger_file)
        self.assertEqual(restored.status(reader=True), 'complete')
        self.assertEqual(restored.pending(), {})

    def test_validate_map_checks_routing_graph_and_anchors(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            (src / 'app.py').write_text('def run(): pass\n')
            (docs / 'access.md').write_text(
                '# Access\n\n'
                '```mapper-routing\n'
                '{"id":"accounts:access","aliases":["access"],"sources":[{"role":"entrypoint","path":"src/app.py","locator":"run"}],"related":[]}\n'
                '```\n\n'
                '## Rules\nValidates caller in [src/app.py](src/app.py#L1).\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"n1","path":"access.md#rules"}],'
                '"edges":[],'
                '"documents":[{"id":"accounts:access","path":"access.md","title":"Access","aliases":["access"],"related":[]}]}'
            )
            self.assertEqual([e for e in validate_map(docs, root) if 'flows.md' in e], [])

            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"n1","path":"access.md#missing"}],'
                '"edges":[{"source":"n1","target":"n2","relation":"bad"}],'
                '"documents":[{"id":"accounts:access","path":"wrong.md","title":"Access","aliases":["z","a"],"related":[]}]}'
            )
            errors = validate_map(docs, root)
            self.assertTrue(any('missing anchor #missing' in e for e in errors))
            self.assertTrue(any('edge endpoint missing' in e for e in errors))
            self.assertTrue(any('invalid edge relation' in e for e in errors))
            self.assertTrue(any('aliases not sorted' in e for e in errors))
            self.assertTrue(any('wrong.md' in e for e in errors))

    def test_deleting_heading_reopens_complete_claim_and_ignores_code_fences(self):
        self.scan()
        self.page.write_text('# Visibility\n```python\n# Fake Heading\n```\n## Rules\n## Rules\n')
        self.ledger.submit('list', 'explained', 'catalog.md#rules-1', 'view.sql:1')
        self.ledger.verify('list', 'reviewer', 'verified duplicate heading')
        self.assertEqual(self.ledger.status(reader=True), 'complete')
        self.page.write_text('# Visibility\n```python\n## Rules\n## Rules\n```\n')
        self.assertEqual(self.ledger.status(reader=True), 'continue')
        self.assertIn('rules-1', self.ledger.pending()['list'][1])

    def test_save_and_load_reject_symlinks_and_corrupt_payloads(self):
        self.scan()
        self.submit()
        self.ledger.verify('list', 'reviewer', 'verified active predicate')
        with tempfile.TemporaryDirectory() as external:
            outside = Path(external) / 'outside.json'
            link = self.root / 'ledger-link.json'
            link.symlink_to(outside)
            with self.assertRaises(ValueError):
                self.ledger.save(link)
            bad = Path(external) / 'bad.json'
            bad.write_text('{"items": {"list": {"owner": "a", "inventory": {"owner": ["x"], "source": ["y"]}, "review": ["a", "self"]}}}')
            with self.assertRaises(ValueError):
                type(self.ledger).load(bad)

    def test_validate_map_catches_missing_graph_malformed_json_and_cli_exit(self):
        import io
        import contextlib

        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        cli_main = mod['main']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / 'docs'
            docs.mkdir()
            (docs / 'page.md').write_text(
                '# Page\n```mapper-routing\n{"id":"p:1","sources":[{"role":"writer","path":"/abs/file.py","locator":"fn"}],"related":[{"target":"missing:id","when":"always"}]}\n```\n'
            )
            errors = validate_map(docs)
            self.assertTrue(any('.graph.json: missing file' in e for e in errors))
            self.assertTrue(any('invalid source path' in e for e in errors))
            self.assertTrue(any('related target' in e for e in errors))

            (docs / '.graph.json').write_text('[]')
            self.assertIn('.graph.json: root must be a JSON object', validate_map(docs))

            (docs / '.graph.json').write_text('{"nodes":[],"edges":[]}')
            self.assertTrue(any('missing documents array' in e for e in validate_map(docs)))

            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                code = cli_main([str(docs)])
            self.assertEqual(code, 1)
            self.assertIn('.graph.json', buf.getvalue())

            with contextlib.redirect_stderr(buf):
                self.assertEqual(cli_main([str(root / 'nope')]), 1)

    def test_cli_subprocess_snake_case_anchors_and_document_parity(self):
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs = root / 'docs'
            docs.mkdir()
            (docs / 'api.md').write_text(
                '# API\n'
                '```mapper-routing\n'
                '{"id":"api:main","aliases":["main api"],"sources":[],"related":[]}\n'
                '```\n\n'
                '````markdown\n```python\n# Ignored\n```\n````\n'
                '## `can_access_account`\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"n1","path":"api.md#can_access_account"}],'
                '"edges":[],'
                '"documents":[{"id":"api:main","path":"api.md","title":"API","aliases":["main api"],"related":[]}]}'
            )
            ok = subprocess.run([sys.executable, str(HELPER), str(docs)], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stderr)

            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"n1","path":"api.md#can_access_account"}],'
                '"edges":[],'
                '"documents":[{"id":"api:main","path":"api.md","title":"API","aliases":["other"],"related":[]}]}'
            )
            bad = subprocess.run([sys.executable, str(HELPER), str(docs)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1)
            self.assertIn('do not match mapper-routing', bad.stderr)

    def test_separate_docs_root_containment_and_directory_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            f = src / 'a.py'
            f.write_text('def x(): pass\n')
            ledger = type(self.ledger)()
            with self.assertRaises(ValueError):
                ledger.inventory(f, {'*.py': 'def'})
            with self.assertRaises(ValueError):
                ledger.scan_map(f)
            ledger.inventory(src, {'*.py': 'def'})
            ledger.scan_map(docs)
            with self.assertRaises(ValueError):
                ledger.save(docs / 'ledger.json')

    def test_scan_map_flags_test_count_summary_and_validate_map_checks_prose_and_locator(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            (src / 'app.py').write_text('def run(): pass\n')
            (docs / 'api.md').write_text(
                '# API\n'
                '```mapper-routing\n'
                '{"id":"api:main","aliases":[],"sources":[{"role":"entrypoint","path":"src/app.py","locator":"missing_fn"}],"related":[]}\n'
                '```\n\n'
                'Covered by `AppTests (4)`.\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[],"edges":[],"documents":[{"id":"api:main","path":"api.md","title":"API","aliases":[],"related":[]}]}'
            )
            ledger = type(self.ledger)()
            ledger.scan_map(docs)
            self.assertIn('map:api.md:6', ledger.candidates())

            errors = validate_map(docs, root)
            self.assertTrue(any('not cited in page prose' in e for e in errors))
            self.assertTrue(any("locator 'missing_fn' not found" in e for e in errors))

    def test_inventory_floor_surfaces_unscanned_families_and_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            (src / 'a').mkdir(parents=True)
            (src / 'b').mkdir(parents=True)
            (src / 'other').mkdir(parents=True)
            docs.mkdir()
            (src / 'a' / 'CreateHandler.cs').write_text('class CreateHandler {}\n')
            (src / 'b' / 'MissedCommandHandler.cs').write_text('class MissedCommandHandler {}\n')
            (src / 'other' / 'worker.cs').write_text('class Worker {}\n')
            (src / 'a' / 'ItemDto.cs').write_text('class ItemDto {}\n')
            (src / 'b' / 'OrderDto.cs').write_text('class OrderDto {}\n')
            (src / 'other' / 'UserDto.cs').write_text('class UserDto {}\n')

            ledger = type(self.ledger)()
            ledger.scan_map(docs)
            ledger.inventory(src, {'a/*Handler.cs': 'class'})
            cands = ledger.candidates()
            self.assertIn('inventory:family:*Handler.cs', cands)
            self.assertIn('inventory:family:*Dto.cs', cands)
            self.assertIn('inventory:dir:other', cands)
            with self.assertRaises(ValueError):
                ledger.assign('inventory:family:*Handler.cs', 'h', 'mod')
            ledger.dismiss('inventory:family:*Dto.cs', 'Passive DTOs without behavior')
            ledger.inventory(src, {'**/*Handler.cs': 'class', 'other/*.cs': 'class'})
            cands2 = ledger.candidates()
            self.assertNotIn('inventory:family:*Handler.cs', cands2)
            self.assertNotIn('inventory:dir:other', cands2)
            self.assertIn('source:b/MissedCommandHandler.cs:1', cands2)

    def test_validate_map_enforces_verified_by_for_test_sources(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            (src / 'rule_tests.py').write_text('def test_ok(): assert True\n')
            (docs / 'rule.md').write_text(
                '# Rule\n'
                '```mapper-routing\n'
                '{"id":"dom:rule","aliases":[],"sources":[{"role":"test","path":"src/rule_tests.py","locator":"test_ok"}],"related":[]}\n'
                '```\n\n'
                '## Guard\nEnforces rule.\n\n'
                '## Verification\nChecked in [src/rule_tests.py](src/rule_tests.py#L1).\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"g","path":"rule.md#guard"},{"id":"v","path":"rule.md#verification"}],'
                '"edges":[],"documents":[{"id":"dom:rule","path":"rule.md","title":"Rule","aliases":[],"related":[]}]}'
            )
            self.assertTrue(any('without any verified_by edge' in e for e in validate_map(docs, root)))

            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"g","path":"rule.md#guard"},{"id":"v","path":"rule.md#guard"}],'
                '"edges":[{"source":"g","target":"v","relation":"verified_by","condition":""}],'
                '"documents":[{"id":"dom:rule","path":"rule.md","title":"Rule","aliases":[],"related":[]}]}'
            )
            errs = validate_map(docs, root)
            self.assertTrue(any('requires condition' in e for e in errs))
            self.assertTrue(any('identical path#anchor' in e for e in errs))

            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"g","path":"rule.md#guard"},{"id":"v","path":"rule.md#verification"}],'
                '"edges":[{"source":"g","target":"v","relation":"verified_by","condition":"test_ok asserts rule"}],'
                '"documents":[{"id":"dom:rule","path":"rule.md","title":"Rule","aliases":[],"related":[]}]}'
            )
            self.assertEqual([e for e in validate_map(docs, root) if 'flows.md' in e], [])

    def test_cross_stack_inventory_families_extensions_and_bin(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            docs.mkdir()
            for d in ('apps/users', 'apps/orders', 'src/bin', 'crates/auth/src', 'crates/pay/src', 'linker', 'boards/dk'):
                (src / d).mkdir(parents=True, exist_ok=True)
            (src / 'apps/users/views.py').write_text('def list_users(): pass\n')
            (src / 'apps/orders/views.py').write_text('def list_orders(): pass\n')
            (src / 'apps/users/models.py').write_text('class User: pass\n')
            (src / 'apps/orders/models.py').write_text('class Order: pass\n')
            (src / 'apps/users/authController.ts').write_text('export const auth = 1;\n')
            (src / 'apps/users/useAuth.ts').write_text('export const useAuth = () => 1;\n')
            (src / 'src/bin/cli.rs').write_text('fn main() {}\n')
            (src / 'crates/auth/src/lib.rs').write_text('pub fn a() {}\n')
            (src / 'crates/pay/src/lib.rs').write_text('pub fn b() {}\n')
            (src / 'linker/stm32.ld').write_text('MEMORY {}\n')
            (src / 'boards/dk/dk.dts').write_text('/ {};\n')
            (src / 'Kconfig').write_text('config FOO\n')

            ledger = type(self.ledger)()
            ledger.scan_map(docs)
            ledger.inventory(src, {'apps/users/views.py': 'def'})
            cands = ledger.candidates()
            self.assertIn('inventory:family:**/views.py', cands)
            self.assertIn('inventory:family:**/models.py', cands)
            self.assertIn('inventory:family:**/lib.rs', cands)
            self.assertIn('inventory:ext:*.ld', cands)
            self.assertIn('inventory:ext:*.dts', cands)
            self.assertIn('inventory:build:Kconfig', cands)
            self.assertIn('inventory:dir:src', cands)
            self.assertIn('inventory:dir:linker', cands)

    def test_ingest_map_batch_helpers_fences_and_qualified_locators(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            (src / 'server.go').write_text('func (s *Server) Handle() {}\n')
            (src / 'auth.rs').write_text('pub mod auth { pub fn login() {} }\n')
            (docs / 'api.md').write_text(
                '# API\n'
                '```mapper-routing\n'
                '{"id":"api:http","aliases":[],"sources":['
                '{"role":"entrypoint","path":"src/server.go","locator":"(*Server).Handle"},'
                '{"role":"enforcement","path":"src/auth.rs","locator":"crate::auth::missing"}'
                '],"related":[]}\n'
                '```\n\n'
                '## Routes\n'
                'Uses [src/server.go](src/server.go#L1) and [src/auth.rs](src/auth.rs#L1).\n'
                '```python\n# TODO inside fence should not flag\n```\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"r","path":"api.md#routes"}],'
                '"edges":[],"documents":[{"id":"api:http","path":"api.md","title":"API","aliases":[],"related":[]}]}'
            )
            errs = validate_map(docs, root)
            self.assertTrue(any("locator 'crate::auth::missing' not found" in e for e in errs))
            self.assertFalse(any('(*Server).Handle' in e for e in errs))

            (docs / 'api.md').write_text(
                (docs / 'api.md').read_text().replace('crate::auth::missing', 'crate::auth::login')
            )
            self.assertEqual([e for e in validate_map(docs, root) if 'flows.md' in e], [])

            ledger = type(self.ledger)()
            ledger.scan_map(docs)
            ledger.inventory(root, {'src/*.go': 'Handle', 'src/*.rs': 'login'})
            ledger.ingest_map()
            self.assertEqual(ledger.candidates(), {})
            self.assertIn('api:http', ledger.pending())
            ledger.verify('api:http', 'reviewer', 'verified go and rust handlers')
            self.assertEqual(ledger.status(reader=True), 'complete')

    def test_per_file_inventory_ingest_preserves_review_and_multi_hit_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            (src / 'orders.py').write_text('def create_order(): pass\ndef cancel_order(): pass\n')
            (docs / 'orders.md').write_text(
                '# Orders\n'
                '```mapper-routing\n'
                '{"id":"orders:main","aliases":["orders"],"sources":[{"role":"writer","path":"src/orders.py","locator":"create_order"}],"related":[]}\n'
                '```\n\n'
                '## Acceptance Criteria\n'
                'Uses `OrderStatus.Pending` and [src/orders.py](src/orders.py#L1) for `create_order`.\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[],"edges":[],"documents":[{"id":"orders:main","path":"orders.md","title":"Orders","aliases":["orders"],"related":[]}]}'
            )
            ledger = type(self.ledger)()
            ledger.scan_map(docs)
            # No match initially, then match clears stale Inspect file
            ledger.inventory(root, {'src/orders.py': 'NOPE'})
            self.assertIn('source:src/orders.py', ledger.candidates())
            ledger.inventory(root, {'src/orders.py': 'def '})
            self.assertNotIn('source:src/orders.py', ledger.candidates())
            # Multi-hit: create_order is assigned, cancel_order stays open despite create_order in prose
            ledger.ingest_map()
            self.assertIn('source:src/orders.py:2', ledger.candidates())
            self.assertNotIn('source:src/orders.py:1', ledger.candidates())
            self.assertEqual(ledger.pending()['orders:main'][1], 'Verify orders.md#orders')
            ledger.assign('source:src/orders.py:2', 'orders:main', 'orders')
            ledger.verify('orders:main', 'reviewer', 'verified both')
            # Re-running ingest_map preserves existing review when claim is unchanged
            ledger.ingest_map()
            self.assertEqual(ledger.status(reader=True), 'complete')

            # per_file=True collapses multi-match file into 1 summary candidate
            pf = type(self.ledger)()
            pf.scan_map(docs)
            pf.inventory(root, {'src/orders.py': 'def '}, per_file=True)
            cands = pf.candidates()
            self.assertEqual(list(cands.keys()), ['source:src/orders.py:1'])
            self.assertIn('[2 matches @ L1,L2]', cands['source:src/orders.py:1'])

    def test_cli_subcommands_sync_documents_and_hash_line_locators(self):
        import json
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            src.mkdir()
            docs.mkdir()
            (src / 'service.cs').write_text('class OrderService { void CreateAsync() {} }\n')
            (docs / 'orders.md').write_text(
                '# Order Service\n'
                '```mapper-routing\n'
                '{"id":"orders:svc","aliases":["svc"],"sources":['
                '{"role":"writer","path":"src/service.cs","locator":"OrderService#CreateAsync"},'
                '{"role":"observer","path":"src/service.cs","locator":"#L1"}'
                '],"related":[]}\n'
                '```\n\n'
                'Calls [src/service.cs](src/service.cs#L1).\n'
            )
            with tempfile.TemporaryDirectory() as ext:
                ledger_path = Path(ext) / 'ledger.json'
                run = lambda *args: subprocess.run(
                    [sys.executable, str(HELPER), *args], capture_output=True, text=True
                )
                self.assertEqual(run('tree', '--source', str(root), '--docs', str(docs)).returncode, 0)
                self.assertEqual(run('sync-documents', str(docs)).returncode, 0)
                raw_graph = (docs / '.graph.json').read_text()
                self.assertEqual(len(raw_graph.splitlines()), 1)
                graph = json.loads(raw_graph)
                self.assertEqual(graph['documents'][0]['title'], 'Order Service')
                self.assertEqual(run('validate', str(docs), '--source', str(root)).returncode, 0)
                self.assertEqual(
                    run('inventory', '--ledger', str(ledger_path), '--source', str(root), '--docs', str(docs),
                        '--rule', 'src/*.cs=class ', '--per-file').returncode,
                    0,
                )
                self.assertEqual(run('ingest', '--ledger', str(ledger_path), '--docs', str(docs)).returncode, 0)
                self.assertEqual(
                    run('verify', '--ledger', str(ledger_path), '--key', 'orders:svc',
                        '--reviewer', 'rev', '--finding', 'checked').returncode,
                    0,
                )
                st = run('status', '--ledger', str(ledger_path), '--reader-passed')
                self.assertEqual(st.returncode, 0)
                self.assertEqual(st.stdout.strip(), 'complete')

    def test_patterns_validation_gates_and_shared_exemplar_ingest(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'src'
            docs = root / 'docs'
            (docs / 'domains').mkdir(parents=True)
            (docs / 'patterns').mkdir(parents=True)
            src.mkdir()
            (src / 'handler.py').write_text('def handle(): return 1\n')
            (src / 'test_handler.py').write_text('def test_ok(): assert True\n')
            (docs / 'README.md').write_text('# Map\nSee [patterns](patterns/code-patterns.md).\n')
            (docs / '.digest.md').write_text('# Digest\nSee [patterns](patterns/code-patterns.md).\n')
            (docs / 'domains' / 'work.md').write_text(
                '# Work\n```mapper-routing\n'
                '{"id":"dom:work","aliases":[],"sources":[{"role":"writer","path":"src/handler.py","locator":"handle"}],"related":[]}\n'
                '```\n\n## Flow\nUses [src/handler.py](src/handler.py#L1).\n'
            )
            # Invalid pattern fixture: missing feature-wiring/testing-patterns, extra file, ungrounded/long code, no traps, no edge
            (docs / 'patterns' / 'extra.md').write_text('# Extra\n## Do-Not-Copy Traps\nNone.\n')
            (docs / 'patterns' / 'code-patterns.md').write_text(
                '# Code\n```mapper-routing\n'
                '{"id":"patterns:code","aliases":[],"sources":[{"role":"writer","path":"src/handler.py","locator":"handle"}],"related":[]}\n'
                '```\n\n## Archetype\n```python\n' + ('x = 1\n' * 46) + '```\n'
            )
            sync_documents(docs)
            errs = validate_map(docs, root, require_patterns=True)
            self.assertTrue(any('patterns/feature-wiring.md: missing required pattern page' in e for e in errs))
            self.assertTrue(any('unexpected pattern filename' in e for e in errs))
            self.assertTrue(any('requires a Markdown table' in e for e in errs))
            self.assertTrue(any('missing required ## Do-Not-Copy Traps' in e for e in errs))
            self.assertTrue(any('code block exceeds 45 lines' in e for e in errs))
            self.assertTrue(any('code block in section without #L citation' in e for e in errs))
            self.assertTrue(any('requires at least one non-references edge' in e for e in errs))

            # Fix into a valid canonical pattern set + shared exemplar ingest_map test
            trap_table = (
                '## Do-Not-Copy Traps\n'
                '| Trap | Wrong Exemplar | Consequence | Safe Alternative |\n'
                '| --- | --- | --- | --- |\n'
                '| Bypass handler | `src/handler.py#L1` | Skips check | Use `handle()` (`src/handler.py#L1`) |\n'
            )
            (docs / 'patterns' / 'extra.md').unlink()
            (docs / 'patterns' / 'code-patterns.md').write_text(
                '# Code Patterns\n```mapper-routing\n'
                '{"id":"patterns:code","aliases":[],"sources":[{"role":"writer","path":"src/handler.py","locator":"handle"}],"related":[]}\n'
                '```\n\n## Archetype\nExemplar [src/handler.py](src/handler.py#L1):\n```python\ndef handle(): return 1\n```\n\n'
                + trap_table
            )
            (docs / 'patterns' / 'feature-wiring.md').write_text(
                '# Feature Wiring\n```mapper-routing\n'
                '{"id":"patterns:wiring","aliases":[],"sources":[{"role":"entrypoint","path":"src/handler.py","locator":"handle"}],"related":[]}\n'
                '```\n\n## Touchpoints\nRegisters [src/handler.py](src/handler.py#L1).\n\n'
                + trap_table
            )
            (docs / 'patterns' / 'testing-patterns.md').write_text(
                '# Testing Patterns\n```mapper-routing\n'
                '{"id":"patterns:testing","aliases":[],"sources":[{"role":"test","path":"src/test_handler.py","locator":"test_ok"}],"related":[]}\n'
                '```\n\n## Harness\nAsserts via [src/test_handler.py](src/test_handler.py#L1).\n\n'
                + trap_table
            )
            (docs / '.graph.json').write_text(
                '{"nodes":['
                '{"id":"dom:work#flow","path":"domains/work.md#flow"},'
                '{"id":"patterns:code#archetype","path":"patterns/code-patterns.md#archetype"},'
                '{"id":"patterns:wiring#touchpoints","path":"patterns/feature-wiring.md#touchpoints"},'
                '{"id":"patterns:testing#harness","path":"patterns/testing-patterns.md#harness"}'
                '],"edges":['
                '{"source":"patterns:code#archetype","target":"dom:work#flow","relation":"implemented_by","condition":"exemplar"},'
                '{"source":"patterns:code#archetype","target":"patterns:wiring#touchpoints","relation":"requires","condition":"wiring"},'
                '{"source":"patterns:code#archetype","target":"patterns:testing#harness","relation":"verified_by","condition":"test_ok"}'
                ']}'
            )
            sync_documents(docs)
            self.assertEqual(validate_map(docs, root, require_patterns=True), [])

            ledger = type(self.ledger)()
            ledger.scan_map(docs)
            ledger.inventory(root, {'src/*.py': 'def '}, per_file=True)
            ledger.ingest_map()
            self.assertEqual(ledger.candidates(), {})
            for key in list(ledger.pending()):
                ledger.verify(key, 'reviewer', 'verified')
            self.assertEqual(ledger.status(reader=True), 'complete')

    def test_cross_domain_symmetry_gate(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'sale.py').write_text('def checkout(): return 1\n')
            (root / 'src' / 'product.py').write_text('def get_price(): return 10\n')
            docs = root / 'docs'
            (docs / 'domains' / 'sale').mkdir(parents=True)
            (docs / 'domains' / 'product').mkdir(parents=True)
            (docs / 'patterns').mkdir(parents=True)

            (docs / 'README.md').write_text('# Map\nSee [patterns](patterns/code-patterns.md).\n')
            (docs / '.digest.md').write_text('# Digest\nSee [patterns](patterns/code-patterns.md).\n')
            trap_table = (
                '## Do-Not-Copy Traps\n'
                '| Trap | Wrong Exemplar | Consequence | Safe Alternative |\n'
                '| --- | --- | --- | --- |\n'
                '| Skip check | `src/sale.py#L1` | Bad total | Use `checkout()` (`src/sale.py#L1`) |\n'
            )
            (docs / 'patterns' / 'code-patterns.md').write_text(
                '# Code\n```mapper-routing\n{"id":"patterns:code","aliases":[],"sources":[{"role":"writer","path":"src/sale.py","locator":"checkout"}],"related":[]}\n```\n\n## Pattern\nUses [src/sale.py](src/sale.py#L1).\n\n' + trap_table
            )
            (docs / 'patterns' / 'feature-wiring.md').write_text(
                '# Wiring\n```mapper-routing\n{"id":"patterns:wiring","aliases":[],"sources":[{"role":"entrypoint","path":"src/sale.py","locator":"checkout"}],"related":[]}\n```\n\n## Touch\nUses [src/sale.py](src/sale.py#L1).\n\n' + trap_table
            )
            (docs / 'patterns' / 'testing-patterns.md').write_text(
                '# Tests\n```mapper-routing\n{"id":"patterns:testing","aliases":[],"sources":[{"role":"observer","path":"src/product.py","locator":"get_price"}],"related":[]}\n```\n\n## Test\nUses [src/product.py](src/product.py#L1).\n\n' + trap_table
            )

            # One-way link from sale -> product without reciprocal link on product fails
            (docs / 'domains' / 'sale' / 'checkout.md').write_text(
                '# Sale Checkout\n```mapper-routing\n'
                '{"id":"sale:checkout","aliases":[],"sources":[{"role":"writer","path":"src/sale.py","locator":"checkout"}],"related":[{"target":"product:catalog","when":"Reads product price"}]}\n'
                '```\n\n## Flow\nCalls [src/sale.py](src/sale.py#L1).\n'
            )
            (docs / 'domains' / 'product' / 'catalog.md').write_text(
                '# Product Catalog\n```mapper-routing\n'
                '{"id":"product:catalog","aliases":[],"sources":[{"role":"observer","path":"src/product.py","locator":"get_price"}],"related":[]}\n'
                '```\n\n## Pricing\nReads [src/product.py](src/product.py#L1).\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":['
                '{"id":"sale:checkout#flow","path":"domains/sale/checkout.md#flow"},'
                '{"id":"product:catalog#pricing","path":"domains/product/catalog.md#pricing"},'
                '{"id":"patterns:code#pattern","path":"patterns/code-patterns.md#pattern"},'
                '{"id":"patterns:wiring#touch","path":"patterns/feature-wiring.md#touch"},'
                '{"id":"patterns:testing#test","path":"patterns/testing-patterns.md#test"}'
                '],"edges":['
                '{"source":"sale:checkout#flow","target":"product:catalog#pricing","relation":"requires","condition":"reads price"},'
                '{"source":"patterns:code#pattern","target":"sale:checkout#flow","relation":"implemented_by","condition":"ok"},'
                '{"source":"patterns:wiring#touch","target":"sale:checkout#flow","relation":"requires","condition":"ok"},'
                '{"source":"patterns:testing#test","target":"product:catalog#pricing","relation":"requires","condition":"ok"}'
                ']}'
            )
            sync_documents(docs)
            errs = validate_map(docs, root, require_patterns=True)
            self.assertTrue(any('lacks reciprocal related link' in e for e in errs))
            self.assertTrue(any('missing reciprocal related target' in e for e in errs))

            # Adding reciprocal link on product passes
            (docs / 'domains' / 'product' / 'catalog.md').write_text(
                '# Product Catalog\n```mapper-routing\n'
                '{"id":"product:catalog","aliases":[],"sources":[{"role":"observer","path":"src/product.py","locator":"get_price"}],"related":[{"target":"sale:checkout","when":"Inbound consumer: reads price"}]}\n'
                '```\n\n## Pricing\nReads [src/product.py](src/product.py#L1).\n\n## Downstream Consumers\n- [Sale Checkout](domains/sale/checkout.md#flow)\n'
            )
            sync_documents(docs)
            self.assertEqual(validate_map(docs, root, require_patterns=True), [])

    def test_facts_extractor_scripts_env_test_pairing_and_fan_in(self):
        import json
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'package.json').write_text('{"name":"demo","scripts":{"test":"vitest"}}', encoding='utf-8')
            (root / 'src').mkdir()
            (root / 'src' / 'core.ts').write_text('export const x = process.env.API_URL || "1";\n', encoding='utf-8')
            (root / 'src' / 'app.ts').write_text('import { x } from "./core";\nexport const y = x;\n', encoding='utf-8')
            (root / 'src' / 'core.spec.ts').write_text('import { x } from "./core";\nconsole.log(x);\n', encoding='utf-8')
            out_json = root / 'facts.json'
            res = subprocess.run(
                [sys.executable, str(HELPER), 'facts', '--source', str(root), '--out', str(out_json)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            facts = json.loads(out_json.read_text(encoding='utf-8'))
            self.assertEqual(facts['scripts']['package.json']['test'], 'vitest')
            self.assertEqual(facts['env_keys']['API_URL'], ['src/core.ts'])
            self.assertEqual(facts['test_pairing']['src/core.ts'], ['src/core.spec.ts'])
            self.assertEqual(facts['fan_in']['src/core.ts'], 1)

    def test_anti_stub_and_anti_dump_gates(self):
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'npc.ts').write_text('export function canInteract() { return true; }\n')
            (root / 'src' / 'npc.spec.ts').write_text('it("works", () => {});\n')
            docs = root / 'docs'
            (docs / 'domains' / 'core').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\n')
            (docs / '.digest.md').write_text('# Digest\n')
            (docs / 'domains' / 'core' / 'npc.md').write_text(
                '# Core / Npc\n\n```mapper-routing\n'
                '{"id":"domain:core-npc","aliases":[],"sources":[{"role":"entrypoint","path":"src/npc.ts","locator":"canInteract"}],"related":[]}\n'
                '```\n\n## Source responsibilities\n\n'
                '- [src/npc.ts](src/npc.ts#L1) — `canInteract` (L1).\n\n'
                '## Verification\n\nSee the [test specifications](npc-tests.md) for observed assertions.\n'
            )
            dump_blocks = "\n".join(
                f"<details>\n<summary>case {i}</summary>\n\n```ts\nit('case {i}', () => {{\n  expect(true).toBe(true);\n}});\n```\n\n</details>\n"
                for i in range(45)
            )
            (docs / 'domains' / 'core' / 'npc-tests.md').write_text(
                '# Core / Npc Tests\n\n```mapper-routing\n'
                '{"id":"domain:core-npc-tests","aliases":[],"sources":[{"role":"test","path":"src/npc.spec.ts","locator":"#L1"}],"related":[]}\n'
                '```\n\n## Assertions\n\n[src/npc.spec.ts](src/npc.spec.ts#L1)\n\n' + dump_blocks
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"domain:core-npc#src","path":"domains/core/npc.md#source-responsibilities"},'
                '{"id":"domain:core-npc-tests#a","path":"domains/core/npc-tests.md#assertions"}],'
                '"edges":[{"source":"domain:core-npc#src","target":"domain:core-npc-tests#a","relation":"verified_by","condition":"ok"}]}'
            )
            sync_documents(docs)
            errs = validate_map(docs, root)
            self.assertTrue(any('symbol-index stub' in e for e in errs), errs)
            self.assertTrue(any('verbatim test-code dump' in e for e in errs), errs)

    def test_mixed_source_ratio_cap_section_sign_and_facts_grounding(self):
        import json
        import subprocess
        import sys
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            for i in range(7):
                (root / 'src' / f'mod{i}.ts').write_text(
                    f'export const MAX_CAP_{i} = 10;\nexport function run{i}() {{ return {{ ok: false, error: "bad_input_{i}" }}; }}\n'
                )
            (root / 'src' / 'mod0.spec.ts').write_text('it("ok", () => {});\n')
            facts_path = root / 'facts.json'
            f_res = subprocess.run(
                [sys.executable, str(HELPER), 'facts', '--source', str(root), '--out', str(facts_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(f_res.returncode, 0, f_res.stderr)
            facts = json.loads(facts_path.read_text(encoding='utf-8'))
            self.assertEqual(facts['file_facts']['src/mod0.ts']['constants']['MAX_CAP_0'], '10')
            self.assertIn('bad_input_0', facts['file_facts']['src/mod0.ts']['error_literals'])

            docs = root / 'docs'
            (docs / 'domains' / 'core').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\n')
            (docs / '.digest.md').write_text('# Digest\n')
            sources_json = json.dumps(
                [{'role': 'test', 'path': 'src/mod0.spec.ts', 'locator': '#L1'}]
                + [{'role': 'observer', 'path': f'src/mod{i}.ts', 'locator': f'run{i}'} for i in range(7)]
            )
            bullets = '\n'.join(f'- [src/mod{i}.ts](src/mod{i}.ts#L2) — `run{i}` (L2)' for i in range(7))
            (docs / 'domains' / 'core' / 'catchall.md').write_text(
                f'# Catchall\n\n```mapper-routing\n{{"id":"core:catchall","aliases":[],"sources":{sources_json},"related":[]}}\n```\n\n'
                f'Uses §mod0§.\n\n[src/mod0.spec.ts](src/mod0.spec.ts#L1)\n{bullets}\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"core:catchall#c","path":"domains/core/catchall.md#catchall"}],'
                '"edges":[{"source":"core:catchall#c","target":"core:catchall#c","relation":"verified_by","condition":"ok"}]}'
            )
            sync_documents(docs)
            errs = validate_map(docs, root, facts_path=facts_path)
            self.assertTrue(any('invalid §...§ delimiter' in e for e in errs), errs)
            self.assertTrue(any('exceed per-page cap (6)' in e for e in errs), errs)
            self.assertTrue(any('symbol-index stub' in e for e in errs), errs)
            self.assertTrue(any('omits error literal(s) from src/mod0.ts: bad_input_0' in e for e in errs), errs)
            self.assertTrue(any('omits exported constant(s) from src/mod0.ts' in e for e in errs), errs)

    def test_level_minus_one_flows_compilation_and_gates(self):
        import json
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'ui.ts').write_text('export function clickBuy() {}\n')
            (root / 'src' / 'shop.ts').write_text('export function buyItem() {}\n')
            (root / 'src' / 'e2e.spec.ts').write_text('it("buys", () => {});\n')
            docs = root / 'docs'
            (docs / 'domains' / 'client').mkdir(parents=True)
            (docs / 'domains' / 'server').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\n')
            (docs / '.digest.md').write_text('# Digest\n')
            (docs / 'domains' / 'client' / 'ui.md').write_text(
                '# UI\n\n```mapper-routing\n'
                '{"id":"client:ui","aliases":[],"sources":[{"role":"entrypoint","path":"src/ui.ts","locator":"clickBuy"}],"related":[{"target":"server:shop","when":"Sends buy"}]}\n'
                '```\n\n`clickBuy` dispatches a buy request from [src/ui.ts](src/ui.ts#L1).\n'
            )
            (docs / 'domains' / 'server' / 'shop.md').write_text(
                '# Shop\n\n```mapper-routing\n'
                '{"id":"server:shop","aliases":[],"sources":[{"role":"writer","path":"src/shop.ts","locator":"buyItem"}],"related":[{"target":"client:ui","when":"Downstream"}]}\n'
                '```\n\n`buyItem` validates funds and updates inventory in [src/shop.ts](src/shop.ts#L1).\n\n## Downstream Consumers\n- [UI](domains/client/ui.md)\n'
            )
            (docs / 'domains' / 'server' / 'e2e-tests.md').write_text(
                '# E2E Tests\n\n```mapper-routing\n'
                '{"id":"server:e2e","aliases":[],"sources":[{"role":"test","path":"src/e2e.spec.ts","locator":"#L1"}],"related":[]}\n'
                '```\n\nVerifies [src/e2e.spec.ts](src/e2e.spec.ts#L1).\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":['
                '{"id":"client:ui#click","path":"domains/client/ui.md#ui"},'
                '{"id":"server:shop#buy","path":"domains/server/shop.md#shop"},'
                '{"id":"server:e2e#t","path":"domains/server/e2e-tests.md#e2e-tests"}'
                '],"edges":['
                '{"source":"server:shop#buy","target":"server:e2e#t","relation":"verified_by","condition":"buys"}'
                ']}'
            )
            (docs / 'flows.md').write_text(
                '# System Flows\n\n'
                '| Flow (Actor + Trigger -> Outcome) | Level 0 Hops | E2E / Integration Spec |\n'
                '| --- | --- | --- |\n'
                '| Player clicks buy -> item granted | `client:ui#click` -> `server:shop#buy` | `server:e2e#t` |\n'
            )
            sync_documents(docs)
            graph = json.loads((docs / '.graph.json').read_text(encoding='utf-8'))
            biz_nodes = [n for n in graph['nodes'] if n.get('layer') == 'business']
            self.assertEqual(len(biz_nodes), 1)
            self.assertEqual(biz_nodes[0]['id'], 'scenario:player-clicks-buy---item-granted')
            self.assertEqual([e for e in validate_map(docs, root) if 'flows.md' in e], [])

            # Single-layer flow + src/ citation must fail validate_map
            (docs / 'flows.md').write_text(
                '# System Flows\n\n'
                '| Flow | Level 0 Hops | E2E |\n'
                '| --- | --- | --- |\n'
                '| Bad flow | `server:shop#buy` -> `server:shop#buy` | `src/e2e.spec.ts#L1` |\n'
            )
            bad_errs = validate_map(docs, root)
            self.assertTrue(any('src/...#Lx-Ly' in e for e in bad_errs), bad_errs)
            self.assertTrue(any('span >= 2 distinct layers' in e for e in bad_errs), bad_errs)

    def test_adaptive_use_cases_compilation_and_boundary_gates(self):
        import json
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'shop.ts').write_text('export function buyItem() {}\n')
            docs = root / 'docs'
            (docs / 'domains' / 'server').mkdir(parents=True)
            (docs / 'use-cases').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\n')
            (docs / '.digest.md').write_text('# Digest\n')
            (docs / 'domains' / 'server' / 'shop.md').write_text(
                '# Shop\n\n```mapper-routing\n'
                '{"id":"server:shop","aliases":[],"sources":[{"role":"writer","path":"src/shop.ts","locator":"buyItem"}],"related":[]}\n'
                '```\n\n`buyItem` updates inventory in [src/shop.ts](src/shop.ts#L1).\n'
            )
            (docs / 'use-cases' / 'buy-item.md').write_text(
                '# Buy Item\n\n```mapper-routing\n'
                '{"id":"uc:buy-item","aliases":["buy item"],"sources":[],"related":[{"target":"server:shop","when":"Executes purchase"}]}\n'
                '```\n\n## Goal & Actors\nA player in town purchases an item from an NPC merchant to equip or consume it.\n\n'
                '## Business Rules\n- Enforced by [server:shop](../domains/server/shop.md): requires sufficient adena before deducting currency and adding the item to player inventory.\n- Atomic rejection: insufficient funds fail before any mutation with no partial state saved.\n\n'
                '## Scenarios & Test Matrix\n| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |\n'
                '| --- | --- | --- | --- | --- | --- | --- |\n'
                '| Success | `UC-BUY-01` | `adena: 1000, price: 103` | Player buys 1 item | `adena: 897` saved and item added to inventory | [shop](../domains/server/shop.md) | `unit-only` |\n'
            )
            (docs / '.graph.json').write_text(
                '{"nodes":[{"id":"server:shop#buy","path":"domains/server/shop.md#shop"}],"edges":[]}'
            )
            sync_documents(docs)
            graph = json.loads((docs / '.graph.json').read_text(encoding='utf-8'))
            uc_nodes = [n for n in graph['nodes'] if n.get('id') == 'uc:buy-item']
            self.assertEqual(len(uc_nodes), 1)
            self.assertEqual(uc_nodes[0]['layer'], 'business')
            self.assertEqual([e for e in validate_map(docs, root) if 'use-cases' in e], [])

            # Forbidden automated-tests/ dir and src/ citation must fail
            (docs / 'use-cases' / 'buy-item').mkdir()
            (docs / 'use-cases' / 'buy-item' / 'automated-tests').mkdir()
            (docs / 'use-cases' / 'buy-item.md').write_text(
                '# Buy Item\n\n```mapper-routing\n'
                '{"id":"uc:buy-item","aliases":[],"sources":[],"related":[]}\n'
                '```\n\nSee `src/shop.ts#L1`.\n'
            )
            bad_errs = validate_map(docs, root)
            self.assertTrue(any('automated-tests/' in e for e in bad_errs), bad_errs)
            self.assertTrue(any('not source files' in e for e in bad_errs), bad_errs)
            self.assertTrue(any('## Goal & Actors' in e for e in bad_errs), bad_errs)

    def test_use_cases_quality_and_completeness_gates_with_facts(self):
        import json
        import subprocess
        import sys
        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'client.ts').write_text("export function sendBuy(r: any) { r.send('buy', {}); }\n")
            (root / 'src' / 'shop.ts').write_text(
                "export function reg(r: any) { r.onMessage('buy', () => {}); }\n"
                "export function buyItem() { return { ok: false, error: 'insufficient_adena' }; }\n"
            )
            facts_path = root / 'facts.json'
            subprocess.run(
                [sys.executable, str(HELPER), 'facts', '--source', str(root), '--out', str(facts_path)],
                check=True, capture_output=True, text=True,
            )
            docs = root / 'docs'
            (docs / 'domains' / 'server').mkdir(parents=True)
            (docs / 'use-cases').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\n')
            (docs / '.digest.md').write_text('# Digest\n')
            (docs / 'domains' / 'server' / 'shop.md').write_text(
                '# Shop\n\n```mapper-routing\n'
                '{"id":"server:shop","aliases":[],"sources":[{"role":"writer","path":"src/shop.ts","locator":"buyItem"}],"related":[]}\n'
                '```\n\n## Rules\n\n`buyItem` handles `buy` and returns `insufficient_adena` in [src/shop.ts](src/shop.ts#L2).\n'
            )
            (docs / 'use-cases' / 'other.md').write_text(
                '# Other\n\n```mapper-routing\n'
                '{"id":"uc:other","aliases":[],"sources":[],"related":[]}\n'
                '```\n\n## Goal & Actors\nOther.\n\n## Business Rules\n- Broken [bad](../domains/server/missing.md#nope)\n'
                '- Link [shop](../domains/server/shop.md#missing-anchor)\n\n'
                '## Scenarios & Test Matrix\n'
                '| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |\n'
                '| --- | --- | --- | --- | --- | --- | --- |\n'
                '| Happy | `UC-1` | `-` | Buy | OK | `TBD` | `unit-only` |\n'
            )
            (docs / '.graph.json').write_text('{"nodes":[{"id":"server:shop#rules","path":"domains/server/shop.md#rules"}],"edges":[]}')
            sync_documents(docs)
            errs = validate_map(docs, root, facts_path=facts_path)
            self.assertTrue(any('broken docs link' in e for e in errs), errs)
            self.assertTrue(any('missing anchor #missing-anchor' in e for e in errs), errs)
            self.assertTrue(any('placeholder Preconditions & Test Data' in e for e in errs), errs)
            self.assertTrue(any('placeholder Automated Test' in e for e in errs), errs)
            self.assertTrue(any('requires >= 2 rows' in e for e in errs), errs)

            # Uncovered flow_seed 'buy' when use-case doesn't link shop.md or mention 'buy'
            (docs / 'use-cases' / 'other.md').write_text(
                '# Other\n\n```mapper-routing\n'
                '{"id":"uc:other","aliases":[],"sources":[],"related":[]}\n'
                '```\n\n## Goal & Actors\nOther.\n\n## Business Rules\n- See [map](../README.md)\n\n'
                '## Scenarios & Test Matrix\n'
                '| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |\n'
                '| --- | --- | --- | --- | --- | --- | --- |\n'
                '| S1 | `UC-1` | `x=1` | Do | Ok | `spec` | `unit-only` |\n'
            )
            errs2 = validate_map(docs, root, facts_path=facts_path)
            self.assertTrue(any("wired flow_seed 'buy'" in e for e in errs2), errs2)

    def test_domain_fragmentation_gate_and_scenario_dedup(self):
        import json

        mod = runpy.run_path(str(HELPER))
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src').mkdir()
            (root / 'src' / 'a.py').write_text('def a(): return 1\n')
            docs = root / 'docs'
            (docs / 'domains' / 'orders').mkdir(parents=True)
            (docs / 'configuration').mkdir(parents=True)
            (docs / 'use-cases').mkdir(parents=True)
            (docs / 'patterns').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\nSee [patterns](patterns/code-patterns.md).\n')
            (docs / '.digest.md').write_text('# Digest\nSee [patterns](patterns/code-patterns.md).\n')
            (docs / 'configuration' / 'env.md').write_text(
                '# Env\n\n```mapper-routing\n{"id":"cfg:env","aliases":[],"sources":[],"related":[]}\n```\n\n## Vars\nConfig.\n'
            )

            # 3 micro-stub files in domains/orders/ (<15 prose lines or <450 prose chars) fail
            for name in ('one', 'two', 'three'):
                (docs / 'domains' / 'orders' / f'{name}.md').write_text(
                    f'# {name}\n\n```mapper-routing\n'
                    f'{{"id":"orders:{name}","aliases":[],"sources":[{{"role":"writer","path":"src/a.py","locator":"a"}}],"related":[]}}\n'
                    f'```\n\nShort note on [src/a.py](src/a.py#L1).\n'
                )
            # use-case linking configuration/ is accepted; colliding flow slugs deduplicate
            (docs / 'use-cases' / 'cfg.md').write_text(
                '# Config Use Case\n\n```mapper-routing\n{"id":"uc:cfg","aliases":[],"sources":[],"related":[{"target":"cfg:env","when":"Config"}]}\n```\n\n'
                '## Goal & Actors\nAn administrator configures runtime environment keys before starting the service so boundaries boot safely.\n\n## Business Rules\n- Uses [Env](../configuration/env.md#vars) to validate all required database connection strings, ports, and feature flags at startup.\n- Atomic failure: missing required keys fail boot immediately with no partial state persisted.\n\n'
                '## Scenarios & Test Matrix\n| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |\n'
                '| --- | --- | --- | --- | --- | --- | --- |\n| S1 | `UC-1` | `x=1` | Admin sets env | Saved configuration active and error free | [Env](../configuration/env.md#vars) | `unit-only` |\n'
            )
            (docs / 'flows.md').write_text(
                '# Flows\n\n| Flow (Actor + Trigger -> Outcome) | Level 0 Hops | E2E / Integration Spec |\n'
                '| --- | --- | --- |\n'
                '| Create Order (API) | orders:one, cfg:env | unit-only |\n'
                '| Create Order - API | orders:two, cfg:env | unit-only |\n'
            )
            (docs / '.graph.json').write_text('{"nodes":[],"edges":[]}')
            sync_documents(docs)
            graph = json.loads((docs / '.graph.json').read_text(encoding='utf-8'))
            scen_ids = [n['id'] for n in graph['nodes'] if n.get('id', '').startswith('scenario:')]
            self.assertEqual(len(scen_ids), 2)
            self.assertEqual(len(set(scen_ids)), 2)

            errs = validate_map(docs, root)
            self.assertTrue(any('fragmented micro-pages' in e for e in errs), errs)
            self.assertFalse(any('use-cases/cfg.md' in e for e in errs), errs)

            # Replacing with substantive prose (>= 15 lines and >= 450 chars) clears fragmentation
            long_body = '\n'.join(f'Rule {i}: validates order state transition and persists audit trail [src/a.py](src/a.py#L1).' for i in range(16))
            for name in ('one', 'two', 'three'):
                (docs / 'domains' / 'orders' / f'{name}.md').write_text(
                    f'# {name}\n\n```mapper-routing\n'
                    f'{{"id":"orders:{name}","aliases":[],"sources":[{{"role":"writer","path":"src/a.py","locator":"a"}}],"related":[]}}\n'
                    f'```\n\n{long_body}\n'
                )
            errs_ok = validate_map(docs, root)
            self.assertFalse(any('fragmented micro-pages' in e for e in errs_ok), errs_ok)

    def test_polyglot_flow_seeds_and_uc_stub_link_gates(self):
        import json
        mod = runpy.run_path(str(HELPER))
        extract_facts = mod['_extract_facts']
        validate_map = mod['validate_map']
        sync_documents = mod['sync_documents']
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'src' / 'Catalog').mkdir(parents=True)
            (root / 'src' / 'Customers').mkdir(parents=True)
            (root / 'src' / 'Worker').mkdir(parents=True)
            (root / 'src' / 'GoSvc').mkdir(parents=True)
            (root / 'src' / 'Catalog' / 'ProductMapper.cs').write_text(
                'public class ProductMapper {\n'
                '  public object Map() => new ProductCreated(1);\n'
                '  public void Check() { throw new MissingCategoryException("nope"); throw new MaxStockException("max"); }\n'
                '}\n'
            )
            (root / 'src' / 'Customers' / 'ProductCreatedConsumer.cs').write_text(
                'public class ProductCreatedConsumer : IConsumer<ProductCreated> {\n'
                '  public void Consume() { throw new DuplicateSubException("dup"); }\n'
                '}\n'
            )
            (root / 'src' / 'GoSvc' / 'pub.go').write_text('func pub() { w := NewWriter(); _ = Topic: "orders.v1" }\n')
            (root / 'src' / 'GoSvc' / 'sub.go').write_text('func sub() { r := NewReader(); _ = Topic: "orders.v1" }\n')
            (root / 'src' / 'Worker' / 'tasks.py').write_text('@app.task\ndef send_email(uid):\n    raise MailError("fail")\n')
            (root / 'src' / 'Worker' / 'caller.py').write_text('def trigger():\n    send_email.delay(1)\n')

            facts = extract_facts(root)
            seeds = facts['flow_seeds']
            self.assertIn('ProductCreated', seeds)
            self.assertIn('src/Catalog/ProductMapper.cs', seeds['ProductCreated']['senders'])
            self.assertIn('src/Customers/ProductCreatedConsumer.cs', seeds['ProductCreated']['handlers'])
            self.assertIn('orders.v1', seeds)
            self.assertIn('send_email', seeds)
            self.assertIn('MissingCategoryException', facts['file_facts']['src/Catalog/ProductMapper.cs']['error_literals'])

            facts_path = root / 'facts.json'
            facts_path.write_text(json.dumps(facts), encoding='utf-8')
            docs = root / 'docs'
            (docs / 'domains' / 'catalog').mkdir(parents=True)
            (docs / 'use-cases').mkdir(parents=True)
            (docs / 'README.md').write_text('# Map\n')
            (docs / '.digest.md').write_text('# Digest\n')
            (docs / 'domains' / 'catalog' / 'products.md').write_text(
                '# Products\n\n```mapper-routing\n'
                '{"id":"catalog:products","aliases":[],"sources":[{"role":"enforcement","path":"src/Catalog/ProductMapper.cs","locator":"ProductMapper"},{"role":"observer","path":"src/Customers/ProductCreatedConsumer.cs","locator":"ProductCreatedConsumer"}],"related":[]}\n'
                '```\n\n## Rules\nHandles `ProductCreated`, `MissingCategoryException`, `MaxStockException`, `DuplicateSubException` in [src/Catalog/ProductMapper.cs](src/Catalog/ProductMapper.cs#L1) and [src/Customers/ProductCreatedConsumer.cs](src/Customers/ProductCreatedConsumer.cs#L1).\n'
            )
            (docs / 'use-cases' / 'products.md').write_text(
                '# Products UC\n\n```mapper-routing\n'
                '{"id":"uc:products","aliases":[],"sources":[],"related":[]}\n'
                '```\n\n## Goal & Actors\nSync products.\n\n## Business Rules\nSee [products](../domains/catalog/products.md#rules).\n\n'
                '## Scenarios & Test Matrix\n'
                '| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |\n'
                '| --- | --- | --- | --- | --- | --- | --- |\n'
                '| Happy | `P-1` | `id=1` | Create | Synced | `some_plain_test_name` | `ok` |\n'
                '| Fail | `P-2` | `id=0` | Create | Reject | No automated spec | `source` |\n'
            )
            (docs / '.graph.json').write_text('{"nodes":[{"id":"catalog:products#rules","path":"domains/catalog/products.md#rules"}],"edges":[]}')
            sync_documents(docs)
            errs = validate_map(docs, root, facts_path=facts_path)
            self.assertTrue(any('Automated Test must link a Level 0 test doc' in e for e in errs), errs)
            self.assertTrue(any('requires >= 3 rows' in e for e in errs), errs)
            self.assertTrue(any('non-empty mapper-routing.related' in e for e in errs), errs)
            self.assertTrue(any('## Business Rules requires >= 2' in e for e in errs), errs)
            self.assertTrue(any('## Goal & Actors requires >= 10 words' in e for e in errs), errs)
            self.assertTrue(any('Stimulus too vague' in e for e in errs), errs)
            self.assertTrue(any('Expected Outcome too vague' in e for e in errs), errs)
