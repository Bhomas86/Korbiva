import contextlib
import json
import sqlite3
from types import SimpleNamespace
import unittest

from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_cloud as cloud
from tools.tests import test_ap12_single_device as fixtures
from worker import engine


class SingleCloudTests(unittest.TestCase):
    setUp = fixtures.SingleDeviceTests.setUp
    save_manifest = fixtures.SingleDeviceTests.save_manifest
    advanced = fixtures.SingleDeviceTests.advanced
    run_prepare = fixtures.SingleDeviceTests.run_prepare

    def ready(self):
        self.advanced(); self.run_prepare()
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            self.snapshot = engine.state(db)
        self.visible = ['a'*32, 'b'*32]
        self.folders = {'inbox': False, 'receipts': False}
        self.requests = []
        def request(method, parts, body=None, headers=None, **kwargs):
            self.requests.append((method, parts))
            self.assertEqual('PROPFIND', method)
            self.assertEqual('0', headers['Depth'])
            if not self.folders[parts[0]]: return 404, b'', {}
            href = self.url(*parts)
            payload = ('<d:multistatus xmlns:d="DAV:"><d:response><d:href>' + href +
                       '</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop>'
                       '<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response></d:multistatus>').encode()
            return 207, payload, {}
        self.dav = SimpleNamespace(list_devices=lambda: list(self.visible), list_operations=lambda d: [],
                                   _url=self.url, _req=request)
        self.client = SimpleNamespace(uid=self.manifest['worker_uid'], dav=self.dav,
                                      snapshot=lambda: json.loads(json.dumps(self.snapshot)))

    @staticmethod
    def url(*parts): return 'https://example.invalid/remote.php/dav/files/worker/Fachtest-synthetic/' + '/'.join(parts)

    def check(self, factory=None):
        return cloud.check(self.output, factory=factory or (lambda selected: self.client), group_folder=lambda c: 7)

    def test_exact_snapshot_and_missing_new_folders_report_visibility_only_without_mutations(self):
        self.ready()
        before = self.database.read_bytes()
        result = self.check()
        self.assertTrue(result['passed']); self.assertFalse(result['new_folders_ready'])
        self.assertEqual(2, result['visible_inbox_devices']); self.assertEqual(7, result['verified_groupfolder_id'])
        self.assertFalse(result['phone_acl_verified']); self.assertFalse(result['app_write_ready'])
        self.assertEqual(0, result['cloud_writes']); self.assertEqual(before, self.database.read_bytes())
        self.assertEqual([('PROPFIND', ('inbox', self.new)), ('PROPFIND', ('receipts', self.new))], self.requests)
        saved = json.loads((self.output / 'cloud-check/run.json').read_text())
        self.assertTrue(saved['result']['passed']); self.assertTrue(saved['plan_binding'])
        self.assertNotIn(self.new, json.dumps(result)); self.assertNotIn(self.uid, json.dumps(result))

    def test_both_new_folders_can_exist_without_implying_acl_or_write_readiness(self):
        self.ready(); self.visible.append(self.new); self.folders = {'inbox': True, 'receipts': True}
        result = self.check()
        self.assertTrue(result['new_folders_ready']); self.assertFalse(result['phone_acl_verified'])
        self.assertFalse(result['negative_http_write_probes_performed']); self.assertFalse(result['app_write_ready'])

    def test_same_version_changed_data_and_worker_identity_mismatch_are_rejected(self):
        self.ready(); self.snapshot['data']['stores'][0]['name'] = 'synthetic-tamper'
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-snapshot-database-mismatch'): self.check()
        self.client.uid = 'different'
        with self.assertRaisesRegex(prep.PreparationError, 'worker-ocs-identity-mismatch'): self.check()
        self.assertFalse((self.output / 'cloud-check').exists())

    def test_unknown_inbox_or_pending_old_device_stops_without_deletion(self):
        self.ready(); self.visible.append('f'*32)
        with self.assertRaisesRegex(prep.PreparationError, 'unknown-visible-device-inbox'): self.check()
        self.visible.pop(); self.dav.list_operations = lambda d: ['pending'] if d == 'a'*32 else []
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-inbox-not-empty-do-not-reset'): self.check()
        self.assertFalse((self.output / 'cloud-check').exists())

    def test_changed_database_stops_before_reading_any_credential(self):
        self.ready()
        with sqlite3.connect(self.database) as db: db.execute('UPDATE metadata SET state_version=99')
        with self.assertRaisesRegex(prep.PreparationError, 'database-changed-after-single-preparation'):
            self.check(factory=lambda c: self.fail('credentials must not be accessed'))

    def test_tampered_backup_or_candidate_stops_before_credential_access(self):
        self.ready()
        config = self.output / 'worker.toml'
        config.write_text(config.read_text().replace('allow_writes = false', 'allow_writes = true'))
        with self.assertRaisesRegex(prep.PreparationError, 'single-phone-config-mismatch'): self.check()
        config.write_text(config.read_text().replace('allow_writes = true', 'allow_writes = false'))
        with (self.output / 'backup.sqlite3').open('ab') as f: f.write(b'tampered')
        with self.assertRaisesRegex(prep.PreparationError, 'single-backup-hash-mismatch'): self.check()

    def test_cloud_changed_during_read_check_is_not_saved(self):
        self.ready(); calls = []
        def changing():
            calls.append(True)
            result = json.loads(json.dumps(self.snapshot))
            if len(calls) > 1: result['state_version'] += 1
            return result
        self.client.snapshot = changing
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-changed-during-single-check'): self.check()
        self.assertFalse((self.output / 'cloud-check').exists())

    def test_forbidden_folder_access_is_not_treated_as_missing_or_acl_pass(self):
        self.ready(); self.dav._req = lambda *a, **k: (403, b'private', {})
        with self.assertRaisesRegex(prep.PreparationError, 'new-phone-folder-read-not-confirmed'): self.check()
        self.assertFalse((self.output / 'cloud-check').exists())

    def test_inconsistent_listing_or_wrong_folder_href_fails(self):
        self.ready(); self.folders['inbox'] = True
        with self.assertRaisesRegex(prep.PreparationError, 'new-inbox-listing-inconsistent'): self.check()
        self.visible.append(self.new)
        original = self.dav._req
        def wrong(*args, **kwargs):
            status, body, headers = original(*args, **kwargs)
            return status, body.replace(self.new.encode(), b'f'*32), headers
        self.dav._req = wrong
        with self.assertRaisesRegex(prep.PreparationError, 'new-phone-folder-response-mismatch'): self.check()


if __name__ == '__main__': unittest.main()
