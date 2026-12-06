import json
from pathlib import Path
import tempfile
import unittest
from tools.ap15_enrollment import EnrollmentPump
from tools.ap15_provision import Provisioner,ProvisionError
from tools.tests import test_ap15_provision as fixtures


class PumpTests(unittest.TestCase):
    def test_native_proof_precedes_grant_and_ready_requires_snapshot_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            base=fixtures.Fake();calls=[];members=['member'];confirmed=[None];device='b'*32
            def api(action,v):
                calls.append((action,v))
                if action=='members':return members[:]
                if action=='requests':return [dict(uid='member',device=device,request_id=device,digest='a'*64)] if members else []
                if action=='request_status':return True
                if action.startswith('device_'):return dict(inbox=101,receipts=102)
                return base(action,v)
            p=Provisioner(d,api);p.setup(fixtures.ProvisionTests.target,True)
            file=Path(d)/'registry.json';clock=[0]
            pump=EnrollmentPump(p,file,lambda *_:confirmed[0],monotonic=lambda:clock[0])
            self.assertEqual(pump.cycle(),0)
            self.assertEqual([v['status']['stage'] for a,v in calls if a=='request_status'],['provisioning','waiting_worker'])
            self.assertTrue(json.loads(file.read_text())['devices'][device]['active'])
            confirmed[0]=42;self.assertEqual(pump.cycle(),1)
            self.assertEqual([v['status']['stage'] for a,v in calls if a=='request_status'][-1],'ready')
            calls.clear(); clock[0]=5
            self.assertEqual(pump.cycle(),0)
            self.assertEqual([action for action,_ in calls],['members','requests'])
            clock[0]=60
            self.assertEqual(pump.cycle(),1)
            self.assertIn('device_verify', [action for action,_ in calls])
            members.clear();pump.cycle()
            self.assertFalse(json.loads(file.read_text())['devices'][device]['active'])
            members.append('member')
            self.assertEqual(pump.cycle(),1)
    def test_unproven_owner_never_gets_device_acl(self):
        with tempfile.TemporaryDirectory() as d:
            base=fixtures.Fake();calls=[]
            def api(action,v):
                calls.append(action)
                if action=='members':return ['member']
                if action=='requests':return [dict(uid='foreign',device='b'*32,request_id='b'*32,digest='a'*64)]
                return base(action,v)
            p=Provisioner(d,api);p.setup(fixtures.ProvisionTests.target,True)
            with self.assertRaises(ProvisionError):EnrollmentPump(p,Path(d)/'registry.json',lambda *_:None).cycle()
            self.assertNotIn('device_reserve',calls)

    def test_prepared_acl_journal_is_known_but_does_not_activate_without_app_request(self):
        with tempfile.TemporaryDirectory() as d:
            base=fixtures.Fake();device='c'*32
            def api(action,value):
                if action=='members':return ['member']
                if action=='requests':return []
                if action.startswith('device_'):return dict(inbox=101,receipts=102)
                return base(action,value)
            p=Provisioner(d,api);p.setup(fixtures.ProvisionTests.target,True);p.enroll('member',device)
            path=Path(d)/'registry.json'
            EnrollmentPump(p,path,lambda *_:None).cycle()
            self.assertEqual(json.loads(path.read_text())['devices'][device],dict(uid='member',active=False))

class DiagnosticTests(unittest.TestCase):
    def test_service_reports_bounded_known_codes_without_arbitrary_exception_content(self):
        from tools.ap15_enrollment_service import failure_code
        self.assertEqual(failure_code(ProvisionError('nextcloud-config-not-writable')),'nextcloud-config-not-writable')
        self.assertEqual(failure_code(ProvisionError('https://private.invalid password=PRIVATE')),'internal-error')
        self.assertEqual(failure_code(PermissionError('PRIVATE')),'PermissionError')
        self.assertEqual(failure_code(RuntimeError('PRIVATE')),'internal-error')
