"""Behavioral contract for the opt-in Workbench run-memory coordinator."""

import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "skills" / "workbench" / "run_memory.py"
RUN = "run-one"
TASK = "configure"
REVISION = "revision-one"
CANDIDATE = "candidate-one"
TARGET = {"fixture": "synthetic", "resource": "staging-a"}


class RunMemoryTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(
            RUNTIME.is_file(),
            "Workbench run memory is missing; the coordinator cannot share or restore a run",
        )
        module = importlib.import_module("skills.workbench.run_memory")
        self.assertTrue(hasattr(module, "RunMemory"), "RunMemory coordinator API is missing")
        self.runtime = module.RunMemory
        self.temporary = tempfile.TemporaryDirectory(prefix="workbench-memory-test-")
        self.addCleanup(self.temporary.cleanup)
        self.temp = Path(self.temporary.name)
        self.checkout = self.temp / "checkout"
        self.checkout.mkdir()
        self.memories = []
        self.addCleanup(self.close_memories)

    def close_memories(self):
        for memory in self.memories:
            memory.close()

    def open_memory(self, run_id=RUN, **kwargs):
        memory = self.runtime.open(checkout=self.checkout, run_id=run_id, **kwargs)
        self.memories.append(memory)
        return memory

    def close_memory(self, memory):
        memory.close()
        self.memories.remove(memory)

    def set_context(self, memory, task=TASK, revision=REVISION, candidate=CANDIDATE, target=TARGET):
        memory.set_context(task_id=task, revision=revision, candidate=candidate, target=target)

    def event(self, event_id, kind="claim", **changes):
        event = {
            "id": event_id,
            "run_id": RUN,
            "task_id": TASK,
            "revision": REVISION,
            "candidate": CANDIDATE,
            "target": TARGET.copy(),
            "kind": kind,
            "producer": "session-builder-1" if kind == "claim" else "session-verifier-1",
            "summary": "A bounded observation",
            "evidence_ref": "evidence://fixture/observation-1",
        }
        event.update(changes)
        return event

    def view(self, memory, role="verifier", **changes):
        query = {
            "run_id": RUN,
            "task_id": TASK,
            "role": role,
            "revision": REVISION,
            "candidate": CANDIDATE,
            "target": TARGET.copy(),
            "limit": 20,
        }
        query.update(changes)
        return memory.view(**query)

    def test_scoped_projection_preserves_provenance_and_role_boundaries(self):
        memory = self.open_memory()
        self.set_context(memory)
        other_target = {"fixture": "synthetic", "resource": "staging-b"}
        self.set_context(memory, task="other-task", target=other_target)
        memory.record(role="builder", event=self.event("claim-1"))
        memory.record(role="verifier", event=self.event("observation-1", "observation"))
        memory.record(
            role="builder",
            event=self.event("other-claim", task_id="other-task", target=other_target),
        )

        view = self.view(memory)
        self.assertEqual(view["run_id"], RUN)
        self.assertEqual(view["task_id"], TASK)
        self.assertEqual(view["role"], "verifier")
        self.assertEqual(view["revision"], REVISION)
        self.assertEqual(view["candidate"], CANDIDATE)
        self.assertEqual(view["target"], TARGET)
        events = {event["id"]: event for event in view["events"]}
        self.assertEqual(set(events), {"claim-1", "observation-1"})
        self.assertEqual(events["claim-1"]["role"], "builder")
        self.assertEqual(events["observation-1"]["role"], "verifier")
        self.assertEqual(events["observation-1"]["producer"], "session-verifier-1")
        self.assertEqual(events["observation-1"]["evidence_ref"], "evidence://fixture/observation-1")

        builder_events = self.view(memory, role="builder")["events"]
        self.assertEqual({event["id"] for event in builder_events}, {"claim-1"})
        with self.assertRaises(ValueError):
            memory.record(role="builder", event=self.event("forged", "observation"))
        with self.assertRaises(ValueError):
            memory.record(role="builder", event=self.event("approved", "approval"))

    def test_wrong_run_task_role_revision_candidate_or_target_fails_closed(self):
        memory = self.open_memory()
        self.set_context(memory)
        bad_bindings = {
            "run_id": "another-run",
            "task_id": "another-task",
            "revision": "old-revision",
            "candidate": "old-candidate",
            "target": {"fixture": "synthetic", "resource": "staging-b"},
        }
        for field, value in bad_bindings.items():
            with self.subTest(operation="record", field=field):
                with self.assertRaises(ValueError):
                    memory.record(role="verifier", event=self.event("bad", "observation", **{field: value}))
            with self.subTest(operation="view", field=field):
                with self.assertRaises(ValueError):
                    self.view(memory, **{field: value})
        with self.assertRaises(ValueError):
            self.view(memory, role="untrusted-role")
        self.assertEqual(self.view(memory)["events"], [])

    def test_new_context_cannot_return_or_accept_stale_observations(self):
        memory = self.open_memory()
        self.set_context(memory)
        old = self.event("old-observation", "observation")
        memory.record(role="verifier", event=old)
        self.set_context(memory, revision="revision-two", candidate="candidate-two")

        with self.assertRaises(ValueError):
            self.view(memory)
        with self.assertRaises(ValueError):
            memory.record(role="verifier", event=old)
        current = self.view(memory, revision="revision-two", candidate="candidate-two")
        self.assertNotIn("old-observation", {event["id"] for event in current["events"]})
        memory.record(
            role="verifier",
            event=self.event("fresh-observation", "observation", revision="revision-two", candidate="candidate-two"),
        )
        current = self.view(memory, revision="revision-two", candidate="candidate-two")
        self.assertEqual({event["id"] for event in current["events"]}, {"fresh-observation"})

    def test_duplicate_event_ids_are_idempotent_or_rejected_without_overwrite(self):
        memory = self.open_memory()
        self.set_context(memory)
        original = self.event("event-1")
        memory.record(role="builder", event=original)
        try:
            memory.record(role="builder", event=original.copy())
        except ValueError:
            pass
        with self.assertRaises(ValueError):
            memory.record(role="builder", event=self.event("event-1", summary="Conflicting replacement"))
        events = self.view(memory)["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["id"], "event-1")
        self.assertEqual(events[0]["summary"], original["summary"])

    def test_projection_bounds_events_and_excludes_transcript_shaped_input(self):
        memory = self.open_memory()
        self.set_context(memory)
        marker = "RAW-TRANSCRIPT-PRIVATE-MARKER"
        oversized = self.event("raw-probe", summary="x" * 16384, raw_log=marker * 500)
        try:
            memory.record(role="builder", event=oversized)
        except ValueError:
            pass
        else:
            view = self.view(memory)
            self.assertIn("raw-probe", {event["id"] for event in view["events"]})
            self.assertNotIn(marker, json.dumps(view))
            self.assertLessEqual(len(json.dumps(view)), 4096)
        for index in range(30):
            memory.record(role="builder", event=self.event(f"event-{index}"))
        bounded = self.view(memory, limit=3)
        self.assertGreater(len(bounded["events"]), 0)
        self.assertLessEqual(len(bounded["events"]), 3)
        self.assertNotIn(marker, json.dumps(bounded))

    def test_ephemeral_run_is_external_and_removed_without_a_checkpoint(self):
        memory = self.open_memory()
        run_dir = Path(memory.run_dir).resolve()
        self.assertTrue(run_dir.is_dir())
        self.assertFalse(run_dir.is_relative_to(self.checkout.resolve()))
        self.set_context(memory)
        memory.record(role="builder", event=self.event("temporary"))
        self.close_memory(memory)
        self.assertFalse(run_dir.exists(), "Closing an ephemeral run must not retain it")

    def test_run_and_checkpoint_paths_reject_checkout_and_symlink_aliases(self):
        alias = self.temp / "checkout-alias"
        alias.symlink_to(self.checkout, target_is_directory=True)
        for root in (self.checkout, alias):
            with self.subTest(path=str(root), kind="run"):
                forbidden = root / "forbidden-run"
                with self.assertRaises(ValueError):
                    self.open_memory(run_dir=forbidden)
                self.assertFalse(forbidden.exists())

        memory = self.open_memory()
        self.set_context(memory)
        for root in (self.checkout, alias):
            with self.subTest(path=str(root), kind="checkpoint"):
                forbidden = root / "forbidden-checkpoint.json"
                with self.assertRaises(ValueError):
                    memory.checkpoint(forbidden)
                self.assertFalse(forbidden.exists())

    def test_explicit_checkpoint_restores_original_metadata_in_a_fresh_process(self):
        memory = self.open_memory()
        self.set_context(memory)
        memory.record(role="verifier", event=self.event("verified", "observation"))
        expected = self.view(memory)
        checkpoint = self.temp / "checkpoint.json"
        memory.checkpoint(checkpoint)
        self.assertTrue(checkpoint.is_file())
        self.assertFalse(checkpoint.resolve().is_relative_to(self.checkout.resolve()))
        run_dir = Path(memory.run_dir)
        self.close_memory(memory)
        self.assertFalse(run_dir.exists())

        command = [
            sys.executable, "-B", str(RUNTIME), "restore",
            "--checkout", str(self.checkout),
            "--checkpoint", str(checkpoint),
            "--run-id", RUN,
            "--task-id", TASK,
            "--role", "verifier",
            "--revision", REVISION,
            "--candidate", CANDIDATE,
            "--target-json", json.dumps(TARGET),
            "--limit", "20",
        ]
        restored = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
        self.assertEqual(restored.returncode, 0, restored.stderr)
        self.assertEqual(json.loads(restored.stdout), expected)

        wrong_run = command.copy()
        wrong_run[wrong_run.index("--run-id") + 1] = "another-run"
        rejected = subprocess.run(wrong_run, cwd=ROOT, text=True, capture_output=True, check=False)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertNotIn("evidence://fixture/observation-1", rejected.stdout)
        self.assertNotIn("Traceback", rejected.stderr)
        self.assertIn("run", rejected.stderr.lower())


if __name__ == "__main__":
    unittest.main()
