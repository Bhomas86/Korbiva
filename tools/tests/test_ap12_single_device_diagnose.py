import json
import os
from pathlib import Path
import subprocess
import unittest

from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_diagnose as diagnostic
from tools.tests import test_ap12_single_device_provision as fixtures


class DiagnosticTests(unittest.TestCase):
    setUp = fixtures.ProvisionTests.setUp
    save_manifest = fixtures.ProvisionTests.save_manifest
    advanced = fixtures.ProvisionTests.advanced
    run_prepare = fixtures.ProvisionTests.run_prepare
    url = staticmethod(fixtures.ProvisionTests.url)
    ready = fixtures.ProvisionTests.ready
    remote_check = fixtures.ProvisionTests.remote_check

    def interrupted(self):
        self.ready()
        folder=self.output/'provision';folder.mkdir(mode=0o700)
        self.prior={'phase':'calling-native','binding':'old-failed-code-binding'}
        prep.write_private(folder/'run.json',prep.json_bytes(self.prior))

    def invoke(self,native):
        return diagnostic.diagnose(self.output,factory=lambda cfg:self.client,native=native,remote_check=self.remote_check)

    def test_diagnosis_accepts_interrupted_code_binding_without_rewriting_or_running_it(self):
        self.interrupted(); before=(self.output/'provision/run.json').read_bytes(); db=self.database.read_bytes()
        def inspect(payload):
            self.assertFalse(payload['apply']);self.assertEqual({},payload['completed_ids'])
            return {'passed':True,'cloud_writes':0,'new_targets':{'inbox':{'exists':True,'empty':True}},
                    'private_admin_missing_paths':['private-device-path'], 'admin_directories_missing_read':1}
        result=self.invoke(inspect)
        self.assertEqual(before,(self.output/'provision/run.json').read_bytes())
        self.assertEqual(db,self.database.read_bytes())
        self.assertNotIn('private_admin_missing_paths',result)
        private=json.loads((self.output/'provision-inspection/run.json').read_text())
        self.assertEqual(['private-device-path'],private['result']['private_admin_missing_paths'])
        self.assertEqual('calling-native',result['prior_provision_phase'])
        self.assertFalse(result['app_write_ready'])

    def test_native_type_error_fields_are_kept_without_replacing_original_failed_record(self):
        self.interrupted()
        detail={'passed':False,'cloud_writes':0,'failed_stage':'inspect-parent-permissions',
                'error_class':'TypeError','call_functions':['OCA\\Example::method'],
                'expected_type':'int','actual_type':'string','partial_new_targets':{}}
        result=self.invoke(lambda payload:detail)
        self.assertFalse(result['passed']);self.assertEqual('TypeError',result['error_class'])
        self.assertEqual(self.prior,json.loads((self.output/'provision/run.json').read_text()))

    def test_changed_db_blocks_native_before_credential_access(self):
        self.interrupted()
        import sqlite3
        with sqlite3.connect(self.database) as db:db.execute('UPDATE metadata SET state_version=99')
        with self.assertRaisesRegex(prep.PreparationError,'database-changed-after-single-preparation'):
            self.invoke(lambda payload:self.fail('native must not run'))

    def test_inspection_adapter_routes_into_read_only_body_not_provisioning(self):
        source=diagnostic.native_source()
        self.assertNotIn('return korbivaProvision($input, $api);',source)
        self.assertIn('inspect-admin-directory-read',source)
        self.assertNotIn("$api['mkdir'](",diagnostic.INSPECTION)
        self.assertNotIn("$api['set_rules'](",diagnostic.INSPECTION)
        self.assertNotIn('$error->getMessage()',diagnostic.WRAPPER.split("if ($error instanceof TypeError")[0])


@unittest.skipUnless(os.environ.get('KORBIVA_TEST_PHP'),'Explicit local PHP runtime required')
class PHPDiagnosticTests(unittest.TestCase):
    def php(self,source,payload=None):
        result=subprocess.run([os.environ['KORBIVA_TEST_PHP'],'-n','-r',source],
                              input=json.dumps(payload or {}).encode(),capture_output=True)
        self.assertIn(result.returncode,(0,2),result.stdout+result.stderr)
        return json.loads(result.stdout)

    def test_combined_inspection_source_has_valid_php_syntax(self):
        checked=subprocess.run([os.environ['KORBIVA_TEST_PHP'],'-n','-l'],
                               input=('<?php '+diagnostic.native_source()).encode(),capture_output=True)
        self.assertEqual(0,checked.returncode,checked.stdout+checked.stderr)

    def test_actual_php_type_error_does_not_leak_message_paths_or_arguments(self):
        payload={'expected_projection':{}}
        source='''function korbivaRequire($ok,$code){};
function onlyArray(array $x) {};
function korbivaNative($input) {
 $GLOBALS['korbiva_stage']='read-folder-memberships';
 onlyArray('private-user-name');
}
'''+diagnostic.WRAPPER
        result=self.php(source,payload)
        self.assertEqual('TypeError',result['error_class']);self.assertEqual('array',result['expected_type'])
        self.assertEqual('string',result['actual_type']);self.assertNotIn('private-user-name',json.dumps(result))
        self.assertIn('onlyArray',result['call_functions'])

    def test_actual_read_inspection_finds_preexisting_partial_folder_and_missing_admin_read(self):
        root=Path(__file__).resolve().parents[2]
        core=(root/'tools/nextcloud_single_device_core.php').read_text().replace('<?php','',1)
        fake='''
function korbivaNative($input) {
 $api=[
  'read_snapshot'=>fn()=>json_encode((object)['state_version'=>47]),
  'exists'=>fn($p)=>$p==='inbox/'.str_repeat('e',32),
  'is_dir'=>fn($p)=>true,
  'children'=>fn($p)=>$p==='' ? ['inbox','receipts'] : [],
  'id'=>fn($p)=>101,
  'rules_digest'=>fn($exclude)=>'synthetic-unchanged-acls',
  'permissions'=>fn($u,$p)=>$p==='receipts'?0:1,
  'mkdir'=>function($p){throw new RuntimeException('MUST-NOT-WRITE');},
  'set_rules'=>function($p){throw new RuntimeException('MUST-NOT-WRITE');}
 ];
'''+diagnostic.INSPECTION+'}\n'
        result=self.php(core+fake+diagnostic.WRAPPER,
                        dict(expected_projection={'state_version':47},device='e'*32,admin='synthetic-admin',users=['synthetic-admin']))
        self.assertTrue(result['passed']);self.assertTrue(result['new_targets']['inbox']['exists'])
        self.assertFalse(result['new_targets']['receipts']['exists'])
        self.assertEqual(3,result['admin_directories_checked']);self.assertEqual(1,result['admin_directories_missing_read'])
        self.assertFalse(result['admin_all_directories_readable']);self.assertEqual(0,result['cloud_writes'])


if __name__=='__main__':unittest.main()
