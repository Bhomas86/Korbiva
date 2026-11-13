"""Offline crash/replay tests for the WebDAV single-writer orchestration."""
import datetime
import json
import tempfile
from pathlib import Path
import unittest

from worker.engine import canonical, sqlite_db, state
from worker.processor import run_once, SyncError, operation_filename

A = "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa"
B = "bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb"
P = "cccccccccccc4ccc8ccccccccccccccc"
UNIT = "dddddddddddd4ddd8ddddddddddddddd"
STORE = "eeeeeeeeeeee4eee8eeeeeeeeeeeeeee"
ITEM_A = "11111111111141118111111111111111"
ITEM_B = "22222222222242228222222222222222"


def operation(device, seq, entry, scope="general", store=None):
    opid = "%032x" % (1000 + seq + (10 if device == B else 0))
    cmd = {
        "schema_version": 1, "device_id": device, "sequence": seq,
        "operation_id": opid, "client_created_at": "2026-11-13T08:00:00Z",
        "base_state_version": 0,
        "operation": {"type": "entry.add", "entry_id": entry,
                      "product_id": P, "list_scope": scope,
                      "store_id": store, "quantity": "1", "unit_id": UNIT}
    }
    return operation_filename(seq, opid), canonical(cmd)


class FakeDav:
    def __init__(self):
        self.inbox = {A: {}, B: {}}
        self.receipts = {}
        self.snapshot = None
        self.events = []
        self.fail_on = None
        self.block_delete = False
    def add(self, device, seq, item, scope="general", store=None):
        fn, raw = operation(device, seq, item, scope, store)
        self.inbox[device][fn] = raw
        return fn
    def fail(self, when):
        if self.fail_on == when:
            self.fail_on = None
            raise SyncError("Injected network interruption: " + when)
    def list_devices(self):
        return sorted(self.inbox)
    def list_operations(self, device):
        return list(self.inbox[device])
    def read_operation(self, device, filename):
        return self.inbox[device][filename]
    def read_state(self):
        return json.loads(self.snapshot) if self.snapshot is not None else None
    def publish_state(self, raw):
        self.fail("before_state")
        self.snapshot = raw
        self.events.append("state")
        self.fail("after_state")
    def publish_receipt(self, device, filename, raw):
        self.fail("before_receipt")
        self.receipts[(device, filename)] = raw
        self.events.append("receipt")
        self.fail("after_receipt")
    def delete_processed(self, device, filename, expected):
        self.fail("before_delete")
        if self.block_delete:
            return False
        assert self.inbox[device][filename] == expected
        del self.inbox[device][filename]
        self.events.append("delete")
        return True


class ProcessorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dbpath = Path(self.tmp.name) / "engine.sqlite3"
        self.db = sqlite_db(self.dbpath)
        self.dav = FakeDav()
        self.fixed_time = lambda: datetime.datetime(2026, 11, 13, tzinfo=datetime.timezone.utc)
    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()
    def go(self):
        return run_once(self.db, self.dav, clock=self.fixed_time)
    def test_two_devices_committed_before_cleanup_and_receipts(self):
        a = self.dav.add(A, 1, ITEM_A)
        b = self.dav.add(B, 1, ITEM_B, "store", STORE)
        result = self.go()
        self.assertEqual(result["applied"], 2)
        self.assertEqual(result["state_version"], 2)
        self.assertEqual(result["cleaned"], 2)
        self.assertEqual(self.dav.events, ["state", "receipt", "receipt", "delete", "delete"])
        self.assertEqual(len(self.dav.receipts), 2)
        snap = json.loads(self.dav.snapshot)
        self.assertEqual(snap["processed_sequences"], {A: 1, B: 1})
        self.assertEqual(len(snap["data"]["entries"]), 2)
        self.assertEqual(json.loads(self.dav.receipts[A, a])["status"], "applied")
        self.assertEqual(json.loads(self.dav.receipts[B, b])["status"], "applied")
    def test_failure_after_sql_commit_can_republish(self):
        name = self.dav.add(A, 1, ITEM_A)
        self.dav.fail_on = "before_state"
        with self.assertRaises(SyncError):
            self.go()
        self.assertEqual(state(self.db)["state_version"], 1)
        self.assertIn(name, self.dav.inbox[A])
        result = self.go()
        self.assertEqual(result["duplicate"], 1)
        self.assertEqual(result["applied"], 0)
        self.assertEqual(result["cleaned"], 1)
    def test_failure_after_state_before_receipt_no_delete(self):
        name = self.dav.add(A, 1, ITEM_A)
        self.dav.fail_on = "after_state"
        with self.assertRaises(SyncError):
            self.go()
        self.assertIn(name, self.dav.inbox[A])
        self.assertEqual(json.loads(self.dav.snapshot)["state_version"], 1)
        self.assertFalse(self.dav.receipts)
        self.assertEqual(self.go()["duplicate"], 1)
        self.assertNotIn(name, self.dav.inbox[A])
    def test_failure_after_receipt_before_delete_replays(self):
        name = self.dav.add(A, 1, ITEM_A)
        self.dav.fail_on = "after_receipt"
        with self.assertRaises(SyncError):
            self.go()
        self.assertIn(name, self.dav.inbox[A])
        self.assertIn((A, name), self.dav.receipts)
        self.assertEqual(self.go()["duplicate"], 1)
        self.assertEqual(state(self.db)["state_version"], 1)
    def test_failed_cleanup_keeps_request_for_replay(self):
        name = self.dav.add(A, 1, ITEM_A)
        self.dav.block_delete = True
        r1 = self.go()
        self.assertEqual(r1["cleaned"], 0)
        self.assertIn(name, self.dav.inbox[A])
        self.dav.block_delete = False
        r2 = self.go()
        self.assertEqual((r2["duplicate"], r2["cleaned"]), (1, 1))
    def test_device_gap_does_not_block_other_device(self):
        name_a = self.dav.add(A, 2, ITEM_A)
        name_b = self.dav.add(B, 1, ITEM_B)
        r = self.go()
        self.assertEqual((r["applied"], r["gaps"], r["cleaned"]), (1, 1, 1))
        self.assertIn(name_a, self.dav.inbox[A])
        self.assertNotIn(name_b, self.dav.inbox[B])
        self.assertEqual(json.loads(self.dav.snapshot)["processed_sequences"], {B: 1})
    def test_stale_db_never_overwrites_newer_cloud(self):
        self.dav.snapshot = canonical({
            "schema_version": 1, "state_version": 50, "generated_at": "2026-11-13T00:00:00Z",
            "processed_sequences": {}, "data": {} })
        self.dav.add(A, 1, ITEM_A)
        with self.assertRaisesRegex(SyncError, "neuer"):
            self.go()
        self.assertEqual(state(self.db)["state_version"], 0)
    def test_same_version_conflict_refuses_overwrite(self):
        self.dav.snapshot = canonical({"schema_version": 1, "state_version": 0,
                                     "generated_at": "2026-11-13T00:00:00Z",
                                     "processed_sequences": {"abc": 10}, "data": {}})
        with self.assertRaisesRegex(SyncError, "Snapshot-Konflikt"):
            self.go()
    def test_invalid_filename_kept_and_no_state_written(self):
        self.dav.inbox[A]["../secrets.json"] = b"abc"
        with self.assertRaisesRegex(SyncError, "Unerwartete Datei"):
            self.go()
        self.assertIsNone(self.dav.snapshot)
    def test_malformed_payload_kept_in_inbox(self):
        name = self.dav.add(A, 1, ITEM_A)
        self.dav.inbox[A][name] = b"{}"
        with self.assertRaisesRegex(SyncError, "Ungültiger"):
            self.go()
        self.assertIn(name, self.dav.inbox[A])
        self.assertEqual(state(self.db)["state_version"], 0)
    def test_rejected_has_receipt_and_does_not_advance_global_version(self):
        filename, raw = operation(A, 1, ITEM_A)
        obj = json.loads(raw)
        obj["operation"]["type"] = "trip.finish"
        self.dav.inbox[A][filename] = canonical(obj)
        r = self.go()
        self.assertEqual((r["rejected"], r["state_version"]), (1, 0))
        receipt = json.loads(self.dav.receipts[A, filename])
        self.assertEqual(receipt["status"], "rejected")
        self.assertEqual(receipt["code"], "UNSUPPORTED_OPERATION")
        self.assertEqual(json.loads(self.dav.snapshot)["processed_sequences"][A], 1)
    def test_rejected_operation_crash_can_recover_same_state_version(self):
        # Start with version 0 snapshot (no accepted business changes).
        self.go()
        name, raw = operation(A, 1, ITEM_A)
        obj = json.loads(raw)
        obj["operation"]["type"] = "trip.finish"
        self.dav.inbox[A][name] = canonical(obj)
        self.dav.fail_on = "before_state"
        with self.assertRaises(SyncError):
            self.go()
        self.assertEqual(state(self.db)["state_version"], 0)
        self.assertEqual(state(self.db)["processed_sequences"], {A: 1})
        # Remote snapshot is still version 0, but ACK A is missing.
        self.assertEqual(json.loads(self.dav.snapshot)["processed_sequences"], {})
        recovered = self.go()
        self.assertEqual((recovered["duplicate"], recovered["cleaned"]), (1, 1))
        self.assertEqual(json.loads(self.dav.snapshot)["processed_sequences"], {A: 1})

    def test_remote_ack_ahead_same_version_fails_closed(self):
        self.go()
        snapshot = json.loads(self.dav.snapshot)
        snapshot["processed_sequences"][A] = 3
        self.dav.snapshot = canonical(snapshot)
        with self.assertRaisesRegex(SyncError, "Cloud-Sequenz neuer"):
            self.go()

    def test_reopen_sqlite_after_commit_failure(self):
        self.dav.add(A, 1, ITEM_A)
        self.dav.fail_on = "before_state"
        with self.assertRaises(SyncError):
            self.go()
        self.db.close()
        self.db = sqlite_db(self.dbpath)
        self.assertEqual(self.go()["duplicate"], 1)
        self.assertEqual(state(self.db)["state_version"], 1)


if __name__ == "__main__":
    unittest.main()
