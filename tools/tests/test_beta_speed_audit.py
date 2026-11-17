import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import beta_speed_audit as audit
from tools.tests import test_beta_speed_lab as fixtures
from worker import engine


class ReadDav:
    def __init__(self, files):
        self.files = files; self.calls = []; self.locked = {}; self.after_snapshot = None
    def _url(self, *parts): return 'https://cloud.example.invalid/lab/' + '/'.join(parts)
    def _req(self, method, parts, **kwargs):
        assert method in ('GET', 'PROPFIND'), 'mutation attempted'
        self.calls.append((method, parts))
        if self.locked.get(parts, 0):
            self.locked[parts] -= 1
            return 423, b'', {}
        if method == 'PROPFIND':
            raw = ('<d:multistatus xmlns:d="DAV:"><d:response><d:href>/lab/'+ '/'.join(parts) +
                   '</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop>'
                   '<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response></d:multistatus>')
            return 207, raw.encode(), {}
        if parts == ('state', 'current.json') and self.after_snapshot: self.after_snapshot()
        return (200, self.files[parts], {}) if parts in self.files else (404, b'', {})


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.SpeedLabTests(); self.fixture.setUp(); self.fixture.prepare()
        self.plan = json.loads((self.fixture.directory / 'run.json').read_text())
        self.dav = ReadDav(self.fixture.dav.files)
    def tearDown(self): self.fixture.tearDown()
    def run_audit(self, **kwargs):
        with patch.object(audit.lab.cloud, 'load_plan', return_value=(None, self.fixture.original, self.fixture.phone, self.fixture.source)):
            return audit.audit(self.fixture.directory, factory=lambda *a: SimpleNamespace(dav=self.dav),
                               inspector=lambda *a: audit.block('not_verified', reason='no-native-test-server'), **kwargs)
    def test_audit_never_writes_and_does_not_claim_phone_verification(self):
        path = self.fixture.directory / 'benchmark.sqlite3'
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        result = self.run_audit()
        self.assertEqual(result['status'], 'partial')
        self.assertFalse(result['phone_http_verified'])
        self.assertEqual(result['checks']['lab_binding']['status'], 'passed')
        self.assertEqual(result['checks']['publication']['status'], 'passed')
        self.assertEqual(len(result['checks']['worker_folder_access']['resources']), 8)
        self.assertEqual(before, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(result['cloud_writes'], 0)
        for secret in (self.plan['phone_uid'], self.plan['lab'], *self.plan['devices'], 'cloud.example'):
            self.assertNotIn(secret, json.dumps(result))
    def test_changed_endpoint_is_refused_before_credential_or_network(self):
        plan = copy.deepcopy(self.plan)
        plan['config']['nextcloud']['url'] = 'https://foreign.example.invalid'
        (self.fixture.directory / 'run.json').write_text(json.dumps(plan))
        with self.assertRaises(audit.lab.LabError): self.run_audit()
        self.assertEqual(self.dav.calls, [])

    def test_changed_phone_is_refused_before_network(self):
        plan = copy.deepcopy(self.plan)
        plan['phone_uid'] = 'other-synthetic-user'
        plan['config']['worker']['device_owners'] = {d: plan['phone_uid'] for d in plan['devices']}
        (self.fixture.directory / 'run.json').write_text(json.dumps(plan))
        with self.assertRaises(audit.lab.LabError): self.run_audit()
        self.assertEqual(self.dav.calls, [])

    def test_foreign_manifest_stops_remote_traversal(self):
        self.dav.files[('benchmark.json',)] = b'{}'
        result = self.run_audit()
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(len(self.dav.calls), 2)
    def test_concurrent_worker_advance_is_inconclusive(self):
        def advance():
            with engine.sqlite_db(self.fixture.directory / 'benchmark.sqlite3') as db:
                db.execute('UPDATE metadata SET state_version=state_version+1'); db.commit()
        self.dav.after_snapshot = advance
        result = self.run_audit()
        self.assertEqual(result['checks']['publication']['status'], 'inconclusive')
    def test_missing_database_is_not_created(self):
        path = self.fixture.root / 'missing.sqlite3'
        with self.assertRaises(ValueError): audit.local_state(path, [])
        self.assertFalse(path.exists())
    def test_readonly_connection_rejects_sql_write(self):
        # Verify our read function doesn't silently use the mutating connection factory.
        with patch.object(audit.engine, 'sqlite_db', side_effect=AssertionError('writer factory called')):
            audit.local_state(self.fixture.directory / 'benchmark.sqlite3', self.plan['devices'])
    def test_reader_retries_only_423_and_keeps_resource(self):
        self.dav.locked[('benchmark.json',)] = 2
        sleeps = []
        reader = audit.Reader(self.dav, sleeps.append)
        code, value = reader.get_json(('benchmark.json',), 'manifest')
        self.assertEqual(code, 200); self.assertEqual(sleeps, [.5, 1])
        self.assertEqual([r['http_status'] for r in reader.events], [423,423,200])
        with self.assertRaises(ValueError): reader.request('PUT', (), 'root')
    def test_permanent_lock_is_bounded(self):
        self.dav.locked[('benchmark.json',)] = 10
        reader = audit.Reader(self.dav, lambda _: None)
        self.assertEqual(reader.get_json(('benchmark.json',), 'manifest'), (423, None))
        self.assertEqual(len(reader.events), 3)
    def test_forbidden_is_not_retried(self):
        class Denied:
            def _req(self, *a, **k): return 403, b'secret-server-response', {}
        reader = audit.Reader(Denied(), lambda _: self.fail('unexpected sleep'))
        self.assertEqual(reader.get_json((), 'root'), (403, None))
        self.assertEqual(len(reader.events), 1)
    def test_published_receipt_is_compared_to_immutable_journal(self):
        from worker import processor
        import datetime
        device = self.plan['devices'][0]
        opid = 'e'*32
        raw = engine.canonical(dict(schema_version=1, device_id=device, sequence=1, operation_id=opid,
            client_created_at='2026-11-17T00:00:00Z', base_state_version=0,
            operation=dict(type='store.create', id='d'*32, name='Synthetic audit store')))
        with engine.sqlite_db(self.fixture.directory / 'benchmark.sqlite3') as db:
            receipt, _ = engine.process(db, raw, device, 1, opid)
            self.dav.files[('state','current.json')] = engine.canonical(processor.snapshot_for(db, lambda: datetime.datetime.now(datetime.timezone.utc)))
        target = ('receipts',device,processor.operation_filename(1,opid))
        self.dav.files[target] = engine.canonical(receipt)
        self.assertEqual(self.run_audit()['checks']['receipt_sample']['status'], 'passed')
        receipt['state_version'] += 1
        self.dav.files[target] = engine.canonical(receipt)
        self.assertEqual(self.run_audit()['checks']['receipt_sample']['status'], 'failed')

    def test_sequence_gap_prevents_further_cloud_traversal(self):
        with engine.sqlite_db(self.fixture.directory / 'benchmark.sqlite3') as db:
            db.execute('INSERT INTO devices VALUES (?,?)', (self.plan['devices'][0], 5)); db.commit()
        result = self.run_audit()
        self.assertEqual(result['checks']['lab_binding']['status'], 'failed')
        self.assertEqual(len(self.dav.calls), 2)

    def test_native_failure_does_not_export_stderr_or_raw_output(self):
        with patch.object(audit.subprocess, 'run', return_value=SimpleNamespace(returncode=1,stdout='private',stderr='token')):
            result = audit.native(self.plan,self.fixture.original, True)
        self.assertNotIn('private', json.dumps(result)); self.assertNotIn('token', json.dumps(result))
        self.assertEqual(result['status'], 'not_verified')


if __name__ == '__main__': unittest.main()


class AccessLogTests(unittest.TestCase):
    def test_only_selected_lab_and_no_private_content_exported(self):
        import tempfile
        from tools.beta_speed_audit_logs import inspect
        folder = 'Tempo-Test-' + 'a'*32
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'access.log'
            path.write_text('192.0.2.2 private-user [17/Nov/2026:12:00:00 +0100] "GET /remote.php/dav/files/private-user/'+folder+'/state/current.json HTTP/1.1" 423 0\n'
                            '192.0.2.2 private-user [x] "GET /other/Tempo-Test-'+'b'*32+'/state/current.json HTTP/1.1" 403 0\n')
            report = inspect(folder, [path])
        self.assertEqual(report['responses'], {'GET state/current.json HTTP 423':1})
        for value in ('private-user','192.0.2.2',folder): self.assertNotIn(value, json.dumps(report))
        self.assertFalse(report['lock_duration_verified'])
    def test_invalid_folder_and_symlink_refused(self):
        import tempfile
        from tools.beta_speed_audit_logs import inspect
        with self.assertRaises(ValueError): inspect('../household', [])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'link';p.symlink_to('/dev/null')
            self.assertEqual(inspect('Tempo-Test-'+'a'*32,[p])['scanned_files'],0)
