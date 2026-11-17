import contextlib
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from tools import beta_speed_lab as lab
from tools.beta_speed_diagnostics import Diagnostics, DiagnosticTransport
from worker.processor import SyncError
from worker.webdav import NextcloudDav, TransientDavError


DEVICE = 'a' * 32
FILE = '000000000277_' + 'b' * 32 + '.json'
PRIVATE = 'https://private.invalid/token user-secret /home/private payload-secret'


class DiagnosticTests(unittest.TestCase):
    def setup_transport(self, responses):
        dav = NextcloudDav('https://cloud.example.invalid', 'worker', 'secret')
        diagnostic = Diagnostics()
        original = lambda *args, **kwargs: responses.pop(0)
        dav._req = lambda *args, **kwargs: diagnostic.request(original, *args, **kwargs)
        return DiagnosticTransport(dav, diagnostic), diagnostic

    def test_receipt_lock_stops_once_with_context_and_does_not_publish(self):
        responses = [(423, PRIVATE.encode(), {'Authorization': PRIVATE})]
        transport, diagnostic = self.setup_transport(responses)
        diagnostic.last_completed_version = 286
        with self.assertRaises(SyncError):
            diagnostic.call('process_cycle', transport.publish_receipt, DEVICE, FILE, b'{}')
        self.assertEqual(diagnostic.failure['stage'], 'publish_receipt')
        self.assertEqual(diagnostic.failure['reason'], 'dav-locked')
        self.assertEqual(diagnostic.failure['last_http']['status'], 423)
        self.assertEqual(diagnostic.failure['last_http']['method'], 'GET')
        self.assertEqual(diagnostic.failure['last_http']['resource'], 'receipts')
        self.assertEqual(diagnostic.failure['last_completed_cycle_version'], 286)
        self.assertEqual(responses, [])
        for secret in (PRIVATE, DEVICE, FILE, 'Authorization'):
            self.assertNotIn(secret, json.dumps(diagnostic.failure))

    def test_snapshot_readback_mismatch_is_not_reported_as_http_failure(self):
        responses = [(204, b'', {}), (200, b'wrong-private-payload', {})]
        transport, diagnostic = self.setup_transport(responses)
        with self.assertRaises(SyncError): transport.publish_state(b'{}')
        self.assertEqual(diagnostic.failure['stage'], 'publish_state')
        self.assertEqual(diagnostic.failure['reason'], 'publication-verification-failed')
        self.assertEqual(diagnostic.failure['last_http']['status'], 200)
        self.assertNotIn('wrong-private-payload', json.dumps(diagnostic.failure))

    def test_each_stage_clears_previous_http_context(self):
        transport, diagnostic = self.setup_transport([(200, b'{}', {})])
        self.assertEqual(transport.read_state(), {})
        def fail(): raise SyncError('Snapshot-Konflikt bei gleicher Version')
        with self.assertRaises(SyncError): diagnostic.call('process_cycle', fail)
        self.assertIsNone(diagnostic.failure['last_http'])
        self.assertEqual(diagnostic.failure['reason'], 'snapshot-same-version-conflict')

    def test_control_lock_is_reported_even_without_sync_exception(self):
        transport, diagnostic = self.setup_transport([(423, b'', {})])
        with self.assertRaises(lab.LabError):
            diagnostic.call('control_read', lab.read_control, transport.adapter)
        self.assertEqual(diagnostic.failure['stage'], 'control_read')
        self.assertEqual(diagnostic.failure['reason'], 'dav-locked')
        self.assertEqual(diagnostic.failure['last_http']['resource'], 'control')

    def test_wrapped_transient_http_error_exports_code_only(self):
        diagnostic = Diagnostics()
        def request(*args):
            cause = urllib.error.HTTPError(PRIVATE, 503, PRIVATE, {}, None)
            raise TransientDavError(PRIVATE) from cause
        with self.assertRaises(TransientDavError):
            diagnostic.call('read_state', diagnostic.request, request, 'GET', ('state', 'current.json'))
        self.assertEqual(diagnostic.failure['last_http']['status'], 503)
        self.assertEqual(diagnostic.failure['reason'], 'dav-http-error')
        self.assertNotIn(PRIVATE, json.dumps(diagnostic.failure))

    def test_unknown_exception_text_and_path_are_not_exported(self):
        diagnostic = Diagnostics()
        def request(*args): raise SyncError(PRIVATE)
        with self.assertRaises(SyncError):
            diagnostic.call('read_operation', diagnostic.request, request, 'GET', ('inbox', DEVICE, FILE))
        self.assertEqual(diagnostic.failure['reason'], 'sync-validation-failed')
        self.assertNotIn(PRIVATE, json.dumps(diagnostic.failure))
        self.assertNotIn(DEVICE, json.dumps(diagnostic.failure))

    def test_cli_failure_includes_diagnostics_and_preserves_exit_code(self):
        def fail(*args, diagnostics, **kwargs):
            transport, _ = self.setup_transport([(423, b'', {})])
            transport.diagnostics = diagnostics
            # Use the same diagnostic instance for request and semantic stage.
            transport.adapter._req = lambda *a, **k: diagnostics.request(lambda *a, **k: (423, b'', {}), *a, **k)
            transport.read_state()
        output = io.StringIO()
        with patch('sys.argv', ['beta_speed_lab.py', 'run', '--enable-writes']), \
             patch.object(lab, 'run', side_effect=fail), contextlib.redirect_stdout(output):
            self.assertEqual(lab.main(), 2)
        report = json.loads(output.getvalue())
        self.assertEqual(report['error_class'], 'SyncError')
        self.assertEqual(report['diagnostics']['stage'], 'read_state')
        self.assertEqual(report['diagnostics']['reason'], 'dav-locked')
        self.assertTrue(report['cloud_changes_possible'])


if __name__ == '__main__': unittest.main()
