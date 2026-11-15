import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tools import nextcloud_worker_inbox_probe as probe
from tools.nextcloud_worker_readiness import local_state as server_local_state
from worker import engine


class FakeServer:
    """Real mutation/journal engine, in-memory DAV, no network or live files."""
    def __init__(self, root):
        self.path = Path(root) / 'test.sqlite3'
        self.db = engine.sqlite_db(self.path)
        self.db.close()
        self.lock = threading.Lock()
        self.receipts = {}; self.puts = []; self.before = None
        self.cfg = dict(nextcloud=dict(url='https://example.invalid', mount='Isolated-Test'),
                        worker=dict(database=str(self.path), devices=list(probe.DEVICES)),
                        safety=dict(test_only=True, allow_writes=True))
        self.clients = [FakeClient(self, str(i)) for i in range(2)]
        self.fail_device = None; self.lose_response = False

    def apply(self, item):
        raw = probe.canonical(item)
        with self.lock:
            self.puts.append(raw)
            if self.fail_device == item['device_id']:
                raise OSError('private remote host and SECRET must not be printed')
            db = engine.sqlite_db(self.path)
            try:
                result, _ = engine.process(db, raw, item['device_id'], item['sequence'], item['operation_id'])
            finally:
                db.close()
            filename = probe.operation_filename(item['sequence'], item['operation_id'])
            self.receipts[(item['device_id'], filename)] = engine.canonical(result)
            if self.lose_response:
                self.lose_response = False
                raise TimeoutError('committed but response lost')


class FakeClient:
    def __init__(self, server, uid):
        self.server = server; self.uid = uid; self.extra_pending = []

    def pending(self, device):
        return list(self.extra_pending)

    def snapshot(self):
        return server_local_state(self.server.path)[0]

    def read(self, parts):
        if parts[0] == 'inbox':
            return None
        return self.server.receipts.get((parts[1], parts[2]))

    def upload(self, item):
        start = time.monotonic()
        time.sleep(0.005)
        self.server.apply(item)
        return dict(result='created', start=start, end=time.monotonic())


