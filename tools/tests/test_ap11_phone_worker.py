import contextlib
import json
import sqlite3
import unittest

from tools import ap11_phone_worker as start
from tools import ap11_lab_prepare as prep
from tools.tests import test_ap11_phone_acl as aclfixtures
from worker import domain, engine, processor, service


class PhoneWorkerTests(unittest.TestCase):
    setUp = aclfixtures.PhoneACLTests.setUp
    save_manifest = aclfixtures.PhoneACLTests.save_manifest
    cloud_client = aclfixtures.PhoneACLTests.cloud_client
    phone_fixture = aclfixtures.PhoneACLTests.phone_fixture
    setup_plan = aclfixtures.PhoneACLTests.setup_plan
    runner = aclfixtures.PhoneACLTests.runner
    run_check = aclfixtures.PhoneACLTests.run_check

    def ready(self):
        self.setup_plan(); self.run_check()
        raw = self.client.snapshot()
        self.remote = json.loads(json.dumps(raw)); self.remote['generated_at'] = '2026-11-15T00:00:00Z'
        self.client.dav.read_state = lambda: self.remote
        self.client.dav.verify_folder = lambda *parts: True

    def launch(self, execute):
        return start.run(self.output, True, factory=lambda selected: self.client,
                         runner=self.runner, folder=lambda client: 7, execute=execute)

    def test_preview_is_local_only_and_no_activation_record_or_database_change(self):
        self.ready()
        before = self.database.read_bytes()
        result = start.preview(self.output)
        self.assertEqual('first-activation', result['action'])
        self.assertFalse(result['deployment_performed'])
        self.assertEqual(0, result['cloud_requests'])
        self.assertFalse((self.output / 'activation').exists())
        self.assertEqual(before, self.database.read_bytes())

    def test_write_flag_and_bound_acl_report_are_required(self):
        self.ready()
        with self.assertRaisesRegex(prep.PreparationError, 'explicit-enable-writes-required'):
            start.run(self.output)
        path = self.output / 'acl-check/run.json'
        record = json.loads(path.read_text()); record['result']['passed'] = False
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(prep.PreparationError, 'passed-bound-phone-acl-report-required'):
            start.preview(self.output)

    def test_activation_keeps_durable_original_plan_and_uses_real_service_and_same_database(self):
        self.ready()
        before = (self.lab / 'run.json').read_bytes()
        owner_before = dict(self.manifest['config']['worker']['device_owners'])
        calls = []
        def execute(cfg, mode, **kwargs):
            self.assertEqual(str(self.database), cfg['worker']['database'])
            self.assertTrue(cfg['safety']['allow_writes']); self.assertEqual('run', mode)
            self.assertTrue((self.output / 'activation/run.json').exists())
            self.client.dav.publish_state = lambda raw: setattr(self, 'remote', json.loads(raw))
            self.client.dav.publish_receipt = lambda *args: self.fail('no pending operations')
            # Run the actual service loop for one successful cycle, including locks,
            # configure_owners and verified projection publication.
            callback = kwargs['on_cycle']
            def once(result):
                callback(result); calls.append(result); service.STOP.set()
            return service.execute(cfg, mode, **dict(kwargs, on_cycle=once))
        result = self.launch(execute)
        self.assertEqual('run', result['mode'])
        self.assertEqual(1, len(calls))
        self.assertEqual(before, (self.lab / 'run.json').read_bytes())
        self.assertFalse(json.loads((self.output / 'candidate-config.json').read_text())['safety']['allow_writes'])
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            owners = dict(db.execute('SELECT device_id,uid FROM device_owners'))
            self.assertEqual(4, len(owners))
            self.assertTrue(all(owners[k] == v for k, v in owner_before.items()))
        self.assertEqual('resume', start.preview(self.output)['action'])
        # Resuming after activation must not bump the version or regenerate IDs.
        version = self.remote['state_version']
        self.launch(execute)
        self.assertEqual(version, self.remote['state_version'])

    def test_durable_start_record_recovers_crash_before_commit(self):
        self.ready()
        def interrupted(*args, **kwargs):
            raise RuntimeError('synthetic crash before commit')
        with self.assertRaises(RuntimeError):
            self.launch(interrupted)
        result = start.preview(self.output)
        self.assertEqual('resume', result['action'])
        self.assertEqual(self.remote['state_version'], result['current_state_version'])

    def test_resume_after_binding_commit_before_snapshot_publication_keeps_version_and_ids(self):
        self.ready()
        def crash_after_commit(cfg, *args, **kwargs):
            db = engine.sqlite_db(cfg['worker']['database'])
            try:
                domain.configure_owners(db, cfg['worker']['device_owners'])
            finally:
                db.close()
            raise RuntimeError('synthetic crash after commit before publication')
        with self.assertRaises(RuntimeError):
            self.launch(crash_after_commit)
        version = start.preview(self.output)['current_state_version']
        self.assertEqual(self.remote['state_version'] + 1, version)
        def finish(cfg, mode, **kwargs):
            self.client.dav.publish_state = lambda raw: setattr(self, 'remote', json.loads(raw))
            callback = kwargs['on_cycle']
            def once(result):
                callback(result); service.STOP.set()
            return service.execute(cfg, mode, **dict(kwargs, on_cycle=once))
        self.launch(finish)
        self.assertEqual(version, self.remote['state_version'])

    def test_server_ahead_or_changed_dataset_stops_before_service_execute(self):
        self.ready()
        self.remote['state_version'] += 1
        with self.assertRaises(processor.SyncError):
            self.launch(lambda *args, **kwargs: self.fail('must not execute'))
        self.assertFalse((self.output / 'activation/run.json').exists())

    def test_changed_original_journal_is_rejected_on_resume(self):
        self.ready()
        with self.assertRaises(RuntimeError):
            self.launch(lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError('interrupted')))
        with sqlite3.connect(self.database) as db:
            db.execute("UPDATE operations SET payload_sha='tampered'")
        with self.assertRaisesRegex(prep.PreparationError, 'original-journal-changed'):
            start.preview(self.output)


if __name__ == '__main__':
    unittest.main()
