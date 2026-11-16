import contextlib
import fcntl
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from tools import ap12_single_device as single
from tools import ap11_lab_prepare as prep
from tools.tests import test_ap11_lab_prepare as fixtures
from worker import domain, engine


class SingleDeviceTests(unittest.TestCase):
    setUp = fixtures.PreparationTests.setUp
    save_manifest = fixtures.PreparationTests.save_manifest

    def advanced(self):
        self.new = 'e' * 32
        self.uid = 'synthetic-user-a'
        with contextlib.closing(engine.sqlite_db(self.database)) as db:
            old = dict(db.execute('SELECT device_id,uid FROM device_owners'))
            domain.configure_owners(db, dict(old, **{'a' * 32: self.uid, 'b' * 32: 'synthetic-user-b'}))
            self.before = prep.database_manifest(db)
            self.owners = dict(db.execute('SELECT device_id,uid FROM device_owners'))
        self.saved_manifest = (self.lab / 'run.json').read_bytes()

    def run_prepare(self, **changes):
        args = dict(lab_path=self.lab, service_config=self.service, output=self.output,
                    device=self.new, uid=self.uid, expected_version=self.before['state_version'], expected_owners=4)
        args.update(changes)
        return single.prepare(**args)

    def test_additive_single_device_rehearsal_keeps_four_bindings_data_journal_and_ack(self):
        self.advanced()
        result = self.run_prepare()
        self.assertTrue(result['passed']); self.assertEqual(0, result['cloud_requests'])
        self.assertFalse(result['app_write_ready']); self.assertFalse(result['deployment_performed'])
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(self.before, prep.database_manifest(db))
            self.assertEqual(self.owners, dict(db.execute('SELECT device_id,uid FROM device_owners')))
        with contextlib.closing(sqlite3.connect(self.output / 'backup.sqlite3')) as db:
            self.assertEqual(self.before, prep.database_manifest(db))
        with contextlib.closing(sqlite3.connect(self.output / 'rehearsal.sqlite3')) as db:
            after = prep.database_manifest(db)
            self.assertEqual(dict(self.owners, **{self.new: self.uid}), dict(db.execute('SELECT device_id,uid FROM device_owners')))
            self.assertEqual(self.before['processed_sequences'], after['processed_sequences'])
            self.assertEqual(self.before['operation_count'], after['operation_count'])
            self.assertEqual(self.before['dataset_id'], after['dataset_id'])
            self.assertEqual(self.before['state_version'] + 1, after['state_version'])
        from worker.service import read_config
        cfg = read_config(self.output / 'worker.toml')
        self.assertEqual([self.new], cfg['worker']['devices'])
        self.assertEqual({self.new: self.uid}, cfg['worker']['device_owners'])
        self.assertFalse(cfg['safety']['allow_writes'])
        self.assertEqual(self.saved_manifest, (self.lab / 'run.json').read_bytes())
        for path in self.output.rglob('*'):
            self.assertEqual(0, path.stat().st_mode & 0o077)
        self.assertNotIn(self.uid, json.dumps(result))
        self.assertNotIn(self.new, json.dumps(result))

    def test_existing_device_or_new_account_are_rejected_before_backup(self):
        self.advanced()
        for changes, error in [({'device': 'a'*32}, 'new-device-must-be-unused'),
                               ({'uid': 'unknown-user'}, 'existing-phone-account-required')]:
            with self.assertRaisesRegex(prep.PreparationError, error): self.run_prepare(**changes)
            self.assertFalse(self.output.exists())

    def test_changed_version_owner_count_or_dataset_do_not_create_output(self):
        self.advanced()
        for changes in ({'expected_version': self.before['state_version'] - 1}, {'expected_owners': 2}):
            with self.assertRaisesRegex(prep.PreparationError, 'observed-baseline-changed'):
                self.run_prepare(**changes)
        self.manifest['dataset_id'] = '0' * 32; self.save_manifest()
        with self.assertRaisesRegex(prep.PreparationError, 'existing-dataset-mismatch'): self.run_prepare()
        self.assertFalse(self.output.exists())

    def test_busy_worker_lock_is_not_removed_or_bypassed(self):
        self.advanced()
        with Path(str(self.database) + '.worker-lock').open('rb') as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(prep.PreparationError, 'lab-or-client-running'): self.run_prepare()
        self.assertFalse(self.output.exists())

    def test_pending_client_and_changed_historical_owner_are_rejected(self):
        self.advanced()
        folder = self.lab / 'client'; folder.mkdir(mode=0o700)
        (folder / 'run.lock').touch(mode=0o600)
        prep.write_private(folder / 'run.json', prep.json_bytes({'pending': {'operation_id': 'c'*32}}))
        with self.assertRaisesRegex(prep.PreparationError, 'unresolved-client-operation'): self.run_prepare()
        (folder / 'run.json').write_text('{"pending": null}')
        self.manifest['config']['worker']['device_owners'][next(iter(self.owners))] = 'rebound'
        self.save_manifest()
        with self.assertRaisesRegex(prep.PreparationError, 'historical-owner-rebinding'): self.run_prepare()
        self.assertFalse(self.output.exists())

    def test_existing_output_never_overwritten_and_incomplete_copy_has_no_ready_marker(self):
        self.advanced()
        self.output.mkdir(mode=0o700)
        with self.assertRaisesRegex(prep.PreparationError, 'fresh-absolute-output-required'): self.run_prepare()
        self.output.rmdir()
        with patch.object(prep, 'rehearse', side_effect=RuntimeError('synthetic interrupted rehearsal')):
            with self.assertRaises(RuntimeError): self.run_prepare()
        self.assertFalse((self.output / 'READY.json').exists())
        self.assertTrue((self.output / 'backup.sqlite3').is_file())

    def test_same_service_and_lab_database_are_rejected(self):
        self.advanced()
        self.service.write_text('[nextcloud]\nurl="https://example.invalid"\nusername="synthetic-worker"\nmount="Old-Test"\n[worker]\ndatabase="' + str(self.database) + '"\n')
        with self.assertRaisesRegex(prep.PreparationError, 'service-and-lab-must-remain-separated'):
            self.run_prepare()
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
