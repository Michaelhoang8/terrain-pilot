import concurrent.futures
import tempfile
from pathlib import Path
import unittest

from pilot.ownership import OwnerLock
from pilot.store import Conflict, Store


VALUE = {
    "scenario": "nominal",
    "planner": "AStar",
    "start": [-1.5, -1.5],
    "goal": [1.5, 1.5],
}


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.store = Store(self.root / "ledger.sqlite")

    def tearDown(self):
        self.temporary.cleanup()

    def create(self, key="request1"):
        return self.store.submit(key, VALUE, {"sha256": "method"}, "source")

    def test_retry_is_same_identity_and_changed_key_content_conflicts(self):
        first, created = self.create()
        second, repeated = self.create()
        self.assertTrue(created)
        self.assertFalse(repeated)
        self.assertEqual(first["id"], second["id"])
        with self.assertRaises(Conflict):
            self.store.submit(
                "request1",
                {**VALUE, "planner": "Dijkstra"},
                {"sha256": "method"},
                "source",
            )
        with self.assertRaises(Conflict):
            self.store.submit("request1", VALUE, {"sha256": "different"}, "source")

    def test_concurrent_admission_never_exceeds_two(self):
        def admit(index):
            try:
                self.create(f"request{index}")
                return True
            except Conflict:
                return False

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
            accepted = list(executor.map(admit, range(6)))
        self.assertEqual(sum(accepted), 2)
        self.assertEqual(len(self.store.list()), 2)

    def test_revision_and_unknown_id_errors_do_not_append(self):
        row, _ = self.create()
        with self.assertRaises(Conflict):
            self.store.cancel(row["id"], 9)
        with self.assertRaises(KeyError):
            self.store.cancel("missing", 1)
        with self.assertRaises(ValueError):
            self.store.cancel(row["id"], True)
        self.assertEqual(len(self.store.get(row["id"])["history"]), 1)

    def test_cancelled_queued_run_is_never_claimed(self):
        row, _ = self.create()
        cancelled = self.store.cancel(row["id"], 1)
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertIsNone(self.store.claim())
        with self.assertRaises(Conflict):
            self.store.cancel(row["id"], 2)

    def test_cancel_wins_success_publication_and_cannot_resurrect(self):
        self.create()
        running = self.store.claim()
        self.store.cancel(running["id"], running["revision"])
        self.store.finish(running["id"], "digest", outcome="succeeded")
        result = self.store.get(running["id"])
        self.assertEqual(result["status"], "cancelled")
        self.assertIsNone(result["report_sha"])
        with self.assertRaises(Conflict):
            self.store.finish(running["id"], "other", outcome="succeeded")

    def test_verified_cancelled_action_can_publish_terminal_failure_evidence(self):
        self.create()
        running = self.store.claim()
        self.store.cancel(running["id"], running["revision"])
        self.store.finish(running["id"], "digest", outcome="cancelled")
        result = self.store.get(running["id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["report_sha"], "digest")

    def test_restart_marks_incomplete_worker_interrupted_and_preserves_queued(self):
        self.create()
        self.create("request2")
        active = self.store.claim()
        restarted = Store(self.root / "ledger.sqlite")
        restarted.recover()
        result = restarted.get(active["id"])
        self.assertEqual(result["status"], "interrupted")
        self.assertIsNone(result["report_sha"])
        self.assertIsNotNone(restarted.claim())
        with self.assertRaises(Conflict):
            restarted.finish(active["id"], "digest", outcome="succeeded")

    def test_os_lock_rejects_second_owner_and_releases_on_close(self):
        path = self.root / "owner.lock"
        with OwnerLock(path):
            with self.assertRaises((RuntimeError, OSError)):
                OwnerLock(path)
        with OwnerLock(path):
            pass


if __name__ == "__main__":
    unittest.main()
