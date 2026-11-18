import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from worker.partitioned_dav import PartitionedDav
from worker.webdav import NextcloudDav, TransientDavError
from worker.partitioned_service import read_config, execute
from worker.service import ConfigError
from worker.tests.test_service import FakeTransport, A, B


class PartitionedDavTests(unittest.TestCase):
    def test_content_addressed_logo_url_and_all_other_path_guards(self):
        from worker.processor import SyncError
        dav = PartitionedDav("https://example.invalid", "test", "synthetic", "AP13-Test")
        name = "logo-" + "a" * 64 + ".png"
        self.assertEqual(len(name), 73)
        self.assertEqual(dav._url("catalog", name),
                         "https://example.invalid/remote.php/dav/files/test/AP13-Test/catalog/" + name)
        for parts in [("archive", name), ("catalog", "x" * 73),
                      ("catalog", "logo-" + "a" * 63 + ".png"),
                      ("catalog", "logo-" + "A" * 64 + ".png"),
                      ("catalog", name + "/../x"), ("catalog", name, "x"),
                      ("catalog", ".."), ("catalog", "logo-" + "a" * 64 + ".svg")]:
            with self.subTest(parts=parts), self.assertRaises(SyncError):
                dav._url(*parts)
        legacy = NextcloudDav("https://example.invalid", "test", "synthetic", "AP13-Test")
        with self.assertRaises(SyncError): legacy._url("catalog", name)

    def test_new_config_accepts_one_second_and_defaults_to_one_without_weakening_test_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "worker.toml"
            text = f'''[nextcloud]
url = "https://example.invalid"
username = "synthetic"
mount = "AP13-Test"
[worker]
database = "{directory}/worker.sqlite3"
devices = ["{A}", "{B}"]
[safety]
test_only = true
allow_writes = false
'''
            for poll in ("", "poll_seconds = 1\n"):
                path.write_text(text.replace("[safety]", poll + "[safety]"))
                cfg = read_config(path)
                self.assertEqual(cfg["worker"]["poll_seconds"], 1)
                dav = FakeTransport()
                self.assertEqual(execute(cfg, "check", transport=dav)["poll_seconds"], 1)
                self.assertFalse(Path(cfg["worker"]["database"]).exists())
                self.assertTrue(all(method == "PROPFIND" for method, _ in dav.requests))
            path.write_text(text.replace("test_only = true", "test_only = false"))
            with self.assertRaises(ConfigError): read_config(path)

    def test_locks_retry_identical_request_at_most_four_times(self):
        dav = PartitionedDav("https://example.invalid", "test", "synthetic", "AP13-Test")
        calls = []
        def request(*args, **kwargs):
            calls.append((args[1:], kwargs))
            return (423 if len(calls) < 4 else 201), b"", {}
        with patch.object(NextcloudDav, "_req", request), patch("worker.partitioned_dav.time.sleep") as sleep:
            self.assertEqual(dav._req("PUT", ("catalog", "current.json"), b"immutable", {"If-None-Match": "*"})[0], 201)
            self.assertEqual(len(calls), 4)
            self.assertTrue(all(c == calls[0] for c in calls))
            self.assertEqual([x.args[0] for x in sleep.call_args_list], [0.5, 1, 2])

    def test_exhaustion_is_transient_but_permission_failure_is_not_retried(self):
        dav = PartitionedDav("https://example.invalid", "test", "synthetic", "AP13-Test")
        with patch.object(NextcloudDav, "_req", return_value=(423, b"", {})) as request, patch("worker.partitioned_dav.time.sleep"):
            with self.assertRaises(TransientDavError): dav._req("GET", ("state", "current.json"))
            self.assertEqual(request.call_count, 4)
        with patch.object(NextcloudDav, "_req", return_value=(403, b"", {})) as request:
            self.assertEqual(dav._req("GET", ("state", "current.json"))[0], 403)
            self.assertEqual(request.call_count, 1)
