import contextlib
import fcntl
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import uuid
from unittest.mock import patch

from tools import ap11_lab_prepare as prep
from worker import domain, engine


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.lab = self.root / 'lab'; self.lab.mkdir(mode=0o700)
        self.database = self.lab / 'worker.sqlite3'
        identity = uuid.UUID(int=123)
        devices = [uuid.uuid5(identity, 'device-' + role).hex for role in ('A', 'B')]
        owners = dict(zip(devices, ('synthetic-user-a', 'synthetic-user-b')))
        db = engine.sqlite_db(self.database)
        domain.configure_owners(db, owners)
        sequence = {d: 0 for d in devices}
        def send(kind, actor=0, **fields):
            device = devices[actor]; sequence[device] += 1
            op_id = uuid.uuid4().hex
            raw = engine.canonical(dict(schema_version=1, device_id=device,
                sequence=sequence[device], operation_id=op_id, client_created_at='2026-11-15T00:00:00Z',
                base_state_version=0, operation=dict(type=kind, **fields)))
            receipt, _ = engine.process(db, raw, device, sequence[device], op_id)
            self.assertEqual('applied', receipt['status'])
        unit, product, store, entry, trip = [uuid.UUID(int=i).hex for i in range(1, 6)]
        send('unit.create', id=unit, name='Liter', symbol='l', compatibility_key='volume', base_factor='1')
        send('product.create', id=product, name='Synthetic milk', unit_ids=[unit], default_unit_id=unit)
        send('store.create', actor=1, id=store, name='Synthetic test store')
        send('catalog.activate', expected_state_version=3)
        send('entry.add', entry_id=entry, product_id=product, list_scope='general', store_id=None,
             quantity='2', unit_id=unit)
        send('trip.start', trip_id=trip, store_id=store)
        send('trip.check_group', trip_id=trip, expected_revision=1, product_id=product, source_revisions={entry: 1})
        purchases = domain.objects(db, 'purchased_entries')
        send('trip.finish', trip_id=trip, expected_revision=2, open_source_revisions={},
             purchase_revisions={p['id']: p['revision'] for p in purchases})
        # Model the actual old server projection, without AP11 capabilities.
        marker = domain.objects(db, 'metadata')[0]
        for key in ('client_protocol', 'device_owners', 'capabilities'):
            marker.pop(key, None)
        domain.put(db, 'metadata', marker)
        dataset = domain.objects(db, 'metadata')[0]['id']
        db.close()
        self.manifest = dict(schema_version=1, code_hash=prep.LEGACY_CODE_HASH, id=identity.hex,
                             child='Fachtest-' + identity.hex[:12], layout='top-level', source_mount='Old-Test',
                             verified=True, started=True, dataset_id=dataset, worker_uid='synthetic-worker-uid',
                             config=dict(nextcloud=dict(url='https://example.invalid', username='synthetic-worker', mount='Fachtest-' + identity.hex[:12]),
                                         worker=dict(database=str(self.database), devices=devices, device_owners=owners, poll_seconds=5),
                                         safety=dict(test_only=True, allow_writes=True)))
        self.save_manifest()
        (self.lab / 'run.lock').touch(mode=0o600)
        Path(str(self.database) + '.worker-lock').touch(mode=0o600)
        self.service = self.root / 'service.toml'
        self.service.write_text('[nextcloud]\nurl="https://example.invalid"\nusername="synthetic-worker"\nmount="Old-Test"\n[worker]\ndatabase="' + str(self.root / 'old.sqlite3') + '"\n')
        self.output = self.root / 'prepared'

    def save_manifest(self):
        path = self.lab / 'run.json'
        path.write_text(json.dumps(self.manifest)); path.chmod(0o600)

    def read(self):
        return prep.prepare(self.lab, self.service)

    def prepare(self):
        return prep.prepare(self.lab, self.service, self.output)

    def cloud_client(self):
        from types import SimpleNamespace
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            snapshot = engine.state(db)
        return SimpleNamespace(uid=self.manifest['worker_uid'], snapshot=lambda: snapshot,
            dav=SimpleNamespace(list_devices=lambda: self.manifest['config']['worker']['devices'],
                                list_operations=lambda device: []))

    def test_cloud_check_requires_exact_snapshot_and_leaves_original_unchanged(self):
        client = self.cloud_client()
        original = (self.lab / 'run.json').read_bytes()
        result = prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)
        self.assertTrue(result['cloud_snapshot_matches'])
        self.assertEqual(0, result['cloud_inbox_operations'])
        self.assertFalse(result['app_write_ready'])
        self.assertEqual(original, (self.lab / 'run.json').read_bytes())
        self.assertFalse(self.output.exists())

    def test_same_version_but_altered_cloud_data_is_rejected(self):
        client = self.cloud_client(); snapshot = client.snapshot()
        snapshot['data']['stores'][0]['name'] = 'untrusted change'
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-snapshot-database-mismatch'):
            prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)

    def test_pending_cloud_operations_are_never_deleted_or_ignored(self):
        client = self.cloud_client(); client.dav.list_operations = lambda device: ['pending.json']
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-inbox-not-empty-do-not-reset'):
            prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)

    def test_worker_identity_and_device_set_must_match_before_snapshot_read(self):
        client = self.cloud_client(); client.uid = 'other-worker'
        with self.assertRaisesRegex(prep.PreparationError, 'worker-ocs-identity-mismatch'):
            prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)
        client.uid = self.manifest['worker_uid']; client.dav.list_devices = lambda: ['unknown-device']
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-device-folders-changed'):
            prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)

    def test_folder_mismatch_reports_missing_and_additional_valid_device_ids(self):
        client = self.cloud_client()
        expected = self.manifest['config']['worker']['devices']
        extra = 'f' * 32
        client.dav.list_devices = lambda: [expected[0], extra]
        with self.assertRaises(prep.PreparationError) as failure:
            prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)
        self.assertEqual([expected[1]], failure.exception.details['missing_expected_devices'])
        self.assertEqual([extra], failure.exception.details['additional_device_directories'])
        self.assertEqual(2, failure.exception.details['visible_device_count'])
        self.assertFalse(self.output.exists())

    def test_cli_folder_diagnostic_preserves_failure_and_never_prints_paths_or_credentials(self):
        client = self.cloud_client()
        extra = 'e' * 32
        client.dav.list_devices = lambda: self.manifest['config']['worker']['devices'] + [extra]
        output = io.StringIO()
        with patch('tools.model_lab_service_credential.source_path', return_value=Path('/private-secret-path')):
            with patch('tools.model_lab_service_credential.worker_client', return_value=client):
                with contextlib.redirect_stdout(output):
                    code = prep.main(['cloud-check', '--lab', str(self.lab), '--service-config', str(self.service)])
        result = json.loads(output.getvalue())
        self.assertEqual(2, code); self.assertFalse(result['passed'])
        self.assertEqual([], result['missing_expected_devices'])
        self.assertEqual([extra], result['additional_device_directories'])
        self.assertFalse(result['deployment_performed']); self.assertFalse(result['app_write_ready'])
        self.assertNotIn('/private-secret-path', output.getvalue())
        self.assertNotIn('example.invalid', output.getvalue())
        self.assertNotIn('synthetic-worker', output.getvalue())

    def phone_fixture(self):
        phones = {'e' * 32: 'synthetic-user-a', 'f' * 32: 'synthetic-new-user'}
        client = self.cloud_client()
        client.dav.list_devices = lambda: sorted(phones)
        client.dav.verify_folder = lambda *parts: True
        return phones, client

    def test_phone_plan_preserves_old_journal_ack_and_owners_but_configures_only_explicit_new_inboxes(self):
        phones, client = self.phone_fixture()
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            before = prep.database_manifest(db)
        original = (self.lab / 'run.json').read_bytes()
        report = prep.prepare(self.lab, self.service, self.output, lambda lab: client, phones)
        self.assertEqual('plan-phones', report['action'])
        self.assertTrue(report['cloud_snapshot_matches']); self.assertTrue(report['rehearsal_passed'])
        self.assertEqual(2, report['proposed_phones']); self.assertFalse(report['phone_acl_verified'])
        self.assertFalse(report['app_write_ready']); self.assertFalse(report['deployment_performed'])
        from worker.service import read_config
        candidate = read_config(self.output / 'worker.toml')
        self.assertEqual(sorted(phones), candidate['worker']['devices'])
        self.assertEqual(phones, candidate['worker']['device_owners'])
        self.assertEqual(str(self.database), candidate['worker']['database'])
        self.assertFalse(candidate['safety']['allow_writes'])
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(before, prep.database_manifest(db))
        with contextlib.closing(sqlite3.connect(self.output / 'rehearsal.sqlite3')) as copied:
            after = prep.database_manifest(copied)
            self.assertEqual(before['processed_sequences'], after['processed_sequences'])
            self.assertEqual(before['operation_count'], after['operation_count'])
            self.assertEqual(4, len(domain.objects(copied, 'metadata')[0]['device_owners']))
        self.assertEqual(original, (self.lab / 'run.json').read_bytes())

    def test_phone_plan_refuses_historical_device_reuse(self):
        phones, client = self.phone_fixture()
        old = self.manifest['config']['worker']['devices'][0]
        phones.pop('e' * 32); phones[old] = 'synthetic-user-a'
        with self.assertRaisesRegex(prep.PreparationError, 'phone-must-use-new-device-identity'):
            prep.prepare(self.lab, self.service, self.output, lambda lab: client, phones)
        self.assertFalse(self.output.exists())

    def test_phone_plan_requires_both_inbox_and_receipt_folders_before_creating_any_output(self):
        phones, client = self.phone_fixture()
        checked = []
        def folder(*parts):
            checked.append(parts)
            if parts[0] == 'receipts':
                raise prep.PreparationError('artificial-missing-receipt-folder')
        client.dav.verify_folder = folder
        with self.assertRaisesRegex(prep.PreparationError, 'artificial-missing-receipt-folder'):
            prep.prepare(self.lab, self.service, self.output, lambda lab: client, phones)
        self.assertEqual(['inbox', 'receipts'], [p[0] for p in checked])
        self.assertFalse(self.output.exists())

    def test_phone_plan_cli_keeps_proposed_ids_and_uids_in_private_files_not_public_report(self):
        phones, client = self.phone_fixture(); output = io.StringIO()
        args = ['plan-phones', '--lab', str(self.lab), '--service-config', str(self.service), '--backup-dir', str(self.output)]
        for device, uid in phones.items():
            args.extend(['--phone', uid + '=' + device])
        with patch('tools.model_lab_service_credential.source_path', return_value=Path('/private-credential')):
            with patch('tools.model_lab_service_credential.worker_client', return_value=client):
                with contextlib.redirect_stdout(output):
                    code = prep.main(args)
        self.assertEqual(0, code)
        for uid in phones.values():
            self.assertNotIn(uid, output.getvalue())
        for device in phones:
            self.assertNotIn(device, output.getvalue())

    def test_plain_cloud_check_never_accepts_new_inboxes_implicitly(self):
        phones, client = self.phone_fixture()
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-device-folders-changed'):
            prep.prepare(self.lab, self.service, cloud_factory=lambda lab: client)

    def test_inspect_does_not_discover_or_read_service_credential(self):
        with patch('tools.model_lab_service_credential.source_path', side_effect=AssertionError('must not discover')):
            with contextlib.redirect_stdout(io.StringIO()):
                code = prep.main(['inspect', '--lab', str(self.lab), '--service-config', str(self.service)])
        self.assertEqual(0, code)

    def test_inspection_opens_no_new_database_and_preserves_original_files(self):
        original = (self.lab / 'run.json').read_bytes()
        db = self.database.read_bytes()
        with patch.object(engine, 'sqlite_db', side_effect=AssertionError('inspection must not migrate')):
            report = self.read()
        self.assertTrue(report['passed']); self.assertFalse(report['app_write_ready'])
        self.assertFalse(self.output.exists())
        self.assertEqual(original, (self.lab / 'run.json').read_bytes())
        self.assertEqual(db, self.database.read_bytes())

    def test_verified_sqlite_backup_and_copy_rehearsal_preserve_dataset_ack_and_original_binding(self):
        original = (self.lab / 'run.json').read_bytes()
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            before = prep.database_manifest(db)
        report = self.prepare()
        self.assertTrue(report['backup_verified']); self.assertTrue(report['rehearsal_passed'])
        self.assertEqual(before['state_version'] + 1, report['rehearsal_version'])
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(before, prep.database_manifest(db))
        with contextlib.closing(sqlite3.connect(self.output / 'backup.sqlite3')) as db:
            self.assertEqual(before, prep.database_manifest(db))
        self.assertEqual(original, (self.lab / 'run.json').read_bytes())
        self.assertEqual(original, (self.output / 'run.json').read_bytes())
        candidate = json.loads((self.output / 'candidate-config.json').read_text())
        self.assertEqual(self.manifest['config']['worker'], candidate['worker'])
        self.assertFalse(candidate['safety']['allow_writes'])
        self.assertTrue(json.loads((self.output / 'READY.json').read_text())['complete'])
        self.assertEqual(0o700, self.output.stat().st_mode & 0o777)
        self.assertTrue(all(p.stat().st_mode & 0o077 == 0 for p in self.output.rglob('*') if p.is_file()))

    def test_unreviewed_hash_is_not_silently_rebound(self):
        self.manifest['code_hash'] = 'f' * 64; self.save_manifest()
        with self.assertRaisesRegex(prep.PreparationError, 'unreviewed-source-binding'):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_running_worker_blocks_preparation(self):
        with Path(str(self.database) + '.worker-lock').open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(prep.PreparationError, 'lab-or-client-running'):
                self.prepare()
        self.assertFalse(self.output.exists())

    def test_running_client_blocks_preparation(self):
        client = self.lab / 'client'; client.mkdir(mode=0o700)
        prep.write_private(client / 'run.json', b'{"pending": null}')
        (client / 'run.lock').touch(mode=0o600)
        with (client / 'run.lock').open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(prep.PreparationError, 'lab-or-client-running'):
                self.prepare()

    def test_pending_client_operation_is_preserved_and_blocks_preparation(self):
        client = self.lab / 'client'; client.mkdir(mode=0o700)
        prep.write_private(client / 'run.json', b'{"pending": {"sequence": 18}}')
        (client / 'run.lock').touch(mode=0o600)
        with self.assertRaisesRegex(prep.PreparationError, 'unresolved-client-operation'):
            self.prepare()
        self.assertEqual(18, json.loads((client / 'run.json').read_text())['pending']['sequence'])

    def test_dataset_mismatch_or_same_service_target_blocks_preparation(self):
        self.manifest['dataset_id'] = 'f' * 32; self.save_manifest()
        with self.assertRaisesRegex(prep.PreparationError, 'lab-dataset-mismatch'):
            self.prepare()
        self.service.write_text(self.service.read_text().replace('Old-Test', self.manifest['child']))
        with self.assertRaisesRegex(prep.PreparationError, 'service-and-lab-must-stay-separated'):
            self.prepare()

    def test_existing_destination_is_not_overwritten(self):
        self.output.mkdir(); (self.output / 'keep').write_text('preserve')
        with self.assertRaisesRegex(prep.PreparationError, 'backup-destination-already-exists'):
            self.prepare()
        self.assertEqual('preserve', (self.output / 'keep').read_text())

    def test_missing_db_is_not_recreated(self):
        self.database.unlink()
        with self.assertRaisesRegex(prep.PreparationError, 'existing-lab-database-required'):
            self.prepare()
        self.assertFalse(self.database.exists())

    def test_symlink_or_public_manifest_is_rejected(self):
        path = self.lab / 'run.json'; path.chmod(0o644)
        with self.assertRaisesRegex(prep.PreparationError, 'private-record-required'):
            self.prepare()
        path.chmod(0o600)
        link = self.root / 'linked'; link.symlink_to(self.lab, target_is_directory=True)
        with self.assertRaisesRegex(prep.PreparationError, 'lab-directory-symlink'):
            prep.prepare(link, self.service)

    def test_failed_rehearsal_has_no_ready_marker_and_cannot_modify_original(self):
        original = (self.lab / 'run.json').read_bytes()
        with patch.object(prep, 'rehearse', side_effect=prep.PreparationError('artificial-rehearsal-failure')):
            with self.assertRaisesRegex(prep.PreparationError, 'artificial-rehearsal-failure'):
                self.prepare()
        self.assertFalse((self.output / 'READY.json').exists())
        self.assertEqual(original, (self.lab / 'run.json').read_bytes())

    def test_cli_reports_no_private_paths_on_error_and_never_requests_credentials(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = prep.main(['prepare', '--lab', '/private-do-not-print'])
        self.assertEqual(2, result)
        self.assertNotIn('/private-do-not-print', output.getvalue())
        self.assertFalse(json.loads(output.getvalue())['app_write_ready'])

    def test_backup_includes_committed_wal_content(self):
        db = engine.sqlite_db(self.database)
        self.addCleanup(db.close)
        db.execute('PRAGMA wal_autocheckpoint=0')
        db.execute('UPDATE metadata SET state_version=27')
        self.assertTrue(Path(str(self.database) + '-wal').exists())
        self.prepare()
        with contextlib.closing(sqlite3.connect(self.output / 'backup.sqlite3')) as copied:
            self.assertEqual(27, prep.database_manifest(copied)['state_version'])


if __name__ == '__main__':
    unittest.main()
