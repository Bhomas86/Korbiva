import datetime
import json
import os
from pathlib import Path
import tempfile
import unittest
from worker.enrollment_registry import Registry
from worker.partitioned_service import execute
from worker.tests.test_partitioned_snapshot import ResourceDav
from tools.ap15_enrollment_service import confirmed_snapshot


class EnrollmentWorkerTests(unittest.TestCase):
    def test_new_grant_is_published_and_revoked_input_is_not_processed(self):
        with tempfile.TemporaryDirectory() as d:
            device='a'*32;path=Path(d)/'registry.json'
            def save(active):
                devices={} if active is None else {device:dict(uid='member',active=active)}
                path.write_text(json.dumps(dict(schema=1,mount='AP15-Test',updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),devices=devices)));path.chmod(0o600)
            class Dav(ResourceDav):
                def verify_folder(self,*parts):pass
            dav=Dav();dav.inbox={};save(None)
            cfg=dict(nextcloud=dict(url='https://example.invalid',username='writer',mount='AP15-Test'),worker=dict(database=str(Path(d)/'state.sqlite3'),devices=[],poll_seconds=1),safety=dict(test_only=True,allow_writes=True))
            registry=Registry(path,owner_uid=os.getuid(),mount='AP15-Test')
            execute(cfg,'once',enable_writes=True,transport=dav,registry=registry,initialize_empty=True)
            self.assertIsNone(confirmed_snapshot(dav,device,'member'))
            save(True);dav.inbox[device]={}
            result=execute(cfg,'once',enable_writes=True,transport=dav,registry=registry)
            self.assertTrue(result['snapshot_published'])
            self.assertIsInstance(confirmed_snapshot(dav,device,'member'),int)
            save(False);dav.inbox[device]['not-a-valid-operation']='invalid'
            result=execute(cfg,'once',enable_writes=True,transport=dav,registry=registry)
            self.assertEqual(result['applied'],0)
