import contextlib
import json
import sqlite3
import subprocess
import unittest

from tools import ap11_phone_acl as audit
from tools import ap11_lab_prepare as prep
from tools import nextcloud_acl_audit as policy
from tools.tests import test_ap11_lab_prepare as fixtures


class PhoneACLTests(unittest.TestCase):
    setUp = fixtures.PreparationTests.setUp
    save_manifest = fixtures.PreparationTests.save_manifest
    cloud_client = fixtures.PreparationTests.cloud_client
    phone_fixture = fixtures.PreparationTests.phone_fixture

    def setup_plan(self):
        phones, client = self.phone_fixture()
        prep.prepare(self.lab, self.service, self.output, lambda lab: client, phones)
        self.client = client
        self.roles = audit.load_plan(self.output)[4]
        self.commands = []

    def runner(self, command, **kwargs):
        self.commands.append(command)
        uid = command[command.index('--user') + 1]
        role = next((r for r, (_, u) in self.roles.items() if uid == u), 'worker')
        path = command[-2]
        label = {'/': 'lab_root', 'inbox': 'inbox', 'receipts': 'receipts', 'state': 'state', 'state/current.json': 'snapshot'}.get(path)
        if label is None:
            area, device = path.split('/')
            owner = next(r for r, (d, _) in self.roles.items() if device == d)
            label = area + '_' + owner
        wanted, hidden = policy.policy(role, label)
        actual = dict(read=wanted.get('read', False), write=wanted.get('update', False), create=wanted.get('create_files', False), delete=wanted.get('delete', False), share=wanted.get('share', False))
        if hidden:
            actual = dict.fromkeys(actual, False)
        raw = ', '.join(('+' if enabled else '-') + right for right, enabled in actual.items()).encode()
        return subprocess.CompletedProcess(command, 0, raw, b'')

    def run_check(self, runner=None):
        return audit.run(self.output, factory=lambda selected: self.client,
                         group_folder=lambda client: 7, runner=runner or self.runner)

    def test_readonly_effective_matrix_preserves_source_and_saves_private_bound_report(self):
        self.setup_plan()
        before = self.database.read_bytes()
        result = self.run_check()
        self.assertTrue(result['passed']); self.assertTrue(result['phone_acl_verified'])
        self.assertEqual(27, result['checked_resources']); self.assertEqual([], result['checks'])
        self.assertFalse(result['app_write_ready']); self.assertFalse(result['negative_http_write_probes_performed'])
        self.assertEqual(0, result['cloud_writes'])
        self.assertEqual(before, self.database.read_bytes())
        for command in self.commands:
            self.assertEqual(['sudo', '-n', '-u', 'www-data', '--', '/usr/bin/php', '/var/www/nextcloud/occ', 'groupfolders:permissions', '7', '--user'], command[:10])
            self.assertEqual('--test', command[-1])
        report = self.output / 'acl-check/run.json'
        self.assertEqual(0, report.stat().st_mode & 0o077)
        self.assertTrue(json.loads(report.read_text())['result']['passed'])
        self.assertEqual(27, len(json.loads(report.read_text())['result']['checks']))
        self.assertNotIn('synthetic', json.dumps(result))

    def test_foreign_create_permission_fails_without_changing_acl(self):
        self.setup_plan()
        def broad(command, **kwargs):
            value = self.runner(command, **kwargs)
            uid_b = self.roles['B'][1]
            if command[command.index('--user') + 1] == uid_b and command[-2] == 'inbox/' + self.roles['A'][0]:
                value.stdout = b'-read, -write, +create, -delete, -share'
            return value
        result = self.run_check(broad)
        self.assertFalse(result['passed']); self.assertFalse(result['phone_acl_verified'])
        failed = [c for c in result['checks'] if not c['passed']]
        self.assertEqual([('B', 'inbox_A')], [(c['account'], c['target']) for c in failed])
        self.assertTrue(all(command[-1] == '--test' for command in self.commands))

    def test_inherited_create_on_existing_snapshot_does_not_fail_file_acl(self):
        self.setup_plan()
        def inherited(command, **kwargs):
            value = self.runner(command, **kwargs)
            if command[-2] == 'state/current.json':
                value.stdout = value.stdout.replace(b'-create', b'+create')
            return value
        result = self.run_check(inherited)
        self.assertTrue(result['passed'])
        saved = json.loads((self.output / 'acl-check/run.json').read_text())
        for row in saved['result']['checks']:
            if row['target'] == 'snapshot':
                self.assertNotIn('create', row['expected_permissions'])
                self.assertIn('write', row['expected_permissions'])
                self.assertIn('delete', row['expected_permissions'])

    def test_phone_snapshot_write_and_state_folder_create_remain_forbidden(self):
        self.setup_plan()
        def unsafe(command, **kwargs):
            value = self.runner(command, **kwargs)
            uid = command[command.index('--user') + 1]
            if uid == self.roles['B'][1]:
                if command[-2] == 'state/current.json':
                    value.stdout = value.stdout.replace(b'-write', b'+write')
                elif command[-2] == 'state':
                    value.stdout = value.stdout.replace(b'-create', b'+create')
            return value
        result = self.run_check(unsafe)
        self.assertFalse(result['passed'])
        self.assertEqual({'snapshot', 'state'}, {c['target'] for c in result['checks']})

    def test_command_failure_is_safe_and_no_verified_report_is_written(self):
        self.setup_plan()
        def denied(command, **kwargs):
            return subprocess.CompletedProcess(command, 1, b'private content', b'private user path')
        with self.assertRaisesRegex(prep.PreparationError, 'effective-acl-read-failed-check-sudo-access'):
            self.run_check(denied)
        self.assertFalse((self.output / 'acl-check/run.json').exists())

    def test_database_change_after_preparation_blocks_credential_access(self):
        self.setup_plan()
        with sqlite3.connect(self.database) as db:
            db.execute('UPDATE metadata SET state_version=99')
        def unexpected(selected):
            self.fail('credentials must not be accessed after local state changed')
        with self.assertRaisesRegex(prep.PreparationError, 'database-changed-after-phone-plan'):
            audit.run(self.output, factory=unexpected)

    def test_modified_candidate_config_is_not_used(self):
        self.setup_plan()
        path = self.output / 'candidate-config.json'
        value = json.loads(path.read_text()); value['safety']['allow_writes'] = True
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(prep.PreparationError, 'phone-plan-config-mismatch'):
            self.run_check()

    def test_cloud_change_during_permission_check_blocks_verified_report(self):
        self.setup_plan()
        original = self.client.snapshot
        calls = []
        def snapshot():
            result = original(); calls.append(True)
            if len(calls) > 1:
                result['state_version'] += 1
            return result
        self.client.snapshot = snapshot
        with self.assertRaisesRegex(prep.PreparationError, 'cloud-changed-during-acl-check'):
            self.run_check()
        self.assertFalse((self.output / 'acl-check/run.json').exists())


if __name__ == '__main__':
    unittest.main()
