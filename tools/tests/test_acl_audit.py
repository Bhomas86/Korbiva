import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.sax.saxutils import escape

from tools import nextcloud_acl_audit as acl
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_worker_inbox_probe as probe


def xml(path, flags='G', folder=True, permission_status=200, mount='false'):
    kind = '<d:collection/>' if folder else ''
    return (f'<d:multistatus xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" xmlns:nc="http://nextcloud.org/ns">'
            f'<d:response><d:href>{escape(path)}</d:href><d:propstat><d:prop>'
            f'<d:resourcetype>{kind}</d:resourcetype><nc:is-mount-root>{mount}</nc:is-mount-root>'
            f'</d:prop><d:status>HTTP/1.1 200 OK</d:status></d:propstat>'
            f'<d:propstat><d:prop><oc:permissions>{flags}</oc:permissions></d:prop>'
            f'<d:status>HTTP/1.1 {permission_status} Status</d:status></d:propstat>'
            f'</d:response></d:multistatus>').encode()


FLAGS = {
    'A': dict(lab_root='G', inbox='G', receipts='G', state='G', snapshot='G',
              inbox_A='GCK', inbox_B='G', receipts_A='G', receipts_B='G',
              receipt_A_file='G', receipt_B_file='G'),
    'B': dict(lab_root='G', inbox='G', receipts='G', state='G', snapshot='G',
              inbox_A=None, inbox_B='GCK', receipts_A=None, receipts_B='G',
              receipt_A_file=None, receipt_B_file='G'),
    'worker': dict(lab_root='G', inbox='G', receipts='G', state='GNVCK', snapshot='GNVW',
                   inbox_A='GD', inbox_B='GD', receipts_A='GCK', receipts_B='GCK',
                   receipt_A_file='G', receipt_B_file='G'),
}


class Dav:
    def __init__(self, role, listing):
        self.role = role; self.listing = {parts: (name, folder) for name, parts, folder in listing}
        self.overrides = {}; self.calls = []

    def _url(self, *parts):
        return 'https://example.invalid/remote.php/dav/files/' + self.role + '/Lab-Test/' + '/'.join(parts)

    def _req(self, method, parts, data, headers, max_response):
        self.calls.append((method, parts, headers, data))
        if method != 'PROPFIND': raise AssertionError('Audit must not send a write method')
        name, folder = self.listing[parts]
        if name in self.overrides:
            value = self.overrides[name]
            if isinstance(value, Exception): raise value
            return value
        flags = FLAGS[self.role][name]
        if flags is None: return 404, b'', {}
        path = '/remote.php/dav/files/' + self.role + '/Lab-Test/' + '/'.join(parts)
        return 207, xml(path, flags, folder), {}


class Client:
    def __init__(self, role, state, listing):
        self.uid = role; self.state = state; self.dav = Dav(role, listing)
    def snapshot(self): return copy.deepcopy(self.state)


