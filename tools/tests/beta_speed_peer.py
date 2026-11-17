"""No-network RPC peer for beta benchmark tests: actual lab seed, SQLite and worker."""
import datetime
import json
import tempfile
from pathlib import Path
import sys
import time
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import beta_speed_lab as labtool
from tools.tests.shopping_flow_worker import Peer, A, B
from worker import engine, domain, processor
from worker.tests.test_processor import FakeDav


class BenchPeer(Peer):
    def __init__(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / 'benchmark.sqlite3'
        self.lab = 'f0' * 16
        plan = dict(lab=self.lab, unit='f1'*16, devices=[A, B], phone_uid='audit-a')
        labtool.seed(path, plan)
        self.db = engine.sqlite_db(path)
        self.case = SimpleNamespace(path=path, db=self.db)
        self.dav = FakeDav(); self.dav.inbox = {A: {}, B: {}}
        self.offset = 0; self.uploads = []
        self.manifest = dict(schema=1, test_only=True, lab=self.lab, dataset=domain.objects(self.db, 'metadata')[0]['id'],
                             uid='audit-a', devices=[A, B], unit=plan['unit'])
        self.stats = None
        self.tick()

    def http(self, request):
        method, path = request['method'], request['path']
        if path == 'benchmark.json' and method == 'GET':
            return self.response(200, engine.canonical(self.manifest))
        if path == 'benchmark-control.json' and method == 'PUT':
            v = labtool.validate_control(json.loads(request['body']), self.lab)
            marker = domain.objects(self.db, 'metadata')[0]
            marker.update(benchmark_run_id=v['run'], benchmark_poll_ms=v['poll_ms'])
            self.db.execute('BEGIN IMMEDIATE'); domain.put(self.db, 'metadata', marker)
            self.db.execute('UPDATE metadata SET state_version=state_version+1'); self.db.commit()
            self.tick()
            if v['action'] == 'report':
                self.stats = dict(schema=1, run=v['run'], poll_ms=v['poll_ms'], cpu_ms=0, elapsed_ms=1,
                                  http_requests=1, http_ms=0, cycles=1, applied=0, rejected=0, gaps=0, duplicate=0)
            return self.response(204)
        if path == 'benchmark-stats.json' and method == 'GET':
            return self.response(200, engine.canonical(self.stats)) if self.stats else self.response(404)
        result = super().http(request)
        self.tick()
        return result

    def tick(self, failOn=None):
        self.dav.fail_on = failOn
        return processor.run_once(self.db, self.dav, self.clock)

    def close(self):
        self.db.close(); self.temp.cleanup()


if __name__ == '__main__':
    peer = BenchPeer()
    try:
        for line in sys.stdin:
            try:
                result = peer.handle(json.loads(line))
                print(json.dumps(dict(ok=True, result=result)), flush=True)
            except Exception as e:
                import traceback
                traceback.print_exc(file=sys.stderr)
                print(json.dumps(dict(ok=False, error=type(e).__name__)), flush=True)
    finally:
        peer.close()
