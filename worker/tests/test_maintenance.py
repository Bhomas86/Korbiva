import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from worker.maintenance import Maintenance
from worker.managed_runner import main
from worker.processor import SyncError


class MaintenanceTests(unittest.TestCase):
    def test_error_is_secret_free_and_survives_restart_success_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'status.json'
            status = Maintenance(path, 'synthetic-v1')
            try:
                raise SyncError('https://secret.invalid token=DO-NOT-LOG')
            except SyncError as error:
                status.failure(error)
            raw = path.read_text()
            self.assertNotIn('DO-NOT-LOG', raw)
            self.assertNotIn('secret.invalid', raw)
            history=path.with_name('maintenance-errors.jsonl').read_text()
            self.assertNotIn('DO-NOT-LOG',history)
            self.assertEqual(json.loads(history)['code'],'SyncError')
            failure = json.loads(raw)['last_error']
            self.assertEqual(failure['code'], 'SyncError')
            self.assertTrue(failure['locations'])
            resumed = Maintenance(path, 'synthetic-v2')
            resumed.cycle(dict(state_version=42, applied=1, secret='DO-NOT-LOG', rejected=True))
            self.assertEqual(resumed.state['last_error'], failure)
            self.assertEqual(resumed.state['cycle'], dict(state_version=42, applied=1))
            resumed.stopped()
            self.assertEqual(json.loads(path.read_text())['status'], 'stopped')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_symlink_oversize_and_invalid_version_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'target'; p.write_text('{}')
            link=Path(d)/'link'; link.symlink_to(p)
            with self.assertRaises(ValueError): Maintenance(link, 'v1')
            p.write_bytes(b'x'*32769)
            with self.assertRaises(ValueError): Maintenance(p, 'v1')
            with self.assertRaises(ValueError): Maintenance(Path(d)/'new', 'bad\nversion')

    def test_runner_records_failure_without_raw_exception(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'status.json'
            with patch('worker.managed_runner.read_config', side_effect=SyncError('PRIVATE')):
                self.assertEqual(main(['--config','synthetic','--status-file',str(p),'--version','test']),1)
            self.assertNotIn('PRIVATE',p.read_text())
            self.assertEqual(json.loads(p.read_text())['status'],'failed')

    def test_public_heartbeat_is_throttled_sanitized_and_failure_does_not_stop_worker(self):
        from worker.maintenance import Publisher
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as d:
            status=Maintenance(Path(d)/'status.json','synthetic')
            status.failure(SyncError('PRIVATE'))
            dav=Mock();clock=[1]
            publisher=Publisher(status,dav,lambda:clock[0])
            publisher.cycle(dict(state_version=42,applied=1));publisher.cycle(dict(state_version=43))
            self.assertEqual(dav._publish_verified.call_count,1)
            parts,raw=dav._publish_verified.call_args.args
            self.assertEqual(parts,('state','maintenance.json'))
            public=json.loads(raw);self.assertNotIn('locations',public['last_error'])
            self.assertNotIn('PRIVATE',raw.decode())
            clock[0]=61;dav._publish_verified.side_effect=SyncError('not reachable')
            publisher.cycle(dict(state_version=44))
            self.assertEqual(status.state['cycle']['state_version'],44)
            self.assertEqual(dav._publish_verified.call_count,2)
