import pathlib
import contextlib
import io
import shutil
import uuid
import unittest
from unittest.mock import patch

import sync_skills


@contextlib.contextmanager
def temporary_directory():
    # Default mkdir permissions remain accessible inside Windows managed sandboxes.
    root = sync_skills.ROOT_DIR / ("sync-test-" + uuid.uuid4().hex)
    root.mkdir()
    try:
        yield root
    finally:
        shutil.rmtree(root)


class SyncSkillsTests(unittest.TestCase):
    def test_renamed_skills_are_only_removed_when_explicitly_requested(self):
        with temporary_directory() as root:
            root = pathlib.Path(root)
            source = root / 'source'
            (source / 'new-scope').mkdir(parents=True)
            (source / 'new-scope' / 'SKILL.md').write_text('name: new-scope')
            destination = root / 'destination'
            destination.mkdir()
            for name in ('blueprint', 'forge', 'unrelated'):
                (destination / name).mkdir()
                (destination / name / 'SKILL.md').write_text(name)

            def run(*flags):
                args = ['sync_skills.py', '--target', 'codex', '--skill', 'new-scope', *flags]
                with patch.object(sync_skills, 'REPO_SKILLS', source), \
                     patch.object(sync_skills, 'TARGETS', {'codex': destination}), \
                     patch('sys.argv', args), contextlib.redirect_stdout(io.StringIO()):
                    sync_skills.main()

            run('--dry-run', '--prune-renamed')
            self.assertTrue((destination / 'blueprint').exists())
            self.assertFalse((destination / 'new-scope').exists())
            run()
            self.assertTrue((destination / 'blueprint').exists())
            self.assertTrue((destination / 'new-scope').exists())
            run('--prune-renamed')
            self.assertFalse((destination / 'blueprint').exists())
            self.assertTrue((destination / 'forge').exists())
            self.assertTrue((destination / 'unrelated').exists())

    def test_mapper_policy_renders_for_all_targets_without_changing_source(self):
        with temporary_directory() as root:
            source = pathlib.Path(root) / 'source'
            source.mkdir()
            token = b'{{PROJECT_MAPPER_SEMANTIC_WORKER_POLICY}}'
            (source / 'SKILL.md').write_bytes(token)
            expected = {'antigravity': b'flash', 'codex': b'gpt-6-luna',
                        'claude': b'haiku-5.5', 'opencode': b'haiku-5.5'}
            for target, model in expected.items():
                dest = pathlib.Path(root) / target
                sync_skills.sync_single_skill(source, dest, target_name=target)
                rendered = (dest / 'SKILL.md').read_bytes()
                self.assertIn(model, rendered)
                self.assertNotIn(token, rendered)
                self.assertIn(b'semantic', rendered.lower())
            self.assertEqual((source / 'SKILL.md').read_bytes(), token)

    def test_unknown_target_with_mapper_policy_fails_before_mutation(self):
        with temporary_directory() as root:
            source = pathlib.Path(root) / 'source'
            source.mkdir()
            (source / 'SKILL.md').write_bytes(b'{{PROJECT_MAPPER_SEMANTIC_WORKER_POLICY}}')
            dest = pathlib.Path(root) / 'dest'
            with self.assertRaises(ValueError):
                sync_skills.sync_single_skill(source, dest, target_name='unknown')
            self.assertFalse(dest.exists())

    def test_both_provider_policies_render_in_the_same_file(self):
        with temporary_directory() as root:
            source = pathlib.Path(root) / 'source'
            source.mkdir()
            (source / 'SKILL.md').write_bytes(sync_skills.FAST_CODE_POLICY_TOKEN + b'\n' +
                                               sync_skills.SEMANTIC_WORKER_POLICY_TOKEN)
            dest = pathlib.Path(root) / 'dest'
            sync_skills.sync_single_skill(source, dest, target_name='codex')
            content = (dest / 'SKILL.md').read_bytes()
            self.assertNotIn(sync_skills.FAST_CODE_POLICY_TOKEN, content)
            self.assertNotIn(sync_skills.SEMANTIC_WORKER_POLICY_TOKEN, content)
            self.assertIn(b'builder', content)
            self.assertIn(b'semantic investigation', content)

    def test_actual_mapper_documents_direct_use_and_precedence(self):
        content = (sync_skills.REPO_SKILLS / 'project-mapper' / 'SKILL.md').read_text(encoding='utf-8')
        self.assertIn('User instructions and host capabilities take precedence', content)
        self.assertIn('canonical skill directly', content)
        self.assertIn('report the requested and actual configuration', content)
        self.assertIn(sync_skills.SEMANTIC_WORKER_POLICY_TOKEN.decode(), content)

    def test_discovery(self):
        self.assertIn("ask-claude", sync_skills.get_available_skills())

    def test_only_initialized_forks_supply_optional_skills(self):
        with temporary_directory() as root:
            root = pathlib.Path(root)
            x100 = root / '100x' / 'skills'
            rea = root / 'rea' / 'reverse-engineer-anything'
            unslop = root / '100x' / 'unslop-text'
            phone = root / 'phone' / 'phone-harness'
            for skill in (x100 / '100x', x100 / 'qa-scope', rea, unslop, phone):
                skill.mkdir(parents=True)
                (skill / 'SKILL.md').write_text(f'name: {skill.name}')
            with patch.object(sync_skills, 'X100_SKILLS', x100), \
                 patch.object(sync_skills, 'REA_SKILL', rea), \
                 patch.object(sync_skills, 'UNSLOP_SKILL', unslop), \
                 patch.object(sync_skills, 'PHONE_SKILL', phone):
                core = sync_skills.get_skill_sources(())
                for skill in ('100x', 'reverse-engineer-anything', 'unslop-text', 'phone-harness'):
                    self.assertNotIn(skill, core)
                sources = sync_skills.get_skill_sources({'100x', 'rea', 'phone-harness'})
                self.assertEqual(sources['qa-scope'], sync_skills.REPO_SKILLS / 'qa-scope')
                self.assertEqual(sources['100x'], x100 / '100x')
                self.assertEqual(sources['reverse-engineer-anything'], rea)
                self.assertEqual(sources['unslop-text'], unslop)
                self.assertEqual(sources['phone-harness'], phone)

    def test_optional_skill_can_be_copied_without_its_runtime(self):
        with temporary_directory() as root:
            root = pathlib.Path(root)
            checkout = root / 'checkout'
            source = checkout / 'skills' / 'phone-harness'
            launcher = pathlib.Path('scripts/run_phone_harness.py')
            (source / 'scripts').mkdir(parents=True)
            (source / 'SKILL.md').write_bytes(b'Standalone skill')
            (source / launcher).write_bytes(b'# Launcher')
            (checkout / 'pyproject.toml').write_bytes(b'[project]')
            (checkout / 'src').mkdir()
            dest = root / 'agent' / 'phone-harness'
            sync_skills.sync_single_skill(source, dest, target_name='codex')
            self.assertEqual((dest / 'SKILL.md').read_bytes(), (source / 'SKILL.md').read_bytes())
            self.assertEqual((dest / launcher).read_bytes(), (source / launcher).read_bytes())
            self.assertFalse((dest / 'src').exists())
            self.assertFalse((dest / 'pyproject.toml').exists())

    def test_render_and_dry_run_for_every_provider(self):
        with temporary_directory() as root:
            root = pathlib.Path(root)
            source = root / "source"
            source.mkdir()
            original = b"before\r\n" + sync_skills.FAST_CODE_POLICY_TOKEN * 2 + b"\r\nafter"
            (source / "SKILL.md").write_bytes(original)
            (source / "asset.bin").write_bytes(b"\x00\xff\x80")
            for target, policy in sync_skills.FAST_CODE_PROVIDER_POLICIES.items():
                destination = root / target
                plan = sync_skills.sync_single_skill(source, destination, True, target)
                self.assertIn(target, plan)
                self.assertFalse(destination.exists())
                sync_skills.sync_single_skill(source, destination, target_name=target)
                self.assertEqual((destination / "SKILL.md").read_bytes(),
                                 original.replace(sync_skills.FAST_CODE_POLICY_TOKEN, policy.encode()))
                self.assertEqual((destination / "asset.bin").read_bytes(), b"\x00\xff\x80")
                (destination / "stale").touch()
                before = (destination / "SKILL.md").read_bytes()
                sync_skills.sync_single_skill(source, destination, True, target)
                self.assertEqual((destination / "SKILL.md").read_bytes(), before)
                self.assertTrue((destination / "stale").exists())
                sync_skills.sync_single_skill(source, destination, target_name=target)
                self.assertFalse((destination / "stale").exists())
            self.assertEqual((source / "SKILL.md").read_bytes(), original)

    def test_unknown_provider_fails_before_mutation(self):
        with temporary_directory() as root:
            source = pathlib.Path(root) / "source"
            source.mkdir()
            (source / "SKILL.md").write_bytes(sync_skills.FAST_CODE_POLICY_TOKEN)
            destination = pathlib.Path(root) / "destination"
            with self.assertRaises(ValueError):
                sync_skills.sync_single_skill(source, destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
