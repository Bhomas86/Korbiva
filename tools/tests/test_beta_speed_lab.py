import copy
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from tools import beta_speed_lab as lab
from worker import domain, engine
from worker.processor import SyncError


class MemoryDav:
    def __init__(self):
        self.folders = set(); self.files = {}; self.mutations = 0
    def _req(self, method, parts, data=None, headers=None, max_response=None):
        if method == 'MKCOL':
            if parts in self.folders: return 405, b'', {}
            self.folders.add(parts); self.mutations += 1
            return 201, b'', {}
        if method == 'GET':
            return (200, self.files[parts], {}) if parts in self.files else (404, b'', {})
        if method == 'PUT':
            if headers and headers.get('If-None-Match') == '*' and parts in self.files: return 412, b'', {}
            self.files[parts] = data; self.mutations += 1
            return 201, b'', {}
        raise AssertionError('Unexpected method')
    def publish_state(self, data):
        self.files[('state', 'current.json')] = data; self.mutations += 1


class SpeedLabTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.directory = self.root / 'separate-bench'
        self.source = dict(nextcloud=dict(url='https://cloud.example.invalid', username='worker-test', mount='Existing-Test'),
                           worker=dict(database=str(self.root / 'model-lab' / 'worker.sqlite3')), safety=dict(test_only=True, allow_writes=False))
        self.original = dict(worker_uid='worker-test')
        self.phone = dict(proposed_phone={'a'*32: 'phone-test'})
        self.dav = MemoryDav()
    def tearDown(self): self.temp.cleanup()
    def prepare(self):
        with patch.object(lab.cloud, 'load_plan', return_value=(None, self.original, self.phone, self.source)), \
             patch.object(lab, 'client_for', return_value=type('Client', (), dict(dav=self.dav))()), \
             patch.object(lab, 'share') as share:
            result = lab.prepare(self.directory, self.root / 'source', False)
            share.assert_called_once_with(self.dav, 'phone-test')
            return result
    def test_prepare_is_new_namespace_and_idempotent_without_live_mutation(self):
        original = copy.deepcopy(self.source)
        first = self.prepare(); writes = self.dav.mutations
        second = self.prepare()
        self.assertEqual(first, second); self.assertEqual(writes, self.dav.mutations)
        self.assertEqual(self.source, original)
        manifest = json.loads(self.dav.files[('benchmark.json',)])
        self.assertTrue(manifest['test_only']); self.assertEqual(len(manifest['devices']), 2)
        self.assertEqual(set(self.dav.folders), {(), ('state',), ('inbox',), ('receipts',)} | {(a,d) for a in ('inbox','receipts') for d in manifest['devices']})
        with sqlite3.connect((self.directory / 'benchmark.sqlite3').as_uri()+'?mode=ro', uri=True) as db:
            self.assertEqual(domain.objects(db, 'metadata')[0]['benchmark_lab'], manifest['lab'])
            self.assertEqual(engine.state(db)['data']['entries'], [])
    def test_existing_unowned_cloud_folder_is_not_adopted(self):
        self.dav.folders.add(())
        with self.assertRaises(lab.LabError): self.prepare()
        self.assertFalse(self.dav.files)
    def test_live_database_and_mount_are_refused(self):
        self.prepare()
        plan = json.loads((self.directory / 'run.json').read_text())
        changed = copy.deepcopy(plan); changed['config']['nextcloud']['mount'] = self.source['nextcloud']['mount']
        with self.assertRaises(lab.LabError): lab.validate_plan(changed, self.directory, self.source)
        changed = copy.deepcopy(plan); changed['config']['worker']['database'] = self.source['worker']['database']
        with self.assertRaises(lab.LabError): lab.validate_plan(changed, self.directory, self.source)
    def test_seed_refuses_foreign_existing_database(self):
        path = self.root / 'existing.sqlite3'
        with engine.sqlite_db(path) as db:
            db.execute('UPDATE metadata SET state_version=1'); db.commit()
        with self.assertRaises(lab.LabError): lab.seed(path, dict(lab='a'*32, unit='b'*32, devices=['c'*32,'d'*32], phone_uid='test'))
    def test_control_is_bounded_and_cannot_change_other_lab_or_operations(self):
        value = dict(schema=1, lab='a'*32, run='b'*32, poll_ms=500, action='run', heartbeat=0)
        self.assertEqual(lab.validate_control(value, 'a'*32), value)
        for key, replacement in [('poll_ms', 0), ('poll_ms', .5), ('poll_ms', True), ('heartbeat', -1), ('action', 'sql'), ('lab', 'c'*32)]:
            with self.assertRaises(lab.LabError): lab.validate_control(dict(value, **{key:replacement}), 'a'*32)
        with self.assertRaises(lab.LabError): lab.validate_control(dict(value, operation={}), 'a'*32)

    def test_fast_poll_expires_without_new_heartbeat_and_report_restores_default(self):
        state = lab.PollControl()
        value = dict(schema=1, lab='a'*32, run='b'*32, poll_ms=500, action='run', heartbeat=0)
        self.assertEqual(state.poll(0), 3000)
        self.assertTrue(state.update(value, 10))
        self.assertEqual(state.poll(99), 500)
        self.assertFalse(state.update(value, 99))  # rereading the same file is not liveness
        self.assertEqual(state.poll(100), 3000)
        state.update(dict(value, heartbeat=1), 101)
        self.assertEqual(state.poll(102), 500)
        state.update(dict(value, heartbeat=2, action='report'), 103)
        self.assertEqual(state.poll(103), 3000)
        self.assertTrue(state.update(dict(value, run='c'*32, poll_ms=1000), 104))
        self.assertEqual(state.poll(105), 1000)

    def test_real_run_reports_failed_dav_stage_without_repeating_cycle(self):
        self.prepare()
        diagnostic = lab.Diagnostics()
        def read_state():
            self.dav._req('GET', ('state', 'current.json'))
            raise SyncError('Snapshot-Konflikt bei gleicher Version')
        self.dav.read_state = read_state
        def cycle(db, transport, clock):
            transport.read_state()
        with patch.object(lab.cloud, 'load_plan', return_value=(None, self.original, self.phone, self.source)), \
             patch.object(lab, 'client_for', return_value=type('Client', (), dict(dav=self.dav))()), \
             patch.object(lab.service, 'preflight'), \
             patch.object(lab.processor, 'run_once', side_effect=cycle) as run_once:
            with self.assertRaises(SyncError): lab.run(self.directory, False, 1, diagnostic)
        run_once.assert_called_once()
        self.assertEqual(diagnostic.failure['stage'], 'read_state')
        self.assertEqual(diagnostic.failure['reason'], 'snapshot-same-version-conflict')
        self.assertEqual(diagnostic.failure['last_http']['resource'], 'snapshot')
        self.assertEqual(diagnostic.failure['last_http']['status'], 200)


if __name__ == '__main__': unittest.main()
