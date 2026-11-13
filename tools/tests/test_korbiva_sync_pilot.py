"""Offline safety and failure recovery checks for the isolated Korbiva sync pilot."""
import concurrent.futures
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import korbiva_sync_pilot as p


class LocalDav:
    def __init__(self):
        self.files = {}
        self.lock = threading.Lock()
        self.events = []
        self.fail_publish = False
        self.fail_delete = False
    def list_files(self, device):
        with self.lock:
            return sorted(x[2] for x in self.files
                          if x[:2] == ("inbox", device))
    def get(self, *path):
        with self.lock:
            if path not in self.files:
                return 404, b"", {}
            return 200, self.files[path], {"ETag": '"test"'}
    def create_command(self, device, filename, raw):
        with self.lock:
            key = ("inbox", device, filename)
            if key in self.files:
                raise p.PilotError("Existing file – no overwrite")
            self.files[key] = raw
            self.events.append("create")
            return 201
    def publish(self, raw):
        if self.fail_publish:
            raise p.PilotError("Injected publish failure")
        with self.lock:
            self.files[("state", "current.json")] = raw
            self.events.append("published")
    def cleanup(self, device, filename, expected):
        if self.fail_delete:
            return False
        with self.lock:
            key = ("inbox", device, filename)
            if self.files.get(key) != expected:
                raise p.PilotError("changed")
            del self.files[key]
            self.events.append("deleted")
            return True


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "pilot.sqlite3")
    def tearDown(self):
        self.tmp.cleanup()
    def command(self, d, seq, name):
        fn, raw = p.new_command(d, seq, name)
        self.assertEqual(p.valid_command(d, fn, raw)["name"], name)
        return fn, raw
    def test_paths_never_escape_pilot(self):
        for val in ("../../secrets", "/", "Korbiva Pilot", "",
                    "%2e%2e", "private/file"):
            with self.assertRaises(p.PilotError):
                p.safe_child(val, "inbox")
        with self.assertRaises(p.PilotError):
            p.safe_child("Korbiva-Pilot", "..", "other")
        self.assertEqual(p.safe_child("Korbiva-Pilot", "inbox", "a"),
                         "Korbiva-Pilot/inbox/a")
    def test_invalid_commands_stop(self):
        fn, raw = self.command("a", 1, "Milch")
        for wrong_device, wrong_filename, body in (
            ("b", fn, raw),
            ("a", fn.replace("000000000001", "000000000002"), raw),
            ("a", fn, b'{}'),
            ("a", fn, b'{"schema": 1,'),
            ("a", fn, b"x" * 5000),
        ):
            with self.subTest(label=wrong_filename):
                with self.assertRaises(p.PilotError):
                    p.valid_command(wrong_device, wrong_filename, body)
    def test_invalid_json_types_fail_as_pilot_errors(self):
        fn, raw = self.command("a", 1, "Milch")
        for field, value in (("schema", True), ("seq", True),
                             ("item_id", 4), ("item_id", None),
                             ("op_id", []), ("name", 2)):
            with self.subTest(field=field, value=value):
                obj = json.loads(raw)
                obj[field] = value
                with self.assertRaises(p.PilotError):
                    p.valid_command("a", fn, p.canonical(obj))

    def test_rejects_non_dav_xml_in_folder_probe(self):
        with self.assertRaisesRegex(p.PilotError, "DAV multistatus"):
            p.parse_propfind(b"<html/>")

    def test_db_add_and_replay(self):
        fn, raw = self.command("a", 1, "Milch")
        db = p.open_db(self.db)
        try:
            self.assertEqual(p.apply(db, "a", fn, raw), "APPLIED")
            self.assertEqual(p.apply(db, "a", fn, raw), "DUPLICATE")
            self.assertEqual(json.loads(p.database_snapshot(db))["version"], 1)
            self.assertEqual(db.execute("SELECT count(*) FROM items").fetchone()[0], 1)
        finally:
            db.close()
    def test_same_seq_modified_content_is_blocked(self):
        fn, raw = self.command("a", 1, "Milch")
        db = p.open_db(self.db)
        try:
            self.assertEqual(p.apply(db, "a", fn, raw), "APPLIED")
            changed = json.loads(raw)
            changed["name"] = "Brot"
            with self.assertRaisesRegex(p.PilotError, "Widersprüchlicher"):
                p.apply(db, "a", fn, p.canonical(changed))
            self.assertEqual(json.loads(p.database_snapshot(db))["version"], 1)
        finally:
            db.close()
    def test_out_of_order_does_not_skip_sequence(self):
        fn1, raw1 = self.command("a", 1, "Milch")
        fn2, raw2 = self.command("a", 2, "Brot")
        db = p.open_db(self.db)
        try:
            self.assertEqual(p.apply(db, "a", fn2, raw2), "GAP")
            self.assertEqual(p.apply(db, "a", fn1, raw1), "APPLIED")
            self.assertEqual(p.apply(db, "a", fn2, raw2), "APPLIED")
            self.assertEqual(json.loads(p.database_snapshot(db))["ack"], {"a": 2, "b": 0})
        finally:
            db.close()
    def test_two_clients_different_names_same_time(self):
        dav = LocalDav()
        commands = [("a",) + self.command("a", 1, "Milch"),
                    ("b",) + self.command("b", 1, "Brot")]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
            results = list(ex.map(lambda t: dav.create_command(*t), commands))
        self.assertEqual(results, [201, 201])
        with redirect_stdout(io.StringIO()):
            p.process_inbox(dav, self.db)
        db = p.open_db(self.db)
        try:
            state = json.loads(p.database_snapshot(db))
            self.assertEqual(state["version"], 2)
            self.assertEqual(state["ack"], {"a": 1, "b": 1})
            self.assertEqual(sorted(x["name"] for x in state["items"]), ["Brot", "Milch"])
            self.assertFalse(dav.list_files("a"))
            self.assertFalse(dav.list_files("b"))
            self.assertEqual(dav.events[-3:], ["published", "deleted", "deleted"])
        finally:
            db.close()
    def test_after_commit_failure_then_replay_safe(self):
        dav = LocalDav()
        fn, raw = self.command("a", 1, "Milch")
        dav.create_command("a", fn, raw)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(p.PilotError, "SIMULIERTER ABBRUCH"):
                p.process_inbox(dav, self.db, fail_after_commit=True)
        self.assertIn(("inbox", "a", fn), dav.files)
        self.assertNotIn(("state", "current.json"), dav.files)
        with redirect_stdout(io.StringIO()):
            c = p.process_inbox(dav, self.db)
        self.assertEqual(c["APPLIED"], 0)
        self.assertEqual(c["DUPLICATE"], 1)
        self.assertNotIn(("inbox", "a", fn), dav.files)
        self.assertEqual(json.loads(dav.files[("state", "current.json")])["version"], 1)
    def test_publish_failure_does_not_delete_inputs(self):
        dav = LocalDav()
        fn, raw = self.command("a", 1, "Milch")
        dav.create_command("a", fn, raw)
        dav.fail_publish = True
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(p.PilotError, "publish"):
                p.process_inbox(dav, self.db)
        self.assertEqual(dav.list_files("a"), [fn])
        db = p.open_db(self.db)
        try:
            self.assertEqual(json.loads(p.database_snapshot(db))["version"], 1)
        finally:
            db.close()
        dav.fail_publish = False
        with redirect_stdout(io.StringIO()):
            p.process_inbox(dav, self.db)
        self.assertFalse(dav.list_files("a"))
    def test_delete_failure_can_retry_without_duplication(self):
        dav = LocalDav()
        fn, raw = self.command("a", 1, "Milch")
        dav.create_command("a", fn, raw)
        dav.fail_delete = True
        with redirect_stdout(io.StringIO()):
            p.process_inbox(dav, self.db)
        self.assertEqual(dav.list_files("a"), [fn])
        dav.fail_delete = False
        with redirect_stdout(io.StringIO()):
            result = p.process_inbox(dav, self.db)
        self.assertEqual(result["DUPLICATE"], 1)
        self.assertFalse(dav.list_files("a"))
    def test_dup_same_operation_different_path_fails_closed(self):
        dav = LocalDav()
        fn1, raw1 = self.command("a", 1, "Milch")
        fn2, raw2 = self.command("b", 1, "Brot")
        data2 = json.loads(raw2)
        data2["op_id"] = json.loads(raw1)["op_id"]
        fn2 = fn2[:13] + data2["op_id"] + ".json"
        dav.create_command("a", fn1, raw1)
        dav.create_command("b", fn2, p.canonical(data2))
        with redirect_stdout(io.StringIO()):
            with self.assertRaises(sqlite3.IntegrityError):
                p.process_inbox(dav, self.db)
        # first op committed, second unchanged and still present for inspection
        self.assertEqual(len(dav.files), 2)
    def test_inbox_ignored_if_gapped_and_not_deleted(self):
        dav = LocalDav()
        fn2, raw2 = self.command("a", 2, "Brot")
        dav.create_command("a", fn2, raw2)
        with redirect_stdout(io.StringIO()):
            r = p.process_inbox(dav, self.db)
        self.assertEqual(r["GAP"], 1)
        self.assertEqual(dav.list_files("a"), [fn2])
        self.assertEqual(json.loads(dav.files[("state", "current.json")])["version"], 0)
    def test_new_local_db_never_overwrites_existing_cloud_snapshot(self):
        dav = LocalDav()
        dav.files[("state", "current.json")] = p.canonical({
            "schema": 1, "version": 12, "ack": {"a": 7, "b": 5},
            "items": []
        })
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(p.PilotError, "neueren Stand"):
                p.process_inbox(dav, self.db)
        self.assertEqual(json.loads(dav.files[("state", "current.json")])["version"], 12)

    def test_same_version_different_state_is_rejected(self):
        dav = LocalDav()
        dav.files[("state", "current.json")] = p.canonical({
            "schema": 1, "version": 0, "ack": {"a": 0, "b": 0},
            "items": [{"id": "x", "name": "stale", "checked": False}]
        })
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(p.PilotError, "Snapshot-Konflikt"):
                p.process_inbox(dav, self.db)

    def test_invalid_remote_json_never_overwritten(self):
        dav = LocalDav()
        dav.files[("state", "current.json")] = b"unknown content"
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(p.PilotError, "Snapshot ungültig"):
                p.process_inbox(dav, self.db)
        self.assertEqual(dav.files[("state", "current.json")], b"unknown content")

    def test_first_snapshot_is_constant_size_per_device(self):
        db = p.open_db(self.db)
        try:
            size0 = len(p.database_snapshot(db))
            for i in range(1, 151):
                fn, raw = self.command("a", i, "Milch")
                p.apply(db, "a", fn, raw)
            size1 = len(p.database_snapshot(db))
            self.assertLess(size1 - size0, 12000)  # only actual items, no op-id list
            self.assertEqual(json.loads(p.database_snapshot(db))["ack"]["a"], 150)
        finally:
            db.close()
    def test_refuses_unknown_existing_sqlite_database(self):
        with sqlite3.connect(self.db) as conn:
            conn.execute("CREATE TABLE private_data (secret TEXT)")
        with self.assertRaisesRegex(p.PilotError, "keine Korbiva"):
            p.open_db(self.db)
        with sqlite3.connect(self.db) as conn:
            self.assertIsNotNone(conn.execute(
                "SELECT name FROM sqlite_master WHERE name='private_data'"
            ).fetchone())

    def test_pilot_sqlite_application_id_set(self):
        db = p.open_db(self.db)
        self.assertEqual(db.execute("PRAGMA application_id").fetchone()[0],
                         1263684182)
        db.close()
        db2 = p.open_db(self.db)
        db2.close()

    def test_only_one_worker_per_host(self):
        with p.single_writer(self.db):
            with self.assertRaisesRegex(p.PilotError, "anderer Pilot-Worker"):
                with p.single_writer(self.db):
                    pass
    def test_fileid_must_match_across_accounts(self):
        class FolderDav:
            def __init__(self, uid):
                self.uid = uid
            def stat(self, *path):
                return {"folder": True, "fileid": self.uid}
        with self.assertRaisesRegex(p.PilotError, "unterschiedliche"):
            p.verify_folders(FolderDav("101"), FolderDav("999"))
    def test_no_redirect_on_https_clients(self):
        c = p.Client("https://example.com", "myuser", "password")
        self.assertTrue(c.opener)
        with self.assertRaises(p.PilotError):
            p.request(c, "https://evil.example/remote.php/dav/files/x/a")
    def test_propfind_parses_nextcloud_fileid_and_directory(self):
        data = b'''<d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">
          <d:response><d:href>/remote.php/dav/files/a/Korbiva-Pilot/</d:href>
          <d:propstat><d:prop><oc:fileid>1234</oc:fileid>
          <d:resourcetype><d:collection/></d:resourcetype>
          </d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>
          </d:response></d:multistatus>'''
        entries = p.parse_propfind(data)
        self.assertEqual(len(entries), 1)
        self.assertTrue(entries[0]["folder"])
        self.assertEqual(entries[0]["fileid"], "1234")
    def test_json_validation_rejects_noncanonical_identifiers(self):
        fn, raw = self.command("a", 1, "A")
        obj = json.loads(raw)
        obj["name"] = "\x00hello"
        with self.assertRaises(p.PilotError):
            p.valid_command("a", fn, p.canonical(obj))


if __name__ == "__main__":
    unittest.main()
