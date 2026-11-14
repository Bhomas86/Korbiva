import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

from tools import model_lab_service_credential as helper
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe


class ServiceCredentialTests(unittest.TestCase):
    def test_metadata_selects_only_fixed_service_and_named_credential(self):
        raw = json.dumps({'type': 'a(ss)', 'data': [['other', '/private/unrelated'], ['nextcloud-password', '/private/credential']]}).encode()
        result = subprocess.CompletedProcess([], 0, raw, b'')
        with patch.object(helper.subprocess, 'run', return_value=result) as run:
            self.assertEqual(helper.source_path(), Path('/private/credential'))
        self.assertEqual(run.call_args.args[0], ['/usr/bin/busctl', '--system', '--json=short', 'get-property',
                         'org.freedesktop.systemd1', '/org/freedesktop/systemd1/unit/korbiva_2dworker_2eservice',
                         'org.freedesktop.systemd1.Service', 'LoadCredential'])

    def test_missing_ambiguous_and_relative_sources_are_rejected(self):
        for pairs in [[], [['nextcloud-password', 'relative']], [['nextcloud-password', '/one'], ['nextcloud-password', '/two']]]:
            value = json.dumps({'type': 'a(ss)', 'data': pairs}).encode()
            with patch.object(helper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, value, b'')):
                with self.assertRaises(probe.ProbeError): helper.source_path()

    def test_existing_private_file_is_used_without_sudo_or_copy(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'credential'; path.write_bytes(b'SECRET\n'); path.chmod(0o600)
            before = path.read_bytes()
            with patch.object(helper, 'source_path', return_value=path), patch.object(helper.subprocess, 'run') as sudo:
                self.assertEqual(helper.load_existing(True), 'SECRET')
            sudo.assert_not_called(); self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(root).iterdir()), [path])

    def test_protected_file_needs_explicit_opt_in_and_never_prints_secret(self):
        stream = io.StringIO()
        with patch.object(helper, 'source_path', return_value=Path('/private/credential')), \
                patch.object(helper.os, 'open', side_effect=PermissionError), \
                patch.object(helper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, b'SECRET\n')) as sudo, \
                contextlib.redirect_stdout(stream):
            with self.assertRaises(probe.ProbeError): helper.load_existing(False)
            sudo.assert_not_called()
            self.assertEqual(helper.load_existing(True), 'SECRET')
        self.assertEqual(stream.getvalue(), '')
        self.assertEqual(sudo.call_args.args[0], ['sudo', '--', '/usr/bin/cat', '--', '/private/credential'])
        self.assertEqual(sudo.call_args.kwargs['stdout'], subprocess.PIPE)

    def test_invalid_credential_is_not_returned_or_echoed(self):
        for raw in [b'', b'x' * 515, b'SECRET\nsecond', b'SECRET\x00']:
            with self.assertRaises(probe.ProbeError) as error:
                helper.decode(raw)
            self.assertNotIn('SECRET', str(error.exception))

    def test_wrapper_keeps_user_authentication_and_reuses_only_worker_secret(self):
        original = labtool.authenticate; calls = []
        worker = Mock()
        def invoke(arguments):
            calls.append(arguments)
            self.assertEqual(labtool.authenticate({}, 'A'), 'normal-user')
            self.assertIs(labtool.authenticate({'config': {'nextcloud': {'username': 'worker'}}}, 'worker'), worker)
            return 0
        normal = Mock(return_value='normal-user')
        with patch.object(labtool, 'authenticate', normal), patch.object(labtool, 'main', side_effect=invoke), \
                patch.object(helper, 'source_path', return_value=Path('/private/credential')), \
                patch.object(helper, 'load_existing', return_value='SECRET') as load, \
                patch.object(probe, 'Client', return_value=worker) as client:
            self.assertEqual(helper.main(['check', '--use-sudo', '--acl-checked']), 0)
            self.assertIs(labtool.authenticate, normal)
        self.assertIs(labtool.authenticate, original)
        load.assert_called_once_with(True, Path('/private/credential'))
        self.assertEqual(calls, [['check', '--acl-checked']])
        self.assertEqual(client.call_args.args[-1], 'SECRET')

    def test_wrapper_restores_authentication_after_error(self):
        original = labtool.authenticate
        with patch.object(labtool, 'main', side_effect=RuntimeError('test')), \
                patch.object(helper, 'source_path', return_value=Path('/private/credential')):
            with self.assertRaises(RuntimeError): helper.main(['worker', '--enable-writes'])
        self.assertIs(labtool.authenticate, original)

    def test_unprintable_systemctl_output_is_not_mistaken_for_a_path(self):
        raw = b'LoadCredential=[unprintable]\n'
        with patch.object(helper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, raw, b'')):
            with self.assertRaisesRegex(probe.ProbeError, 'invalid-json'):
                helper.source_path()

    def test_wrong_signature_nested_message_and_duplicate_json_keys_are_rejected(self):
        invalid = [b'{"type":"s","data":"SECRET"}',
                   b'{"type":"a(ss)","data":[[["nextcloud-password","/private/SECRET"]]]}',
                   b'{"type":"a(ss)","data":[],"data":[["nextcloud-password","/private/SECRET"]]}']
        for raw in invalid:
            with patch.object(helper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, raw, b'')):
                with self.assertRaises(probe.ProbeError) as error:
                    helper.source_path()
                self.assertNotIn('SECRET', str(error.exception))

    def test_failed_discovery_stops_before_password_prompts_or_privileged_reads(self):
        output = io.StringIO()
        with patch.object(helper, 'source_path', side_effect=probe.ProbeError('plain-loadcredential-id-not-found')), \
                patch.object(labtool, 'main') as login, patch.object(helper, 'load_existing') as secret, \
                contextlib.redirect_stdout(output):
            code = helper.main(['check', '--acl-checked', '--use-sudo'])
        self.assertEqual(code, 2); login.assert_not_called(); secret.assert_not_called()
        result = json.loads(output.getvalue())
        self.assertFalse(result['credential_content_read'])
        self.assertEqual(result['failed_stage'], 'worker.discover_existing_credential')

    def test_diagnose_only_checks_metadata_without_revealing_path_or_password(self):
        output = io.StringIO()
        with patch.object(helper, 'source_path', return_value=Path('/private/SECRET')), \
                patch.object(helper, 'load_existing') as secret, patch.object(labtool, 'main') as login, \
                contextlib.redirect_stdout(output):
            code = helper.main(['diagnose', '--use-sudo'])
        self.assertEqual(code, 0); secret.assert_not_called(); login.assert_not_called()
        self.assertNotIn('SECRET', output.getvalue()); self.assertNotIn('/private', output.getvalue())
        self.assertFalse(json.loads(output.getvalue())['credential_content_read'])

    def test_explicit_credential_path_prints_only_path_and_never_reads_password(self):
        stream = io.StringIO()
        with patch.object(helper, 'source_path', return_value=Path('/private/credential')), \
                patch.object(helper, 'load_existing') as secret, contextlib.redirect_stdout(stream):
            code = helper.main(['credential-path'])
        self.assertEqual(code, 0); self.assertEqual(stream.getvalue(), '/private/credential\n')
        secret.assert_not_called()

    def dav(self, status=207, bad_children=None):
        from worker.tests.test_webdav import FakeDav, propfind
        import urllib.parse
        client = Mock(); client.dav = FakeDav()
        devices = ['a' * 32, 'b' * 32]
        targets = [(), ('inbox',), ('state',), ('receipts',), ('inbox', devices[0]),
                   ('inbox', devices[1]), ('receipts', devices[0]), ('receipts', devices[1])]
        for parts in targets:
            path = urllib.parse.urlsplit(client.dav._url(*parts)).path
            children = [(d, True, None) for d in devices] if parts == ('inbox',) else []
            if parts == ('inbox',) and bad_children is not None:
                children = bad_children
            client.dav.queue(status if parts == ('inbox',) else 207, propfind(path, children))
        return {'config': {'worker': {'devices': devices}}}, client

    def test_dav_diagnosis_reports_http_403_without_paths_or_response_bodies(self):
        lab, client = self.dav(status=403)
        report = helper.dav_diagnose(lab, client)
        self.assertFalse(report['passed']); self.assertFalse(report['writes_performed'])
        self.assertEqual(report['checks'][1]['http_status'], 403)
        self.assertNotIn('/remote.php', json.dumps(report))
        self.assertTrue(all(c[0] == 'PROPFIND' for c in client.dav.calls))

    def test_dav_diagnosis_distinguishes_valid_two_device_tree_from_extra_files(self):
        lab, client = self.dav()
        report = helper.dav_diagnose(lab, client)
        self.assertTrue(report['passed']); self.assertEqual(report['checks'][1]['child_folder_count'], 2)
        lab, client = self.dav(bad_children=[('SECRET.txt', False, 10)])
        report = helper.dav_diagnose(lab, client)
        self.assertFalse(report['passed']); self.assertEqual(report['checks'][1]['child_file_count'], 1)
        self.assertNotIn('SECRET', json.dumps(report))

    def test_dav_diagnosis_uses_only_worker_auth_and_preserves_manifest(self):
        lab, client = self.dav()
        stream = io.StringIO()
        with patch.object(helper, 'source_path', return_value=Path('/private/credential')), \
                patch.object(labtool, 'read_lab', return_value=lab), \
                patch.object(helper, 'worker_client', return_value=client), \
                patch.object(labtool, 'main') as normal, contextlib.redirect_stdout(stream):
            code = helper.main(['dav-diagnose', '--use-sudo'])
        self.assertEqual(code, 0); normal.assert_not_called()
        self.assertTrue(json.loads(stream.getvalue())['worker_ocs_authenticated'])

    def client_fixture(self, root):
        from tools.tests.test_model_lab import ModelLabTests
        from worker.tests.test_webdav import FakeDav
        fixture = ModelLabTests()
        server, directory, lab, _, worker = fixture.fixture(root)
        from tools.tests.test_model_lab import LabClient
        clients = [LabClient(server, str(i)) for i in range(2)]
        lab['verified'] = True; lab['started'] = True; lab['dataset_id'] = 'c' * 32
        devices = lab['config']['worker']['devices']
        lab['config']['worker']['device_owners'] = dict(zip(devices, ['0', '1']))
        with probe.Ledger(directory) as store: store.save(lab)
        item = dict(schema_version=1, device_id=devices[0], sequence=2, operation_id=labtool.cases.ident(lab, 'operation-product'),
                    client_created_at='2026-11-14T00:00:00Z', base_state_version=1,
                    operation=dict(type='product.create', id=labtool.cases.ident(lab, 'product'), name='Test',
                                   unit_ids=[labtool.cases.ident(lab, 'unit')], default_unit_id=labtool.cases.ident(lab, 'unit')))
        record = dict(binding=probe.digest([lab['id'], lab['code_hash'], lab['dataset_id']]), index=1,
                      pending=dict(step='product', device=0, item=item))
        with probe.Ledger(directory / 'client') as store: store.save(record)
        for client in clients: client.dav = FakeDav()
        state = clients[0].snapshot(); state['state_version'] = 2
        for client in clients:
            client.dav.queue(200, probe.canonical(state))
            client.dav.queue(207, b'')
            client.dav.queue(207, b'')
        clients[0].dav.queue(403, b'SECRET-DENIAL')
        clients[0].dav.queue(404, b'')
        return directory, clients

    def test_client_diagnosis_locates_forbidden_receipt_and_preserves_recovery_record(self):
        with tempfile.TemporaryDirectory() as root:
            directory, clients = self.client_fixture(root)
            before = (directory / 'client/run.json').read_bytes()
            with patch.object(labtool, 'authenticate', side_effect=clients):
                report = helper.client_diagnose(directory)
            self.assertFalse(report['passed']); self.assertEqual(report['pending_step'], 'product')
            self.assertEqual(report['confirmed_steps'], 1)
            denied = [c for c in report['checks'] if not c['passed']]
            self.assertEqual([(c['account'], c['target'], c['http_status']) for c in denied], [('A', 'pending_receipt', 403)])
            self.assertEqual((directory / 'client/run.json').read_bytes(), before)
            self.assertNotIn('SECRET', json.dumps(report)); self.assertNotIn(root, json.dumps(report))
            self.assertTrue(all(c[0] in ('GET', 'PROPFIND') for client in clients for c in client.dav.calls))

    def test_client_diagnosis_never_uses_service_credential_or_source_discovery(self):
        with tempfile.TemporaryDirectory() as root:
            directory, clients = self.client_fixture(root); output = io.StringIO()
            with patch.object(labtool, 'authenticate', side_effect=clients), \
                    patch.object(helper, 'source_path') as discovery, \
                    patch.object(helper, 'load_existing') as service_secret, contextlib.redirect_stdout(output):
                code = helper.main(['client-diagnose', '--lab', str(directory)])
            self.assertEqual(code, 2); discovery.assert_not_called(); service_secret.assert_not_called()
            self.assertFalse(json.loads(output.getvalue())['writes_performed'])
