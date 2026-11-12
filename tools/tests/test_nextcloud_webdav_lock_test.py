"""Offline-only tests for the WebDAV LOCK proof. Never connect to Nextcloud."""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import nextcloud_webdav_lock_test as probe


class TestWebdavLockProbe(unittest.TestCase):
    def test_safe_relative_paths(self):
        self.assertEqual(probe.safe_relative_path("folder/test file.txt"), "folder/test%20file.txt")
        for item in ("", "../passwd", "a/../b", "a//b", "/../b",
                     "abc?x=1", "a#b", "a\\b", "a/./b", "a/\n/b"):
            with self.subTest(item=item):
                with self.assertRaises(ValueError):
                    probe.safe_relative_path(item)

    def test_propfind_fileid_and_lock_status(self):
        xml = b'''<?xml version="1.0"?>
        <d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"
           xmlns:nc="http://nextcloud.org/ns">
        <d:response><d:propstat><d:prop><oc:fileid>12345</oc:fileid>
          <d:resourcetype/><d:getetag>"x"</d:getetag>
          <nc:lock>0</nc:lock></d:prop>
          <d:status>HTTP/1.1 200 OK</d:status>
        </d:propstat></d:response></d:multistatus>'''
        with patch.object(probe, "request", return_value=probe.Result(207, {}, xml)):
            self.assertEqual(probe.props(None, "url"), (12345, False))

    def test_propfind_rejects_missing_id_and_collection(self):
        for prop in ("<d:resourcetype/>",
                     "<oc:fileid>1</oc:fileid><d:resourcetype><d:collection/></d:resourcetype>"):
            xml = ('''<d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">
              <d:response><d:propstat><d:status>HTTP/1.1 200 OK</d:status>
              <d:prop>''' + prop + '''</d:prop>
              </d:propstat></d:response></d:multistatus>''').encode()
            with patch.object(probe, "request", return_value=probe.Result(207, {}, xml)):
                with self.assertRaises(RuntimeError):
                    probe.props(None, "url")

    def test_requires_exact_probe_content(self):
        for content in (b"PRIVATE", b"", b"KORBIVA_LOCK_PROBE_V1_extra"):
            with patch.object(probe, "request", return_value=probe.Result(200, {}, content)):
                with self.assertRaises(RuntimeError):
                    probe.get_probe(None, "url")
        with patch.object(probe, "request", return_value=probe.Result(
                200, {}, b"KORBIVA_LOCK_PROBE_V1\n")):
            self.assertEqual(probe.get_probe(None, "url"), b"KORBIVA_LOCK_PROBE_V1\n")

    def test_lock_token_header_or_xml_body(self):
        header = probe.Result(200, {"Lock-Token": "<opaquelocktoken:123>"}, b"")
        self.assertEqual(probe.lock_token(header), "<opaquelocktoken:123>")
        body = b'<d:prop xmlns:d="DAV:"><d:lockdiscovery><d:activelock><d:locktoken><d:href>opaquelocktoken:abc</d:href></d:locktoken></d:activelock></d:lockdiscovery></d:prop>'
        self.assertEqual(probe.lock_token(probe.Result(200, {}, body)),
                         "<opaquelocktoken:abc>")
        self.assertIsNone(probe.lock_token(probe.Result(423, {}, b"")))

    def test_two_direction_denies_competing_lock_and_write(self):
        steps = []
        def acquire(client, url):
            steps.append((client, "LOCK"))
            return (200, "<token>") if client == "A" else (423, None)
        def release(client, url, token):
            steps.append((client, "UNLOCK", token))
            return 204
        def put(client, url, content):
            steps.append((client, "PUT"))
            return 423
        with patch.object(probe, "acquire", acquire):
            with patch.object(probe, "release", release):
                with patch.object(probe, "same_content_put", put):
                    with redirect_stdout(io.StringIO()):
                        ok = probe.run_turn("A", "B", "urlA", "urlB", b"MARK", "A", "B")
        self.assertTrue(ok)
        self.assertEqual(steps, [("A", "LOCK"), ("B", "LOCK"), ("B", "PUT"),
                                 ("A", "UNLOCK", "<token>")])

    def test_second_lock_is_never_accepted_as_exclusive(self):
        steps = []
        def acquire(client, url):
            return (200, "<tokenA>") if client == "A" else (200, "<tokenB>")
        def release(client, url, token):
            steps.append((client, token))
            return 204
        with patch.object(probe, "acquire", acquire):
            with patch.object(probe, "release", release):
                with patch.object(probe, "same_content_put", side_effect=AssertionError("should not PUT")):
                    with redirect_stdout(io.StringIO()):
                        ok = probe.run_turn("A", "B", "urlA", "urlB", b"MARK", "A", "B")
        self.assertFalse(ok)
        self.assertEqual(steps, [("B", "<tokenB>"), ("A", "<tokenA>")])

    def test_write_without_token_accepted_is_failure(self):
        unlocked = []
        with patch.object(probe, "acquire", side_effect=[(200, "<a>"), (423, None)]):
            with patch.object(probe, "release", side_effect=lambda c, u, t: unlocked.append(t) or 204):
                with patch.object(probe, "same_content_put", return_value=204):
                    with redirect_stdout(io.StringIO()):
                        ok = probe.run_turn("A", "B", "urlA", "urlB", b"MARK", "A", "B")
        self.assertFalse(ok)
        self.assertEqual(unlocked, ["<a>"])

    def test_cleanup_failure_is_hard_error(self):
        with patch.object(probe, "acquire", side_effect=[(200, "<a>"), (423, None)]):
            with patch.object(probe, "release", return_value=500):
                with patch.object(probe, "same_content_put", return_value=423):
                    with redirect_stdout(io.StringIO()):
                        with self.assertRaisesRegex(RuntimeError, "UNLOCK"):
                            probe.run_turn("A", "B", "urlA", "urlB", b"MARK", "A", "B")


if __name__ == "__main__":
    unittest.main()
