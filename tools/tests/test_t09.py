import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tools import nextcloud_t09 as t09
from tools import nextcloud_acl_audit as acl
from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_worker_inbox_probe as probe
from tools.tests import test_acl_audit as fixtures
from worker import engine, service


DENIED = b'-read, -write, -create, -delete, -share\n'


class Dav(fixtures.Dav):
    def __init__(self, role, listing, cloud):
        super().__init__(role, listing); self.cloud = cloud

    def rights(self, parts):
        area = parts[0]
        if area == 'state': return True, self.role == 'worker', self.role == 'worker', False
        owner = 'A' if parts[1] == self.cloud.devices[0] else 'B'
        read = self.role in ('A', 'worker', owner)
        if area == 'inbox': return read, self.role == owner, False, self.role == 'worker'
        return read, self.role == 'worker', False, False

    def _req(self, method, parts, data=None, headers=None, max_response=None):
        parts = tuple(parts); headers = headers or {}
        self.cloud.calls.append((self.role, method, parts, data, copy.deepcopy(headers)))
        if method == 'PROPFIND':
            if not parts and b'group-folder-id' in data:
                path = '/remote.php/dav/files/' + self.role + '/Lab-Test/'
                raw = fixtures.xml(path, 'G', mount='true')
                raw = raw.replace(b'<d:resourcetype>', b'<nc:group-folder-id>17</nc:group-folder-id><nc:acl-enabled>1</nc:acl-enabled><d:resourcetype>')
                return 207, raw, {}
            return super()._req(method, parts, data, headers, max_response)
        read, create, update, delete = self.rights(parts)
        existing = self.cloud.files.get(parts)
        if method == 'GET':
            if not read or existing is None: return 404, b'', {}
            return 200, existing[0], {'ETag': existing[1]}
        permitted = create if existing is None and method == 'PUT' else update if method == 'PUT' else delete
        if self.cloud.allow_forbidden and self.cloud.allow_forbidden(self.role, method, parts, existing):
            permitted = True
        if not permitted:
            if self.cloud.lose_denial:
                self.cloud.lose_denial = False
                raise TimeoutError('PRIVATE HOST SECRET denial response lost')
            return (403 if read else 404), b'', {}
        if method == 'PUT':
            if existing is None:
                if headers != {'If-None-Match': '*'}: return 412, b'', {}
                status = 201
            else:
                if headers != {'If-Match': existing[1]}: return 412, b'', {}
                status = 204
            self.cloud.counter += 1
            self.cloud.files[parts] = (data, '"tag-' + str(self.cloud.counter) + '"')
        elif method == 'DELETE':
            if existing is None: return 404, b'', {}
            if headers != {'If-Match': existing[1]}: return 412, b'', {}
            del self.cloud.files[parts]; status = 204
        else:
            raise AssertionError('Only reserved GET/PUT/DELETE or metadata reads')
        self.cloud.writes.append((self.role, method, parts, data))
        if self.cloud.lose and self.cloud.lose(self.role, method, parts, status):
            self.cloud.lose = None
            raise TimeoutError('PRIVATE HOST SECRET response lost')
        return status, b'', {}


class Client(fixtures.Client):
    def __init__(self, role, state, listing, cloud):
        super().__init__(role, state, listing); self.dav = Dav(role, listing, cloud)
    def pending(self, device):
        return [path[2] for path in self.dav.cloud.files if path[:2] == ('inbox', device)]


