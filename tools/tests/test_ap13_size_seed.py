"""Size-seed safety, restart and real engine/projection checks; no network."""
import contextlib
from pathlib import Path
import sqlite3
import unittest

from tools.ap13_size_seed import DEVICE, STORE, generate, measure, run
from worker.engine import state, process
from worker.engine import canonical
from worker.processor import snapshot_for, run_once
from worker.partitioned_transport import PartitionedTransport
from worker.partitioned_snapshot import project
from worker.tests.test_partitioned_snapshot import ResourceDav, CLOCK
from worker.service import WriterLock
from worker.tests import test_domain


class SizeSeedTests(unittest.TestCase):
    def setUp(self):
        self.lab = test_domain.DomainTests()
        self.lab.setUp()
        self.cfg = dict(nextcloud=dict(mount="Fachtest-synthetic"),
                        worker=dict(database=str(self.lab.path), devices=["0" * 31 + "1"]))

    def tearDown(self):
        self.lab.tearDown()

    def test_preview_preserves_source_and_apply_crosses_limit_with_phone_sequences_unchanged(self):
        self.lab.add()
        before = state(self.lab.db)
        old_journal = self.lab.db.execute("SELECT * FROM operations ORDER BY operation_id").fetchall()
        preview = run(self.cfg, "Fachtest-synthetic")
        self.assertEqual(state(self.lab.db), before)
        self.assertGreater(preview["after"]["full_bytes"], 1048576)
        self.assertLess(preview["after"]["current_bytes"], 1048576)
        self.assertTrue(all(n <= 4194304 for n in preview["after"]["resource_bytes"].values()))
        dav = ResourceDav()
        old_current, dav.resources = project(snapshot_for(self.lab.db, CLOCK))
        dav.snapshot = canonical(old_current)
        result = run(self.cfg, "Fachtest-synthetic", apply=True)
        after = state(self.lab.db)
        self.assertEqual(result["cloud_writes"], 0)
        self.assertGreater(result["after"]["full_bytes"], 1048576)
        self.assertEqual({k: v for k, v in after["processed_sequences"].items() if k != DEVICE},
                         before["processed_sequences"])
        self.assertTrue(all(row in self.lab.db.execute("SELECT * FROM operations").fetchall()
                            for row in old_journal))
        self.assertEqual([e for e in after["data"]["entries"] if not e["removed"]], before["data"]["entries"])
        again = run(self.cfg, "Fachtest-synthetic", apply=True)
        self.assertEqual(again["operations"], 0)
        self.assertEqual(again["after"]["state_version"], result["after"]["state_version"])
        adapter = PartitionedTransport(dav, self.lab.db, CLOCK)
        published = run_once(self.lab.db, adapter, CLOCK)
        self.assertTrue(published["snapshot_published"])
        self.assertLess(len(dav.snapshot), 1048576)
        self.assertTrue(any(len(raw) > 1048576 for p, raw in dav.resources.items()
                            if p.startswith("archive/") and p != "archive/index.json"))
        # A fresh adapter represents a worker restart and must stay idle.
        self.assertFalse(run_once(self.lab.db, PartitionedTransport(dav, self.lab.db, CLOCK), CLOCK)["snapshot_published"])

    def test_wrong_mount_and_held_worker_lock_refuse_before_mutation(self):
        original = state(self.lab.db)
        with self.assertRaisesRegex(ValueError, "unexpected-mount"):
            run(self.cfg, "other", True)
        with WriterLock(self.lab.path):
            with self.assertRaises(Exception):
                run(self.cfg, "Fachtest-synthetic", True)
        self.assertEqual(state(self.lab.db), original)

    def test_interrupted_after_buy_continues_same_trip(self):
        with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as clone:
            self.lab.db.backup(clone)
            commands, _, _ = generate(clone, target=1)
        for command in commands:
            rec, disposition = process(self.lab.db, *command)
            self.assertEqual(rec["status"], "applied")
            import json
            if json.loads(command[0])["operation"]["type"] == "trip.check_group":
                break
        pending = next(t for t in state(self.lab.db)["data"]["trips"] if t["store_id"] == STORE)
        generate(self.lab.db, target=1)
        trips = [t for t in state(self.lab.db)["data"]["trips"] if t["store_id"] == STORE]
        self.assertTrue(all(t["state"] == "closed" for t in trips))
        self.assertEqual(sum(t["id"] == pending["id"] for t in trips), 1)


if __name__ == "__main__":
    unittest.main()
