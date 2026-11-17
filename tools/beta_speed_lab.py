#!/usr/bin/env python3
"""Separate disposable WebDAV/SQLite speed laboratory; never the bound S10 worker.
Prepare once with the existing worker credential; run in an explicit terminal.
No boot service, no automatic cleanup. The entire laboratory share is writable by
one test user (two simulated installations), not a production ACL/auth proof.
"""
import argparse
import contextlib
import copy
import datetime
import json
import re
import signal
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap12_single_device_cloud as cloud
from tools import model_lab_service_credential as credential
from tools.nextcloud_worker_inbox_probe import Ledger
from tools.beta_speed_diagnostics import Diagnostics, DiagnosticTransport
from tools.beta_speed_retry import LockRetry, RetryInterrupted
from tools import beta_speed_snapshot
from worker import domain, engine, processor, service

DEFAULT = '~/.local/state/korbiva/beta-speed-lab'
SOURCE = '~/.local/state/korbiva/ap12-s10-preparation-01'
HEX = re.compile(r'[0-9a-f]{32}')
POLLS = (500, 1000, 3000)


class LabError(ValueError):
    pass


def require(value, code):
    if not value:
        raise LabError(code)


def canonical(value):
    return engine.canonical(value)


def validate_plan(plan, directory, source_cfg):
    lab = plan['lab']
    require(HEX.fullmatch(lab) and plan['schema'] == 1, 'invalid-lab-plan')
    cfg = plan['config']
    require(cfg['nextcloud']['mount'] == 'Tempo-Test-' + lab, 'not-a-benchmark-root')
    db = Path(cfg['worker']['database'])
    require(not db.is_symlink() and db == directory / 'benchmark.sqlite3', 'wrong-benchmark-database')
    original = Path(source_cfg['worker']['database']).resolve()
    require(db.resolve() != original and original.parent not in db.resolve().parents, 'database-not-isolated')
    require(cfg['nextcloud']['mount'] != source_cfg['nextcloud']['mount'], 'mount-not-isolated')
    require(len(plan['devices']) == 2 and len(set(plan['devices'])) == 2
            and all(HEX.fullmatch(d) for d in plan['devices']), 'invalid-benchmark-devices')
    require(cfg['worker']['devices'] == plan['devices']
            and cfg['worker']['device_owners'] == {d: plan['phone_uid'] for d in plan['devices']}, 'wrong-device-owners')
    require(cfg['safety'] == dict(test_only=True, allow_writes=True), 'not-test-only')


def client_for(plan, original, use_sudo):
    selected = copy.deepcopy(original)
    selected['config'] = plan['config']
    client = credential.worker_client(selected, use_sudo, credential.source_path())
    require(client.uid == original['worker_uid'], 'worker-identity-mismatch')
    return client


def checked_get(dav, parts):
    code, raw, _ = dav._req('GET', parts)
    require(code == 200, 'lab-resource-unreadable')
    return json.loads(raw)


def create_folder(dav, parts):
    code, _, _ = dav._req('MKCOL', parts, max_response=4096)
    require(code in (201, 405), 'lab-folder-creation-failed')
    return code == 201


def put_json(dav, parts, value, create_only=False):
    headers = {'Content-Type': 'application/json'}
    if create_only:
        headers['If-None-Match'] = '*'
    code, _, _ = dav._req('PUT', parts, canonical(value), headers, max_response=4096)
    require(code in (200, 201, 204), 'lab-publication-failed')
    require(checked_get(dav, parts) == value, 'lab-publication-not-verified')


