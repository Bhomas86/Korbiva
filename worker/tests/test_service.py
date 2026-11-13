"""Offline unit tests for staged systemd-compatible worker lifecycle."""
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from worker.engine import canonical
from worker.service import (
    ConfigError, STOP, WriterLock, execute, load_password, main, preflight, read_config
)
from worker.webdav import TransientDavError
from worker.processor import SyncError

A = "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa"
B = "bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb"
ITEM = "11111111111141118111111111111111"
PRODUCT = "22222222222242228222222222222222"
UNIT = "33333333333343338333333333333333"


class FakeTransport:
    def __init__(self):
        self.inbox = {A: {}, B: {}}
        self.snapshot = None
        self.receipts = {}
        self.requests = []
        self.fail_folder = None
        self.unexpected = False

    def verify_folder(self, *parts):
        self.requests.append(("PROPFIND", parts))
        if parts == self.fail_folder:
            raise SyncError("Missing folder")
        return True

    def list_devices(self):
        self.requests.append(("PROPFIND", ("inbox",)))
        return [A, B] + (["cccccccccccc4ccc8ccccccccccccccc"] if self.unexpected else [])

    def list_operations(self, device):
        self.requests.append(("PROPFIND", ("inbox", device)))
        return sorted(self.inbox[device])

    def read_operation(self, device, filename):
        self.requests.append(("GET", ("inbox", device, filename)))
        return self.inbox[device][filename]

    def read_state(self):
        self.requests.append(("GET", ("state", "current.json")))
        return json.loads(self.snapshot) if self.snapshot is not None else None

    def publish_state(self, raw):
        self.requests.append(("PUT", ("state", "current.json")))
        self.snapshot = raw

    def publish_receipt(self, device, filename, raw):
        self.requests.append(("PUT", ("receipts", device, filename)))
        self.receipts[device, filename] = raw

    def delete_processed(self, device, filename, expected):
        self.requests.append(("DELETE", ("inbox", device, filename)))
        if self.inbox[device].get(filename) != expected:
            raise AssertionError("Changed")
        del self.inbox[device][filename]
        return True

    def add(self, device=A, seq=1):
        opid = "%032x" % (2000 + seq)
        filename = f"{seq:012d}_{opid}.json"
        data = canonical({
            "schema_version": 1, "operation_id": opid,
            "device_id": device, "sequence": seq,
            "client_created_at": "2026-11-13T09:00:00Z",
            "base_state_version": 0,
            "operation": {
                "type": "entry.add", "entry_id": ITEM,
                "product_id": PRODUCT, "list_scope": "general",
                "store_id": None, "quantity": "1",
                "unit_id": UNIT
            }
        })
        self.inbox[device][filename] = data
        return filename


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.conf_path = self.root / "test-worker.toml"
        self.db = str(self.root / "storage" / "pilot.sqlite3")
        self.cfg = {
            "nextcloud": {
                "url": "https://cloud.example",
                "username": "korbiva-worker",
                "mount": "Korbiva-Worker-Test",
            },
            "worker": {
                "database": self.db,
                "poll_seconds": 5,
                "devices": [A, B],
            },
            "safety": {"test_only": True, "allow_writes": False}
        }
        self.dav = FakeTransport()
        STOP.clear()

    def tearDown(self):
        STOP.clear()
        self.temp.cleanup()

    def write_config(self, text=None):
        if text is None:
            text = f'''[nextcloud]
url = "https://cloud.example"
username = "korbiva-worker"
mount = "Korbiva-Worker-Test"
[worker]
database = "{self.db}"
poll_seconds = 5
devices = ["{A}","{B}"]
[safety]
test_only = true
allow_writes = false
'''
        self.conf_path.write_text(text, encoding="utf-8")

    def test_read_only_check_never_writes_or_creates_database(self):
        result = execute(self.cfg, "check", transport=self.dav)
        self.assertEqual(result["devices"], 2)
        self.assertFalse(Path(self.db).exists())
        self.assertFalse(any(method in ("PUT", "DELETE", "MKCOL")
                             for method, _ in self.dav.requests))

    def test_test_and_writes_double_opt_in(self):
        with self.assertRaisesRegex(ConfigError, "enable-writes"):
            execute(self.cfg, "once", enable_writes=False, transport=self.dav)
        with self.assertRaisesRegex(ConfigError, "allow_writes=true"):
            execute(self.cfg, "once", enable_writes=True, transport=self.dav)
        self.assertFalse(Path(self.db).exists())

    def test_enabled_one_shot_keeps_data_in_local_sqlite(self):
        self.cfg["safety"]["allow_writes"] = True
        name = self.dav.add()
        result = execute(self.cfg, "once", enable_writes=True, transport=self.dav)
        self.assertEqual(result["applied"], 1)
        self.assertEqual(result["cleaned"], 1)
        self.assertEqual(result["state_version"], 1)
        self.assertTrue(Path(self.db).is_file())
        self.assertIn((A, name), self.dav.receipts)
        self.assertFalse(self.dav.inbox[A])

    def test_no_snapshot_reupload_during_idle_worker_cycle(self):
        self.cfg["safety"]["allow_writes"] = True
        execute(self.cfg, "once", enable_writes=True, transport=self.dav)
        state_put_count = sum(
            r == ("PUT", ("state", "current.json"))
            for r in self.dav.requests)
        self.assertEqual(state_put_count, 1)
        result = execute(self.cfg, "once", enable_writes=True, transport=self.dav)
        self.assertFalse(result["snapshot_published"])
        self.assertEqual(sum(r == ("PUT", ("state", "current.json"))
                             for r in self.dav.requests), 1)

    def test_background_loop_stops_after_one_safe_cycle(self):
        self.cfg["safety"]["allow_writes"] = True
        self.dav.add()
        result = execute(self.cfg, "run", enable_writes=True, transport=self.dav,
                         on_cycle=lambda result: STOP.set())
        self.assertEqual(result["iterations"], 1)
        self.assertTrue(Path(self.db).exists())

    def test_unknown_device_between_preflight_and_cycle_stops(self):
        self.cfg["safety"]["allow_writes"] = True
        original = self.dav.list_devices
        n = 0
        def changing_list():
            nonlocal n
            n += 1
            if n > 1:
                self.dav.unexpected = True
            return original()
        with patch.object(self.dav, "list_devices", changing_list):
            with self.assertRaisesRegex(SyncError, "Unerwarteter Geräteordner"):
                execute(self.cfg, "once", enable_writes=True, transport=self.dav)

    def test_missing_receipt_directory_stops_before_all_writes(self):
        self.cfg["safety"]["allow_writes"] = True
        self.dav.fail_folder = ("receipts", A)
        with self.assertRaisesRegex(SyncError, "Missing folder"):
            execute(self.cfg, "once", enable_writes=True, transport=self.dav)
        self.assertFalse(Path(self.db).exists())

    def test_config_parses_only_explicit_test_settings(self):
        self.write_config()
        result = read_config(self.conf_path)
        self.assertTrue(result["safety"]["test_only"])
        self.assertFalse(result["safety"]["allow_writes"])

    def test_config_rejects_production_mount(self):
        self.write_config()
        text = self.conf_path.read_text().replace(
            "Korbiva-Worker-Test", "Korbiva/sync/v1")
        self.write_config(text)
        with self.assertRaisesRegex(ConfigError, "Test/Pilot"):
            read_config(self.conf_path)

    def test_config_rejects_wrong_data_types(self):
        self.write_config()
        for original, replacement in (
            ("poll_seconds = 5", "poll_seconds = true"),
            ("devices = [", "devices = [\"wrong\","),
            ("test_only = true", "test_only = false"),
            ("allow_writes = false", "allow_writes = 1"),
            ("poll_seconds = 5", "poll_seconds = 0"),
        ):
            with self.subTest(replacement=replacement):
                text = self.conf_path.read_text()
                self.conf_path.write_text(text.replace(original, replacement))
                with self.assertRaises(ConfigError):
                    read_config(self.conf_path)
                self.write_config()

    def test_config_rejects_db_in_nextcloud_folder(self):
        self.write_config()
        text = self.conf_path.read_text().replace(
            self.db, "/data/nextcloud/files/pilot.sqlite3")
        self.write_config(text)
        with self.assertRaisesRegex(ConfigError, "Nextcloud-Dateiordner"):
            read_config(self.conf_path)

    def test_process_lock_does_not_allow_second_writer(self):
        with WriterLock(self.db):
            with self.assertRaisesRegex(ConfigError, "zweiter Worker|Bereits ein"):
                with WriterLock(self.db):
                    pass

    def test_two_path_spellings_cannot_run_parallel_workers(self):
        alias = str(self.root / "storage" / ".." / "storage" / "pilot.sqlite3")
        with WriterLock(self.db):
            with self.assertRaisesRegex(ConfigError, "Bereits ein Worker"):
                with WriterLock(alias):
                    pass

    def test_only_private_password_file_is_allowed(self):
        path = self.root / "password"
        path.write_text("not-real-secret\n", encoding="utf-8")
        self.cfg["nextcloud"]["password_file"] = str(path)
        path.chmod(0o644)
        with patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": ""}):
            with self.assertRaisesRegex(ConfigError, "0600"):
                load_password(self.cfg)
            path.chmod(0o600)
            self.assertEqual(load_password(self.cfg), "not-real-secret")

    def test_systemd_credentials_takes_precedence(self):
        p = self.root / "nextcloud-password"
        p.write_text("test-systemd-token\n", encoding="utf-8")
        with patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": str(self.root)}):
            self.assertEqual(load_password(self.cfg), "test-systemd-token")

    def test_startup_outage_is_retryable_exit_75(self):
        with patch("worker.service.read_config", return_value=self.cfg), patch(
                "worker.service.execute", side_effect=TransientDavError("offline")):
            self.assertEqual(main(["--config", "test.toml",
                                   "--enable-writes", "once"]), 75)

    def test_invalid_configuration_is_non_retryable_exit_78(self):
        with patch("worker.service.read_config",
                   side_effect=ConfigError("Test-Konfiguration fehlt")):
            self.assertEqual(main(["--config", "test.toml", "check"]), 78)

    def test_secret_does_not_allow_multiline(self):
        p = self.root / "nextcloud-password"
        p.write_text("line1\nline2\n", encoding="utf-8")
        with patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": str(self.root)}):
            with self.assertRaisesRegex(ConfigError, "Unzulässiger"):
                load_password(self.cfg)


if __name__ == "__main__":
    unittest.main()
