"""Artificial JSON-line test peer: actual SQLite engine and publication loop.

No sockets, credentials, Nextcloud, private plans or operator databases are used.
Android tests drive the ordinary WebDAV adapter against this process through Wire.
"""
import contextlib
import datetime
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from worker import domain, engine, processor
from worker.tests.test_domain import DomainTests, ident
from worker.tests.test_processor import FakeDav
from worker.partitioned_transport import PartitionedTransport

A, B = ident(92), ident(93)
OWNERS = {A: 'audit-a', B: 'audit-b'}


class ResourceDav(FakeDav):
    def __init__(self):
        super().__init__()
        self.resources = {}

    def _req(self, method, parts, data=None, headers=None, max_response=None):
        path = '/'.join(parts)
        if method == 'GET':
            return (200, self.resources[path], {}) if path in self.resources else (404, b'', {})
        if method == 'PUT':
            self.resources[path] = data
            return 204, b'', {}
        raise ValueError('Unexpected test resource method')


class Peer:
    def __init__(self):
        self.case = DomainTests()
        self.case.setUp()
        self.db = self.case.db
        c = self.case
        c.send('unit.create', id=ident(5), name='Milliliter', symbol='ml', compatibility_key='volume', base_factor='0.001')
        c.send('product.units.set', id=c.product, expected_revision=1, unit_ids=[c.unit, ident(5)], default_unit_id=c.unit)
        c.add('2')
        c.send('entry.add', entry_id=ident(12001), product_id=c.product, list_scope='store', store_id=c.store, quantity='500', unit_id=ident(5))
        c.send('product.create', id=ident(7), name='Ohne Menge', unit_ids=[c.unit], default_unit_id=c.unit)
        c.send('entry.add', entry_id=ident(12002), product_id=ident(7), list_scope='store', store_id=c.store, quantity=None, unit_id=c.unit)
        c.send('product.create', id=ident(8), name='Bleibt offen', unit_ids=[c.unit], default_unit_id=c.unit)
        c.send('entry.add', entry_id=ident(12003), product_id=ident(8), list_scope='general', store_id=None, quantity='3', unit_id=c.unit)
        c.add('1', 'store', c.other)
        domain.configure_owners(self.db, OWNERS)
        self.dav = ResourceDav()
        self.partitioned = None
        self.dav.inbox = {device: {} for device in OWNERS}
        self.offset = 0
        self.dav.snapshot = engine.canonical(processor.snapshot_for(self.db, self.clock))
        self.uploads = []

    def clock(self):
        return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=self.offset)

    def response(self, status, raw=b''):
        return dict(status=status, body=raw.decode('utf-8'), etag='"' + hashlib.sha256(raw).hexdigest() + '"', now_ms=int(self.clock().timestamp() * 1000))

    def http(self, request):
        method, path, device = request['method'], request['path'], request['device']
        if device not in OWNERS:
            return self.response(403)
        if path == 'state/current.json' and method == 'GET':
            raw = self.dav.snapshot
        elif method == 'GET' and path in getattr(self.dav, 'resources', {}):
            raw = self.dav.resources[path]
        else:
            parts = path.split('/')
            if len(parts) != 3 or parts[1] != device or not processor.OPERATION_FILE.fullmatch(parts[2]):
                return self.response(403)
            area, _, name = parts
            if area == 'inbox':
                target = self.dav.inbox[device]
                if method == 'PUT':
                    if request.get('create_only') is not True:
                        return self.response(403)
                    if name in target:
                        return self.response(412)
                    raw = request['body'].encode('utf-8')
                    target[name] = raw
                    self.uploads.append(json.loads(raw))
                    return self.response(201)
                raw = target.get(name)
            elif area == 'receipts' and method == 'GET':
                raw = self.dav.receipts.get((device, name))
            else:
                return self.response(403)
        if raw is None:
            return self.response(404)
        result = self.response(200, raw)
        if request.get('etag') == result['etag']:
            return self.response(304)
        return result

    def handle(self, request):
        action = request['action']
        if action == 'http':
            return self.http(request)
        if action == 'enable_v2':
            self.partitioned = PartitionedTransport(self.dav, self.db, self.clock)
            return processor.run_once(self.db, self.partitioned, self.clock)
        if action == 'tick':
            self.dav.fail_on = request.get('fail_on')
            try:
                return processor.run_once(self.db, getattr(self, 'partitioned', None) or self.dav, self.clock)
            except processor.SyncError as exc:
                return dict(worker_error=str(exc))
        if action == 'restart':
            self.db.close()
            self.db = self.case.db = engine.sqlite_db(self.case.path)
            if getattr(self, 'partitioned', None):
                self.partitioned = PartitionedTransport(self.dav, self.db, self.clock)
            return dict(restarted=True)
        if action == 'clock':
            self.offset = request['offset']
        if action in ('state', 'clock'):
            return dict(database=processor.snapshot_for(self.db, self.clock), cloud=json.loads(self.dav.snapshot), uploads=self.uploads,
                        resources={p: raw.decode() for p, raw in getattr(self.dav, 'resources', {}).items()},
                        inbox_count=sum(map(len, self.dav.inbox.values())), receipts_count=len(self.dav.receipts),
                        journal_count=self.db.execute('SELECT count(*) FROM operations').fetchone()[0])
        raise ValueError('Unknown test action')

    def close(self):
        self.case.tearDown()


if __name__ == '__main__':
    with contextlib.closing(Peer()) as peer:
        for line in sys.stdin:
            try:
                result = peer.handle(json.loads(line))
                print(json.dumps(dict(ok=True, result=result)), flush=True)
            except Exception as exc:
                import traceback
                traceback.print_exc(file=sys.stderr)
                print(json.dumps(dict(ok=False, error=type(exc).__name__, message=str(exc))), flush=True)