def seed(path, plan):
    with contextlib.closing(engine.sqlite_db(path)) as db:
        if domain.active(db):
            require(domain.objects(db, 'metadata')[0].get('benchmark_lab') == plan['lab'], 'unowned-lab-database')
            return
        require(engine.state(db)['state_version'] == 0, 'nonempty-unowned-database')
        bootstrap = uuid.uuid4().hex
        operations = [dict(type='unit.create', id=plan['unit'], name='Teststück', symbol='Stk', compatibility_key='count', base_factor='1'),
                      dict(type='product.create', id=uuid.uuid4().hex, name='Laborkontrolle', unit_ids=[plan['unit']], default_unit_id=plan['unit']),
                      dict(type='store.create', id=uuid.uuid4().hex, name='Laborkontrolle'),
                      dict(type='catalog.activate', expected_state_version=3)]
        for seq, op in enumerate(operations, 1):
            opid = uuid.uuid4().hex
            raw = canonical(dict(schema_version=1, device_id=bootstrap, operation_id=opid, sequence=seq,
                                 client_created_at='2026-11-17T00:00:00Z', base_state_version=0, operation=op))
            rec, _ = engine.process(db, raw, bootstrap, seq, opid)
            require(rec['status'] == 'applied', 'lab-seed-failed')
        domain.configure_owners(db, {d: plan['phone_uid'] for d in plan['devices']})
        db.execute('BEGIN IMMEDIATE')
        marker = domain.objects(db, 'metadata')[0]
        marker.update(benchmark_lab=plan['lab'], benchmark_poll_ms=3000, benchmark_run_id='')
        domain.put(db, 'metadata', marker)
        db.execute('UPDATE metadata SET state_version=state_version+1 WHERE singleton=1')
        db.commit()


def share(dav, uid):
    path = '/' + '/'.join(dav.mount)
    def request(method, fields):
        encoded = urllib.parse.urlencode(fields)
        url = dav.base + '/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json'
        if method == 'GET':
            url += '&' + encoded
        req = urllib.request.Request(url, data=encoded.encode() if method == 'POST' else None, method=method,
            headers={'Authorization': dav.authorization, 'OCS-APIRequest': 'true', 'Accept': 'application/json',
                     'Content-Type': 'application/x-www-form-urlencoded'})
        with dav.opener.open(req, timeout=20) as response:
            value = json.loads(response.read(1024 * 1024))['ocs']
        require(value['meta']['statuscode'] in (100, 200), 'lab-sharing-not-confirmed')
        return value['data']
    prior = request('GET', dict(path=path, reshares='true'))
    matches = [s for s in prior if s.get('share_type') in (0, '0') and s.get('share_with') == uid]
    if matches:
        require(len(matches) == 1 and int(matches[0]['permissions']) == 15, 'unexpected-existing-lab-share')
        return
    request('POST', dict(path=path, shareType=0, shareWith=uid, permissions=15))


def prepare(directory, source, use_sudo):
    directory = Path(directory).expanduser().absolute()
    _, original, phone_plan, source_cfg = cloud.load_plan(source)
    with Ledger(directory) as ledger:
        plan = ledger.load()
        if plan is None:
            lab = uuid.uuid4().hex
            devices = [uuid.uuid4().hex for _ in range(2)]
            cfg = copy.deepcopy(source_cfg)
            cfg['nextcloud']['mount'] = 'Tempo-Test-' + lab
            cfg['worker'] = dict(database=str(directory / 'benchmark.sqlite3'), devices=devices,
                                 device_owners={d: next(iter(phone_plan['proposed_phone'].values())) for d in devices}, poll_seconds=3)
            cfg['safety'] = dict(test_only=True, allow_writes=True)
            plan = dict(schema=1, lab=lab, devices=devices, phone_uid=next(iter(phone_plan['proposed_phone'].values())),
                        source=str(Path(source).expanduser().absolute()), config=cfg, unit=uuid.uuid4().hex, phase='allocated')
            ledger.save(plan)  # Durable ownership intent before any possible cloud change.
        validate_plan(plan, directory, source_cfg)
        require(plan['source'] == str(Path(source).expanduser().absolute()), 'source-plan-changed')
        client = client_for(plan, original, use_sudo)
        dav = client.dav
        owner = dict(schema=1, lab=plan['lab'])
        if create_folder(dav, ()):
            put_json(dav, ('benchmark-owner.json',), owner, create_only=True)
        else:
            require(checked_get(dav, ('benchmark-owner.json',)) == owner, 'unowned-existing-lab-root')
        for parts in [('state',), ('inbox',), ('receipts',)] + [(area, d) for area in ('inbox', 'receipts') for d in plan['devices']]:
            create_folder(dav, parts)
        with service.WriterLock(directory / 'benchmark.sqlite3'):
            seed(directory / 'benchmark.sqlite3', plan)
            with contextlib.closing(engine.sqlite_db(directory / 'benchmark.sqlite3')) as db:
                marker = domain.objects(db, 'metadata')[0]
                manifest = dict(schema=1, test_only=True, lab=plan['lab'], dataset=marker['id'], uid=plan['phone_uid'],
                                devices=plan['devices'], unit=plan['unit'])
                if plan['phase'] != 'ready':
                    dav.publish_state(canonical(processor.snapshot_for(db, lambda: datetime.datetime.now(datetime.timezone.utc))))
                    put_json(dav, ('benchmark.json',), manifest)
                else:
                    require(checked_get(dav, ('benchmark.json',)) == manifest, 'lab-manifest-changed')
        share(dav, plan['phone_uid'])
        plan['phase'] = 'ready'; ledger.save(plan)
        return dict(test='beta-speed-lab-prepared', passed=True, phone_folder=plan['config']['nextcloud']['mount'],
                    old_service_changed=False, live_dataset_changed=False, separate_database=True,
                    acl_scope='whole disposable lab shared with test user; no production role-isolation claim')


