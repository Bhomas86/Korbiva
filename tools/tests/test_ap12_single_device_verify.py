import json
import unittest

from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_cloud as cloud
from tools import ap12_single_device_verify as verify
from tools.tests import test_ap12_single_device_provision as fixtures


class FreshVerificationTests(unittest.TestCase):
    setUp = fixtures.ProvisionTests.setUp
    save_manifest = fixtures.ProvisionTests.save_manifest
    advanced = fixtures.ProvisionTests.advanced
    run_prepare = fixtures.ProvisionTests.run_prepare
    url = staticmethod(fixtures.ProvisionTests.url)
    ready = fixtures.ProvisionTests.ready
    remote_check = fixtures.ProvisionTests.remote_check
    acl_runner = fixtures.ProvisionTests.acl_runner

    def interrupted(self):
        self.ready();self.folders={'inbox':True,'receipts':True};self.visible.append(self.new)
        _,_,plan,_=cloud.load_plan(self.output)
        self.prior=dict(phase='calling-native',binding=prep.digest(prep.json_bytes([plan,7,verify.KNOWN_INTERRUPTED_SOURCE_HASH])),
                        bootstrap_recovery_proof=dict(passed=True,cloud_writes=0,
                            new_targets={'inbox':{'exists':False},'receipts':{'exists':False}}))
        folder=self.output/'provision';folder.mkdir(mode=0o700)
        prep.write_private(folder/'run.json',prep.json_bytes(self.prior));self.inspections=[]

    def inspect(self,payload):
        self.assertFalse(payload['apply']);self.inspections.append(payload)
        return dict(passed=True,cloud_writes=0,
                    new_targets={'inbox':{'exists':True,'is_directory':True,'empty':True,'cache_id':101},
                                 'receipts':{'exists':True,'is_directory':True,'empty':True,'cache_id':102}},
                    unrelated_acls_digest='synthetic-stable',admin_all_directories_readable=True,
                    admin_directories_checked=8,admin_directories_missing_read=0,unsafe_parent_permission_rows=0)

    def invoke(self,accept=True,inspector=None,runner=None):
        from tools import ap12_single_device_provision as provision
        return verify.verify(self.output,accept_verified=accept,factory=lambda c:self.client,
                             inspector=inspector or self.inspect,remote_check=self.remote_check,
                             checker=lambda orig,plan,folder:provision.effective_checks(orig,plan,folder,runner or self.acl_runner))

    def test_fresh_correct_acls_finish_only_local_record_and_keep_failed_attempt(self):
        self.interrupted();db=self.database.read_bytes()
        result=self.invoke()
        self.assertTrue(result['passed']);self.assertTrue(result['local_provision_record_accepted'])
        self.assertEqual(0,result['cloud_writes']);self.assertFalse(result['app_write_ready'])
        self.assertEqual(db,self.database.read_bytes());self.assertEqual(2,len(self.inspections))
        saved=json.loads((self.output/'provision/run.json').read_text())
        self.assertEqual('verified',saved['phase']);self.assertEqual(self.prior,saved['previous_attempt'])
        self.assertEqual({'inbox':101,'receipts':102},saved['native']['directory_ids'])
        self.assertTrue(saved['phone_acl_verified'])
        self.assertNotIn(self.new,json.dumps(result));self.assertNotIn(self.uid,json.dumps(result))

    def test_really_wrong_receipt_rights_are_reported_without_any_rewrite(self):
        self.interrupted()
        def wrong(command,**kwargs):
            row=self.acl_runner(command,**kwargs)
            if command[-2]=='receipts/'+self.new and command[command.index('--user')+1]==self.uid:
                row.stdout=row.stdout.replace(b'-delete',b'+delete')
            return row
        result=self.invoke(runner=wrong)
        self.assertFalse(result['passed']);self.assertFalse(result['local_provision_record_accepted'])
        self.assertEqual(self.prior,json.loads((self.output/'provision/run.json').read_text()))
        self.assertEqual('new_receipts',result['checks'][0]['target'])

    def test_missing_admin_read_on_any_directory_prevents_acceptance(self):
        self.interrupted()
        def missing(payload):
            result=self.inspect(payload);result.update(admin_all_directories_readable=False,admin_directories_missing_read=1)
            return result
        result=self.invoke(inspector=missing)
        self.assertFalse(result['passed']);self.assertFalse(result['admin_all_directories_readable'])
        self.assertEqual(self.prior,json.loads((self.output/'provision/run.json').read_text()))

    def test_nonempty_targets_or_changed_file_ids_cannot_be_adopted(self):
        self.interrupted()
        def nonempty(payload):
            result=self.inspect(payload);result['new_targets']['inbox']['empty']=False;return result
        with self.assertRaisesRegex(prep.PreparationError,'existing-empty-cached-phone-folders-required'):
            self.invoke(inspector=nonempty)
        def switched(payload):
            result=self.inspect(payload)
            if len(self.inspections)>1:result['new_targets']['inbox']['cache_id']=999
            return result
        self.inspections=[]
        with self.assertRaisesRegex(prep.PreparationError,'phone-folder-identity-changed-during-verification'):
            self.invoke(inspector=switched)
        self.assertEqual(self.prior,json.loads((self.output/'provision/run.json').read_text()))

    def test_unknown_source_and_missing_prior_absence_proof_are_rejected(self):
        self.interrupted();path=self.output/'provision/run.json';record=dict(self.prior,binding='untrusted')
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(prep.PreparationError,'reviewed-interrupted-source-required'):self.invoke()
        record=dict(self.prior);record.pop('bootstrap_recovery_proof');path.write_text(json.dumps(record))
        with self.assertRaisesRegex(prep.PreparationError,'recorded-absence-before-known-attempt-required'):self.invoke()
        self.assertEqual([],self.inspections)

    def test_verification_without_acceptance_preserves_even_successful_interrupted_record(self):
        self.interrupted();result=self.invoke(accept=False)
        self.assertTrue(result['passed']);self.assertFalse(result['local_provision_record_accepted'])
        self.assertEqual(self.prior,json.loads((self.output/'provision/run.json').read_text()))

    def test_unrelated_acl_changes_between_independent_reads_stop_acceptance(self):
        self.interrupted()
        def changed(payload):
            result=self.inspect(payload)
            if len(self.inspections)>1:result['unrelated_acls_digest']='synthetic-changed'
            return result
        with self.assertRaisesRegex(prep.PreparationError,'unrelated-acls-changed-during-verification'):
            self.invoke(inspector=changed)
        self.assertEqual(self.prior,json.loads((self.output/'provision/run.json').read_text()))

    def test_repeated_accepted_verification_retains_history_and_rechecks_ids(self):
        self.interrupted();self.invoke();saved=(self.output/'provision/run.json').read_bytes()
        result=self.invoke();self.assertTrue(result['passed'])
        self.assertEqual(saved,(self.output/'provision/run.json').read_bytes())


if __name__=='__main__':unittest.main()