class AclAuditTests(unittest.TestCase):
    def fixture(self, root):
        directory = Path(root) / 'lab'
        source = dict(nextcloud=dict(url='https://example.invalid', username='worker', mount='Existing-Test'),
                      worker=dict(database=str(Path(root) / 'old.sqlite3')))
        lab = labtool.prepare(source, directory, ['A', 'B'])
        devices = lab['config']['worker']['devices']
        lab.update(verified=True, started=True, dataset_id='a' * 32, worker_uid='worker')
        lab['config']['worker']['device_owners'] = dict(zip(devices, ('A', 'B')))
        state = dict(schema_version=1, state_version=36, processed_sequences=dict(zip(devices, (24, 18))),
                     data={k: [] for k in ('entries', 'products', 'stores', 'units', 'trips', 'purchased_entries', 'history', 'presence')})
        listing = acl.targets(lab, state)
        clients = [Client(role, state, listing) for role in ('A', 'B')]
        worker = Client('worker', state, listing)
        original = dict(binding=probe.digest([lab['id'], lab['code_hash'], lab['dataset_id']]),
                        index=28, pending=None, last_hash='historical-28-step-hash')
        record = dict(binding=parallel.binding(lab, clients, original), index=7, pending=None,
                      last_hash=probe.digest(state), stages=[dict(stage=s, initial_request_intervals_overlap=True,
                      business_outcome_verified=True, byte_identical_receipts_on_replay=True) for s in parallel.STEPS])
        with probe.Ledger(directory) as store: store.save(lab)
        with probe.Ledger(directory / 'client') as store: store.save(original)
        with parallel.ParallelLedger(directory / 'parallel') as store: store.save(record)
        return directory, lab, clients, worker, original, record

    def test_official_flags_distinguish_read_and_share_and_content_update(self):
        rights, _ = acl.metadata(xml('/x', 'G'), '/x', True)
        self.assertTrue(rights['read']); self.assertFalse(rights['share']); self.assertFalse(rights['update'])
        rights, _ = acl.metadata(xml('/x', 'R'), '/x', True)
        self.assertFalse(rights['read']); self.assertTrue(rights['share'])
        rights, _ = acl.metadata(xml('/x', 'SMGNVW', False), '/x', False)
        self.assertTrue(rights['update']); self.assertTrue(rights['move']); self.assertFalse(rights['share'])

    def test_missing_property_is_unknown_instead_of_empty_permissions(self):
        with self.assertRaisesRegex(probe.ProbeError, 'property-unavailable'):
            acl.metadata(xml('/x', 'G', permission_status=404), '/x', True)
        rights, _ = acl.metadata(xml('/x', ''), '/x', True)
        self.assertFalse(any(rights.values()))

    def test_xml_rejects_entities_foreign_urls_multiple_responses_and_duplicate_permissions(self):
        valid = xml('/x')
        variants = [b'<!DOCTYPE x [<!ENTITY y "SECRET">]>' + valid,
                    valid.replace(b'<d:href>/x', b'<d:href>/other'),
                    valid.replace(b'<d:href>/x', b'<d:href>https://example.invalid/x'),
                    valid.replace(b'</d:multistatus>', valid[valid.index(b'<d:response>'):valid.index(b'</d:multistatus>')] + b'</d:multistatus>'),
                    valid.replace(b'</oc:permissions>', b'</oc:permissions><oc:permissions>G</oc:permissions>')]
        for raw in variants:
            with self.subTest(raw=raw[:20]), self.assertRaises(probe.ProbeError):
                acl.metadata(raw, '/x', True)

    def test_unknown_flags_and_wrong_resource_type_fail_closed(self):
        for raw in [xml('/x', 'GZ'), xml('/x', 'GG'), xml('/x', 'G', folder=False), b'invalid']:
            with self.assertRaises(probe.ProbeError): acl.metadata(raw, '/x', True)

    def test_matrix_only_uses_propfind_and_marks_hidden_resources_unverified(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, worker, original, record = self.fixture(root)
            result = acl.audit(lab, clients, worker, original, record)
            self.assertTrue(result['passed']); self.assertEqual(len(result['checks']), 33)
            self.assertEqual(result['hidden_resources_unverified'], 3)
            self.assertFalse(result['permissions_matrix_complete']); self.assertFalse(result['t09_complete'])
            self.assertFalse(result['nextcloud_writes_performed']); self.assertFalse(result['app_write_ready'])
            for client in [*clients, worker]:
                self.assertTrue(all(c[0] == 'PROPFIND' and c[2] == {'Depth': '0'} for c in client.dav.calls))

    def test_extra_state_write_share_and_foreign_create_permissions_are_rejected(self):
        for target, flags, folder in [('state', 'GNVCK', True), ('snapshot', 'GR', False), ('inbox_A', 'GCK', True)]:
            with self.subTest(target=target), tempfile.TemporaryDirectory() as root:
                _, lab, clients, worker, original, record = self.fixture(root)
                parts = next(p for name, p, _ in acl.targets(lab, clients[0].state) if name == target)
                path = '/remote.php/dav/files/B/Lab-Test/' + '/'.join(parts)
                clients[1].dav.overrides[target] = (207, xml(path, flags, folder), {})
                result = acl.audit(lab, clients, worker, original, record)
                self.assertFalse(result['passed'])
                check = next(c for c in result['checks'] if c['account'] == 'B' and c['target'] == target)
                self.assertTrue(check['mismatched_rights'])

    def test_admin_exception_only_allows_read_and_does_not_hide_write_grants(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, worker, original, record = self.fixture(root)
            result = acl.audit(lab, clients, worker, original, record)
            check = next(c for c in result['checks'] if c['account'] == 'A' and c['target'] == 'inbox_B')
            self.assertTrue(check['trusted_acl_admin_read_exception']); self.assertTrue(check['passed'])
            part = next(p for n, p, _ in acl.targets(lab, clients[0].state) if n == 'inbox_B')
            clients[0].dav.overrides['inbox_B'] = (207, xml('/remote.php/dav/files/A/Lab-Test/' + '/'.join(part), 'GCK'), {})
            self.assertFalse(acl.audit(lab, clients, worker, original, record)['passed'])

    def test_visible_missing_permissions_and_auth_errors_never_pass(self):
        for status in (401, 403, 404):
            with tempfile.TemporaryDirectory() as root:
                _, lab, clients, worker, original, record = self.fixture(root)
                clients[1].dav.overrides['state'] = (status, b'SECRET', {})
                result = acl.audit(lab, clients, worker, original, record)
                self.assertFalse(result['passed']); self.assertFalse(result['visible_metadata_matches'])

    def test_movable_root_rename_does_not_claim_content_write_and_child_mount_needs_review(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, worker, original, record = self.fixture(root)
            path = '/remote.php/dav/files/A/Lab-Test/'
            clients[0].dav.overrides['lab_root'] = (207, xml(path, 'GMNV', mount='true'), {})
            result = acl.audit(lab, clients, worker, original, record)
            self.assertTrue(result['passed'])
            check = next(c for c in result['checks'] if c['account'] == 'A' and c['target'] == 'lab_root')
            self.assertTrue(check['mount_root_content_update_unknown'])
            self.assertNotIn('update', check['observed_rights'])
            clients[0].dav.overrides['state'] = (207, xml(path + 'state', 'G', mount='true'), {})
            self.assertFalse(acl.audit(lab, clients, worker, original, record)['passed'])

    def test_unexpected_identity_or_unfinished_parallel_lab_stops_before_metadata_requests(self):
        for problem in ('worker', 'client', 'pending', 'overlap'):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as root:
                _, lab, clients, worker, original, record = self.fixture(root)
                if problem == 'worker': worker.uid = 'other'
                elif problem == 'client': clients[1].uid = 'other'
                elif problem == 'pending': record['pending'] = {}
                else: record['stages'][0]['initial_request_intervals_overlap'] = False
                with self.assertRaises(probe.ProbeError): acl.audit(lab, clients, worker, original, record)
                self.assertFalse(any(c.dav.calls for c in [*clients, worker]))

    def test_external_business_change_is_not_mistaken_for_preserved_state(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, worker, original, record = self.fixture(root)
            clients[0].state = copy.deepcopy(clients[0].state); clients[0].state['state_version'] += 1
            with self.assertRaisesRegex(probe.ProbeError, 'state-changed-outside-test'):
                acl.audit(lab, clients, worker, original, record)

    def test_cli_reads_existing_records_while_worker_manifest_is_locked_and_does_not_change_them(self):
        with tempfile.TemporaryDirectory() as root:
            directory, _, clients, worker, _, _ = self.fixture(root)
            paths = [directory / p / 'run.json' for p in ('client', 'parallel')]
            before = [p.read_bytes() for p in paths]; output = io.StringIO()
            with probe.Ledger(directory), patch.object(acl.credential, 'source_path', return_value=Path('/private/secret')), \
                    patch.object(acl.credential, 'worker_client', return_value=worker), \
                    patch.object(labtool, 'authenticate', side_effect=clients), contextlib.redirect_stdout(output):
                code = acl.main(['--lab', str(directory), '--use-sudo'])
            self.assertEqual(code, 0); self.assertTrue(json.loads(output.getvalue())['passed'])
            self.assertEqual([p.read_bytes() for p in paths], before)
            self.assertNotIn('/private', output.getvalue())

    def test_secret_bearing_transport_exceptions_are_redacted(self):
        with tempfile.TemporaryDirectory() as root:
            _, lab, clients, worker, original, record = self.fixture(root)
            clients[0].dav.overrides['state'] = OSError('https://PRIVATE SECRET')
            result = acl.audit(lab, clients, worker, original, record)
            text = json.dumps(result)
            self.assertFalse(result['passed']); self.assertNotIn('SECRET', text); self.assertNotIn('PRIVATE', text)

    def test_parallel_client_lock_blocks_audit_before_credential_access(self):
        with tempfile.TemporaryDirectory() as root:
            directory, _, _, _, _, _ = self.fixture(root); output = io.StringIO()
            with probe.Ledger(directory / 'client'), patch.object(acl.credential, 'source_path') as credential, contextlib.redirect_stdout(output):
                code = acl.main(['--lab', str(directory)])
            self.assertEqual(code, 2); credential.assert_not_called()
            self.assertEqual(json.loads(output.getvalue())['error_code'], 'BlockingIOError')


if __name__ == '__main__':
    unittest.main()