def validate_control(value, lab):
    require(type(value) is dict and set(value) == {'schema', 'lab', 'run', 'poll_ms', 'action', 'heartbeat'}, 'invalid-control-shape')
    require(value['schema'] == 1 and value['lab'] == lab and type(value['run']) is str and HEX.fullmatch(value['run']), 'wrong-control-lab')
    require(type(value['poll_ms']) is int and value['poll_ms'] in POLLS and value['action'] in ('run', 'report', 'idle')
            and type(value['heartbeat']) is int and 0 <= value['heartbeat'] <= 10000, 'invalid-control-profile')
    return value


def read_control(dav):
    code, raw, _ = dav._req('GET', ('benchmark-control.json',), max_response=8192)
    require(code in (200, 404), 'control-not-readable')
    return code, raw


class PollControl:
    """Only a growing app heartbeat grants a temporary faster cycle pause."""
    def __init__(self):
        self.run = None
        self.heartbeat = -1
        self.expires = 0.0
        self.value = None

    def update(self, value, now):
        changed = value['run'] != self.run
        if changed:
            self.run = value['run']; self.heartbeat = -1
        if value['heartbeat'] > self.heartbeat:
            self.expires = now + 90
            self.heartbeat = value['heartbeat']
        self.value = value
        return changed

    def poll(self, now):
        return self.value['poll_ms'] if self.value and self.value['action'] == 'run' and now < self.expires else 3000


