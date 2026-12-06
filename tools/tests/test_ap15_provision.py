import tempfile
import unittest
from pathlib import Path
from tools.ap15_provision import Provisioner, ProvisionError, accounts_confirmed


class Fake:
    def __init__(self): self.calls=[]; self.created=0; self.fail=None; self.exists=False
    def __call__(self, action, value):
        self.calls.append((action,value))
        if action==self.fail: self.fail=None; raise RuntimeError('interrupted')
        if action=='accounts': return dict(nextcloud='34.0.5',groupfolders='22.0.6',authorized=True)
        if action=='lookup': return self.exists
        if action=='create_private': self.created+=1; return 42
        return True


class ProvisionTests(unittest.TestCase):
    target=dict(group='synthetic',worker='writer',admin='operator',mount='Synthetic')
    def test_account_proof_requires_an_exact_supported_pair_and_boolean_authorization(self):
        for core, folders, authorized, expected in (
            ('34.0.5', '22.0.6', True, True),
            ('35.0.3', '23.0.2', True, True),
            ('35.0.3', '22.0.6', True, False),
            ('35.0.4', '23.0.2', True, False),
            ('35.0.3', '23.0.2', 1, False),
            ([], '23.0.2', True, False),
        ):
            with self.subTest(core=core, folders=folders, authorized=authorized):
                self.assertIs(accounts_confirmed(dict(nextcloud=core, groupfolders=folders,
                                                      authorized=authorized)), expected)
    def test_preview_does_not_create_journal_or_mutate(self):
        with tempfile.TemporaryDirectory() as d:
            a=Fake(); p=Provisioner(Path(d)/'absent',a)
            self.assertEqual(p.setup(self.target)['mode'],'preview')
            self.assertEqual([x[0] for x in a.calls],['accounts'])
            self.assertFalse((Path(d)/'absent').exists())
    def test_resume_rechecks_everything_without_second_folder(self):
        with tempfile.TemporaryDirectory() as d:
            a=Fake();a.fail='catalog'; p=Provisioner(d,a)
            with self.assertRaises(RuntimeError): p.setup(self.target,True)
            self.assertTrue(p.setup(self.target,True)['structure_ready'])
            self.assertEqual(a.created,1)
            self.assertGreaterEqual([x[0] for x in a.calls].count('root_acl'),2)
            with self.assertRaises(ProvisionError): p.setup(dict(self.target,mount='Other'),True)
    def test_unknown_existing_folder_never_adopted(self):
        with tempfile.TemporaryDirectory() as d:
            a=Fake();a.exists=True
            with self.assertRaises(ProvisionError): Provisioner(d,a).setup(self.target,True)
            self.assertEqual(a.created,0)
    def test_changed_group_authority_blocks_resume(self):
        with tempfile.TemporaryDirectory() as d:
            a=Fake();p=Provisioner(d,a);p.setup(self.target,True)
            def revoked(action,value): return {'authorized':False}
            with self.assertRaises(ProvisionError): Provisioner(d,revoked).setup(self.target,True)

class EnrollmentTests(unittest.TestCase):
    target=ProvisionTests.target
    def test_device_owner_bound_and_successful_repeat_only_verifies(self):
        with tempfile.TemporaryDirectory() as d:
            base=Fake();calls=[]
            def api(action,value):
                if action.startswith('device_'):
                    calls.append(action);return {'inbox':101,'receipts':102}
                return base(action,value)
            p=Provisioner(d,api);p.setup(self.target,True)
            result=p.enroll('member','a'*32)
            self.assertTrue(result['acl_verified']);self.assertFalse(result['worker_activated'])
            p.enroll('member','a'*32)
            self.assertEqual(calls.count('device_create'),1)
            with self.assertRaises(ProvisionError):p.enroll('other','a'*32)
    def test_partial_rule_write_can_resume_with_reserved_ids(self):
        with tempfile.TemporaryDirectory() as d:
            base=Fake();failed=[False]
            def api(action,value):
                if action.startswith('device_'):
                    if action=='device_create' and not failed[0]:
                        failed[0]=True;raise RuntimeError('interrupted')
                    return {'inbox':101,'receipts':102}
                return base(action,value)
            p=Provisioner(d,api);p.setup(self.target,True)
            with self.assertRaises(RuntimeError):p.enroll('member','b'*32)
            self.assertTrue(p.enroll('member','b'*32)['acl_verified'])
    def test_untrusted_device_names_never_reach_native_adapter(self):
        with tempfile.TemporaryDirectory() as d:
            base=Fake();p=Provisioner(d,base)
            for name in ('../secret','a'*31,'A'*32):
                with self.assertRaises(ProvisionError):p.enroll('member',name)
            self.assertEqual(base.calls,[])
