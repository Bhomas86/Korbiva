import copy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe
from tools import model_test_cases as cases
from tools.tests.test_worker_inbox_probe import FakeServer, FakeClient
from worker import engine, domain


class ReadOnlyDav:
    def __init__(self, devices):
        self.devices = devices; self.calls = []
    def list_devices(self):
        self.calls.append('list'); return self.devices
    def verify_folder(self, *parts):
        self.calls.append(parts); return True
    def read_state(self):
        return None
    def _list(self, parts):
        self.calls.append(parts); return []


class LabClient(FakeClient):
    def read(self, parts):
        if parts[0] == 'state':
            return None
        return super().read(parts)


class ModelLabTests(unittest.TestCase):
    def server(self, root):
        server = FakeServer(root)
        server.cfg['nextcloud']['username'] = 'worker'
        return server

    def fixture(self, root):
        server = self.server(root)
        directory = Path(root) / 'lab'
        lab = labtool.prepare(server.cfg, directory, ['user-a', 'user-b'])
        clients = [LabClient(server, str(i)) for i in range(2)]
        worker = LabClient(server, 'worker')
        for client in [*clients, worker]:
            client.dav = ReadOnlyDav(lab['config']['worker']['devices'])
        return server, directory, lab, clients, worker

    def activate_fixture(self, server, lab, clients, worker):
        labtool.check(lab, clients, worker, True)
        db = engine.sqlite_db(server.path)
        domain.configure_owners(db, lab['config']['worker']['device_owners'])
        lab.update(started=True, dataset_id=domain.objects(db, 'metadata')[0]['id'])
        db.close()

    def test_prepare_is_local_only_and_reuses_ids_without_touching_source_database(self):
        with tempfile.TemporaryDirectory() as root:
            server = self.server(root); before = server.path.read_bytes(); original = copy.deepcopy(server.cfg)
            directory = Path(root) / 'lab'
            lab = labtool.prepare(server.cfg, directory, ['a', 'b'])
            again = labtool.prepare(server.cfg, directory, ['a', 'b'])
            self.assertEqual(lab, again); self.assertEqual(server.cfg, original)
            self.assertEqual(server.path.read_bytes(), before)
            self.assertFalse((directory / 'worker.sqlite3').exists())
            self.assertFalse(lab['verified']); self.assertFalse(lab['config']['safety']['allow_writes'])
            self.assertFalse(set(probe.DEVICES) & set(lab['config']['worker']['devices']))
            self.assertEqual((directory / 'run.json').stat().st_mode & 0o777, 0o600)

    def test_target_mount_or_database_cannot_be_redirected_to_old_worker(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, _, _ = self.fixture(root)
            changed = copy.deepcopy(lab); changed['config']['nextcloud']['mount'] = server.cfg['nextcloud']['mount']
            with self.assertRaisesRegex(probe.ProbeError, 'mount-mismatch'):
                labtool.validate_lab(changed, directory)
            changed = copy.deepcopy(lab); changed['config']['worker']['database'] = str(server.path)
            with self.assertRaisesRegex(probe.ProbeError, 'database-mismatch'):
                labtool.validate_lab(changed, directory)

    def test_check_needs_operator_acl_review_and_does_not_claim_http_write_isolation(self):
        with tempfile.TemporaryDirectory() as root:
            _, _, lab, clients, worker = self.fixture(root)
            with self.assertRaisesRegex(probe.ProbeError, 'acl-review'):
                labtool.check(lab, clients, worker, False)
            self.assertFalse(worker.dav.calls)
            labtool.check(lab, clients, worker, True)
            self.assertTrue(lab['verified']); self.assertTrue(lab['config']['safety']['allow_writes'])
            self.assertEqual(set(lab['config']['worker']['device_owners'].values()), {'0', '1'})

    def test_check_refuses_existing_snapshot_or_wrong_device_folders(self):
        with tempfile.TemporaryDirectory() as root:
            _, _, lab, clients, worker = self.fixture(root)
            worker.dav.devices = list(probe.DEVICES)
            with self.assertRaisesRegex(probe.ProbeError, 'devices-mismatch'):
                labtool.check(lab, clients, worker, True)
            worker.dav.devices = lab['config']['worker']['devices']
            with patch.object(clients[0], 'read', return_value=b'{}'):
                with self.assertRaisesRegex(probe.ProbeError, 'already-has-state'):
                    labtool.check(lab, clients, worker, True)

    def test_full_positive_scenario_on_actual_engine_and_journal(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            with probe.Ledger(directory / 'client') as store:
                result = labtool.test(lab, clients, store)
                self.assertTrue(result['passed']); self.assertEqual(result['steps_completed'], 28)
                self.assertFalse(result['parallel_mutations_tested']); self.assertFalse(result['app_write_ready'])
                before = len(server.puts)
                self.assertEqual(labtool.test(lab, clients, store), result)
                self.assertEqual(len(server.puts), before)
            db = engine.sqlite_db(server.path)
            try:
                state = engine.state(db)
                self.assertEqual(state['state_version'], 25)
                self.assertEqual(db.execute('SELECT count(*) FROM operations').fetchone()[0], 28)
                self.assertEqual(db.execute("SELECT count(*) FROM operations WHERE status='rejected'").fetchone()[0], 3)
                self.assertEqual(len(server.puts), 30)
                self.assertEqual(len(state['data']['trips']), 1)
                self.assertEqual(state['data']['trips'][0]['completion_revision'], 2)
            finally:
                db.close()

    def test_lost_reply_resumes_same_pending_bytes_and_sequence(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker); server.lose_response = True
            with probe.Ledger(directory / 'client') as store:
                with self.assertRaises(TimeoutError): labtool.test(lab, clients, store)
                pending = copy.deepcopy(store.load()['pending'])
                self.assertEqual(pending['step'], 'unit')
                self.assertTrue(labtool.test(lab, clients, store)['passed'])
                self.assertEqual(server.puts.count(probe.canonical(pending['item'])), 1)

    def test_lost_finish_response_does_not_double_archive_or_first_completion(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            original = clients[0].upload; once = [False]
            def lose_finish(item):
                if item['operation']['type'] == 'trip.finish' and not once[0]:
                    once[0] = True; server.lose_response = True
                return original(item)
            with probe.Ledger(directory / 'client') as store:
                with patch.object(clients[0], 'upload', side_effect=lose_finish):
                    with self.assertRaises(TimeoutError): labtool.test(lab, clients, store)
                self.assertEqual(store.load()['pending']['step'], 'finish1')
                self.assertTrue(labtool.test(lab, clients, store)['passed'])
                self.assertEqual(clients[0].snapshot()['data']['trips'][0]['first_completion_ordinal'], 1)

    def test_modified_saved_payload_is_blocked_before_any_write(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            with probe.Ledger(directory / 'client') as store:
                with patch.object(clients[0], 'upload', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): labtool.test(lab, clients, store)
                record = store.load(); record['pending']['item']['operation']['name'] = 'Tampered'
                store.save(record)
                with self.assertRaisesRegex(probe.ProbeError, 'payload-mismatch'):
                    labtool.test(lab, clients, store)
                self.assertEqual(server.puts, [])

    def test_worker_never_recreates_missing_registered_database_or_adopts_existing_one(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, clients, worker = self.fixture(root)
            labtool.check(lab, clients, worker, True)
            lab.update(started=True, dataset_id='a' * 32)
            with self.assertRaisesRegex(probe.ProbeError, 'missing-do-not-recreate'):
                labtool.run_worker(lab, directory, worker, lambda value: None)
            self.assertFalse((directory / 'worker.sqlite3').exists())
            lab['started'] = False
            db = engine.sqlite_db(directory / 'worker.sqlite3'); db.close()
            before = (directory / 'worker.sqlite3').read_bytes()
            with self.assertRaisesRegex(probe.ProbeError, 'target-not-empty'):
                labtool.run_worker(lab, directory, worker, lambda value: None)
            self.assertEqual((directory / 'worker.sqlite3').read_bytes(), before)

    def test_client_can_read_private_manifest_while_worker_holds_manifest_lock(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            with probe.Ledger(directory) as store:
                store.save(lab)
                self.assertEqual(labtool.read_lab(directory), lab)
                output = io.StringIO()
                with patch.object(labtool, 'authenticate', side_effect=clients), contextlib.redirect_stdout(output):
                    code = labtool.main(['test', '--lab', str(directory)])
                self.assertEqual(code, 0); self.assertTrue(json.loads(output.getvalue())['passed'])
            (directory / 'run.json').chmod(0o644)
            with self.assertRaisesRegex(probe.ProbeError, 'manifest-not-private'):
                labtool.read_lab(directory)

    def test_worker_initialization_creates_only_new_lab_database_and_pins_identity(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            labtool.check(lab, clients, worker, True)
            before = server.path.read_bytes(); saved = []
            from worker import service
            with patch.object(service, 'execute', return_value={'mode': 'run'}) as execute:
                labtool.run_worker(lab, directory, worker, lambda value: saved.append(copy.deepcopy(value)))
            self.assertTrue(lab['started']); self.assertTrue(saved[0]['dataset_id'])
            self.assertTrue((directory / 'worker.sqlite3').is_file())
            self.assertEqual(server.path.read_bytes(), before)
            self.assertEqual(execute.call_args.args[0]['worker']['database'], str(directory / 'worker.sqlite3'))
            self.assertTrue(execute.call_args.kwargs['enable_writes'])
            lab['dataset_id'] = 'f' * 32
            with self.assertRaisesRegex(probe.ProbeError, 'dataset-mismatch'):
                labtool.run_worker(lab, directory, worker, lambda value: None)

    def test_unrelated_mutation_after_interruption_stops_before_resending_pending(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            with probe.Ledger(directory / 'client') as store:
                with patch.object(clients[0], 'upload', side_effect=TimeoutError):
                    with self.assertRaises(TimeoutError): labtool.test(lab, clients, store)
                item = dict(store.load()['pending']['item'], device_id=lab['config']['worker']['devices'][1],
                            operation_id='f' * 32, operation=dict(type='unit.create', id='e' * 32,
                            name='Unrelated', symbol='x', compatibility_key='test', base_factor='1'))
                server.apply(item); before = list(server.puts)
                with self.assertRaisesRegex(probe.ProbeError, 'unrelated-sequence'):
                    labtool.test(lab, clients, store)
                self.assertEqual(server.puts, before)

    @patch.object(labtool, 'behavior_hash', return_value=labtool.LEGACY_BEHAVIOR_HASH)
    def test_legacy_prestart_plan_relinks_to_top_level_preserving_ids_and_database(self, historical_backend):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, _, _ = self.fixture(root)
            lab['code_hash'] = labtool.LEGACY_PRESTART_HASH
            with probe.Ledger(directory) as store: store.save(lab)
            old = copy.deepcopy(lab); before = server.path.read_bytes()
            result = labtool.use_top_level(directory)
            updated = labtool.read_lab(directory)
            self.assertTrue(result['passed']); self.assertTrue(result['changed'])
            self.assertEqual(result['cloud_requests'], 0)
            self.assertEqual(updated['config']['nextcloud']['mount'], old['child'])
            self.assertEqual(updated['config']['worker'], old['config']['worker'])
            self.assertEqual(updated['id'], old['id']); self.assertEqual(updated['users'], old['users'])
            self.assertEqual(updated['source_mount'], old['source_mount'])
            self.assertFalse(updated['verified']); self.assertFalse(updated['started'])
            self.assertEqual(server.path.read_bytes(), before)
            self.assertFalse(labtool.use_top_level(directory)['changed'])

    def test_layout_change_refuses_verified_started_database_or_pending_outbox(self):
        for problem in ['verified', 'started', 'database', 'pending']:
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as root:
                _, directory, lab, _, _ = self.fixture(root)
                if problem in ('verified', 'started'): lab[problem] = True
                if problem == 'database': (directory / 'worker.sqlite3').write_bytes(b'preserve')
                if problem == 'pending':
                    (directory / 'client').mkdir(); (directory / 'client/run.json').write_text('{}')
                with probe.Ledger(directory) as store: store.save(lab)
                before = (directory / 'run.json').read_bytes()
                with self.assertRaises(probe.ProbeError): labtool.use_top_level(directory)
                self.assertEqual((directory / 'run.json').read_bytes(), before)

    def test_legacy_layout_upgrade_rejects_unknown_hash_or_changed_backend(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, _, _ = self.fixture(root)
            lab['code_hash'] = 'unknown'
            with probe.Ledger(directory) as store: store.save(lab)
            with self.assertRaisesRegex(probe.ProbeError, 'code-or-schema'):
                labtool.use_top_level(directory)
            lab['code_hash'] = labtool.LEGACY_PRESTART_HASH
            with probe.Ledger(directory) as store: store.save(lab)
            with patch.object(labtool, 'behavior_hash', return_value='changed'):
                with self.assertRaisesRegex(probe.ProbeError, 'backend-code-changed'):
                    labtool.use_top_level(directory)

    def test_top_level_mount_cannot_be_replaced_by_unrelated_root(self):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, _, _ = self.fixture(root)
            labtool.use_top_level(directory)
            updated = labtool.read_lab(directory)
            updated['config']['nextcloud']['mount'] = 'Unrelated-Test'
            with self.assertRaisesRegex(probe.ProbeError, 'mount-mismatch'):
                labtool.validate_lab(updated, directory)

    @patch.object(labtool, 'behavior_hash', return_value=labtool.LEGACY_BEHAVIOR_HASH)
    def test_top_level_cli_changes_local_plan_only(self, historical_backend):
        with tempfile.TemporaryDirectory() as root:
            _, directory, lab, _, _ = self.fixture(root)
            with probe.Ledger(directory) as store:
                lab['code_hash'] = labtool.LEGACY_PRESTART_HASH; store.save(lab)
            output = io.StringIO()
            with patch.object(labtool, 'authenticate') as auth, contextlib.redirect_stdout(output):
                code = labtool.main(['use-top-level', '--lab', str(directory)])
            self.assertEqual(code, 0); auth.assert_not_called()
            result = json.loads(output.getvalue())
            self.assertEqual(result['nextcloud_relative_mount'], lab['child'])
            self.assertTrue(result['devices_preserved'])

    def test_read_denied_after_two_commits_keeps_pending_product_and_resumes_once(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            original = clients[0].read
            def denied(parts):
                if len(server.puts) == 2 and parts[0] == 'receipts':
                    raise probe.DiagnosticFailure('account_A.read_receipts', probe.ProbeError('read-not-confirmed-http-403'))
                return original(parts)
            with probe.Ledger(directory / 'client') as store:
                with patch.object(clients[0], 'read', side_effect=denied):
                    with self.assertRaises(probe.DiagnosticFailure): labtool.test(lab, clients, store)
                saved = store.load()
                self.assertEqual(saved['index'], 1); self.assertEqual(saved['pending']['step'], 'product')
                product_raw = probe.canonical(saved['pending']['item'])
                self.assertTrue(labtool.test(lab, clients, store)['passed'])
                self.assertEqual(server.puts.count(product_raw), 1)

    def test_real_client_read_retry_survives_lock_during_second_operation_cleanup(self):
        with tempfile.TemporaryDirectory() as root:
            server, directory, lab, clients, worker = self.fixture(root)
            self.activate_fixture(server, lab, clients, worker)
            from unittest.mock import Mock
            reader = object.__new__(probe.Client); reader.label = 'A'; reader.dav = Mock()
            seen = []; locked = [False]
            def get(method, parts):
                self.assertEqual(method, 'GET'); seen.append(parts)
                if parts[0] == 'inbox' and len(server.puts) == 2 and not locked[0]:
                    locked[0] = True
                    return 423, b'PRIVATE LOCK BODY', {}
                if parts[0] == 'inbox': return 404, b'', {}
                raw = server.receipts.get((parts[1], parts[2]))
                return (200, raw, {}) if raw is not None else (404, b'', {})
            reader.dav._req.side_effect = get
            with probe.Ledger(directory / 'client') as store, \
                    patch.object(clients[0], 'read', side_effect=reader.read), patch.object(probe.time, 'sleep') as delay:
                report = labtool.test(lab, clients, store)
            self.assertTrue(locked[0]); self.assertTrue(report['passed'])
            self.assertEqual([call.args[0] for call in delay.call_args_list if call.args[0] != 0.005], [0.25])
            self.assertEqual(len(server.puts), 30)
            product = [raw for raw in server.puts if json.loads(raw)['operation']['type'] == 'product.create']
            self.assertEqual(len(product), 1)