def run(directory, use_sudo, minutes, diagnostics=None):
    diagnostics = diagnostics if diagnostics is not None else Diagnostics()
    directory = Path(directory).expanduser().absolute()
    require(1 <= minutes <= 120, 'invalid-runtime-limit')
    overall = time.monotonic() + minutes * 60
    with Ledger(directory) as ledger:
        plan = ledger.load()
        require(plan is not None and plan['phase'] == 'ready', 'prepare-lab-first')
        _, original, _, source_cfg = cloud.load_plan(plan['source'])
        validate_plan(plan, directory, source_cfg)
        dav = client_for(plan, original, use_sudo).dav
        beta_speed_snapshot.install(dav, lambda event: print(json.dumps(
            dict(test='beta-speed-lab-snapshot', **event)), flush=True))
        request = dav._req
        counters = dict(http_requests=0, http_ms=0.0, cycles=0, applied=0, rejected=0, gaps=0, duplicate=0,
                        lock_responses=0, retry_attempts_started=0, scheduled_retry_wait_ms=0,
                        actual_retry_wait_ms=0, locks_cleared=0)
        def counted(*args, **kwargs):
            before = time.monotonic()
            try:
                response = request(*args, **kwargs)
                if response[0] == 423:
                    counters['lock_responses'] += 1
                return response
            finally:
                counters['http_requests'] += 1
                counters['http_ms'] += (time.monotonic() - before) * 1000
        def retry_event(event):
            if event['kind'] == 'lock_retry_wait':
                counters['scheduled_retry_wait_ms'] += event['scheduled_wait_ms']
            elif event['kind'] == 'lock_retry_started':
                counters['retry_attempts_started'] += 1
            elif event['kind'] == 'lock_retry_wait_finished':
                counters['actual_retry_wait_ms'] += event['actual_wait_ms']
            elif event['kind'] == 'lock_retry_finished' and event['lock_cleared']:
                counters['locks_cleared'] += 1
            print(json.dumps(dict(test='beta-speed-lab-transport', **event)), flush=True)
        service.STOP.clear()
        dav._req = LockRetry(lambda *args, **kwargs: diagnostics.request(counted, *args, **kwargs),
                             service.STOP, overall, retry_event)
        owner = diagnostics.call('owner_check', checked_get, dav, ('benchmark-owner.json',))
        require(owner == dict(schema=1, lab=plan['lab']), 'lab-owner-changed')
        previous_signals = {sig: signal.signal(sig, service._stop) for sig in (signal.SIGINT, signal.SIGTERM)}
        try:
            with service.WriterLock(directory / 'benchmark.sqlite3'), contextlib.closing(engine.sqlite_db(directory / 'benchmark.sqlite3')) as db:
                require(domain.objects(db, 'metadata')[0].get('benchmark_lab') == plan['lab'], 'unowned-database')
                diagnostics.call('preflight', service.preflight, dav, plan['devices'])
                allowed = DiagnosticTransport(service.AllowedTransport(dav, plan['devices']), diagnostics)
                counters = {key: 0 for key in counters}
                controls = PollControl()
                cpu = time.process_time(); started = time.monotonic()
                reported = set()
                while not service.STOP.is_set() and time.monotonic() < overall:
                    code, raw = diagnostics.call('control_read', read_control, dav)
                    if code == 200:
                        control = diagnostics.call('control_validate', lambda: validate_control(json.loads(raw), plan['lab']))
                        if controls.update(control, time.monotonic()):
                            counters = {key: 0 for key in counters}; cpu = time.process_time(); started = time.monotonic()
                    else:
                        control = None
                    poll = controls.poll(time.monotonic())
                    marker = domain.objects(db, 'metadata')[0]
                    if (marker.get('benchmark_run_id'), marker.get('benchmark_poll_ms')) != (controls.run or '', poll):
                        db.execute('BEGIN IMMEDIATE')
                        marker.update(benchmark_run_id=controls.run or '', benchmark_poll_ms=poll)
                        domain.put(db, 'metadata', marker)
                        db.execute('UPDATE metadata SET state_version=state_version+1 WHERE singleton=1'); db.commit()
                    result = diagnostics.call('process_cycle', processor.run_once, db, allowed, lambda: datetime.datetime.now(datetime.timezone.utc))
                    diagnostics.last_completed_version = result['state_version']
                    counters['cycles'] += 1
                    for key in ('applied', 'rejected', 'gaps', 'duplicate'):
                        counters[key] += result[key]
                    if control and control['action'] == 'report' and controls.run not in reported:
                        stats = dict(schema=1, run=controls.run, poll_ms=control['poll_ms'], cpu_ms=(time.process_time()-cpu)*1000,
                                     elapsed_ms=(time.monotonic()-started)*1000, **counters)
                        diagnostics.call('stats_publish', put_json, dav, ('benchmark-stats.json',), stats)
                        reported.add(controls.run)
                    poll = controls.poll(time.monotonic())
                    print(json.dumps(dict(test='beta-speed-lab-cycle', version=result['state_version'], poll_ms=poll,
                                          applied=result['applied'], rejected=result['rejected'])), flush=True)
                    service.STOP.wait(min(poll / 1000, max(0, overall - time.monotonic())))
        finally:
            for sig, handler in previous_signals.items():
                signal.signal(sig, handler)
    return dict(test='beta-speed-lab-stopped', old_service_changed=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('prepare', 'run'))
    p.add_argument('--directory', default=DEFAULT)
    p.add_argument('--source-plan', default=SOURCE)
    p.add_argument('--use-sudo', action='store_true')
    p.add_argument('--enable-writes', action='store_true')
    p.add_argument('--minutes', type=int, default=30)
    args = p.parse_args()
    diagnostics = Diagnostics()
    try:
        require(args.enable_writes, 'explicit-enable-writes-required')
        result = prepare(args.directory, args.source_plan, args.use_sudo) if args.action == 'prepare' else run(args.directory, args.use_sudo, args.minutes, diagnostics=diagnostics)
        print(json.dumps(result, indent=2)); return 0
    except RetryInterrupted:
        print(json.dumps(dict(test='beta-speed-lab-stopped', reason='signal_or_runtime_limit',
                              old_service_changed=False, cloud_changes_possible=args.enable_writes)), flush=True)
        return 0
    except Exception as e:
        # Never print server bodies, URLs, credentials or private plan content.
        report = dict(test='beta-speed-lab', passed=False, error_class=type(e).__name__, error_code=str(e) if type(e) is LabError else 'lab-operation-failed', cloud_changes_possible=args.enable_writes)
        if diagnostics.failure is not None:
            report['diagnostics'] = diagnostics.failure
        print(json.dumps(report), flush=True)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
