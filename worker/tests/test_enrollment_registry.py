import json
import datetime
import os
from pathlib import Path
import tempfile
import unittest
from worker.enrollment_registry import Registry,RegisteredTransport
from worker.processor import SyncError


class RegistryTests(unittest.TestCase):
    def test_add_revoke_and_owner_history_are_enforced(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'grants.json';device='a'*32
            def save(devices):path.write_text(json.dumps(dict(schema=1,mount='Synthetic',updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),devices=devices)));path.chmod(0o600)
            r=Registry(path,owner_uid=os.getuid(),mount='Synthetic')
            save({device:dict(uid='member',active=True)})
            self.assertEqual(r.load(),{device:'member'})
            save({device:dict(uid='member',active=False)})
            self.assertEqual(r.load(),{})
            save({device:dict(uid='other',active=True)})
            with self.assertRaises(SyncError):r.load()
            save({})
            with self.assertRaises(SyncError):r.load()
    def test_untrusted_file_and_unknown_directory_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'grants.json';path.write_text(json.dumps(dict(schema=1,mount='Synthetic',updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),devices={})));path.chmod(0o666)
            r=Registry(path,owner_uid=os.getuid(),mount='Synthetic')
            with self.assertRaises(SyncError):r.load()
            path.chmod(0o600)
            class Dav:
                def list_devices(self):return ['b'*32]
            a=RegisteredTransport(Dav(),r);a.refresh()
            with self.assertRaises(SyncError):a.list_devices()
    def test_known_revoked_folders_are_not_processed(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'grants.json';device='a'*32
            path.write_text(json.dumps(dict(schema=1,mount='Synthetic',updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),devices={device:dict(uid='member',active=False)})));path.chmod(0o600)
            class Dav:
                def list_devices(self):return [device]
            a=RegisteredTransport(Dav(),Registry(path,owner_uid=os.getuid(),mount='Synthetic'));a.refresh()
            self.assertEqual(a.list_devices(),[])

    def test_trusted_new_reservation_during_cycle_does_not_widen_active_set(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'grants.json';device='a'*32
            def save(devices):
                path.write_text(json.dumps(dict(schema=1,mount='Synthetic',updated_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),devices=devices)));path.chmod(0o600)
            save({})
            class Dav:
                def list_devices(self):return [device]
            r=Registry(path,owner_uid=os.getuid(),mount='Synthetic');a=RegisteredTransport(Dav(),r);a.refresh()
            save({device:dict(uid='member',active=False)})
            self.assertEqual(a.list_devices(),[])
            self.assertEqual(r.known,{device:'member'})
