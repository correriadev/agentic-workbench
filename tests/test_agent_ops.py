"""Unit and CLI tests for skills/agent-ops/ops_check.py."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
OPS_CHECK_PATH = REPO_ROOT / "skills" / "agent-ops" / "ops_check.py"


def load_ops_check():
    spec = importlib.util.spec_from_file_location("ops_check", OPS_CHECK_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AgentOpsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.docs = self.root / "docs"
        self.patterns = self.docs / "patterns"
        self.src = self.root / "src"
        self.ops = self.docs / ".ops"
        self.patterns.mkdir(parents=True)
        self.src.mkdir(parents=True)

        # Sample build manifest
        (self.root / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")

        # Sample source files
        (self.src / "orders.py").write_text(
            "def create_order(item):\n    return {'ok': True}\n",
            encoding="utf-8",
        )
        (self.src / "billing.py").write_text(
            "def charge():\n    return True\n",
            encoding="utf-8",
        )
        (self.src / "legacy.py").write_text(
            "def old_helper():\n    return 1\n",
            encoding="utf-8",
        )
        (self.src / "test_orders.py").write_text(
            "def test_create_order():\n    assert True\n",
            encoding="utf-8",
        )

        # Sample docs/patterns/code-patterns.md with mapper-routing + Do-Not-Copy Traps
        (self.patterns / "code-patterns.md").write_text(
            "# Code Patterns\n\n"
            "```mapper-routing\n"
            '{"id":"patterns:code","aliases":["code patterns"],'
            '"sources":['
            '{"role":"writer","path":"src/orders.py","locator":"create_order"},'
            '{"role":"test","path":"src/test_orders.py","locator":"test_create_order"}'
            '],"related":[]}\n'
            "```\n\n"
            "## Reusable Shared Primitives\n\nUse `create_order`.\n\n"
            "## Do-Not-Copy Traps\n\n"
            "| Trap | Anti-Pattern | Safe Alternative | Evidence |\n"
            "| --- | --- | --- | --- |\n"
            "| Direct SQL | Calling raw_sql() in handlers | Use Repository.save() | src/orders.py#L1-L2 |\n",
            encoding="utf-8",
        )

        # Billing doc (unverified writer -> untested_surface)
        (self.docs / "billing.md").write_text(
            "# Billing\n\n"
            "```mapper-routing\n"
            '{"id":"billing:core","aliases":["billing"],'
            '"sources":[{"role":"writer","path":"src/billing.py","locator":"charge"}],'
            '"related":[]}\n'
            "```\n\n"
            "## Rules\n\nCharges card.\n",
            encoding="utf-8",
        )

        # Legacy doc (contradicts -> doc_conflict)
        (self.docs / "legacy.md").write_text(
            "# Legacy\n\n"
            "```mapper-routing\n"
            '{"id":"legacy:old","aliases":["legacy"],'
            '"sources":[{"role":"observer","path":"src/legacy.py","locator":"old_helper"}],'
            '"related":[]}\n'
            "```\n\n"
            "## Status\n\nDeprecated.\n",
            encoding="utf-8",
        )

        graph = {
            "nodes": [
                {"id": "patterns:code#primitives", "path": "patterns/code-patterns.md#reusable-shared-primitives"},
                {"id": "billing:core#rules", "path": "billing.md#rules"},
                {"id": "legacy:old#status", "path": "legacy.md#status"},
            ],
            "edges": [
                {
                    "source": "patterns:code#primitives",
                    "target": "patterns:code#primitives",
                    "relation": "verified_by",
                    "condition": "test_create_order passes",
                },
                {
                    "source": "billing:core#rules",
                    "target": "billing:events#charged",
                    "relation": "publishes",
                    "condition": "OrderCharged",
                },
                {
                    "source": "legacy:old#status",
                    "target": "patterns:code#primitives",
                    "relation": "contradicts",
                    "condition": "Legacy doc disagrees with new pattern",
                },
            ],
            "documents": [
                {"id": "patterns:code", "path": "patterns/code-patterns.md", "title": "Code Patterns"},
                {"id": "billing:core", "path": "billing.md", "title": "Billing"},
                {"id": "legacy:old", "path": "legacy.md", "title": "Legacy"},
            ],
        }
        (self.docs / ".graph.json").write_text(json.dumps(graph), encoding="utf-8")

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(OPS_CHECK_PATH), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def _write_valid_routers(self):
        (self.root / "CLAUDE.md").write_text(
            "# Entry\nRead `AGENTS.md`. Run `drift` and `tripwire`.\n",
            encoding="utf-8",
        )
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n\n"
            "<!-- human-rules:start -->\n"
            "- MUST DO: Team rule without receipt is exempted here\n"
            "<!-- human-rules:end -->\n\n"
            "- MUST DO: Check risk gate before editing [ev: docs/.ops/risk-index.json]\n"
            "- SHOULD DO: Follow shared primitives without receipt tax\n\n"
            "| Intent | Playbook | Primary Docs |\n"
            "| --- | --- | --- |\n"
            "| Open / Unmatched | — (explore freely) | `docs/.digest.md` |\n",
            encoding="utf-8",
        )
        playbooks = self.ops / "playbooks"
        playbooks.mkdir(parents=True, exist_ok=True)
        (playbooks / "add-slice.md").write_text(
            "# Add Slice\n\n"
            "## Start Here\n"
            "- Inspect order writer: `src/orders.py`\n\n"
            "## Hard Invariants\n"
            "- MUST DO: Inspect order writer [ev: src/orders.py#L1-L2]\n"
            "- MUST NOT DO: Copy traps [ev: docs/patterns/code-patterns.md#do-not-copy-traps]\n",
            encoding="utf-8",
        )

    def test_compile_generates_artifacts_and_preserves_tripwire_regex(self):
        res = self._run_cli(
            "compile",
            "--docs", str(self.docs),
            "--source", str(self.src),
            "--out", str(self.ops),
        )
        self.assertEqual(res.returncode, 0, res.stderr)

        risk = json.loads((self.ops / "risk-index.json").read_text(encoding="utf-8"))
        self.assertEqual(risk["version"], 2)
        files = risk["files"]
        nodes = risk["nodes"]
        self.assertEqual(files["src/orders.py"]["gate"], "doc_conflict")
        self.assertEqual(files["src/legacy.py"]["gate"], "doc_conflict")
        self.assertEqual(files["src/billing.py"]["gate"], "untested_surface")
        self.assertIn("billing:events#charged", nodes[files["src/billing.py"]["node_id"]]["async_peers"])
        self.assertNotIn("src/test_orders.py", files)

        # Add pattern_regex, severity, target_paths, ignore_paths, scan_removed and re-compile
        trip_path = self.ops / "tripwires.json"
        trip = json.loads(trip_path.read_text(encoding="utf-8"))
        self.assertEqual(len(trip["tripwires"]), 1)
        self.assertEqual(trip["tripwires"][0]["trap"], "Direct SQL")
        self.assertEqual(trip["tripwires"][0]["severity"], "warn")
        self.assertEqual(trip["tripwires"][0]["target_paths"], ["**/*.py"])
        self.assertFalse(trip["tripwires"][0]["scan_removed"])
        trip["tripwires"][0]["pattern_regex"] = r"raw_sql\("
        trip["tripwires"][0]["severity"] = "block"
        trip["tripwires"][0]["target_paths"] = ["src/**/*.py"]
        trip["tripwires"][0]["ignore_paths"] = ["src/legacy.py"]
        trip["tripwires"][0]["scan_removed"] = True
        trip_path.write_text(json.dumps(trip, indent=2), encoding="utf-8")

        res2 = self._run_cli(
            "compile",
            "--docs", str(self.docs),
            "--source", str(self.src),
            "--out", str(self.ops),
        )
        self.assertEqual(res2.returncode, 0, res2.stderr)
        trip2 = json.loads(trip_path.read_text(encoding="utf-8"))
        self.assertEqual(trip2["tripwires"][0]["pattern_regex"], r"raw_sql\(")
        self.assertEqual(trip2["tripwires"][0]["severity"], "block")
        self.assertEqual(trip2["tripwires"][0]["target_paths"], ["src/**/*.py"])
        self.assertEqual(trip2["tripwires"][0]["ignore_paths"], ["src/legacy.py"])
        self.assertTrue(trip2["tripwires"][0]["scan_removed"])

        manifest = json.loads((self.ops / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("docs/.graph.json", manifest["inputs"]["docs"])
        self.assertIn("pyproject.toml", manifest["inputs"]["manifests"])
        self.assertIn("docs/.ops/risk-index.json", manifest["outputs"])

    def test_validate_enforces_byte_caps_and_receipts(self):
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self._write_valid_routers()
        sync_res = self._run_cli(
            "sync-manifest", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops)
        )
        self.assertEqual(sync_res.returncode, 0, sync_res.stderr)

        ok_res = self._run_cli(
            "validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops)
        )
        self.assertEqual(ok_res.returncode, 0, ok_res.stderr)

        # Byte cap breach on CLAUDE.md (> 512 B)
        (self.root / "CLAUDE.md").write_text("x" * 513, encoding="utf-8")
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 1)
        self.assertIn("512 B", res.stderr)
        self._write_valid_routers()

        # Missing receipt on MUST DO bullet
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n"
            "- MUST DO: Do something without evidence\n",
            encoding="utf-8",
        )
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 1)
        self.assertIn("missing [ev: ...] or [cmd: ...]", res.stderr)

        # Missing receipt on MUST NOT bullet
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n"
            "- MUST NOT: Skip evidence\n",
            encoding="utf-8",
        )
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 1)
        self.assertIn("missing [ev: ...] or [cmd: ...]", res.stderr)

        # Missing Open / Unmatched row in AGENTS.md
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n- SHOULD DO: No receipt needed\n",
            encoding="utf-8",
        )
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 1)
        self.assertIn("Open / Unmatched", res.stderr)

        # Broken path in [ev: ...]
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n"
            "- MUST DO: Cite missing file [ev: src/missing.py#L1-L2]\n",
            encoding="utf-8",
        )
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 1)
        self.assertIn("Broken citation path", res.stderr)

        # Broken markdown anchor in [ev: ...] (even on SHOULD DO, cited receipts are still checked)
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n"
            "- SHOULD DO: Bad anchor [ev: docs/patterns/code-patterns.md#nonexistent]\n",
            encoding="utf-8",
        )
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 1)
        self.assertIn("Missing markdown anchor", res.stderr)

        # Valid directory citation passes; empty dir, #locator on dir, trailing / on file, absolute path fail
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n"
            "- MUST DO: Check pattern dir [ev: docs/patterns/]\n",
            encoding="utf-8",
        )
        res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(res.returncode, 0, res.stderr)

        (self.root / "empty_dir").mkdir(exist_ok=True)
        for bad_cite in (
            "empty_dir/",
            "docs/patterns/#anchor",
            "src/orders.py/",
            "/etc/passwd",
        ):
            (self.root / "AGENTS.md").write_text(
                "# AGENTS.md\n"
                "| Open / Unmatched | — | `docs/.digest.md` |\n"
                f"- MUST DO: Bad cite [ev: {bad_cite}]\n",
                encoding="utf-8",
            )
            res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
            self.assertEqual(res.returncode, 1, f"Expected failure for {bad_cite}")

    def test_drift_detects_ok_ops_stale_and_map_drift(self):
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))

        ok_res = self._run_cli("drift", "--root", str(self.root), "--ops", str(self.ops))
        self.assertEqual(ok_res.returncode, 0)
        self.assertEqual(ok_res.stdout.strip(), "OK")

        # Modify source file -> MAP_DRIFT
        orders_path = self.src / "orders.py"
        orig_orders = orders_path.read_text(encoding="utf-8")
        orders_path.write_text(orig_orders + "\n# changed\n", encoding="utf-8")
        map_res = self._run_cli("drift", "--root", str(self.root), "--ops", str(self.ops))
        self.assertEqual(map_res.returncode, 1)
        self.assertIn("MAP_DRIFT", map_res.stdout)

        # Restore source, modify docs -> OPS_STALE
        orders_path.write_text(orig_orders, encoding="utf-8")
        (self.patterns / "code-patterns.md").write_text(
            (self.patterns / "code-patterns.md").read_text(encoding="utf-8") + "\n",
            encoding="utf-8",
        )
        stale_res = self._run_cli("drift", "--root", str(self.root), "--ops", str(self.ops))
        self.assertEqual(stale_res.returncode, 1)
        self.assertIn("OPS_STALE", stale_res.stdout)

    def test_tripwire_scans_only_added_lines_and_respects_ignore_paths(self):
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        trip_path = self.ops / "tripwires.json"
        trip = json.loads(trip_path.read_text(encoding="utf-8"))
        trip["tripwires"][0]["pattern_regex"] = r"raw_sql\("
        trip["tripwires"][0]["ignore_paths"] = ["src/legacy.py"]
        trip_path.write_text(json.dumps(trip, indent=2), encoding="utf-8")

        # Legacy context/removed line or ignored path -> exit 0
        safe_diff = self.root / "safe.diff"
        safe_diff.write_text(
            "--- a/src/orders.py\n"
            "+++ b/src/orders.py\n"
            "@@ -1,2 +1,3 @@\n"
            " raw_sql('untouched context')\n"
            "-raw_sql('removed')\n"
            "+Repository.save(item)\n"
            "--- a/src/legacy.py\n"
            "+++ b/src/legacy.py\n"
            "@@ -1,1 +1,2 @@\n"
            "+raw_sql('ignored file')\n",
            encoding="utf-8",
        )
        res_ok = self._run_cli(
            "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(safe_diff)
        )
        self.assertEqual(res_ok.returncode, 0, res_ok.stderr)

        # Added line in non-ignored file with default severity="warn" -> exit 0 with TRIPWIRE [WARN]
        bad_diff = self.root / "bad.diff"
        bad_diff.write_text(
            "--- a/src/orders.py\n"
            "+++ b/src/orders.py\n"
            "@@ -1,2 +1,3 @@\n"
            "+    raw_sql('SELECT 1')\n",
            encoding="utf-8",
        )
        res_warn = self._run_cli(
            "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(bad_diff)
        )
        self.assertEqual(res_warn.returncode, 0, res_warn.stderr)
        self.assertIn("TRIPWIRE [WARN]", res_warn.stderr)
        self.assertIn("WARN:", res_warn.stdout)

        # Promote to severity="block" with target_paths=["src/**/*.py"] -> exit 1 + Safe Alternative
        trip["tripwires"][0]["severity"] = "block"
        trip["tripwires"][0]["target_paths"] = ["src/**/*.py"]
        trip_path.write_text(json.dumps(trip, indent=2), encoding="utf-8")

        res_fail = self._run_cli(
            "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(bad_diff)
        )
        self.assertEqual(res_fail.returncode, 1)
        self.assertIn("TRIPWIRE [BLOCK]", res_fail.stderr)
        self.assertIn("Safe Alternative: Use Repository.save()", res_fail.stderr)

        # Outside target_paths -> exit 0
        outside_diff = self.root / "outside.diff"
        outside_diff.write_text(
            "--- a/tests/test_other.py\n"
            "+++ b/tests/test_other.py\n"
            "@@ -1,1 +1,2 @@\n"
            "+raw_sql('outside target_paths')\n",
            encoding="utf-8",
        )
        res_out = self._run_cli(
            "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(outside_diff)
        )
        self.assertEqual(res_out.returncode, 0, res_out.stderr)

        # scan_removed=True catches removed lines including deleted file (+++ /dev/null)
        trip["tripwires"][0]["scan_removed"] = True
        trip_path.write_text(json.dumps(trip, indent=2), encoding="utf-8")
        del_diff = self.root / "deleted.diff"
        del_diff.write_text(
            "--- a/src/orders.py\n"
            "+++ /dev/null\n"
            "@@ -1,2 +0,0 @@\n"
            "-raw_sql('deleted')\n",
            encoding="utf-8",
        )
        res_del = self._run_cli(
            "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(del_diff)
        )
        self.assertEqual(res_del.returncode, 1)
        self.assertIn("in src/orders.py", res_del.stderr)

    def test_split_source_and_root_options(self):
        out_root = Path(self.tmp.name) / "out-root"
        out_docs = out_root / "docs"
        out_ops = out_root / ".agents" / "ops"
        out_docs.mkdir(parents=True)
        # Copy docs into separate out_root
        import shutil
        shutil.copytree(self.docs, out_docs, dirs_exist_ok=True)

        res_c = self._run_cli(
            "compile",
            "--docs", str(out_docs),
            "--source", str(self.root),
            "--root", str(out_root),
            "--out", str(out_ops),
        )
        self.assertEqual(res_c.returncode, 0, res_c.stderr)

        (out_root / "CLAUDE.md").write_text("# Entry\nRead `AGENTS.md`.\n", encoding="utf-8")
        (out_root / "AGENTS.md").write_text(
            "# AGENTS.md\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n"
            "- MUST DO: Check order writer [ev: src/orders.py#L1-L2]\n",
            encoding="utf-8",
        )

        res_s = self._run_cli(
            "sync-manifest",
            "--root", str(out_root),
            "--docs", str(out_docs),
            "--ops", str(out_ops),
            "--source", str(self.root),
        )
        self.assertEqual(res_s.returncode, 0, res_s.stderr)

        res_v = self._run_cli(
            "validate",
            "--root", str(out_root),
            "--docs", str(out_docs),
            "--ops", str(out_ops),
            "--source", str(self.root),
        )
        self.assertEqual(res_v.returncode, 0, res_v.stderr)

        res_d = self._run_cli(
            "drift",
            "--root", str(out_root),
            "--ops", str(out_ops),
            "--source", str(self.root),
        )
        self.assertEqual(res_d.returncode, 0, res_d.stdout)
        self.assertEqual(res_d.stdout.strip(), "OK")

    def test_nested_glob_manifests_and_ignored_dirs(self):
        (self.src / "sub").mkdir(parents=True, exist_ok=True)
        (self.src / "sub" / "app.csproj").write_text("<Project />", encoding="utf-8")
        (self.root / "Cargo.lock").write_text("# lock\n", encoding="utf-8")
        wf_dir = self.root / ".github" / "workflows"
        wf_dir.mkdir(parents=True, exist_ok=True)
        (wf_dir / "ci.yml").write_text("name: CI\n", encoding="utf-8")

        # Ignored dirs & docs dir should not appear in manifests
        (self.root / "node_modules" / "pkg").mkdir(parents=True, exist_ok=True)
        (self.root / "node_modules" / "pkg" / "package.json").write_text("{}", encoding="utf-8")
        (self.root / ".venv").mkdir(parents=True, exist_ok=True)
        (self.root / ".venv" / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
        (self.docs / "package.json").write_text("{}", encoding="utf-8")

        res = self._run_cli(
            "compile",
            "--docs", str(self.docs),
            "--source", str(self.src),
            "--root", str(self.root),
            "--out", str(self.ops),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        manifest = json.loads((self.ops / "manifest.json").read_text(encoding="utf-8"))
        manifests = manifest["inputs"]["manifests"]
        self.assertIn("src/sub/app.csproj", manifests)
        self.assertNotIn("sub/app.csproj", manifests)
        self.assertIn("Cargo.lock", manifests)
        self.assertIn(".github/workflows/ci.yml", manifests)
        self.assertNotIn("node_modules/pkg/package.json", manifests)
        self.assertNotIn(".venv/pyproject.toml", manifests)
        self.assertNotIn("docs/package.json", manifests)

    def test_playbooks_and_ownership_in_risk_index(self):
        # Create CODEOWNERS and one playbook on disk
        (self.root / "CODEOWNERS").write_text("src/billing.py @billing-team\n", encoding="utf-8")
        playbooks_dir = self.ops / "playbooks"
        playbooks_dir.mkdir(parents=True, exist_ok=True)
        (playbooks_dir / "debug-async.md").write_text("# Debug Async\n", encoding="utf-8")

        # Add mapper-routing owner/playbooks on legacy.md (referencing a nonexistent playbook + existing)
        (self.docs / "legacy.md").write_text(
            "# Legacy\n\n"
            "```mapper-routing\n"
            '{"id":"legacy:old","aliases":["legacy"],"owner":"@legacy-owners",'
            '"playbooks":["nonexistent-pb"],'
            '"sources":[{"role":"observer","path":"src/legacy.py","locator":"old_helper"}],'
            '"related":[]}\n'
            "```\n\n"
            "## Status\n\nDeprecated.\n",
            encoding="utf-8",
        )

        res = self._run_cli(
            "compile",
            "--docs", str(self.docs),
            "--source", str(self.src),
            "--root", str(self.root),
            "--out", str(self.ops),
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        risk = json.loads((self.ops / "risk-index.json").read_text(encoding="utf-8"))
        files = risk["files"]
        self.assertEqual(files["src/billing.py"]["ownership"], "@billing-team")
        self.assertEqual(files["src/billing.py"]["playbooks"], ["debug-async"])
        self.assertEqual(files["src/legacy.py"]["ownership"], "@legacy-owners")
        self.assertNotIn("playbooks", files["src/legacy.py"])
        self.assertNotIn("ownership", files["src/orders.py"])

    def test_fenced_code_block_exemption_and_json_validation(self):
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self._write_valid_routers()
        (self.root / "AGENTS.md").write_text(
            "# AGENTS.md\n\n"
            "| Open / Unmatched | — | `docs/.digest.md` |\n\n"
            "```markdown\n"
            "- MUST DO: Example inside code fence needs no receipt\n"
            "```\n\n"
            "~~~\n"
            "- MUST NOT: Example inside tilde fence needs no receipt\n"
            "~~~\n",
            encoding="utf-8",
        )
        ok_res = self._run_cli(
            "validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops)
        )
        self.assertEqual(ok_res.returncode, 0, ok_res.stderr)

        # Invalid pattern_regex in tripwires.json fails validate
        trip_path = self.ops / "tripwires.json"
        trip = json.loads(trip_path.read_text(encoding="utf-8"))
        trip["tripwires"][0]["pattern_regex"] = "[unclosed"
        trip_path.write_text(json.dumps(trip), encoding="utf-8")
        bad_res = self._run_cli(
            "validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops)
        )
        self.assertEqual(bad_res.returncode, 1)
        self.assertIn("invalid pattern_regex", bad_res.stderr)

    def test_conditional_standalone_check_py_and_skill_dir_guard(self):
        # Small repo without pattern_regex omits check.py
        res = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(res.returncode, 0, res.stderr)
        check_py = self.ops / "check.py"
        self.assertFalse(check_py.exists())

        # Direct ops_check.py inspect works even without check.py
        insp = self._run_cli("inspect", "billing", "--ops", str(self.ops))
        self.assertEqual(insp.returncode, 0, insp.stderr)
        self.assertIn("src/billing.py", insp.stdout)
        self.assertIn("untested_surface", insp.stdout)

        # Adding pattern_regex emits standalone check.py and tracks it in manifest
        trip_path = self.ops / "tripwires.json"
        trip = json.loads(trip_path.read_text(encoding="utf-8"))
        trip["tripwires"][0]["pattern_regex"] = r"raw_sql\("
        trip["tripwires"][0]["severity"] = "block"
        trip_path.write_text(json.dumps(trip), encoding="utf-8")
        res2 = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertTrue(check_py.is_file())
        manifest = json.loads((self.ops / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("docs/.ops/check.py", manifest["outputs"])

        # Standalone check.py runs inspect and tripwire without ops_check.py
        sa_insp = subprocess.run(
            [sys.executable, str(check_py), "inspect", "billing", "--ops", str(self.ops)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(sa_insp.returncode, 0, sa_insp.stderr)
        self.assertIn("src/billing.py", sa_insp.stdout)

        diff_file = self.root / "sample.diff"
        diff_file.write_text(
            "--- a/src/orders.py\t2026-12-16\n+++ b/src/orders.py\t2026-12-16\n@@ -1 +1,2 @@\n+raw_sql('SELECT 1')\n",
            encoding="utf-8",
        )
        sa_tw = subprocess.run(
            [sys.executable, str(check_py), "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(diff_file)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(sa_tw.returncode, 1)
        self.assertIn("TRIPWIRE [BLOCK]", sa_tw.stderr)

        # Standalone check.py matches root-level file against **/*.py target_paths
        trip["tripwires"][0]["target_paths"] = ["**/*.py"]
        trip_path.write_text(json.dumps(trip), encoding="utf-8")
        diff_file.write_text(
            "--- a/main.py\n+++ b/main.py\n@@ -1 +1,2 @@\n+raw_sql('SELECT 1')\n",
            encoding="utf-8",
        )
        sa_tw_root = subprocess.run(
            [sys.executable, str(check_py), "tripwire", "--root", str(self.root), "--ops", str(self.ops), "--diff-file", str(diff_file)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(sa_tw_root.returncode, 1)
        self.assertIn("main.py", sa_tw_root.stderr)

        # Removing pattern_regex and recompiling removes stale check.py
        trip["tripwires"][0].pop("pattern_regex", None)
        trip_path.write_text(json.dumps(trip), encoding="utf-8")
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertFalse(check_py.exists())

        # validate rejects unresolved <skill_dir> in CLAUDE.md or AGENTS.md
        self._write_valid_routers()
        (self.root / "CLAUDE.md").write_text("Run `<skill_dir>/ops_check.py`\n", encoding="utf-8")
        bad_claude = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(bad_claude.returncode, 1)
        self.assertIn("<skill_dir>", bad_claude.stderr)

    def test_impossibles_logging_preservation_and_validation(self):
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        imp_dir = self.ops / "impossibles"
        self.assertTrue(imp_dir.is_dir())

        log_res = self._run_cli(
            "log-impossible",
            "--ops", str(self.ops),
            "--title", "Deploy to prod cluster",
            "--category", "blocked-environment",
            "--request", "Deploy latest build to production Kubernetes cluster.",
            "--blocker", "No kubeconfig or network access in sandbox.",
            "--suggestion", "Document staging deploy script or run outside sandbox.",
        )
        self.assertEqual(log_res.returncode, 0, log_res.stderr)
        imp_file = imp_dir / "deploy-to-prod-cluster.md"
        self.assertTrue(imp_file.is_file())
        content = imp_file.read_text(encoding="utf-8")
        self.assertIn("Status: open", content)
        self.assertIn("Occurrences: 1", content)

        # Second log with same title deduplicates and increments Occurrences
        log_res2 = self._run_cli(
            "log-impossible",
            "--ops", str(self.ops),
            "--title", "Deploy to prod cluster",
            "--category", "blocked-environment",
            "--request", "Deploy latest build to production Kubernetes cluster.",
            "--blocker", "Still no kubeconfig.",
        )
        self.assertEqual(log_res2.returncode, 0, log_res2.stderr)
        self.assertEqual(len(list(imp_dir.glob("*.md"))), 1)
        self.assertIn("Occurrences: 2", imp_file.read_text(encoding="utf-8"))

        # Secret leak rejected in log-impossible before writing
        secret_res = self._run_cli(
            "log-impossible",
            "--ops", str(self.ops),
            "--title", "Auth failed",
            "--category", "blocked-environment",
            "--request", "Call external API.",
            "--blocker", "Failed with Bearer supersecrettoken1234567890",
        )
        self.assertEqual(secret_res.returncode, 1)
        self.assertIn("potential secret", secret_res.stderr)
        self.assertFalse((imp_dir / "auth-failed.md").exists())

        # Byte cap enforced in log-impossible before writing
        big_res = self._run_cli(
            "log-impossible",
            "--ops", str(self.ops),
            "--title", "Too big",
            "--request", "Test cap.",
            "--blocker", "x" * 2100,
        )
        self.assertEqual(big_res.returncode, 1)
        self.assertIn("2048 B cap", big_res.stderr)

        # Re-compile preserves impossibles/ and surfaces open count on stderr
        recomp = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertTrue(imp_file.is_file())
        self.assertIn("NOTE: 1 open impossible(s)", recomp.stderr)
        drift_res = self._run_cli("drift", "--root", str(self.root), "--ops", str(self.ops))
        self.assertEqual(drift_res.returncode, 0)
        self.assertEqual(drift_res.stdout.strip(), "OK")
        self.assertIn("NOTE: 1 open impossible(s)", drift_res.stderr)

        # Setting Status: wontfix silences open impossible note
        self._run_cli(
            "log-impossible",
            "--ops", str(self.ops),
            "--title", "Deploy to prod cluster",
            "--category", "blocked-environment",
            "--request", "Deploy to prod.",
            "--blocker", "Permanent sandbox boundary.",
            "--status", "wontfix",
        )
        drift_wontfix = self._run_cli("drift", "--root", str(self.root), "--ops", str(self.ops))
        self.assertEqual(drift_wontfix.returncode, 0)
        self.assertEqual(drift_wontfix.stderr.strip(), "")

        # validate passes with valid note, fails on secret leak or > 2048 B
        self._write_valid_routers()
        ok_res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(ok_res.returncode, 0, ok_res.stderr)

        imp_file.write_text("Bearer abcdefghijklmnop123456", encoding="utf-8")
        bad_secret = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(bad_secret.returncode, 1)
        self.assertIn("potential secret", bad_secret.stderr)

        imp_file.write_text("x" * 2049, encoding="utf-8")
        bad_res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(bad_res.returncode, 1)
        self.assertIn("2048 B cap", bad_res.stderr)

    def test_tech_debt_compilation_inspection_and_validation(self):
        arch_dir = self.docs / "architecture"
        arch_dir.mkdir(parents=True, exist_ok=True)
        (arch_dir / "tech-debt.md").write_text(
            "# Tech Debt\n\n"
            "| ID | File / Scope | Category | Severity | Evidence | Safe Rule / Impact | Status |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| `billing:no-idempotency` | billing service | `missing_guard` | `high` | `src/billing.py#L1-L2` | Pass idempotencyKey | `open` |\n"
            "| `orders:legacy-helper` | `src/orders.py` | `legacy_coexistence` | `low` | `src/orders.py#L1-L2` | Intentional legacy shim | `accepted` |\n"
            "| `billing:old-flag` | `src/billing.py` | `dead_wiring` | `medium` | `src/billing.py#L1-L2` | Removed | `resolved` |\n",
            encoding="utf-8",
        )

        res = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(res.returncode, 0, res.stderr)

        risk = json.loads((self.ops / "risk-index.json").read_text(encoding="utf-8"))
        billing = risk["files"]["src/billing.py"]
        self.assertEqual(billing["tier"], "high")
        self.assertEqual(len(billing["debt"]), 1)
        self.assertEqual(billing["debt"][0]["id"], "billing:no-idempotency")
        self.assertEqual(billing["debt"][0]["cat"], "missing_guard")
        self.assertEqual(billing["debt"][0]["sev"], "high")

        # accepted rows are excluded and clean files omit 'debt'
        self.assertNotIn("debt", risk["files"]["src/orders.py"])

        # inspect prints debt
        insp = self._run_cli("inspect", "billing", "--ops", str(self.ops))
        self.assertEqual(insp.returncode, 0, insp.stderr)
        self.assertIn("billing:no-idempotency", insp.stdout)

        # validate accepts valid debt and rejects malformed debt
        self._write_valid_routers()
        ok_res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(ok_res.returncode, 0, ok_res.stderr)

        risk["files"]["src/billing.py"]["debt"] = [{"id": "bad", "cat": "x", "sev": "critical", "rule": "y"}]
        (self.ops / "risk-index.json").write_text(json.dumps(risk), encoding="utf-8")
        bad_res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(bad_res.returncode, 1)
        self.assertIn("invalid 'debt'", bad_res.stderr)

    def test_prose_only_traps_fail_compile_and_regex_column_loads(self):
        (self.patterns / "bad.md").write_text(
            "# Bad Patterns\n\n## Do-Not-Copy Traps\n\nDo not use raw SQL in prose.\n",
            encoding="utf-8",
        )
        bad = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(bad.returncode, 1)
        self.assertIn("Markdown table", bad.stderr)

        (self.patterns / "bad.md").write_text(
            "# Good Patterns\n\n## Do-Not-Copy Traps\n\n"
            "| Trap | Anti-Pattern | Safe Alternative | Evidence | Regex |\n"
            "| --- | --- | --- | --- | --- |\n"
            "| Eval ban | `eval(` | Use `ast.literal_eval` | `src/orders.py#L1-L2` | `eval\\(` |\n",
            encoding="utf-8",
        )
        ok = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(ok.returncode, 0, ok.stderr)
        trip = json.loads((self.ops / "tripwires.json").read_text(encoding="utf-8"))
        eval_traps = [t for t in trip["tripwires"] if t["trap"] == "Eval ban"]
        self.assertEqual(len(eval_traps), 1)
        self.assertEqual(eval_traps[0]["pattern_regex"], r"eval\(")

    def test_protected_agents_ops_redirects_impossible_to_workbench(self):
        agents_ops = self.root / ".agents" / "ops"
        agents_ops.mkdir(parents=True, exist_ok=True)
        res = self._run_cli(
            "log-impossible",
            "--ops", str(agents_ops),
            "--title", "Live tunnel check",
            "--category", "blocked-environment",
            "--request", "Start ngrok tunnel",
            "--blocker", "No network in sandbox",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("IMPOSSIBLE_REPORT slug=live-tunnel-check", res.stdout)
        self.assertTrue((self.root / ".workbench" / "impossibles" / "live-tunnel-check.md").is_file())
        self.assertFalse((agents_ops / "impossibles" / "live-tunnel-check.md").exists())

    def test_level_minus_one_flows_compiled_into_risk_index_and_inspect(self):
        graph_path = self.docs / ".graph.json"
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        graph["nodes"].append({"id": "scenario:place-order", "path": "flows.md", "layer": "business", "title": "Place Order"})
        graph["edges"].append({"source": "scenario:place-order", "target": "billing:core#rules", "relation": "realized_by"})
        graph_path.write_text(json.dumps(graph), encoding="utf-8")

        res = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(res.returncode, 0, res.stderr)
        risk = json.loads((self.ops / "risk-index.json").read_text(encoding="utf-8"))
        self.assertIn("scenario:place-order", risk["flows"])
        node_id = risk["files"]["src/billing.py"]["node_id"]
        self.assertIn("scenario:place-order", risk["nodes"][node_id]["flows"])

        insp = self._run_cli("inspect", "Place Order", "--ops", str(self.ops))
        self.assertEqual(insp.returncode, 0, insp.stderr)
        self.assertIn("scenario:place-order: Place Order", insp.stdout)

    def test_anchor_double_hyphen_parity_and_sparse_drift_coverage(self):
        # _github_anchor matches GitHub / coverage_check double-hyphen on " & "
        (self.patterns / "testing-patterns.md").write_text(
            "# Testing Patterns\n\n## Test Suites, Boundaries & Runners\n- Run `pytest`.\n",
            encoding="utf-8",
        )
        res = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        self.assertEqual(res.returncode, 0, res.stderr)
        self._write_valid_routers()
        (self.ops / "playbooks" / "fix-bug.md").write_text(
            "# Fix Bug\n\n- MUST DO: Check runner [ev: docs/patterns/testing-patterns.md#test-suites-boundaries--runners]\n",
            encoding="utf-8",
        )
        val_res = self._run_cli("validate", "--root", str(self.root), "--docs", str(self.docs), "--ops", str(self.ops))
        self.assertEqual(val_res.returncode, 0, val_res.stderr)

        # Sparse risk-index omits standard mapped file, but manifest.json still hashes it for drift
        (self.src / "helper.py").write_text("def help_me(): return 1\n", encoding="utf-8")
        (self.docs / "helper.md").write_text(
            "# Helper\n\n```mapper-routing\n"
            '{"id":"helper:core","aliases":[],"sources":[{"role":"observer","path":"src/helper.py","locator":"help_me"}],"related":[]}\n'
            "```\n\nUses [src/helper.py](src/helper.py#L1).\n",
            encoding="utf-8",
        )
        self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops))
        risk = json.loads((self.ops / "risk-index.json").read_text(encoding="utf-8"))
        self.assertNotIn("src/helper.py", risk["files"])
        (self.src / "helper.py").write_text("def help_me(): return 2\n", encoding="utf-8")
        drift_res = self._run_cli("drift", "--root", str(self.root), "--ops", str(self.ops))
        self.assertEqual(drift_res.returncode, 1)
        self.assertIn("MAP_DRIFT", drift_res.stdout)

    def test_use_cases_compiled_into_risk_index_and_inspect(self):
        uc_dir = self.docs / "use-cases"
        uc_dir.mkdir(parents=True, exist_ok=True)
        (uc_dir / "place-order.md").write_text(
            "# Place Order\n\n```mapper-routing\n"
            '{"id":"uc:place-order","aliases":[],"sources":[],"related":[{"target":"billing:core","when":"Level 0"}]}\n'
            "```\n\n## Goal & Actors\nCustomer places an order.\n\n"
            "## Business Rules\nRejects negative totals and duplicate order IDs.\n\n"
            "## Scenarios & Test Matrix\n"
            "| Scenario | Case ID | Preconditions & Test Data | Stimulus | Expected Outcome | Automated Test | Evidence / Status |\n"
            "| --- | --- | --- | --- | --- | --- | --- |\n"
            "| Valid | `ORD-1` | `total=10` | Submit | Created | [billing](../billing.md) | `ok` |\n"
            "| Negative | `ORD-2` | `total=-1` | Submit | Rejected | No automated spec | `source` |\n",
            encoding="utf-8",
        )
        graph_path = self.docs / ".graph.json"
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        graph["nodes"].append({"id": "uc:place-order", "path": "use-cases/place-order.md", "layer": "business", "title": "Place Order"})
        graph["edges"].append({"source": "uc:place-order", "target": "billing:core#rules", "relation": "realized_by"})
        graph_path.write_text(json.dumps(graph), encoding="utf-8")

        res = self._run_cli("compile", "--docs", str(self.docs), "--source", str(self.src), "--out", str(self.ops), "--emit-check")
        self.assertEqual(res.returncode, 0, res.stderr)
        risk = json.loads((self.ops / "risk-index.json").read_text(encoding="utf-8"))
        self.assertIn("uc:place-order", risk["use_cases"])
        self.assertEqual(risk["use_cases"]["uc:place-order"]["scenarios"], 2)
        self.assertEqual(risk["use_cases"]["uc:place-order"]["unverified"], 1)

        insp = self._run_cli("inspect", "billing.py", "--ops", str(self.ops))
        self.assertEqual(insp.returncode, 0, insp.stderr)
        self.assertIn("uc: uc:place-order (2 scenarios, 1 unverified)", insp.stdout)
        self.assertIn("Rejects negative totals and duplicate order IDs.", insp.stdout)

        standalone = subprocess.run(
            [sys.executable, str(self.ops / "check.py"), "inspect", "billing.py", "--ops", str(self.ops)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(standalone.returncode, 0, standalone.stderr)
        self.assertIn("uc: uc:place-order (2 scenarios, 1 unverified)", standalone.stdout)


if __name__ == "__main__":
    unittest.main()
