import json
import os
from pathlib import Path
import subprocess
import unittest

from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_provision as provision
from tools import nextcloud_t09 as t09
from tools.tests import test_ap12_single_device_cloud as fixtures


class ProvisionTests(unittest.TestCase):
    setUp = fixtures.SingleCloudTests.setUp
    save_manifest = fixtures.SingleCloudTests.save_manifest
    advanced = fixtures.SingleCloudTests.advanced
    run_prepare = fixtures.SingleCloudTests.run_prepare
    url = staticmethod(fixtures.SingleCloudTests.url)

    def ready(self):
        fixtures.SingleCloudTests.ready(self)
        fixtures.SingleCloudTests.check(self)
        self.native_calls = []; self.acl_commands = []; self.remote_calls = []

    def remote_check(self, client, plan, baseline, folder):
        self.remote_calls.append(True)
        self.assertEqual(7, folder)
        prep.require(client.snapshot() == baseline, 'cloud-snapshot-database-mismatch')
        prep.require(set(client.dav.list_devices()) <= set(plan['existing_owners']) | set(plan['proposed_phone']),
                     'unknown-visible-device-inbox')
        prep.require(all(not client.dav.list_operations(d) for d in client.dav.list_devices()), 'pending')

    def native(self, payload):
        self.native_calls.append(payload)
        self.assertEqual(self.new, payload['device'])
        self.assertEqual(self.uid, payload['owner'])
        self.assertEqual(7, payload['folder_id'])
        if not payload['apply']: return dict(passed=True, action='preview')
        self.folders = {'inbox': True, 'receipts': True}
        if self.new not in self.visible: self.visible.append(self.new)
        return dict(passed=True, directory_ids=dict(inbox=101, receipts=102), parent_acl_changes=0)

    def acl_runner(self, command, **kwargs):
        self.acl_commands.append(command)
        self.assertEqual('--test', command[-1])
        uid = command[command.index('--user')+1]; path = command[-2]
        worker = self.manifest['worker_uid']
        if path.endswith('/'+self.new):
            mask = (5 if path.startswith('inbox/') else 1) if uid == self.uid else (
                   (9 if path.startswith('inbox/') else 5) if uid == worker else 0)
        else:
            mask = 7 if uid == worker and path == 'state' else 3 if uid == worker and path == 'state/current.json' else 1
        raw = ', '.join(('+' if mask & bit else '-') + name for name, bit in t09.BITS.items()).encode()
        return subprocess.CompletedProcess(command, 0, raw, b'')

    def invoke(self, apply=False, native=None, runner=None):
        return provision.run(self.output, apply=apply, factory=lambda c: self.client,
                             native=native or self.native, remote_check=self.remote_check,
                             checker=lambda orig,plan,folder:provision.effective_checks(orig,plan,folder,runner or self.acl_runner))

    def test_preview_checks_original_plan_and_never_invokes_apply_or_acl_writes(self):
        self.ready(); before=self.database.read_bytes()
        result = self.invoke()
        self.assertTrue(result['passed']); self.assertEqual(0, result['cloud_writes'])
        self.assertFalse(self.native_calls[0]['apply']); self.assertFalse(self.acl_commands)
        self.assertEqual(before, self.database.read_bytes())
        self.assertFalse((self.output / 'provision/run.json').exists())

    def test_provision_records_native_success_then_separate_effective_acl_checks_without_db_changes(self):
        self.ready(); before=self.database.read_bytes()
        result = self.invoke(True)
        self.assertTrue(result['passed']); self.assertTrue(result['phone_acl_verified'])
        self.assertEqual(16, result['checked_resources']) # 3 accounts: 5 common * 2 + 2 * 3
        self.assertFalse(result['deployment_performed']); self.assertFalse(result['app_write_ready'])
        self.assertFalse(result['negative_http_write_probes_performed'])
        saved=json.loads((self.output/'provision/run.json').read_text())
        self.assertEqual('verified', saved['phase']); self.assertEqual(101, saved['native']['directory_ids']['inbox'])
        self.assertEqual(before,self.database.read_bytes()); self.assertEqual(2,len(self.remote_calls))
        self.assertNotIn(self.new,json.dumps(result)); self.assertNotIn(self.uid,json.dumps(result))

    def test_native_failure_is_durable_and_repeat_apply_is_blocked_before_credential_access(self):
        self.ready()
        def crash(payload): raise RuntimeError('synthetic crash during native mkdir')
        with self.assertRaises(RuntimeError): self.invoke(True,native=crash)
        saved=json.loads((self.output/'provision/run.json').read_text())
        self.assertEqual('calling-native',saved['phase'])
        with self.assertRaisesRegex(prep.PreparationError,'incomplete-provisioning-requires-inspection'):
            self.invoke(True,native=lambda p:self.fail('must not retry incomplete write'))

    def test_successful_repeat_has_bound_directory_ids_and_never_reassigns_identity(self):
        self.ready(); self.invoke(True); result=self.invoke(True)
        self.assertTrue(result['passed']); self.assertEqual({'inbox':101,'receipts':102},self.native_calls[-1]['completed_ids'])

    def test_foreign_write_or_own_receipt_delete_fails_metadata_acceptance(self):
        self.ready()
        def unsafe(command,**kwargs):
            response=self.acl_runner(command,**kwargs)
            if command[-2]=='receipts/'+self.new and command[command.index('--user')+1]==self.uid:
                response.stdout=response.stdout.replace(b'-delete',b'+delete')
            return response
        result=self.invoke(True,runner=unsafe)
        self.assertFalse(result['passed']); self.assertFalse(result['phone_acl_verified'])
        self.assertEqual('new_receipts',result['checks'][0]['target'])
        self.assertEqual('provisioned',json.loads((self.output/'provision/run.json').read_text())['phase'])

    def test_cloud_changed_after_native_changes_never_produces_verified_record(self):
        self.ready()
        original=self.native
        def changed(payload):
            result=original(payload); self.snapshot['state_version']+=1; return result
        with self.assertRaisesRegex(prep.PreparationError,'cloud-snapshot-database-mismatch'):
            self.invoke(True,native=changed)
        self.assertEqual('provisioned',json.loads((self.output/'provision/run.json').read_text())['phase'])

    def test_missing_bound_cloud_report_and_changed_report_binding_block_every_native_call(self):
        self.ready(); path=self.output/'cloud-check/run.json'; saved=json.loads(path.read_text())
        saved['plan_binding']='tampered'; path.write_text(json.dumps(saved))
        with self.assertRaisesRegex(prep.PreparationError,'bound-successful-cloud-report-required'):self.invoke(True)
        self.assertFalse(self.native_calls)

    def test_native_request_carries_private_payload_on_stdin_not_in_source_arguments(self):
        captured=[]
        def runner(command,**kwargs):
            captured.append((command,kwargs))
            self.assertEqual(['sudo','-n','-u','www-data','--','/usr/bin/php','-r'],command[:7])
            self.assertNotIn('private-payload-marker',command[-1])
            self.assertIn(b'private-payload-marker',kwargs['input'])
            return subprocess.CompletedProcess(command,0,b'{"passed":true}',b'')
        self.assertTrue(provision.native_call({'uid':'private-payload-marker'},runner)['passed'])
        self.assertEqual(1,len(captured))

    def test_native_private_error_output_is_not_forwarded(self):
        def runner(*args,**kwargs):return subprocess.CompletedProcess(args,1,b'private-path-or-name',b'private-password')
        with self.assertRaisesRegex(prep.PreparationError,'native-response-not-json'):
            provision.native_call({},runner)


@unittest.skipUnless(os.environ.get('KORBIVA_TEST_PHP'), 'Explicit local PHP runtime required')
class NativePHPTests(unittest.TestCase):
    def test_actual_php_core_ten_cases(self):
        root=Path(__file__).resolve().parents[2]
        result=subprocess.run([os.environ['KORBIVA_TEST_PHP'],'-n',str(root/'tools/tests/php/single_device_core_test.php'),
                              str(root/'tools/nextcloud_single_device_core.php')],capture_output=True,check=True)
        self.assertEqual({'passed':True,'tests':10},json.loads(result.stdout))

    def test_combined_native_adapter_is_valid_php(self):
        def runner(command,**kwargs):
            checked=subprocess.run([os.environ['KORBIVA_TEST_PHP'],'-n','-l'],
                                   input=('<?php '+command[-1]).encode(),capture_output=True)
            self.assertEqual(0,checked.returncode,checked.stdout+checked.stderr)
            return subprocess.CompletedProcess(command,0,b'{"passed":true}',b'')
        provision.native_call({},runner)


if __name__=='__main__':unittest.main()
