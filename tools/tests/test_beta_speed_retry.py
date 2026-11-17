import datetime
import json
from pathlib import Path
import tempfile
import unittest

from tools.beta_speed_diagnostics import Diagnostics, DiagnosticTransport
from tools.beta_speed_retry import LockRetry, RetryInterrupted
from worker import engine, processor
from worker.webdav import NextcloudDav, TransientDavError
from worker.tests.test_processor import FakeDav, A, ITEM_A


class FakeStop:
    def __init__(self):
        self.now = 0
        self.stopped = False
        self.interrupt = False
        self.waits = []
    def is_set(self): return self.stopped
    def wait(self, seconds):
        self.waits.append(seconds)
        self.now += seconds
        self.stopped = self.interrupt
        return self.stopped


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.stop = FakeStop()
        self.events = []
        self.calls = []
    def wrap(self, function, deadline=100):
        def request(*args, **kwargs):
            self.calls.append((args, kwargs))
            return function(*args, **kwargs)
        return LockRetry(request, self.stop, deadline, self.events.append, clock=lambda: self.stop.now)

    def test_identical_requests_recover_for_all_supported_methods(self):
        for method in ('GET', 'PROPFIND', 'PUT', 'DELETE'):
            with self.subTest(method=method):
                self.setUp()
                replies = iter([(423, b'', {}), (423, b'', {}), (204, b'', {})])
                request = self.wrap(lambda *args, **kwargs: next(replies))
                headers = {'If-Match': '"same-etag"', 'Authorization': 'private-token'}
                payload = b'private-payload'
                parts = ('inbox', A, 'private-operation.json')
                self.assertEqual(request(method, parts, payload, headers, max_response=100)[0], 204)
                self.assertEqual(len(self.calls), 3)
                self.assertTrue(all(call == self.calls[0] for call in self.calls))
                self.assertTrue(all(call[0][2] is payload and call[0][3] is headers for call in self.calls))
                self.assertEqual(self.stop.waits, [0.5, 1.0])
                self.assertTrue(self.events[-1]['lock_cleared'])
                for private in ('private-token', 'private-payload', A, 'private-operation'):
                    self.assertNotIn(private, json.dumps(self.events))

    def test_permanent_lock_has_four_attempts_and_bounded_wait(self):
        result = self.wrap(lambda *a, **k: (423, b'', {}))('GET', ('state', 'current.json'))
        self.assertEqual(result[0], 423)
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(self.stop.waits, [0.5, 1.0, 2.0])
        self.assertEqual(self.events[-1]['kind'], 'lock_retry_exhausted')
        self.assertEqual(sum(e['kind'] == 'lock_retry_started' for e in self.events), 3)

    def test_other_statuses_are_never_retried(self):
        for status in (200, 304, 401, 403, 404, 409, 412, 500, 503):
            with self.subTest(status=status):
                self.setUp()
                self.assertEqual(self.wrap(lambda *a, **k: (status, b'', {}))('PUT', ('state', 'current.json'))[0], status)
                self.assertEqual(len(self.calls), 1)
                self.assertFalse(self.stop.waits)

    def test_network_exception_is_preserved_without_blind_write_retry(self):
        problem = TransientDavError('private-url')
        def fail(*a, **k): raise problem
        with self.assertRaises(TransientDavError) as raised:
            self.wrap(fail)('PUT', ('state', 'current.json'), b'{}')
        self.assertIs(raised.exception, problem)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(self.stop.waits)

    def test_stop_interrupts_wait_before_next_http_attempt(self):
        self.stop.interrupt = True
        with self.assertRaises(RetryInterrupted):
            self.wrap(lambda *a, **k: (423, b'', {}))('GET', ('state', 'current.json'))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.stop.waits, [0.5])

    def test_deadline_shortens_wait_and_prevents_further_request(self):
        with self.assertRaises(RetryInterrupted):
            self.wrap(lambda *a, **k: (423, b'', {}), deadline=0.2)('GET', ('state', 'current.json'))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.stop.waits, [0.2])

    def test_already_stopped_does_not_make_request(self):
        self.stop.stopped = True
        with self.assertRaises(RetryInterrupted):
            self.wrap(lambda *a, **k: (200, b'', {}))('GET', ('state', 'current.json'))
        self.assertFalse(self.calls)