class ProbeTests(unittest.TestCase):
    def test_parallel_rejections_and_replay_leave_business_state_and_exactly_two_rows(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                result = probe.execute(server.cfg, server.clients, store)
                self.assertTrue(result['passed']); self.assertTrue(result['initial_uploads']['request_intervals_overlap'])
                self.assertEqual(result['journal_operations_added'], 2)
                self.assertEqual(result['state_version'], 0)
                saved = store.load()
                self.assertEqual(saved['phase'], 'done')
                self.assertCountEqual(server.puts[:2], server.puts[2:])
                count = len(server.puts)
                self.assertEqual(probe.execute(server.cfg, server.clients, store), result)
                self.assertEqual(len(server.puts), count)
            state, summary = probe.local_state(server.path)
            self.assertEqual(summary['journal_operations'], 2)
            self.assertEqual(state['data']['entries'], [])
            self.assertEqual(set(state['processed_sequences'].values()), {1})

    def test_partial_upload_failure_resumes_same_ids_sequences_and_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); server.fail_device = probe.DEVICES[1]
            with probe.Ledger(Path(root) / 'run') as store:
                with self.assertRaises(OSError):
                    probe.execute(server.cfg, server.clients, store)
                before = store.load()
                self.assertEqual(before['phase'], 'initial')
                server.fail_device = None
                self.assertTrue(probe.execute(server.cfg, server.clients, store)['passed'])
                self.assertEqual(store.load()['items'], before['items'])
                self.assertEqual(probe.local_state(server.path)[1]['journal_operations'], 2)

    def test_lost_response_after_commit_is_recovered_without_extra_journal_operations(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); server.lose_response = True
            with probe.Ledger(Path(root) / 'run') as store:
                with self.assertRaises(TimeoutError):
                    probe.execute(server.cfg, server.clients, store)
                self.assertTrue(probe.execute(server.cfg, server.clients, store)['passed'])
                self.assertEqual(probe.local_state(server.path)[1]['journal_operations'], 2)

    def test_changed_account_binding_stops_before_any_put(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                probe.prepare(server.cfg, server.clients, store)
                server.clients[0].uid = 'different'
                with self.assertRaisesRegex(probe.ProbeError, 'binding'):
                    probe.execute(server.cfg, server.clients, store)
            self.assertEqual(server.puts, [])

    def test_existing_pending_operation_stops_without_upload(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); server.clients[0].extra_pending = ['unrelated.json']
            with probe.Ledger(Path(root) / 'run') as store:
                with self.assertRaisesRegex(probe.ProbeError, 'inbox-not-empty'):
                    probe.execute(server.cfg, server.clients, store)
            self.assertEqual(server.puts, [])

    def test_foreign_cloud_projection_stops_before_any_upload(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                probe.prepare(server.cfg, server.clients, store)
                snapshot = server.clients[0].snapshot()
                snapshot['state_version'] = 99
                with patch.object(server.clients[0], 'snapshot', return_value=snapshot):
                    with self.assertRaisesRegex(probe.ProbeError, 'cloud-business'):
                        probe.execute(server.cfg, server.clients, store)
            self.assertEqual(server.puts, [])

    def test_unrelated_journal_operation_stops_before_resumed_upload(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store)
                item = dict(saved['items'][0]); item['operation_id'] = 'f' * 32
                server.apply(item)
                prior_puts = list(server.puts)
                with self.assertRaisesRegex(probe.ProbeError, 'unrelated-journal'):
                    probe.execute(server.cfg, server.clients, store)
                self.assertEqual(server.puts, prior_puts)

    def test_already_active_domain_model_is_not_used_for_legacy_probe(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            db = engine.sqlite_db(server.path)
            db.execute('UPDATE domain_settings SET active=1 WHERE id=1'); db.close()
            with probe.Ledger(Path(root) / 'run') as store:
                with self.assertRaisesRegex(probe.ProbeError, 'legacy-test-only'):
                    probe.execute(server.cfg, server.clients, store)
            self.assertEqual(server.puts, [])

    def test_unexpected_device_or_identity_stops(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            server.clients[1].uid = server.clients[0].uid
            with self.assertRaisesRegex(probe.ProbeError, 'distinct'):
                probe.preflight(server.cfg, server.clients)
            server.clients[1].uid = 'other'; server.cfg['worker']['devices'].append('c' * 32)
            with self.assertRaisesRegex(probe.ProbeError, 'device'):
                probe.preflight(server.cfg, server.clients)

    def test_target_created_after_prepare_stops_before_upload(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store)
                db = sqlite3.connect(server.path)
                db.execute("INSERT INTO entries(entry_id,product_id,list_scope,store_id,quantity,unit_id,revision,removed) VALUES (?,?,'general',NULL,NULL,NULL,1,0)",
                           (saved['items'][0]['operation']['entry_id'], 'd' * 32))
                db.commit(); db.close()
                with self.assertRaises(probe.ProbeError):
                    probe.execute(server.cfg, server.clients, store)
            self.assertEqual(server.puts, [])

    def test_wrong_receipt_and_advanced_ack_are_never_a_success(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store)
                probe.upload_pair(server.clients, saved['items'])
                key = next(iter(server.receipts))
                receipt = json.loads(server.receipts[key]); receipt['status'] = 'applied'
                server.receipts[key] = probe.canonical(receipt)
                with self.assertRaisesRegex(probe.ProbeError, 'receipt'):
                    probe.await_confirmation(server.cfg, server.clients, saved, 5)

    def test_exclusive_lock_private_file_and_no_secret_binding(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); directory = Path(root) / 'run'
            with probe.Ledger(directory) as store:
                probe.prepare(server.cfg, server.clients, store)
                with self.assertRaises(probe.DiagnosticFailure) as failure:
                    probe.Ledger(directory)
                self.assertEqual(failure.exception.error_type, 'BlockingIOError')
                self.assertEqual(failure.exception.stage, 'run_record.open_directory_and_lock')
                self.assertEqual((directory / 'run.json').stat().st_mode & 0o777, 0o600)
                self.assertNotIn('example.invalid', (directory / 'run.json').read_text())
            (directory / 'run.json').chmod(0o644)
            with probe.Ledger(directory) as store:
                with self.assertRaises(probe.DiagnosticFailure) as failure:
                    store.load()
                self.assertEqual(failure.exception.error_code, 'run-record-not-private')

    def test_timeout_keeps_same_pending_operations_for_resume(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store)
                with patch.object(probe.time, 'monotonic', side_effect=[0, 6]):
                    with self.assertRaisesRegex(probe.ProbeError, 'timeout'):
                        probe.await_confirmation(server.cfg, server.clients, saved, 5)
                self.assertEqual(saved, store.load())

    def test_cli_error_output_redacts_private_exception_details(self):
        output = io.StringIO()
        with patch.object(probe, 'config', side_effect=ValueError('SECRET /private/path')), contextlib.redirect_stdout(output):
            code = probe.main([])
        self.assertEqual(code, 2); self.assertNotIn('SECRET', output.getvalue())
        self.assertTrue(json.loads(output.getvalue())['resume_same_run'])

    def test_create_only_http_and_matching_existing_file(self):
        client = object.__new__(probe.Client)
        from unittest.mock import Mock
        client.dav = Mock()
        item = dict(device_id=probe.DEVICES[0], sequence=1, operation_id='e' * 32)
        client.dav._req.return_value = (201, b'', {})
        self.assertEqual(client.upload(item)['result'], 'created')
        args = client.dav._req.call_args.args
        self.assertEqual(args[0], 'PUT'); self.assertEqual(args[3], {'If-None-Match': '*'})
        self.assertEqual(args[1][0:2], ('inbox', probe.DEVICES[0]))
        client.dav._req.side_effect = [(403, b'', {}), (200, probe.canonical(item), {})]
        self.assertEqual(client.upload(item)['result'], 'existing_identical')
        client.dav._req.side_effect = [(412, b'', {}), (200, b'different', {})]
        with self.assertRaises(probe.ProbeError):
            client.upload(item)

    def test_failed_get_identifies_account_resource_and_http_status_without_body(self):
        from unittest.mock import Mock
        client = object.__new__(probe.Client); client.label = 'B'; client.dav = Mock()
        client.dav._req.return_value = (403, b'PRIVATE-SECRET-BODY', {})
        with self.assertRaises(probe.DiagnosticFailure) as failure:
            client.read(('state', 'current.json'))
        self.assertEqual(failure.exception.stage, 'account_B.read_state')
        self.assertEqual(failure.exception.error_code, 'read-not-confirmed-http-403')
        self.assertNotIn('PRIVATE', str(failure.exception))
        client.dav._req.return_value = (404, b'', {})
        self.assertIsNone(client.read(('inbox', probe.DEVICES[1], 'missing.json')))

    def test_locked_inbox_get_retries_same_path_until_worker_cleanup_is_visible(self):
        from unittest.mock import Mock
        client = object.__new__(probe.Client); client.label = 'A'; client.dav = Mock()
        parts = ('inbox', probe.DEVICES[0], 'same-operation.json')
        client.dav._req.side_effect = [(423, b'PRIVATE', {}), (404, b'', {})]
        with patch.object(probe.time, 'sleep') as sleep:
            self.assertIsNone(client.read(parts))
        self.assertEqual([call.args for call in client.dav._req.call_args_list], [('GET', parts), ('GET', parts)])
        sleep.assert_called_once_with(0.25)

    def test_locked_receipt_get_returns_exact_bytes_after_bounded_backoff(self):
        from unittest.mock import Mock
        client = object.__new__(probe.Client); client.label = 'A'; client.dav = Mock()
        parts = ('receipts', probe.DEVICES[0], 'same-operation.json')
        client.dav._req.side_effect = [(423, b'', {}), (423, b'', {}), (200, b'exact receipt bytes', {})]
        with patch.object(probe.time, 'sleep') as sleep:
            self.assertEqual(client.read(parts), b'exact receipt bytes')
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.25, 0.5])
        self.assertTrue(all(call.args == ('GET', parts) for call in client.dav._req.call_args_list))

    def test_persistent_locked_read_stops_with_context_and_never_sends_a_write(self):
        from unittest.mock import Mock
        client = object.__new__(probe.Client); client.label = 'B'; client.dav = Mock()
        client.dav._req.return_value = (423, b'PRIVATE LOCK BODY', {})
        with patch.object(probe.time, 'sleep') as sleep:
            with self.assertRaises(probe.DiagnosticFailure) as failure:
                client.read(('state', 'current.json'))
        self.assertEqual(client.dav._req.call_count, 6); self.assertEqual(sleep.call_count, 5)
        self.assertEqual(failure.exception.error_code, 'read-not-confirmed-http-423')
        self.assertEqual(failure.exception.stage, 'account_B.read_state')
        self.assertNotIn('PRIVATE', str(failure.exception))
        self.assertTrue(all(call.args[0] == 'GET' for call in client.dav._req.call_args_list))

    def test_authentication_and_permission_errors_are_not_retried_as_locks(self):
        from unittest.mock import Mock
        for status in [401, 403]:
            client = object.__new__(probe.Client); client.label = 'A'; client.dav = Mock()
            client.dav._req.return_value = (status, b'', {})
            with patch.object(probe.time, 'sleep') as sleep:
                with self.assertRaises(probe.DiagnosticFailure): client.read(('state', 'current.json'))
            sleep.assert_not_called(); self.assertEqual(client.dav._req.call_count, 1)

    def test_database_permission_error_is_located_before_passwords_and_uploads(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); output = io.StringIO()
            error = PermissionError(13, 'SECRET private database', '/private/SECRET.sqlite3')
            with patch.object(probe, 'config', return_value=server.cfg), \
                    patch.object(probe, '_local_state', side_effect=error), \
                    patch.object(probe, 'password_file') as password, \
                    patch.object(probe, 'Client') as client, contextlib.redirect_stdout(output):
                code = probe.main(['--run-dir', str(Path(root) / 'run'), '--verify-local-db'])
            report = json.loads(output.getvalue())
            self.assertEqual(code, 2); self.assertEqual(report['failed_stage'], 'sqlite.read_snapshot')
            self.assertEqual(report['error_code'], 'PermissionError'); self.assertEqual(report['errno'], 13)
            self.assertFalse(report['upload_attempted_this_invocation'])
            password.assert_not_called(); client.assert_not_called()
            self.assertNotIn('SECRET', output.getvalue()); self.assertNotIn(root, output.getvalue())

    def test_run_record_write_denied_preserves_previous_payload_and_records_stage(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store)
                original = probe.os.open
                def deny_new_save(path, flags, *args, **kwargs):
                    if Path(path).name.startswith('save-'):
                        raise PermissionError(13, 'SECRET', '/private/run.json')
                    return original(path, flags, *args, **kwargs)
                with patch.object(probe.os, 'open', side_effect=deny_new_save):
                    with self.assertRaises(probe.DiagnosticFailure) as failure:
                        store.save(dict(saved, phase='replay'))
                self.assertEqual(failure.exception.stage, 'run_record.write')
                self.assertEqual(failure.exception.errno, 13)
                self.assertNotIn('SECRET', str(failure.exception))
                self.assertEqual(store.load(), saved)

    def test_unreadable_resume_record_is_detected_before_passwords(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); output = io.StringIO()
            failure = probe.DiagnosticFailure('run_record.read', PermissionError(13, 'SECRET'))
            with patch.object(probe, 'config', return_value=server.cfg), \
                    patch.object(probe.Ledger, 'load', side_effect=failure), \
                    patch.object(probe, 'password_file') as password, contextlib.redirect_stdout(output):
                code = probe.main(['--run-dir', str(Path(root) / 'run')])
            self.assertEqual(code, 2); password.assert_not_called()
            self.assertEqual(json.loads(output.getvalue())['failed_stage'], 'run_record.read')

    def test_account_auth_failure_reports_correct_account_without_secret_details(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); output = io.StringIO()
            with patch.object(probe, 'config', return_value=server.cfg), \
                    patch.object(probe, 'password_file', return_value='SECRET'), \
                    patch.object(probe, 'Client', side_effect=[server.clients[0], PermissionError(13, 'SECRET')]), \
                    contextlib.redirect_stdout(output):
                code = probe.main(['--run-dir', str(Path(root) / 'run')])
            result = json.loads(output.getvalue())
            self.assertEqual(code, 2); self.assertEqual(result['failed_stage'], 'account_B.ocs')
            self.assertFalse(result['upload_attempted_this_invocation'])
            self.assertNotIn('SECRET', output.getvalue()); self.assertEqual(server.puts, [])

    def test_default_cli_succeeds_without_any_local_database_or_journal_access(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); output = io.StringIO()
            server.cfg['worker']['database'] = '/private/not-readable/worker.sqlite3'
            with patch.object(probe, 'config', return_value=server.cfg), \
                    patch.object(probe, 'password_file', return_value='SECRET'), \
                    patch.object(probe, 'Client', side_effect=server.clients), \
                    patch.object(probe, 'local_state', side_effect=AssertionError('no direct DB access')) as database, \
                    patch.object(probe, 'journal', side_effect=AssertionError('no direct journal access')) as journal, \
                    contextlib.redirect_stdout(output):
                code = probe.main(['--run-dir', str(Path(root) / 'run')])
            report = json.loads(output.getvalue())
            self.assertEqual(code, 0); self.assertTrue(report['passed'])
            self.assertEqual(report['verification_scope'], 'cloud-only')
            self.assertEqual(report['live_database_open_mode'], 'not_opened')
            self.assertFalse(report['journal_verified']); self.assertIsNone(report['journal_operations_added'])
            self.assertIsNone(report['sqlite_cloud_identical_for_both_accounts'])
            database.assert_not_called(); journal.assert_not_called()
            self.assertEqual(server_local_state(server.path)[1]['journal_operations'], 2)

    def test_cloud_resume_after_partial_upload_keeps_original_operation_ids_and_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root); server.fail_device = probe.DEVICES[1]
            with probe.Ledger(Path(root) / 'run') as store:
                with self.assertRaises(OSError):
                    probe.execute(server.cfg, server.clients, store, verify_local_db=False)
                saved = store.load(); server.fail_device = None
                with patch.object(probe, 'local_state', side_effect=AssertionError('no DB access')):
                    result = probe.execute(server.cfg, server.clients, store, verify_local_db=False)
                self.assertTrue(result['passed']); self.assertEqual(store.load()['items'], saved['items'])
                self.assertEqual(server_local_state(server.path)[1]['journal_operations'], 2)

    def test_existing_local_record_can_resume_via_cloud_without_creating_new_operations(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store)
                with patch.object(probe, 'local_state', side_effect=AssertionError('no DB access')):
                    report = probe.execute(server.cfg, server.clients, store, verify_local_db=False)
                self.assertEqual(saved['items'], store.load()['items'])
                self.assertTrue(report['passed']); self.assertFalse(report['journal_verified'])

    def test_cloud_mode_rejects_ack_without_matching_receipt_or_pending_bytes(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            with probe.Ledger(Path(root) / 'run') as store:
                saved = probe.prepare(server.cfg, server.clients, store, verify_local_db=False)
                item = dict(saved['items'][0]); item['operation_id'] = 'f' * 32
                server.apply(item)
                before = list(server.puts)
                with self.assertRaisesRegex(probe.ProbeError, 'ack-without-own'):
                    probe.execute(server.cfg, server.clients, store, verify_local_db=False)
                self.assertEqual(server.puts, before)

    def test_cloud_mode_rejects_incomplete_snapshot_before_persisting_operations(self):
        with tempfile.TemporaryDirectory() as root:
            server = FakeServer(root)
            snapshot = server.clients[0].snapshot(); snapshot['data'].pop('entries')
            with probe.Ledger(Path(root) / 'run') as store:
                with patch.object(server.clients[0], 'snapshot', return_value=snapshot):
                    with self.assertRaisesRegex(probe.ProbeError, 'invalid-cloud-snapshot'):
                        probe.execute(server.cfg, server.clients, store, verify_local_db=False)
                self.assertIsNone(store.load()); self.assertEqual(server.puts, [])


if __name__ == '__main__':
    unittest.main()
