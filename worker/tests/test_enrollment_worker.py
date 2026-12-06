import datetime
import json
import os
from pathlib import Path
import tempfile
import unittest
from threading import Event
from unittest.mock import patch
from worker.enrollment_registry import Registry
from worker.partitioned_service import execute
from worker.tests.test_partitioned_snapshot import ResourceDav
from tools.ap15_enrollment_service import confirmed_snapshot


class EnrollmentWorkerTests(unittest.TestCase):
    def test_idle_cycles_reuse_projection_but_periodically_verify_device_folders(self):
        from worker.partitioned_transport import project

        with tempfile.TemporaryDirectory() as d:
            device = 'a' * 32
            path = Path(d) / 'registry.json'
            path.write_text(json.dumps(dict(schema=1, mount='AP15-Test',
                updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                devices={device: dict(uid='member', active=True)})))
            path.chmod(0o600)
            checks = []

            class Dav(ResourceDav):
                def verify_folder(self, *parts):
                    checks.append(parts)

            cfg = dict(nextcloud=dict(mount='AP15-Test'),
                       worker=dict(database=str(Path(d) / 'state.sqlite3'), devices=[], poll_seconds=1),
                       safety=dict(allow_writes=True))
            dav = Dav()
            dav.inbox = {device: {}}
            registry = Registry(path, owner_uid=os.getuid(), mount='AP15-Test')
            execute(cfg, 'once', enable_writes=True, transport=dav, registry=registry, initialize_empty=True)
            checks.clear()
            stop = Event()
            cycles = []
            clock = [0]

            def cycle(result):
                cycles.append(result)
                if len(cycles) == 2:
                    clock[0] = 60
                if len(cycles) == 3:
                    stop.set()

            with patch('worker.service.STOP', stop), patch.object(stop, 'wait'), \
                    patch('worker.partitioned_service.time.monotonic', side_effect=lambda: clock[0]), \
                    patch('worker.partitioned_transport.project', wraps=project) as projection:
                execute(cfg, 'run', enable_writes=True, transport=dav, registry=registry, on_cycle=cycle)
            self.assertEqual(len(cycles), 3)
            self.assertFalse(any(result['snapshot_published'] for result in cycles))
            self.assertEqual(checks.count(('inbox', device)), 2)
            self.assertEqual(checks.count(('receipts', device)), 2)
            self.assertEqual(projection.call_count, 1)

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
