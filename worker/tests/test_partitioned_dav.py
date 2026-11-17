import unittest
from unittest.mock import patch

from worker.partitioned_dav import PartitionedDav
from worker.webdav import NextcloudDav, TransientDavError


class PartitionedDavTests(unittest.TestCase):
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
