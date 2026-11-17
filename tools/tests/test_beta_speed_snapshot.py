import contextlib
import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from tools import beta_speed_snapshot as snapshots
from tools.beta_speed_audit import Reader
from tools.beta_speed_diagnostics import Diagnostics, DiagnosticTransport
from tools.beta_speed_retry import LockRetry
from tools.tests.test_beta_speed_retry import MemoryHttpDav, FakeStop
from worker import engine, processor, webdav
from worker.tests.test_processor import A, P, UNIT


def payload(size):
    empty = engine.canonical({'padding': ''})
    return engine.canonical({'padding': 'x' * (size - len(empty))})


class SnapshotDav(MemoryHttpDav):
    publish_state = webdav.NextcloudDav.publish_state
    read_state = webdav.NextcloudDav.read_state

    def _req(self, method, parts, data=None, headers=None, max_response=webdav.MAX_GET):
        if parts == snapshots.STATE:
            self.http_calls.append((method, parts, data, headers, max_response))
            key = (method, 'snapshot')
            if self.locks.get(key, 0):
                self.locks[key] -= 1
                return 423, b'', {}
            if method == 'PUT':
                self.snapshot = data
                self.events.append('state')
                return 204, b'', {}
            if method == 'GET':
                if self.snapshot is None: return 404, b'', {}
                if len(self.snapshot) > max_response:
                    raise processor.SyncError('WebDAV-Antwort überschreitet Größenlimit')
                return 200, self.snapshot, {'ETag': '"snapshot"'}
        return super()._req(method, parts, data=data, headers=headers, max_response=max_response)


