"""No-network tests for safe Nextcloud DAV folder and data operations."""
import json
import unittest
from worker.processor import SyncError
from worker.webdav import NextcloudDav, _children, _xml_entries

DEVICE = "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa"
FILE = "000000000001_11111111111141118111111111111111.json"
ROOT = "/remote.php/dav/files/worker/Korbiva/sync/v1"


def propfind(path, children):
    def item(name, folder, size=None):
        res = "<d:collection/>" if folder else ""
        length = "" if size is None else "<d:getcontentlength>" + str(size) + "</d:getcontentlength>"
        return ('<d:response><d:href>' + name +
                '</d:href><d:propstat><d:prop><d:resourcetype>' + res +
                '</d:resourcetype>' + length +
                '</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>')
    return ('<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' +
            item(path + "/", True) +
            ''.join(item(path + "/" + n, folder, size) for n, folder, size in children) +
            '</d:multistatus>').encode()


class FakeDav(NextcloudDav):
    def __init__(self):
        super().__init__("https://cloud.example", "worker", "fake-token-not-real")
        self.calls = []
        self.responses = []
    def queue(self, status, body=b"", headers=None):
        self.responses.append((status, body, headers or {}))
    def _req(self, method, parts, data=None, headers=None, max_response=1024*1024):
        self.calls.append((method, parts, data, headers))
        if not self.responses:
            raise AssertionError("Unexpected HTTP request " + method)
        return self.responses.pop(0)


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.dav = FakeDav()
    def test_rejects_insecure_and_redirectable_urls(self):
        for url in ("http://cloud.example", "https://cloud.example/a",
                    "https://u:p@cloud.example", "https://cloud.example/?x=2"):
            with self.subTest(url=url), self.assertRaises(SyncError):
                NextcloudDav(url, "worker", "token")
        with self.assertRaises(SyncError):
            NextcloudDav("https://cloud.example", "worker", "token", "../other")
    def test_path_prevents_escape(self):
        with self.assertRaises(SyncError):
            self.dav._url("..", "state")
        with self.assertRaises(SyncError):
            self.dav._url("state/../secrets")
        self.assertEqual(self.dav._url("state", "current.json"),
                         "https://cloud.example" + ROOT + "/state/current.json")
    def test_device_listing_reads_only_direct_subfolders(self):
        self.dav.queue(207, propfind(ROOT + "/inbox", [(DEVICE + "/", True, None)]))
        self.assertEqual(self.dav.list_devices(), [DEVICE])
        self.assertEqual(self.dav.calls[0][0], "PROPFIND")
        self.assertEqual(self.dav.calls[0][3], {"Depth": "1"})
    def test_inbox_rejects_unexpected_filename_or_unbounded_size(self):
        path = ROOT + "/inbox/" + DEVICE
        for name, size in (("intruder.txt", 1), (FILE, 20000)):
            self.dav.queue(207, propfind(path, [(name, False, size)]))
            with self.subTest(name=name), self.assertRaises(SyncError):
                self.dav.list_operations(DEVICE)
    def test_inbox_filename_and_size_pass(self):
        path = ROOT + "/inbox/" + DEVICE
        self.dav.queue(207, propfind(path, [(FILE, False, 1024)]))
        self.assertEqual(self.dav.list_operations(DEVICE), [FILE])
    def test_propfind_fails_on_child_from_different_tree(self):
        data = propfind(ROOT + "/inbox", [("../other", True, None)])
        with self.assertRaises(SyncError):
            _children(_xml_entries(data), ROOT + "/inbox", required_folder=True)
    def test_get_state_missing_is_not_an_error(self):
        self.dav.queue(404)
        self.assertIsNone(self.dav.read_state())
    def test_etag_cache_avoids_repeat_snapshot_download(self):
        raw = b'{"schema_version":1,"state_version":1}'
        self.dav.queue(200, raw, {"ETag": '"version-one"'})
        self.dav.queue(304)
        first = self.dav.read_state()
        second = self.dav.read_state()
        self.assertEqual(first, second)
        self.assertEqual(self.dav.calls[0][3], {})
        self.assertEqual(self.dav.calls[1][3],
                         {"If-None-Match": '"version-one"'})

    def test_failed_conditional_get_keeps_last_valid_cache(self):
        raw = b'{"schema_version":1}'
        self.dav.queue(200, raw, {"ETag": '"a"'})
        self.assertEqual(self.dav.read_state(), {"schema_version": 1})
        self.dav.queue(403)
        with self.assertRaisesRegex(SyncError, "HTTP 403"):
            self.dav.read_state()
        self.dav.queue(304)
        self.assertEqual(self.dav.read_state(), {"schema_version": 1})

    def test_200_get_replaces_old_etag_and_data(self):
        self.dav.queue(200, b'{"state_version":1}', {"ETag": '"old"'})
        self.dav.queue(200, b'{"state_version":2}', {"ETag": '"new"'})
        self.assertEqual(self.dav.read_state()["state_version"], 1)
        self.assertEqual(self.dav.read_state()["state_version"], 2)
        self.assertEqual(self.dav._cached_state_etag, '"new"')

    def test_put_invalidates_conditional_state_cache(self):
        raw = b'{"state_version":3}'
        self.dav.queue(200, b'{"state_version":2}', {"ETag": '"old"'})
        self.dav.read_state()
        self.dav.queue(201)
        self.dav.queue(200, raw)
        self.dav.publish_state(raw)
        self.assertIsNone(self.dav._cached_state_etag)
        self.dav.queue(200, raw, {"ETag": '"new"'})
        self.assertEqual(self.dav.read_state()["state_version"], 3)
        self.assertEqual(self.dav.calls[-1][3], {})

    def test_cloud_state_rejects_ambiguous_json(self):
        self.dav.queue(200, b'{"schema_version":1,"schema_version":1}')
        with self.assertRaisesRegex(SyncError, "mehrdeutiges"):
            self.dav.read_state()
    def test_snapshot_put_requires_exact_get_readback(self):
        raw = b'{"schema_version":1,"state_version":5}'
        self.dav.queue(201)
        self.dav.queue(200, raw)
        self.dav.publish_state(raw)
        self.assertEqual([x[0] for x in self.dav.calls], ["PUT", "GET"])
        self.assertEqual(self.dav.calls[0][2], raw)
        self.assertEqual(self.dav.calls[1][1], ("state", "current.json"))
    def test_publish_mismatch_fails_and_worker_cannot_delete(self):
        self.dav.queue(201)
        self.dav.queue(200, b'{"not":"same"}')
        with self.assertRaisesRegex(SyncError, "nicht bytegenau"):
            self.dav.publish_state(b'{"schema_version":1}')
    def test_receipt_put_and_verify(self):
        raw = b'{"status":"applied"}'
        self.dav.queue(404)
        self.dav.queue(201)
        self.dav.queue(200, raw)
        self.dav.publish_receipt(DEVICE, FILE, raw)
        self.assertEqual([x[0] for x in self.dav.calls], ["GET", "PUT", "GET"])
        self.assertEqual(self.dav.calls[1][1], ("receipts", DEVICE, FILE))
        self.assertEqual(self.dav.calls[1][3], {"If-None-Match": "*"})

    def test_identical_receipt_is_not_uploaded_again(self):
        raw = b'{"status":"applied"}'
        self.dav.queue(200, raw)
        self.dav.publish_receipt(DEVICE, FILE, raw)
        self.assertEqual([x[0] for x in self.dav.calls], ["GET"])

    def test_conflicting_existing_receipt_is_never_overwritten(self):
        self.dav.queue(200, b'{"status":"rejected"}')
        with self.assertRaisesRegex(SyncError, "nicht überein"):
            self.dav.publish_receipt(DEVICE, FILE, b'{"status":"applied"}')
        self.assertEqual([x[0] for x in self.dav.calls], ["GET"])

    def test_receipt_put_412_requires_identical_readback(self):
        raw = b'{"status":"applied"}'
        self.dav.queue(404)
        self.dav.queue(412)
        self.dav.queue(200, raw)
        self.dav.publish_receipt(DEVICE, FILE, raw)
        self.assertEqual([x[0] for x in self.dav.calls], ["GET", "PUT", "GET"])

    def test_receipt_put_412_conflict_fails_closed(self):
        self.dav.queue(404)
        self.dav.queue(412)
        self.dav.queue(200, b'{"status":"other"}')
        with self.assertRaisesRegex(SyncError, "nicht bytegenau"):
            self.dav.publish_receipt(DEVICE, FILE, b'{"status":"applied"}')

    def test_propfound_directory_read_only(self):
        self.dav.queue(207, propfind(ROOT + "/state", []))
        self.assertTrue(self.dav.verify_folder("state"))
        self.assertEqual(self.dav.calls[0][0], "PROPFIND")
        self.assertEqual(self.dav.calls[0][3], {"Depth": "0"})
    def test_delete_requires_matching_bytes_and_strong_etag(self):
        raw = b'{"x":1}'
        self.dav.queue(200, raw, {"ETag": '"abc"'})
        self.dav.queue(204)
        self.assertTrue(self.dav.delete_processed(DEVICE, FILE, raw))
        self.assertEqual(self.dav.calls[1][0], "DELETE")
        self.assertEqual(self.dav.calls[1][3], {"If-Match": '"abc"'})
    def test_delete_refuses_modified_content(self):
        self.dav.queue(200, b'{"changed":true}', {"ETag": '"abc"'})
        with self.assertRaisesRegex(SyncError, "verändert"):
            self.dav.delete_processed(DEVICE, FILE, b'{"old":true}')
        self.assertEqual(len(self.dav.calls), 1)
    def test_delete_refuses_missing_weak_etag(self):
        for headers in ({}, {"ETag": 'W/"abc"'}):
            self.dav.queue(200, b"data", headers)
            self.assertFalse(self.dav.delete_processed(DEVICE, FILE, b"data"))
        self.assertEqual([x[0] for x in self.dav.calls], ["GET","GET"])
    def test_delete_412_keeps_file(self):
        self.dav.queue(200, b"data", {"ETag": '"abc"'})
        self.dav.queue(412)
        self.assertFalse(self.dav.delete_processed(DEVICE, FILE, b"data"))
    def test_same_user_not_used_as_device_id(self):
        with self.assertRaises(SyncError):
            self.dav.list_operations("Thomas")
    def test_xml_parser_refuses_non_multistatus(self):
        with self.assertRaises(SyncError):
            _xml_entries(b"<html/>")


if __name__ == "__main__":
    unittest.main()
