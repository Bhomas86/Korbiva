#!/usr/bin/env python3
"""Read-only combined beta-lab audit. Does not lock/reset the running worker's plan."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
import urllib.parse

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import beta_speed_lab as lab
from tools.beta_speed_snapshot import MAX_SNAPSHOT, STATE
from tools import ap11_lab_prepare as prep
from worker import engine, domain, processor, webdav


def block(status, **detail):
    return dict(status=status, **detail)


class Reader:
    def __init__(self, dav, sleep=time.sleep):
        self.dav = dav; self.sleep = sleep; self.events = []

    def request(self, method, parts, label):
        if method not in ('GET', 'PROPFIND'):
            raise ValueError('read-only-method-required')
        for attempt in range(3):
            at = time.monotonic()
            args = dict(max_response=MAX_SNAPSHOT if parts == STATE else webdav.MAX_GET)
            if method == 'PROPFIND':
                args.update(data=webdav.PROPFIND, headers={'Depth': '0'}, max_response=webdav.MAX_XML)
            status, raw, headers = self.dav._req(method, parts, **args)
            self.events.append(dict(method=method, resource=label, http_status=status,
                                    elapsed_ms=round((time.monotonic()-at)*1000)))
            if status != 423 or attempt == 2:
                return status, raw
            self.sleep((.5, 1)[attempt])

    def get_json(self, parts, label):
        status, raw = self.request('GET', parts, label)
        if status != 200:
            return status, None
        return status, webdav._unique_json(raw)


def local_state(path, devices):
    # Do not call engine.sqlite_db: that function creates/migrates tables and sets WAL.
    if not path.is_file() or path.is_symlink():
        raise ValueError('existing-lab-database-required')
    with contextlib.closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=5)) as db:
        db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
        state = engine.state(db)
        rows = []
        for device in devices:
            rows.extend(db.execute('SELECT device_id,sequence,operation_id,receipt FROM operations WHERE device_id=? ORDER BY sequence DESC LIMIT 3', (device,)).fetchall())
        integrity = db.execute('PRAGMA quick_check').fetchone()[0] == 'ok'
        gaps = 0
        for device in devices:
            count, maximum = db.execute('SELECT COUNT(*),COALESCE(MAX(sequence),0) FROM operations WHERE device_id=?', (device,)).fetchone()
            gaps += int(count != maximum or state['processed_sequences'].get(device, 0) != maximum)
        return state, rows, integrity, gaps


def native(plan, original, use_sudo):
    if not use_sudo:
        return block('not_verified', reason='use-sudo-required-for-native-inspection')
    payload = dict(folder=plan['config']['nextcloud']['mount'], worker=original['worker_uid'],
                   phone=plan['phone_uid'], devices=plan['devices'])
    result = subprocess.run(['sudo', '-n', '-u', 'www-data', '--', '/usr/bin/php',
                             '-r', (REPO / 'tools/beta_speed_audit_native.php').read_text().replace('<?php', '', 1)],
                            input=json.dumps(payload), capture_output=True, text=True, timeout=60)
    if result.returncode or len(result.stdout) > 32768:
        return block('not_verified', reason='native-inspection-unavailable')
    value = json.loads(result.stdout)
    # This adapter emits only fixed labels, numeric permissions and exception classes.
    if value.get('inspection_completed') is not True:
        return block('not_verified', reason='native-inspection-failed', error_class=value.get('error_class'))
    rows = value['directories']
    ok = value['share_permissions_15'] and len(rows) == 8 and all(r['passed'] for r in rows) and len(value['file_resources']) == 5 and all(r['passed'] for r in value['file_resources'])
    return block('passed' if ok else 'failed', **value)


def processes(directory):
    found = 0; unreadable = 0
    for proc in Path('/proc').glob('[0-9]*'):
        try:
            argv = (proc / 'cmdline').read_bytes().decode().strip('\0').split('\0')
            if not any(Path(a).name == 'beta_speed_lab.py' for a in argv) or 'run' not in argv:
                continue
            if proc.stat().st_uid != os.getuid():
                unreadable += 1; continue
            selected = Path(lab.DEFAULT).expanduser()
            equals = next((a.split('=', 1)[1] for a in argv if a.startswith('--directory=')), None)
            if equals is not None:
                selected = Path(equals).expanduser()
                if not selected.is_absolute(): selected = (proc / 'cwd').resolve() / selected
            if '--directory' in argv:
                selected = Path(argv[argv.index('--directory')+1]).expanduser()
                if not selected.is_absolute():
                    selected = (proc / 'cwd').resolve() / selected
            if selected.resolve() == directory.resolve():
                found += 1
        except (OSError, ValueError, UnicodeError, IndexError):
            continue
    return block('passed' if found == 1 else 'failed' if found > 1 else 'not_verified',
                 matching_lab_processes=found, other_user_candidates=unreadable,
                 scope='process-presence-only-not-liveness')


def logs(folder, use_sudo):
    if not use_sudo:
        return block('not_verified', reason='use-sudo-required-for-protected-access-logs')
    value = subprocess.run(['sudo', '-n', '--', '/usr/bin/python3', str(REPO / 'tools/beta_speed_audit_logs.py'), folder],
                           capture_output=True, text=True, timeout=20)
    if value.returncode or len(value.stdout) > 32768:
        return block('not_verified', reason='access-log-inspection-unavailable')
    detail = json.loads(value.stdout)
    return block('passed' if detail.get('scanned_files', 0) > 0 and detail.get('responses') else 'not_verified', **detail)


def audit(directory, use_sudo=False, factory=None, inspector=native):
    directory = Path(directory).expanduser().absolute()
    # private_json uses O_NOFOLLOW and validates ownership/mode/size. No Ledger lock/write.
    _, plan = prep.private_json(directory / 'run.json')
    _, original, source_phone, cfg = lab.cloud.load_plan(plan['source'])
    lab.validate_plan(plan, directory, cfg)
    if any(plan['config']['nextcloud'].get(k) != cfg['nextcloud'].get(k) for k in ('url', 'username')):
        raise lab.LabError('audit-source-endpoint-mismatch')
    if plan['phone_uid'] != next(iter(source_phone['proposed_phone'].values())) or plan['phone_uid'] == original['worker_uid']:
        raise lab.LabError('audit-source-phone-mismatch')
    if plan.get('phase') != 'ready':
        raise ValueError('prepared-lab-required')
    client = factory(plan, original, use_sudo) if factory else lab.client_for(plan, original, use_sudo)
    reader = Reader(client.dav)
    results = {}

    def run(name, fn):
        try:
            results[name] = fn()
        except Exception as exc:
            results[name] = block('not_verified', error_class=type(exc).__name__)

    local, receipts, integrity, gaps = local_state(directory / 'benchmark.sqlite3', plan['devices'])
    marker = domain_marker(local)
    bound = any(row.get('id') == plan['unit'] for row in local['data']['units']) and marker.get('benchmark_lab') == plan['lab'] and marker.get('device_owners') == {d: plan['phone_uid'] for d in plan['devices']}
    if not bound:
        raise ValueError('local-lab-binding-mismatch')

    def binding():
        code, owner = reader.get_json(('benchmark-owner.json',), 'owner_marker')
        c2, manifest = reader.get_json(('benchmark.json',), 'manifest')
        expected = dict(schema=1, test_only=True, lab=plan['lab'], dataset=marker['id'],
                        uid=plan['phone_uid'], devices=plan['devices'], unit=plan['unit'])
        return block('passed' if integrity and gaps == 0 and code == c2 == 200 and owner == dict(schema=1, lab=plan['lab']) and manifest == expected else 'failed',
                     separate_database=True, integrity_ok=integrity, sequence_gaps=gaps)
    run('lab_binding', binding)
    if results['lab_binding']['status'] != 'passed':
        return finish(results, reader.events)  # No further remote traversal for an unverified root.

    run('native_permissions', lambda: inspector(plan, original, use_sudo))
    locking = results['native_permissions'].get('locking', {})
    results['locking_backend'] = block(
        'failed' if locking.get('enabled') is False else 'passed' if locking.get('enabled') and locking.get('redis_locking_configured') and locking.get('effective_backend_redis') and locking.get('backend_read_succeeded') else 'not_verified',
        scope='configuration-and-read-only-cache-get-not-proof-of-lock-duration', **locking)
    def folders():
        targets = [('root', ()), ('state', ('state',)), ('inbox', ('inbox',)), ('receipts', ('receipts',))]
        targets += [(f'{area}_{i}', (area, d)) for i, d in enumerate(plan['devices']) for area in ('inbox', 'receipts')]
        checked = []
        for label, parts in targets:
            code, raw = reader.request('PROPFIND', parts, label)
            entries = webdav._xml_entries(raw) if code == 207 else []
            expected = urllib.parse.unquote(urllib.parse.urlsplit(client.dav._url(*parts)).path).rstrip('/')
            exists = len(entries) == 1 and entries[0][1] and urllib.parse.unquote(entries[0][0]).rstrip('/') == expected
            checked.append(dict(resource=label, http_status=code, passed=bool(exists)))
        return block('passed' if all(x['passed'] for x in checked) else 'failed', scope='worker-identity', resources=checked)
    run('worker_folder_access', folders)

    def publication():
        code, remote = reader.get_json(('state', 'current.json'), 'snapshot')
        after = local_state(directory / 'benchmark.sqlite3', plan['devices'])[0]
        if local != after:
            return block('inconclusive', reason='worker-advanced-during-audit')
        if code != 200:
            return block('not_verified', http_status=code)
        stripped = dict(remote); stripped.pop('generated_at', None)
        equal = stripped == local
        return block('passed' if equal and integrity and gaps == 0 else 'inconclusive' if not equal else 'failed',
                     state_version=local['state_version'], snapshot_matches=equal,
                     integrity_ok=integrity, sequence_gaps=gaps, scope='worker-identity')
    run('publication', publication)

    def journal():
        checks = []
        for device, seq, opid, raw in receipts:
            code, remote = reader.get_json(('receipts', device, processor.operation_filename(seq, opid)), 'receipt')
            checks.append((code, code == 200 and remote == json.loads(raw)))
        mismatched = any(code == 200 and not ok for code, ok in checks)
        return block('failed' if mismatched else 'passed' if checks and all(ok for _, ok in checks) else 'inconclusive',
                     sampled_receipts=len(checks), matching_receipts=sum(ok for _, ok in checks), scope='worker-identity-latest-three-per-device')
    run('receipt_sample', journal)
    def control_files():
        code, control = reader.get_json(('benchmark-control.json',), 'control')
        c2, stats = reader.get_json(('benchmark-stats.json',), 'stats')
        valid = code == 200 and lab.validate_control(control, plan['lab']) == control
        if code not in (200, 404) or c2 not in (200, 404):
            return block('not_verified', control_http=code, stats_http=c2)
        stats_match = stats is not None and control is not None and stats.get('run') == control['run']
        return block('passed' if valid else 'not_verified', control_present=code == 200,
                     stats_present=c2 == 200, stats_matches_current_run=stats_match,
                     missing_stats_can_be_normal_before_completed_profile=True)
    run('control_files', control_files)
    run('worker_process', lambda: processes(directory))
    run('http_history', lambda: logs(plan['config']['nextcloud']['mount'], use_sudo))
    results['phone_http_access'] = block('not_verified', reason='phone-credential-not-available-to-server-audit')
    results['app_423_recovery'] = block('not_verified', reason='phone-app-retry-behaviour-not-observable-in-server-audit')
    return finish(results, reader.events)


def domain_marker(state):
    return next(r for r in state['data']['history'] if r.get('record_type') == 'dataset')


def finish(results, events):
    failed = any(r['status'] == 'failed' for r in results.values())
    complete = bool(results) and all(r['status'] == 'passed' for r in results.values())
    return dict(test='beta-speed-lab-combined-audit', status='failed' if failed else 'passed' if complete else 'partial',
                passed=complete, checks=results, http_observations=events,
                phone_http_verified=False, negative_http_write_probes_performed=False, cloud_writes=0, worker_database_mutations=0,
                worker_started=False, locks_deleted=False, accounts_or_payloads_exported=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', default=lab.DEFAULT)
    parser.add_argument('--use-sudo', action='store_true')
    args = parser.parse_args()
    try:
        report = audit(args.directory, args.use_sudo)
    except Exception as exc:
        report = dict(test='beta-speed-lab-combined-audit', status='failed', passed=False,
                      error_class=type(exc).__name__, error_code=str(exc) if type(exc) is lab.LabError else 'audit-unavailable', cloud_writes=0, worker_database_mutations=0)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 2 if report['status'] == 'failed' else 0


if __name__ == '__main__':
    raise SystemExit(main())