class T09Tests(unittest.TestCase):
    def fixture(self, root):
        directory, lab, old_clients, old_worker, original, previous = fixtures.AclAuditTests().fixture(root)
        state = old_clients[0].state
        listing = acl.targets(lab, state)
        cloud = SimpleNamespace(devices=lab['config']['worker']['devices'], files={}, counter=0,
                                calls=[], writes=[], allow_forbidden=None, lose=None, lose_denial=False)
        for name, parts, folder in listing:
            if name in ('receipt_A_file', 'receipt_B_file'):
                cloud.files[tuple(parts)] = (('OLD-' + name).encode(), '"old-etag"')
        clients = {role: Client(role, state, listing, cloud) for role in ('A', 'B', 'worker')}
        args = SimpleNamespace(occ='/var/www/nextcloud/occ', php='/usr/bin/php', occ_user='www-data', operator_sudo=True)
        operator = Mock(return_value=[dict(account='B', target=t, effective_permissions={k: False for k in t09.BITS}, passed=True)
                                      for t in ('inbox_A', 'receipts_A', 'receipt_A_file')])
        return directory, lab, clients, original, previous, cloud, args, operator

    def test_complete_http_matrix_keeps_business_ack_original_receipts_and_records(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            baseline = probe.digest(clients['A'].snapshot())
            old_files = copy.deepcopy(cloud.files)
            paths = [directory / p / 'run.json' for p in ('client', 'parallel')]
            records = [p.read_bytes() for p in paths]
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                result = t09.run(lab, clients, original, previous, store, args, operator)
                self.assertTrue(result['passed']); self.assertTrue(result['t09_complete'])
                self.assertEqual(result['http_probes_completed'], 55)
                self.assertEqual(result['worker_test_files_deleted'], 2)
                self.assertFalse(result['app_write_ready']); self.assertFalse(result['journal_verified'])
                saved = store.path.read_bytes(); calls = len(cloud.writes)
                self.assertEqual(t09.run(lab, clients, original, previous, store, args, operator), result)
                self.assertEqual(len(cloud.writes), calls); self.assertEqual(store.path.read_bytes(), saved)
                files = store.load()['files']
                self.assertTrue(all(tuple(f['parts']) not in old_files for f in files.values()))
                self.assertTrue(all(p in {tuple(f['parts']) for f in files.values()} for _, _, p, _ in cloud.writes))
                for slot in ('inbox_A', 'inbox_B'):
                    item = probe.strict(files[slot]['bodies'][0])
                    engine.parse(probe.canonical(item), item['device_id'], item['sequence'], item['operation_id'])
            self.assertEqual(probe.digest(clients['A'].snapshot()), baseline)
            self.assertEqual([p.read_bytes() for p in paths], records)
            self.assertTrue(all(cloud.files[p] == value for p, value in old_files.items()))
            self.assertFalse(any(path[0] == 'inbox' for path in cloud.files))
            self.assertEqual(len(cloud.files), len(old_files) + 3)
            self.assertEqual([(a, m) for a, m, _, _ in cloud.writes].count(('worker', 'DELETE')), 2)
            self.assertFalse(any(a != 'worker' and m == 'DELETE' for a, m, _, _ in cloud.writes))

    def test_occ_is_only_three_fixed_read_commands_and_masks_are_not_assumed_from_404(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, _, _, _, args, _ = self.fixture(root)
            args.occ = str(Path(root) / 'occ'); Path(args.occ).touch()
            args.php = str(Path(root) / 'php'); Path(args.php).touch()
            runner = Mock(return_value=subprocess.CompletedProcess([], 0, DENIED, b'not displayed'))
            result = t09.operator_checks(lab, clients['A'].state, 17, args, runner)
            self.assertEqual(len(result), 3); self.assertTrue(all(r['passed'] for r in result))
            for call in runner.call_args_list:
                command = call.args[0]
                self.assertEqual(command[:7], ['sudo', '-n', '-u', 'www-data', '--', args.php, args.occ])
                self.assertEqual(command[7:11], ['groupfolders:permissions', '17', '--user', 'B'])
                self.assertEqual(command[-1], '--test')
                self.assertNotIn('--enable', command); self.assertNotIn('--disable', command)

    def test_occ_permission_parser_requires_all_five_distinct_known_flags(self):
        self.assertFalse(any(t09.parse_permissions(DENIED).values()))
        self.assertTrue(t09.parse_permissions(b'+read, -write, -create, -delete, -share')['read'])
        for raw in (b'SECRET', b'-read, -write', b'-read, -read, -create, -delete, -share', b'-read, -write, -create, -delete, -other'):
            with self.assertRaises(probe.ProbeError): t09.parse_permissions(raw)

    def test_occ_unexpected_allow_stops_before_any_cloud_write(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, _ = self.fixture(root)
            args.occ = str(Path(root) / 'occ'); Path(args.occ).touch()
            args.php = str(Path(root) / 'php'); Path(args.php).touch()
            runner = Mock(return_value=subprocess.CompletedProcess([], 0, b'-read, +write, -create, -delete, -share', b''))
            def operator(*a): return t09.operator_checks(*a, runner=runner)
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaisesRegex(probe.ProbeError, 'hidden-resource-permissions-not-denied'):
                    t09.run(lab, clients, original, previous, store, args, operator)
                self.assertIsNone(store.load()); self.assertFalse(cloud.writes)

    def test_positive_create_update_and_delete_lost_replies_resume_same_targets_and_bytes(self):
        for method, area, status in [('PUT', 'state', 201), ('PUT', 'state', 204), ('DELETE', 'inbox', 204)]:
            with self.subTest(method=method, status=status), tempfile.TemporaryDirectory() as root:
                directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
                cloud.lose = lambda a, m, p, s: m == method and p[0] == area and s == status
                with parallel.ParallelLedger(directory / 'acl-live') as store:
                    with self.assertRaises(probe.DiagnosticFailure):
                        t09.run(lab, clients, original, previous, store, args, operator)
                    saved = copy.deepcopy(store.load())
                    self.assertTrue(saved['pending']['attempted'])
                    result = t09.run(lab, clients, original, previous, store, args, operator)
                    self.assertTrue(result['passed'])
                    self.assertEqual(store.load()['files'], saved['files'])
                    self.assertTrue(any(r['response_reconciled'] for r in result['probe_results']))
                self.assertEqual(len(cloud.writes), 8)  # 5 creates, one update, two deletes exactly once.

    def test_unexpected_client_update_blocks_run_and_never_cleans_or_recreates_it(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            cloud.allow_forbidden = lambda a, m, p, old: a == 'A' and m == 'PUT' and p[0] == 'state' and old is not None
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                self.assertIsNotNone(store.load()['blocked'])
                count = len(cloud.writes)
                with self.assertRaisesRegex(probe.ProbeError, 'blocked-manual-review'):
                    t09.run(lab, clients, original, previous, store, args, operator)
                self.assertEqual(len(cloud.writes), count)
                self.assertFalse(any(m == 'DELETE' for _, m, _, _ in cloud.writes))

    def test_unexpected_client_delete_is_detected_and_only_a_fresh_probe_can_be_affected(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            protected = set(cloud.files)
            cloud.allow_forbidden = lambda a, m, p, old: a == 'A' and m == 'DELETE' and p[0] == 'inbox'
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                self.assertIsNotNone(store.load()['blocked'])
            self.assertTrue(all(p in cloud.files for p in protected))
            self.assertFalse(any(p in protected for _, m, p, _ in cloud.writes if m == 'DELETE'))

    def test_wrong_saved_path_or_body_is_blocked_before_more_writes(self):
        for problem in ('path', 'body'):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as root:
                directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
                cloud.lose = lambda a, m, p, s: s == 201
                with parallel.ParallelLedger(directory / 'acl-live') as store:
                    with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                    record = store.load()
                    if problem == 'path': record['files']['state']['parts'] = ['state', 'current.json']
                    else: record['files']['state']['bodies'][0] = 'other'
                    store.save(record); count = len(cloud.writes)
                    with self.assertRaisesRegex(probe.ProbeError, 'record-changed'):
                        t09.run(lab, clients, original, previous, store, args, operator)
                    self.assertEqual(len(cloud.writes), count)

    def test_missing_fixture_before_request_and_old_receipt_change_stop_without_writes(self):
        for problem in ('fixture', 'receipt'):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as root:
                directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
                cloud.lose = lambda a, m, p, s: s == 201
                with parallel.ParallelLedger(directory / 'acl-live') as store:
                    with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                    record = store.load()
                    if problem == 'fixture':
                        cloud.files[tuple(record['files']['state']['parts'])] = (b'UNRELATED CONTENT', '"other"')
                    else:
                        old = tuple(record['protected_receipts'][0][0]); cloud.files[old] = (b'CHANGED RECEIPT', '"changed"')
                    count = len(cloud.writes)
                    with self.assertRaises((probe.ProbeError, probe.DiagnosticFailure)):
                        t09.run(lab, clients, original, previous, store, args, operator)
                    self.assertEqual(len(cloud.writes), count)

    def test_etags_reject_weak_multivalue_missing_and_injected_headers(self):
        self.assertEqual(t09.etag({'ETag': '"one"'}), '"one"')
        for headers in ({}, {'ETag': 'W/"weak"'}, {'ETag': '"a", "b"'}, {'ETag': '"a\r\nb"'}):
            with self.assertRaises(probe.ProbeError): t09.etag(headers)

    def test_false_precondition_or_locked_is_not_counted_as_permission_denial(self):
        for status in (412, 423):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as root:
                directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
                real = clients['A'].dav._req
                def inconclusive(method, parts, *a, **kw):
                    if method == 'PUT' and parts[0] == 'state': return status, b'', {}
                    return real(method, parts, *a, **kw)
                clients['A'].dav._req = inconclusive
                with parallel.ParallelLedger(directory / 'acl-live') as store:
                    with self.assertRaises(probe.DiagnosticFailure) as error:
                        t09.run(lab, clients, original, previous, store, args, operator)
                    self.assertIn('denial-not-confirmed-http-' + str(status), error.exception.error_code)

    def test_worker_manifest_or_database_lock_blocks_main_before_credential_access(self):
        for kind in ('manifest', 'database'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as root:
                directory, lab, _, _, _, _, _, _ = self.fixture(root)
                database = Path(lab['config']['worker']['database']); database.touch()
                lock = probe.Ledger(directory) if kind == 'manifest' else service.WriterLock(database)
                output = io.StringIO()
                with lock, patch.object(t09.credential, 'source_path') as secret, contextlib.redirect_stdout(output):
                    code = t09.main(['--lab', str(directory)])
                self.assertEqual(code, 2); secret.assert_not_called()
                self.assertFalse(json.loads(output.getvalue())['t09_complete'])

    def test_lost_denial_response_is_repeated_with_identical_condition_and_gets_observed_denial(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            cloud.lose_denial = True
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                saved = copy.deepcopy(store.load()['pending'])
                result = t09.run(lab, clients, original, previous, store, args, operator)
                self.assertTrue(result['passed'])
                attempts = [x for x in cloud.calls if x[0] == 'A' and x[1] == 'PUT' and x[2][0] == 'state']
                self.assertEqual(attempts[0][3:], attempts[1][3:])
                self.assertEqual(attempts[1][4], saved['headers'])

    def test_unexpected_create_with_lost_response_still_blocks_without_cleanup(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            cloud.allow_forbidden = lambda a, m, p, old: a == 'A' and m == 'PUT' and p[0] == 'state' and old is None
            cloud.lose = lambda a, m, p, s: a == 'A' and s == 201
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                count = len(cloud.writes)
                with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                self.assertIsNotNone(store.load()['blocked']); self.assertEqual(len(cloud.writes), count)

    def test_operator_changes_are_rechecked_on_resume_before_more_http_mutations(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            cloud.lose = lambda a, m, p, s: s == 201
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaises(probe.DiagnosticFailure): t09.run(lab, clients, original, previous, store, args, operator)
                count = len(cloud.writes); operator.side_effect = probe.ProbeError('operator-denial-changed')
                with self.assertRaisesRegex(probe.ProbeError, 'operator-denial-changed'):
                    t09.run(lab, clients, original, previous, store, args, operator)
                self.assertEqual(len(cloud.writes), count)

    def test_operator_id_cannot_be_replaced_by_cli_options(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, _, _, _, args, _ = self.fixture(root)
            runner = Mock()
            for value in ('--enable', '--disable', 0, True, -1):
                with self.assertRaises(probe.ProbeError): t09.operator_checks(lab, clients['A'].state, value, args, runner)
            runner.assert_not_called()

    def test_groupfolder_metadata_requires_real_mount_root_and_enabled_acl(self):
        with tempfile.TemporaryDirectory() as root:
            _, _, clients, _, _, _, _, _ = self.fixture(root)
            self.assertEqual(t09.group_folder(clients['A']), 17)
            real = clients['A'].dav._req
            def disabled(*a, **kw):
                status, raw, headers = real(*a, **kw)
                return status, raw.replace(b'<nc:acl-enabled>1', b'<nc:acl-enabled>0'), headers
            clients['A'].dav._req = disabled
            with self.assertRaisesRegex(probe.ProbeError, 'acl-not-enabled'): t09.group_folder(clients['A'])

    def test_changed_cloud_business_or_ack_is_not_treated_as_successful_t09(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, original, previous, cloud, args, operator = self.fixture(root)
            clients['A'].state = copy.deepcopy(clients['A'].state)
            clients['A'].state['processed_sequences'][cloud.devices[0]] += 1
            with parallel.ParallelLedger(directory / 'acl-live') as store:
                with self.assertRaises(probe.ProbeError): t09.run(lab, clients, original, previous, store, args, operator)
            self.assertFalse(cloud.writes)

    def test_successful_cli_outputs_no_credentials_or_private_paths(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, _, _, _, _, operator = self.fixture(root)
            Path(lab['config']['worker']['database']).touch()
            real = t09.run; output = io.StringIO()
            def run(*a): return real(*a, operator=operator)
            with patch.object(t09, 'run', side_effect=run), \
                    patch.object(t09.credential, 'source_path', return_value=Path('/PRIVATE/SECRET')), \
                    patch.object(t09.credential, 'worker_client', return_value=clients['worker']), \
                    patch.object(t09.labtool, 'authenticate', side_effect=[clients['A'], clients['B']]), \
                    contextlib.redirect_stdout(output):
                code = t09.main(['--lab', str(directory), '--use-sudo', '--operator-sudo'])
            self.assertEqual(code, 0); self.assertTrue(json.loads(output.getvalue())['t09_complete'])
            self.assertNotIn('SECRET', output.getvalue()); self.assertNotIn('/PRIVATE', output.getvalue())

    def test_failed_cli_redacts_network_exception_and_marks_worker_restart_unsafe(self):
        with tempfile.TemporaryDirectory() as root:
            directory, lab, clients, _, _, cloud, _, operator = self.fixture(root)
            Path(lab['config']['worker']['database']).touch()
            cloud.lose = lambda a, m, p, s: s == 201
            real = t09.run; output = io.StringIO()
            def run(*a): return real(*a, operator=operator)
            with patch.object(t09, 'run', side_effect=run), \
                    patch.object(t09.credential, 'source_path', return_value=Path('/PRIVATE/SECRET')), \
                    patch.object(t09.credential, 'worker_client', return_value=clients['worker']), \
                    patch.object(t09.labtool, 'authenticate', side_effect=[clients['A'], clients['B']]), \
                    contextlib.redirect_stdout(output):
                code = t09.main(['--lab', str(directory), '--use-sudo', '--operator-sudo'])
            result = json.loads(output.getvalue()); self.assertEqual(code, 2)
            self.assertFalse(result['safe_to_restart_lab_worker']); self.assertNotIn('SECRET', output.getvalue())


if __name__ == '__main__':
    unittest.main()
