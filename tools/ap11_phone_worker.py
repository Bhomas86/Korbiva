#!/usr/bin/env python3
"""Explicit foreground activation/resume of the approved AP11 phone plan."""
import argparse
import contextlib
import json
from pathlib import Path
import signal
import sqlite3
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools import ap11_phone_acl as audit
from tools import model_lab_service_credential as credential
from tools import nextcloud_worker_inbox_probe as probe
from worker import domain, engine, processor, service


def approved(directory):
    directory, original, plan, cfg, roles = audit.load_plan(directory)
    _, acl = prep.private_json(directory / 'acl-check/run.json')
    result = acl.get('result', {})
    checks = result.get('checks', [])
    prep.require(acl.get('plan_binding') == prep.digest(prep.json_bytes(plan))
                 and result.get('passed') is True and result.get('phone_acl_verified') is True
                 and len(checks) == 27 and all(c.get('passed') is True for c in checks),
                 'passed-bound-phone-acl-report-required')
    binding = prep.digest(prep.json_bytes([plan, cfg]))
    return directory, original, plan, cfg, roles, binding


def local_guard(db, directory, original, plan, cfg, resuming):
    current = prep.database_manifest(db)
    baseline = plan['original']
    prep.require(current['dataset_id'] == baseline['dataset_id'], 'activation-dataset-changed')
    if not resuming:
        prep.require(current == baseline, 'database-changed-before-first-activation')
    prep.require(current['state_version'] >= baseline['state_version'], 'activation-version-rollback')
    prep.require(all(current['processed_sequences'].get(d, -1) >= n
                     for d, n in baseline['processed_sequences'].items()), 'activation-ack-rollback')
    old = original['config']['worker']['device_owners']
    proposed = cfg['worker']['device_owners']
    owners = dict(db.execute('SELECT device_id,uid FROM device_owners'))
    prep.require(all(owners.get(d) == uid for d, uid in old.items())
                 and all(d in old or proposed.get(d) == uid for d, uid in owners.items()),
                 'activation-owner-binding-changed')
    prep.require(set(current['processed_sequences']) <= set(old) | set(proposed), 'unknown-device-ack')
    backup = directory / 'backup.sqlite3'
    prep.require(not backup.is_symlink() and prep.digest(backup.read_bytes()) == plan['backup_sha256'],
                 'original-backup-hash-mismatch')
    with contextlib.closing(sqlite3.connect(backup.as_uri() + '?mode=ro', uri=True)) as archived:
        for row in archived.execute('SELECT * FROM operations'):
            prep.require(db.execute('SELECT * FROM operations WHERE operation_id=?', (row[0],)).fetchone() == row,
                         'original-journal-changed')
    return current


def cloud_guard(client, db, dataset):
    remote = client.dav.read_state()
    prep.require(isinstance(remote, dict), 'existing-cloud-snapshot-required')
    markers = [r for r in remote.get('data', {}).get('history', []) if r.get('record_type') == 'dataset']
    prep.require(len(markers) == 1 and markers[0].get('id') == dataset, 'cloud-dataset-changed')
    processor.cloud_state_is_not_newer(client.dav, db, remote_state=remote)
    local = engine.state(db)
    ack = remote.get('processed_sequences')
    prep.require(isinstance(ack, dict) and all(type(n) is int and n >= 0
                 and n <= local['processed_sequences'].get(d, -1) for d, n in ack.items()),
                 'cloud-ack-newer-than-local')


def preview(directory):
    directory, original, plan, cfg, roles, binding = approved(directory)
    path = directory / 'activation/run.json'
    activation = prep.private_json(path)[1] if path.exists() else None
    prep.require(activation is None or activation.get('binding') == binding, 'activation-plan-binding-mismatch')
    database = Path(cfg['worker']['database'])
    with prep.existing_lock(database.parent / 'run.lock'), prep.existing_lock(Path(str(database) + '.worker-lock')):
        with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            state = local_guard(db, directory, original, plan, cfg, activation is not None)
    return dict(test='ap11-phone-worker-preview', passed=True, action='resume' if activation else 'first-activation',
                current_state_version=state['state_version'], journal_operations=state['operation_count'],
                active_phone_inboxes=2, original_dataset_preserved=True,
                systemd_changes=False, cloud_requests=0, deployment_performed=False, app_write_ready=False)