class SnapshotTests(unittest.TestCase):
    def test_snapshot_over_old_limit_publishes_verifies_and_reads_with_new_bound(self):
        dav = SnapshotDav()
        events = []
        snapshots.install(dav, events.append)
        data = payload(1052685)
        dav.publish_state(data)
        self.assertEqual(dav.read_state(), json.loads(data))
        self.assertEqual(dav.snapshot, data)
        self.assertEqual(events[0]['snapshot_bytes'], 1052685)
        self.assertEqual(events[0]['snapshot_limit_bytes'], 4194304)
        self.assertTrue(events[0]['within_limit'])
        gets = [row for row in dav.http_calls if row[0] == 'GET']
        self.assertTrue(all(row[4] == snapshots.MAX_SNAPSHOT for row in gets))

    def test_exact_limit_is_allowed_and_one_extra_byte_is_rejected_before_http(self):
        dav = SnapshotDav()
        snapshots.install(dav, lambda event: None)
        dav.publish_state(payload(snapshots.MAX_SNAPSHOT))
        calls = len(dav.http_calls)
        diagnostic = Diagnostics()
        with self.assertRaises(snapshots.SnapshotSizeError):
            DiagnosticTransport(dav, diagnostic).publish_state(payload(snapshots.MAX_SNAPSHOT + 1))
        self.assertEqual(len(dav.http_calls), calls)
        self.assertEqual(diagnostic.failure['reason'], 'snapshot-size-limit')
        self.assertEqual(diagnostic.failure['snapshot_bytes'], snapshots.MAX_SNAPSHOT + 1)
        self.assertEqual(diagnostic.failure['snapshot_limit_bytes'], snapshots.MAX_SNAPSHOT)
        self.assertIsNone(diagnostic.failure['last_http'])

    def test_read_above_new_limit_remains_bounded(self):
        dav = SnapshotDav()
        snapshots.install(dav, lambda event: None)
        dav.snapshot = payload(snapshots.MAX_SNAPSHOT + 1)
        with self.assertRaises(processor.SyncError): dav.read_state()

    def test_snapshot_readback_must_remain_byte_exact(self):
        dav = SnapshotDav()
        request = dav._req
        def wrong_readback(method, parts, *args, **kwargs):
            if method == 'GET' and parts == snapshots.STATE: return 200, b'wrong', {}
            return request(method, parts, *args, **kwargs)
        dav._req = wrong_readback
        snapshots.install(dav, lambda event: None)
        with self.assertRaisesRegex(processor.SyncError, 'bytegenau'): dav.publish_state(b'{}')

    def test_retry_and_etag_cache_work_with_large_snapshot(self):
        dav = SnapshotDav()
        snapshots.install(dav, lambda event: None)
        dav.snapshot = b'{}'
        dav.read_state()
        self.assertEqual(dav._cached_state_etag, '"snapshot"')
        dav.locks[('PUT', 'snapshot')] = 1
        stop = FakeStop()
        dav._req = LockRetry(dav._req, stop, 100, lambda event: None, clock=lambda: stop.now)
        data = payload(webdav.MAX_GET + 1)
        dav.publish_state(data)
        self.assertIsNone(dav._cached_state_etag)
        self.assertIsNone(dav._cached_state_raw)
        self.assertEqual(dav.read_state(), json.loads(data))
        self.assertEqual(stop.waits, [0.5])
        puts = [row for row in dav.http_calls if row[0] == 'PUT']
        self.assertEqual(puts[0], puts[1])

    def test_regular_worker_and_other_resource_limits_remain_unchanged(self):
        regular = SnapshotDav()
        with self.assertRaises(processor.SyncError): regular.publish_state(payload(webdav.MAX_GET + 1))
        self.assertFalse(regular.http_calls)
        lab = SnapshotDav()
        original = lab._req = Mock(return_value=(200, b'{}', {}))
        snapshots.install(lab, lambda event: None)
        lab._req('GET', ('receipts', A, 'file.json'), max_response=webdav.MAX_COMMAND)
        self.assertEqual(original.call_args.kwargs['max_response'], webdav.MAX_COMMAND)
        lab._req('GET', ('benchmark.json',))
        self.assertEqual(original.call_args.kwargs['max_response'], webdav.MAX_GET)
        lab._req('GET', snapshots.STATE, max_response=17)
        self.assertEqual(original.call_args.kwargs['max_response'], 17)
        lab._req('GET', snapshots.STATE, max_response=8 * 1024 * 1024)
        self.assertEqual(original.call_args.kwargs['max_response'], snapshots.MAX_SNAPSHOT)
        self.assertEqual(webdav.MAX_GET, 1048576)

    def test_read_only_audit_uses_large_limit_only_for_snapshot(self):
        dav = Mock()
        dav._req.return_value = (200, b'{}', {})
        reader = Reader(dav)
        reader.get_json(snapshots.STATE, 'snapshot')
        self.assertEqual(dav._req.call_args.kwargs['max_response'], snapshots.MAX_SNAPSHOT)
        reader.get_json(('benchmark-owner.json',), 'owner')
        self.assertEqual(dav._req.call_args.kwargs['max_response'], webdav.MAX_GET)

    def test_eight_committed_requests_replay_after_old_snapshot_limit_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'snapshot-recovery.sqlite3'
            dav = SnapshotDav()
            clock = lambda: datetime.datetime(2026, 11, 17, tzinfo=datetime.timezone.utc)
            with contextlib.closing(engine.sqlite_db(path)) as db:
                # Synthetic bulk fixture, entirely local. No private snapshot data.
                db.executemany('INSERT INTO entries VALUES(?,?,?,?,?,?,?,?)',
                               [(f'{i:032x}', f'{i + 100000:032x}', 'general', None, '1', UNIT, 1, 0)
                                for i in range(100000, 106000)])
                for sequence in range(1, 9): dav.add(A, sequence, f'{sequence:032x}')
                self.assertGreater(len(engine.canonical(processor.snapshot_for(db, clock))), webdav.MAX_GET)
                with self.assertRaisesRegex(processor.SyncError, 'zu groß'):
                    processor.run_once(db, dav, clock)
                self.assertEqual(engine.state(db)['state_version'], 8)
                self.assertEqual(len(dav.inbox[A]), 8)
                self.assertFalse(dav.receipts)
                self.assertNotIn('delete', dav.events)
            snapshots.install(dav, lambda event: None)
            with contextlib.closing(engine.sqlite_db(path)) as db:
                result = processor.run_once(db, dav, clock)
                self.assertEqual((result['applied'], result['duplicate'], result['cleaned']), (0, 8, 8))
                self.assertEqual(engine.state(db)['state_version'], 8)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM operations').fetchone()[0], 8)
                self.assertEqual(len(dav.receipts), 8)
                self.assertEqual(len(dav.inbox[A]), 0)
                idle = processor.run_once(db, dav, clock)
                self.assertFalse(idle['snapshot_published'])
                self.assertEqual(dav.events.count('state'), 1)


if __name__ == '__main__': unittest.main()
