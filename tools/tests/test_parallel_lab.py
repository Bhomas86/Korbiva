import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe
from tools.tests import test_model_lab as labfixtures
from worker import engine


class ParallelLabTests(unittest.TestCase):
    def fixture(self, root):
        helper = labfixtures.ModelLabTests()
        server, directory, lab, clients, worker = helper.fixture(root)
        helper.activate_fixture(server, lab, clients, worker)
        with probe.Ledger(directory / 'client') as prior:
            self.assertTrue(labtool.test(lab, clients, prior)['passed'])
            original = prior.load()
        with probe.Ledger(directory) as manifest:
            manifest.save(lab)
        return server, directory, lab, clients, original

    def test_real_engine_parallel_sums_conflicts_actors_replay_and_old_archive(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            archive = copy.deepcopy(clients[0].snapshot()['data']['purchased_entries'])
            prior_bytes = (directory / 'client' / 'run.json').read_bytes()
            with parallel.ParallelLedger(directory / 'parallel') as store:
                result = parallel.execute(lab, clients, original, store)
                self.assertTrue(result['passed']); self.assertEqual(result['stages_completed'], 7)
                self.assertTrue(result['initial_upload_overlap_verified'])
                self.assertFalse(result['app_write_ready']); self.assertFalse(result['journal_verified'])
                saved = store.path.read_bytes(); count = len(server.puts)
                self.assertEqual(parallel.execute(lab, clients, original, store), result)
                self.assertEqual(len(server.puts), count); self.assertEqual(store.path.read_bytes(), saved)
            state = clients[0].snapshot()
            self.assertEqual(state['state_version'], 36)
            self.assertEqual(parallel.row(state, 'entries', parallel.ident(lab, 'entry-A'))['quantity'], '5')
            self.assertEqual(parallel.row(state, 'entries', parallel.ident(lab, 'entry-B'))['quantity'], '1')
            self.assertEqual(state['data']['purchased_entries'], archive)
            self.assertEqual((directory / 'client' / 'run.json').read_bytes(), prior_bytes)
            db = engine.sqlite_db(server.path)
            try:
                self.assertEqual(db.execute('SELECT count(*) FROM operations').fetchone()[0], 42)
                self.assertEqual(db.execute("SELECT count(*) FROM operations WHERE status='rejected'").fetchone()[0], 6)
            finally:
                db.close()

    def test_either_account_can_win_each_name_or_unit_revision_conflict(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, clients, original = self.fixture(root)
            def reverse(clients, items):
                # Deterministic B-first reference path, deliberately no overlap claim.
                clients[1].upload(items[1]); clients[0].upload(items[0])
                return dict(created=2, request_intervals_overlap=False)
            with parallel.ParallelLedger(directory / 'parallel') as store, patch.object(probe, 'upload_pair', side_effect=reverse):
                result = parallel.execute(lab, clients, original, store)
            self.assertTrue(result['business_outcomes_verified']); self.assertFalse(result['passed'])
            product = parallel.row(clients[0].snapshot(), 'products', parallel.ident(lab, 'product-A'))
            self.assertEqual(product['default_unit_id'], parallel.ident(lab, 'unit-B'))

    def test_partial_upload_failure_resumes_saved_bytes_without_rebasing(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            server.fail_device = lab['config']['worker']['devices'][1]
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with self.assertRaises(OSError): parallel.execute(lab, clients, original, store)
                saved = copy.deepcopy(store.load()['pending']['items'])
                server.fail_device = None
                result = parallel.execute(lab, clients, original, store)
                self.assertTrue(result['business_outcomes_verified'])
                # Missing initial interval evidence must never become a false pass.
                self.assertFalse(result['passed']); self.assertFalse(result['initial_upload_overlap_verified'])
                for item in saved:
                    matching = [probe.strict(x) for x in server.puts if probe.strict(x)['operation_id'] == item['operation_id']]
                    self.assertTrue(matching); self.assertTrue(all(x == item for x in matching))

    def test_lost_reply_after_commit_preserves_identity_and_reports_missing_overlap_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            server.lose_response = True
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                pending = copy.deepcopy(store.load()['pending'])
                self.assertTrue(pending['attempted'])
                result = parallel.execute(lab, clients, original, store)
                self.assertTrue(result['business_outcomes_verified']); self.assertFalse(result['passed'])
            self.assertEqual(clients[0].snapshot()['state_version'], 36)

    def test_lost_replay_reply_resumes_without_losing_initial_overlap_proof(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, clients, original = self.fixture(root)
            real_pair = probe.upload_pair; calls = [0]
            def lost(*args):
                result = real_pair(*args); calls[0] += 1
                if calls[0] == 2: raise TimeoutError('private host SECRET')
                return result
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(probe, 'upload_pair', side_effect=lost):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                saved = store.load()['pending']
                self.assertEqual(saved['phase'], 'replay'); self.assertTrue(saved['overlap_observed'])
                self.assertTrue(parallel.execute(lab, clients, original, store)['passed'])

    def test_changed_pending_payload_is_blocked_before_put(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(probe, 'upload_pair', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                saved = store.load(); saved['pending']['items'][0]['operation']['base_factor'] = '3'
                store.save(saved); count = len(server.puts)
                with self.assertRaisesRegex(probe.ProbeError, 'payload-changed'):
                    parallel.execute(lab, clients, original, store)
                self.assertEqual(len(server.puts), count)

    def test_unrelated_mutation_during_resume_blocks_before_any_new_put(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(probe, 'upload_pair', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                item = copy.deepcopy(store.load()['pending']['items'][0])
                item['operation_id'] = 'f' * 32
                item['operation'] = dict(type='store.create', id='e' * 32, name='Unrelated')
                server.apply(item); count = len(server.puts)
                with self.assertRaises(probe.ProbeError): parallel.execute(lab, clients, original, store)
                self.assertEqual(len(server.puts), count)

    def test_existing_foreign_inbox_and_changed_predecessor_stop_before_put(self):
        for reason in ('inbox', 'predecessor'):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as root:
                server, directory, lab, clients, original = self.fixture(root)
                if reason == 'inbox': clients[0].extra_pending = ['unrelated.json']
                else: original['last_hash'] = 'changed'
                count = len(server.puts)
                with parallel.ParallelLedger(directory / 'parallel') as store:
                    with self.assertRaises(probe.ProbeError): parallel.execute(lab, clients, original, store)
                self.assertEqual(len(server.puts), count)

    def test_changed_actor_or_archive_is_rejected_by_independent_oracle(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(parallel, 'confirm', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                pending = store.load()['pending']; state = clients[0].snapshot()
                for problem in ('actor', 'archive', 'version', 'history'):
                    wrong = copy.deepcopy(state)
                    if problem == 'actor':
                        event = next(h for h in wrong['data']['history'] if h['id'] == pending['items'][0]['operation_id'])
                        event['actor_user_id'] = 'wrong'
                    elif problem == 'archive': wrong['data']['purchased_entries'][0]['quantity'] = '999'
                    elif problem == 'history': wrong['data']['history'].append(dict(id='f' * 32))
                    else: wrong['state_version'] += 1
                    with self.subTest(problem=problem), self.assertRaises(probe.ProbeError):
                        parallel.oracle(pending, wrong, clients)

    def test_no_overlap_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, clients, original = self.fixture(root)
            real = probe.upload_pair
            def without_overlap(*args):
                result = real(*args); result['request_intervals_overlap'] = False
                return result
            with parallel.ParallelLedger(directory / 'parallel') as store, patch.object(probe, 'upload_pair', side_effect=without_overlap):
                result = parallel.execute(lab, clients, original, store)
            self.assertFalse(result['passed']); self.assertFalse(result['parallel_mutations_tested'])
            self.assertTrue(result['business_outcomes_verified'])

    def test_diagnose_reads_existing_pending_without_changing_record_or_uploading(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(probe, 'upload_pair', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                before = store.path.read_bytes(); count = len(server.puts)
                result = parallel.diagnose(lab, clients, original, store)
                self.assertTrue(result['passed']); self.assertFalse(result['writes_performed'])
                self.assertEqual(result['pending_stage'], 'units')
                self.assertEqual(store.path.read_bytes(), before); self.assertEqual(len(server.puts), count)

    def test_large_private_parallel_record_is_readable_but_public_permissions_are_refused(self):
        with tempfile.TemporaryDirectory() as root:
            with parallel.ParallelLedger(Path(root) / 'parallel') as store:
                saved = dict(padding='x' * 70000); store.save(saved)
                self.assertEqual(store.load(), saved)
                store.path.chmod(0o644)
                with self.assertRaises(probe.DiagnosticFailure): store.load()

    def test_wrong_receipt_is_rejected_instead_of_trusting_ack(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            real = clients[0].read
            def corrupt(parts):
                raw = real(parts)
                if parts[0] == 'receipts' and raw is not None:
                    value = probe.strict(raw); value['object_revision'] = 999
                    return probe.canonical(value)
                return raw
            with parallel.ParallelLedger(directory / 'parallel') as store, patch.object(clients[0], 'read', side_effect=corrupt):
                with self.assertRaisesRegex(probe.ProbeError, 'receipt-mismatch'):
                    parallel.execute(lab, clients, original, store)
                self.assertEqual(store.load()['index'], 0)

    def test_lost_delta_and_changed_entry_unit_are_rejected_by_oracle(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, clients, original = self.fixture(root)
            real = parallel.confirm
            def pause(pending, *args):
                if pending['step'] == 'deltas': raise TimeoutError()
                return real(pending, *args)
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(parallel, 'confirm', side_effect=pause):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                saved = store.load()['pending']; state = clients[0].snapshot()
                for key, value in [('quantity', '4'), ('unit_id', parallel.ident(lab, 'unit-A'))]:
                    wrong = copy.deepcopy(state)
                    parallel.row(wrong, 'entries', parallel.ident(lab, 'entry-A'))[key] = value
                    with self.subTest(key=key), self.assertRaises(probe.ProbeError):
                        parallel.oracle(saved, wrong, clients)

    def test_foreign_receipt_blocks_resume_before_any_upload(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, original = self.fixture(root)
            with parallel.ParallelLedger(directory / 'parallel') as store:
                with patch.object(probe, 'upload_pair', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): parallel.execute(lab, clients, original, store)
                item = store.load()['pending']['items'][0]
                target = parallel.paths(item, 'receipts')
                server.receipts[(target[1], target[2])] = b'{}'
                count = len(server.puts)
                with self.assertRaisesRegex(probe.ProbeError, 'receipt-without-confirmed-ack'):
                    parallel.execute(lab, clients, original, store)
                self.assertEqual(len(server.puts), count)

    def test_cli_redacts_network_exception_and_preserves_pending(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, _, clients, _ = self.fixture(root)
            output = io.StringIO()
            with patch.object(labtool, 'authenticate', side_effect=clients), \
                    patch.object(probe, 'upload_pair', side_effect=OSError('private host SECRET')), \
                    contextlib.redirect_stdout(output):
                code = parallel.main(['test', '--lab', str(directory)])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(output.getvalue())['error_code'], 'OSError')
            self.assertNotIn('SECRET', output.getvalue()); self.assertNotIn('private host', output.getvalue())
            self.assertTrue((directory / 'parallel' / 'run.json').exists())

    def test_old_client_lock_blocks_parallel_cli_before_auth_or_put(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, _, _, _ = self.fixture(root)
            output = io.StringIO()
            with probe.Ledger(directory / 'client'), patch.object(labtool, 'authenticate') as auth, contextlib.redirect_stdout(output):
                code = parallel.main(['test', '--lab', str(directory)])
            self.assertEqual(code, 2); auth.assert_not_called()
            self.assertEqual(json.loads(output.getvalue())['error_code'], 'BlockingIOError')


if __name__ == '__main__':
    unittest.main()
