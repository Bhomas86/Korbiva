import json
import unittest

from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_cloud as cloud
from tools import ap12_single_device_provision as provision
from tools.tests import test_ap12_single_device_provision as fixtures


class BootstrapRecoveryTests(unittest.TestCase):
    setUp = fixtures.ProvisionTests.setUp
    save_manifest = fixtures.ProvisionTests.save_manifest
    advanced = fixtures.ProvisionTests.advanced
    run_prepare = fixtures.ProvisionTests.run_prepare
    url = staticmethod(fixtures.ProvisionTests.url)
    ready = fixtures.ProvisionTests.ready
    remote_check = fixtures.ProvisionTests.remote_check
    native = fixtures.ProvisionTests.native
    acl_runner = fixtures.ProvisionTests.acl_runner

    def interrupted(self):
        self.ready()
        _,_,plan,_=cloud.load_plan(self.output)
        self.old={'phase':'calling-native','binding':prep.digest(prep.json_bytes([plan,7,provision.FAILED_BOOTSTRAP_SOURCE_HASH]))}
        target=self.output/'provision';target.mkdir(mode=0o700)
        prep.write_private(target/'run.json',prep.json_bytes(self.old))

    def proof(self,payload):
        self.assertFalse(payload['apply'])
        self.assertEqual({},payload['completed_ids'])
        return {'passed':True,'cloud_writes':0,'new_targets':{'inbox':{'exists':False},'receipts':{'exists':False}},
                'unsafe_parent_permission_rows':0,'admin_all_directories_readable':True,
                'admin_directories_missing_read':0,'admin_directories_checked':7}

    def invoke(self,inspector=None,native=None):
        return provision.run(self.output,apply=True,resume_bootstrap=True,factory=lambda c:self.client,
                             remote_check=self.remote_check,inspector=inspector or self.proof,
                             native=native or self.native,
                             checker=lambda orig,plan,folder:provision.effective_checks(orig,plan,folder,self.acl_runner))

    def test_reviewed_failed_attempt_is_archived_after_fresh_native_empty_proof(self):
        self.interrupted(); before=self.database.read_bytes()
        result=self.invoke()
        self.assertTrue(result['passed'])
        saved=json.loads((self.output/'provision/run.json').read_text())
        self.assertEqual('verified',saved['phase']);self.assertEqual(self.old,saved['previous_attempt'])
        self.assertTrue(saved['bootstrap_recovery_proof']['admin_all_directories_readable'])
        self.assertEqual(before,self.database.read_bytes())

    def test_unknown_old_code_or_plan_cannot_be_rebound(self):
        self.interrupted(); original=json.loads(json.dumps(self.old));original['binding']='unknown'
        (self.output/'provision/run.json').write_text(json.dumps(original))
        with self.assertRaisesRegex(prep.PreparationError,'reviewed-bootstrap-failure-required'):
            self.invoke(native=lambda p:self.fail('native write forbidden'))

    def test_existing_partial_folder_blocks_recovery_without_rewriting_old_record(self):
        self.interrupted()
        def exists(payload):
            proof=self.proof(payload);proof['new_targets']['inbox']['exists']=True;return proof
        with self.assertRaisesRegex(prep.PreparationError,'fresh-native-proof-of-absent-targets-required'):
            self.invoke(inspector=exists,native=lambda p:self.fail('must not adopt folder'))
        self.assertEqual(self.old,json.loads((self.output/'provision/run.json').read_text()))

    def test_missing_admin_read_or_parent_writes_prevent_cloud_changes(self):
        self.interrupted()
        for key,value in [('admin_all_directories_readable',False),('unsafe_parent_permission_rows',1)]:
            def bad(payload):
                proof=self.proof(payload);proof[key]=value;return proof
            with self.assertRaisesRegex(prep.PreparationError,'safe-parents-and-admin-read-required'):
                self.invoke(inspector=bad,native=lambda p:self.fail('no write before permissions'))
        self.assertEqual(self.old,json.loads((self.output/'provision/run.json').read_text()))

    def test_new_failure_keeps_previous_attempt_and_is_not_eligible_for_blind_retry(self):
        self.interrupted()
        def crash(payload):raise RuntimeError('synthetic later failure')
        with self.assertRaises(RuntimeError):self.invoke(native=crash)
        saved=json.loads((self.output/'provision/run.json').read_text())
        self.assertEqual(self.old,saved['previous_attempt']);self.assertEqual('calling-native',saved['phase'])
        with self.assertRaisesRegex(prep.PreparationError,'reviewed-bootstrap-failure-required'):self.invoke()

    def test_native_inspection_error_is_returned_as_safe_diagnostic_before_any_write(self):
        self.interrupted()
        with self.assertRaises(prep.PreparationError) as failure:
            self.invoke(inspector=lambda p:{'passed':False,'error_class':'TypeError','failed_stage':'bootstrap',
                                           'private_admin_missing_paths':['not-public']},
                        native=lambda p:self.fail('must not write'))
        self.assertEqual('bootstrap',failure.exception.details['diagnosis']['failed_stage'])
        self.assertNotIn('not-public',json.dumps(failure.exception.details))
        self.assertEqual(self.old,json.loads((self.output/'provision/run.json').read_text()))


if __name__=='__main__':unittest.main()