def run(directory, enable_writes=False, use_sudo=False, factory=None, runner=None, folder=None, execute=None):
    prep.require(enable_writes, 'explicit-enable-writes-required')
    directory, original, plan, cfg, roles, binding = approved(directory)
    database = Path(cfg['worker']['database'])
    with probe.Ledger(directory / 'activation') as record, contextlib.ExitStack() as locks:
        activation = record.load()
        prep.require(activation is None or activation.get('binding') == binding, 'activation-plan-binding-mismatch')
        locks.enter_context(prep.existing_lock(database.parent / 'run.lock'))
        raw, _ = prep.private_json(database.parent / 'run.json')
        prep.require(prep.digest(raw) == plan['original_manifest_sha256'], 'original-lab-plan-changed')
        for relative in ('client/run.json', 'acl-live/run.json'):
            path = database.parent / relative
            if path.exists():
                locks.enter_context(prep.existing_lock(path.parent / 'run.lock'))
                _, value = prep.private_json(path)
                prep.require(value.get('pending') is None, 'unresolved-client-operation')
        with prep.existing_lock(Path(str(database) + '.worker-lock')):
            with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
                db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
                current = local_guard(db, directory, original, plan, cfg, activation is not None)
                selected = json.loads(json.dumps(original)); selected['config'] = cfg
                client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
                prep.require(client.uid == original['worker_uid'], 'worker-ocs-identity-mismatch')
                cloud_guard(client, db, current['dataset_id'])
                service.preflight(client.dav, cfg['worker']['devices'])
                if activation is None:
                    prep.require(all(not client.dav.list_operations(d) for d in cfg['worker']['devices']),
                                 'first-activation-inbox-not-empty')
                import subprocess
                checks = audit.effective_checks(roles, client.uid, (folder or audit.t09.group_folder)(client), runner or subprocess.run)
                prep.require(all(c['passed'] for c in checks), 'effective-phone-acl-changed')
                cloud_guard(client, db, current['dataset_id'])
        if activation is None:
            activation = dict(binding=binding, phase='starting', source_version=current['state_version'])
            record.save(activation)  # Durable BEFORE the first DB mutation; permits crash recovery.
        writable = json.loads(json.dumps(cfg)); writable['safety']['allow_writes'] = True
        def cycle(result):
            if activation['phase'] != 'active':
                activation.update(phase='active', first_confirmed_version=result['state_version'])
                record.save(activation)
                print(json.dumps(dict(test='ap11-phone-worker-active', passed=True,
                                      state_version=result['state_version'], phone_bindings_published=True)), flush=True)
        # Keep the original lab/client locks throughout the run. execute takes
        # the standard canonical DB writer lock itself; never run a copied DB.
        service.STOP.clear()
        previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        for sig in previous:
            signal.signal(sig, service._stop)
        try:
            return (execute or service.execute)(writable, 'run', enable_writes=True, transport=client.dav, on_cycle=cycle)
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'run'))
    parser.add_argument('--plan', default='~/.local/state/korbiva/ap11-phone-plan-01')
    parser.add_argument('--enable-writes', action='store_true')
    parser.add_argument('--use-sudo', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.action == 'preview':
            prep.require(not args.enable_writes and not args.use_sudo, 'preview-is-local-read-only')
            result = preview(args.plan)
        else:
            result = run(args.plan, args.enable_writes, args.use_sudo)
    except Exception as exc:
        result = dict(test='ap11-phone-worker', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__)
        if isinstance(exc, probe.DiagnosticFailure):
            result.update(error_code=exc.error_code, failed_stage=exc.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get('passed', result.get('mode') == 'run') else 2


if __name__ == '__main__':
    raise SystemExit(main())