class MemoryHttpDav(FakeDav, NextcloudDav):
    """Real DAV read/receipt/conditional-delete logic with a fake HTTP server."""
    read_operation = NextcloudDav.read_operation
    publish_receipt = NextcloudDav.publish_receipt
    delete_processed = NextcloudDav.delete_processed

    def __init__(self):
        FakeDav.__init__(self)
        NextcloudDav.__init__(self, 'https://cloud.example.invalid', 'worker', 'test-only')
        self.locks = {}
        self.http_calls = []

    def _req(self, method, parts, data=None, headers=None, **kwargs):
        self.http_calls.append((method, parts, data, headers))
        key = (method, parts[0])
        if self.locks.get(key, 0):
            self.locks[key] -= 1
            return 423, b'', {}
        area, device, filename = parts
        if area == 'inbox':
            if method == 'GET': return 200, self.inbox[device][filename], {'ETag': '"original"'}
            if method == 'DELETE':
                assert headers == {'If-Match': '"original"'}
                del self.inbox[device][filename]
                self.events.append('delete')
                return 204, b'', {}
        if area == 'receipts':
            key = (device, filename)
            if method == 'GET':
                return (200, self.receipts[key], {}) if key in self.receipts else (404, b'', {})
            if method == 'PUT':
                assert headers == {'If-None-Match': '*'}
                self.receipts[key] = data
                self.events.append('receipt')
                return 201, b'', {}
        raise AssertionError('Unexpected test request')


class ReplayTests(unittest.TestCase):
    def test_receipt_exhaustion_after_commit_replays_without_duplicate_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            dav = MemoryHttpDav()
            filename = dav.add(A, 1, ITEM_A)
            original_bytes = dav.inbox[A][filename]
            dav.locks[('PUT', 'receipts')] = 4
            stop = FakeStop()
            diagnostic = Diagnostics()
            request = dav._req
            dav._req = LockRetry(lambda *a, **k: diagnostic.request(request, *a, **k), stop, 100,
                                 lambda event: None, clock=lambda: stop.now)
            transport = DiagnosticTransport(dav, diagnostic)
            clock = lambda: datetime.datetime(2026, 11, 17, tzinfo=datetime.timezone.utc)
            path = Path(directory) / 'replay.sqlite3'
            with engine.sqlite_db(path) as db:
                with self.assertRaises(processor.SyncError): processor.run_once(db, transport, clock)
                self.assertEqual(engine.state(db)['state_version'], 1)
                self.assertEqual(diagnostic.failure['stage'], 'publish_receipt')
                self.assertEqual(diagnostic.failure['reason'], 'dav-locked')
                self.assertEqual(dav.inbox[A][filename], original_bytes)
                self.assertFalse(dav.receipts)
                self.assertNotIn('delete', dav.events)
            # Reopen the actual SQLite journal, as on a worker restart.
            with engine.sqlite_db(path) as db:
                result = processor.run_once(db, dav, clock)
                self.assertEqual((result['applied'], result['duplicate'], result['cleaned']), (0, 1, 1))
                self.assertEqual(engine.state(db)['state_version'], 1)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM operations').fetchone()[0], 1)
                self.assertEqual(json.loads(dav.receipts[A, filename])['status'], 'applied')
                self.assertEqual(dav.events, ['state', 'receipt', 'delete'])
                puts = [call for call in dav.http_calls if call[0] == 'PUT']
                self.assertEqual(len(puts), 5)
                self.assertTrue(all(call == puts[0] for call in puts))

    def test_inbox_and_conditional_delete_locks_recover_and_complete_once(self):
        with tempfile.TemporaryDirectory() as directory, engine.sqlite_db(Path(directory) / 'inbox.sqlite3') as db:
            dav = MemoryHttpDav()
            filename = dav.add(A, 1, ITEM_A)
            dav.locks[('GET', 'inbox')] = 1
            dav.locks[('DELETE', 'inbox')] = 1
            stop = FakeStop()
            request = dav._req
            dav._req = LockRetry(request, stop, 100, lambda event: None, clock=lambda: stop.now)
            result = processor.run_once(db, dav)
            self.assertEqual((result['applied'], result['cleaned']), (1, 1))
            self.assertEqual(stop.waits, [0.5, 0.5])
            self.assertEqual(json.loads(dav.receipts[A, filename])['status'], 'applied')
            self.assertEqual(engine.state(db)['state_version'], 1)


if __name__ == '__main__': unittest.main()
