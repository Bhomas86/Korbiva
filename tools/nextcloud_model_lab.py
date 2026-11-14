#!/usr/bin/env python3
"""Prepare/check/run a separate model-v1 test lab; never changes the old service."""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import sys
import time
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_worker_inbox_probe as probe
from tools import model_test_cases as cases
from tools.nextcloud_worker_readiness import config, password_file

DEFAULT_LAB = '~/.local/state/korbiva/model-lab'
LEGACY_PRESTART_HASH = '2e3684dcf85699ebb377bf66a3e5149c731d4f13f3d0e9e5d367ff45025c7f77'
LEGACY_BEHAVIOR_HASH = 'f47e6ec920cab8930a54de5fe81687b0c6da0e3aea3e6f110e4a42959fcce81d'


def require(condition, code):
    if not condition:
        raise probe.ProbeError(code)


def code_hash():
    files = ['worker/engine.py', 'worker/domain.py', 'worker/processor.py', 'worker/service.py',
             'worker/webdav.py', 'tools/model_test_cases.py', 'tools/nextcloud_model_lab.py']
    return hashlib.sha256(b''.join((REPO / name).read_bytes() for name in files)).hexdigest()


def behavior_hash():
    files = ['worker/engine.py', 'worker/domain.py', 'worker/processor.py', 'worker/service.py',
             'worker/webdav.py', 'tools/model_test_cases.py']
    return hashlib.sha256(b''.join((REPO / name).read_bytes() for name in files)).hexdigest()


def prepare(source, directory, users):
    directory = Path(directory).expanduser().resolve()
    with probe.Ledger(directory) as store:
        prior = store.load()
        if prior is not None:
            validate_lab(prior, directory)
            return prior
        require(not (directory / 'worker.sqlite3').exists(), 'unregistered-lab-database')
        namespace = uuid.uuid4().hex
        child = 'Fachtest-' + namespace[:12]
        devices = [uuid.uuid5(uuid.UUID(hex=namespace), 'device-' + name).hex for name in ['A', 'B']]
        worker = dict(nextcloud=dict(url=source['nextcloud']['url'], username=source['nextcloud']['username'],
                                     mount=source['nextcloud']['mount'] + '/' + child),
                      worker=dict(database=str(directory / 'worker.sqlite3'), devices=devices,
                                  device_owners={}, poll_seconds=5), safety=dict(test_only=True, allow_writes=False))
        require(worker['worker']['database'] != source['worker']['database'], 'database-is-not-separated')
        require(not any(p.lower() in ('nextcloud', 'files', 'webdav') for p in directory.parts), 'lab-directory-in-sync-tree')
        lab = dict(schema_version=1, id=namespace, code_hash=code_hash(), source_mount=source['nextcloud']['mount'],
                   child=child, config=worker, users=list(users), verified=False, started=False, dataset_id=None)
        validate_lab(lab, directory)
        store.save(lab)
        return lab


def validate_lab(lab, directory, allow_legacy_prestart=False):
    allowed_hashes = {code_hash()}
    if allow_legacy_prestart:
        allowed_hashes.add(LEGACY_PRESTART_HASH)
    require(lab.get('schema_version') == 1 and lab.get('code_hash') in allowed_hashes, 'lab-code-or-schema-changed')
    uuid.UUID(hex=lab['id'])
    child = 'Fachtest-' + lab['id'][:12]
    require(lab['child'] == child, 'lab-child-mismatch')
    layout = lab.get('layout', 'nested')
    require(layout in ('nested', 'top-level'), 'lab-layout-invalid')
    expected = child if layout == 'top-level' else lab['source_mount'] + '/' + child
    cfg = lab['config']
    require(cfg['nextcloud']['mount'] == expected, 'lab-mount-mismatch')
    require(cfg['worker']['database'] == str(Path(directory).resolve() / 'worker.sqlite3'), 'lab-database-mismatch')
    devices = [cases.ident(lab, 'device-' + name) for name in ['A', 'B']]
    require(cfg['worker']['devices'] == devices and not set(devices) & set(probe.DEVICES), 'lab-device-mismatch')
    require(cfg['safety']['test_only'] is True, 'lab-test-only-required')


def use_top_level(directory):
    """Explicit local-only migration of a known plan before any lab operations."""
    directory = Path(directory).expanduser()
    require(not directory.is_symlink(), 'lab-directory-symlink')
    directory = directory.resolve()
    with probe.Ledger(directory) as store:
        lab = store.load(); require(lab is not None, 'prepare-lab-first')
        validate_lab(lab, directory, allow_legacy_prestart=True)
        already = lab.get('layout') == 'top-level' and lab['code_hash'] == code_hash()
        if not already:
            if lab['code_hash'] == LEGACY_PRESTART_HASH:
                require(behavior_hash() == LEGACY_BEHAVIOR_HASH, 'layout-change-backend-code-changed')
            require(not lab['verified'] and not lab['started'] and lab['dataset_id'] is None,
                    'layout-change-only-before-lab-verification-and-start')
            require(not lab['config']['safety']['allow_writes']
                    and not lab['config']['worker']['device_owners'], 'layout-change-lab-already-provisioned')
            protected = [directory / 'client' / 'run.json'] + [Path(str(directory / 'worker.sqlite3') + suffix)
                        for suffix in ['', '-wal', '-shm', '.worker-lock']]
            require(not any(p.exists() or p.is_symlink() for p in protected), 'layout-change-existing-database-or-outbox')
            lab['layout'] = 'top-level'
            lab['config']['nextcloud']['mount'] = lab['child']
            lab['code_hash'] = code_hash()
            validate_lab(lab, directory)
            store.save(lab)
    return dict(test='korbiva-model-lab-layout', passed=True, layout='top-level',
                nextcloud_relative_mount=lab['child'], changed=not already, devices_preserved=True,
                cloud_requests=0, verified=lab['verified'], started=lab['started'],
                app_write_ready=False, old_service_actions=[])


def read_lab(directory):
    """Atomic writer replacement allows the client to read while worker runs."""
    info = Path(directory).stat()
    require(info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & 0o077, 'lab-directory-not-private')
    fd = os.open(Path(directory) / 'run.json', os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                and not stat.S_IMODE(info.st_mode) & 0o077 and info.st_size <= 65536, 'lab-manifest-not-private')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            lab = probe.strict(stream.read(65537))
    finally:
        os.close(fd)
    validate_lab(lab, directory)
    return lab


def authenticate(lab, role, password_path=None):
    index = {'A': 0, 'B': 1}.get(role)
    user = lab['config']['nextcloud']['username'] if index is None else lab['users'][index]
    secret = probe.diagnosed(role + '.local_password', password_file, password_path,
                             'App-Passwort ' + ('Dienstkonto' if role == 'worker' else 'Konto ' + role) + ' (unsichtbar): ')
    try:
        client = probe.diagnosed(role + '.ocs', probe.Client, lab['config'], user, secret)
    finally:
        del secret
    client.label = role
    return client


def check(lab, clients, worker, acl_checked):
    require(acl_checked, 'operator-acl-review-required')
    require(len({clients[0].uid, clients[1].uid, worker.uid}) == 3, 'three-distinct-identities-required')
    cfg = lab['config']; devices = cfg['worker']['devices']
    require(sorted(probe.diagnosed('worker.list_devices', worker.dav.list_devices)) == sorted(devices), 'lab-inbox-devices-mismatch')
    for label, client, device in zip(['A', 'B'], clients, devices):
        for parts in [(), ('inbox', device), ('state',), ('receipts', device)]:
            role = 'root' if not parts else parts[0]
            probe.diagnosed(label + '.verify_' + role, client.dav.verify_folder, *parts)
        require(not client.pending(device), 'lab-inbox-not-empty')
        probe.diagnosed('worker.verify_inbox_' + label, worker.dav.verify_folder, 'inbox', device)
        probe.diagnosed('worker.verify_receipts_' + label, worker.dav.verify_folder, 'receipts', device)
        if not lab['verified']:
            require(not probe.diagnosed('worker.list_initial_receipts_' + label, worker.dav._list,
                                        ('receipts', device)), 'lab-receipts-not-empty')
    probe.diagnosed('worker.verify_state', worker.dav.verify_folder, 'state')
    owners = dict(zip(devices, [c.uid for c in clients]))
    if lab['verified']:
        require(cfg['worker']['device_owners'] == owners and lab['worker_uid'] == worker.uid, 'lab-identity-changed')
    else:
        require(all(c.read(('state', 'current.json')) is None for c in [*clients, worker]), 'lab-target-already-has-state')
        require(not Path(cfg['worker']['database']).exists(), 'lab-target-already-has-database')
    cfg['worker']['device_owners'] = owners
    lab.update(verified=True, worker_uid=worker.uid)
    # The operator's explicit ACL review enables only this newly generated lab.
    cfg['safety']['allow_writes'] = True


def run_worker(lab, directory, client, save):
    from worker import service, engine, domain
    require(lab['verified'] and client.uid == lab['worker_uid'], 'lab-not-verified-or-worker-changed')
    cfg = lab['config']; database = Path(cfg['worker']['database'])
    service.preflight(client.dav, cfg['worker']['devices'])
    with service.WriterLock(database):
        if not lab['started']:
            require(not database.exists() and client.dav.read_state() is None, 'fresh-lab-target-not-empty')
            connection = engine.sqlite_db(database)
            try:
                lab['dataset_id'] = domain.objects(connection, 'metadata')[0]['id']
                domain.configure_owners(connection, cfg['worker']['device_owners'])
            finally:
                connection.close()
            lab['started'] = True; save(lab)
        else:
            require(database.is_file(), 'lab-database-missing-do-not-recreate')
            # Inspect identity read-only before allowing normal migration/startup.
            import sqlite3
            connection = sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)
            try:
                rows = connection.execute("SELECT body FROM domain_objects WHERE kind='metadata'").fetchall()
                require(len(rows) == 1 and json.loads(rows[0][0])['id'] == lab['dataset_id'], 'lab-dataset-mismatch')
            finally:
                connection.close()
    service.STOP.clear()
    previous = {s: signal.getsignal(s) for s in [signal.SIGINT, signal.SIGTERM]}
    for sig in previous:
        signal.signal(sig, service._stop)
    try:
        return service.execute(cfg, 'run', enable_writes=True, transport=client.dav)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def snapshot(clients):
    states = [c.snapshot() for c in clients]
    for state in states:
        probe.validate_snapshot(state)
    require(states[0] == states[1], 'accounts-snapshot-not-identical')
    return states[0]


def receipt(raw, item, before, expected):
    result = probe.strict(raw)
    require(set(result) == {'schema_version', 'device_id', 'sequence', 'operation_id', 'status', 'state_version',
                            'object_revision', 'code', 'message'}, 'model-receipt-shape')
    expected_version = before['state_version'] + (expected == 'applied')
    expected_fields = dict(schema_version=1, device_id=item['device_id'], sequence=item['sequence'],
                           operation_id=item['operation_id'], status=expected, state_version=expected_version,
                           code=None if expected == 'applied' else 'VERSION_CONFLICT', message=None)
    require(probe.canonical({k: result[k] for k in expected_fields}) == probe.canonical(expected_fields), 'model-receipt-mismatch')
    rev = result['object_revision']
    require((type(rev) is int and rev > 0) if expected == 'applied' else rev is None, 'model-object-revision')
    return result


def confirm(lab, clients, pending, timeout, replay=False):
    item, before = pending['item'], pending['before']
    client = clients[pending['device']]
    filename = probe.operation_filename(item['sequence'], item['operation_id'])
    expected_ack = dict(before['processed_sequences']); expected_ack[item['device_id']] = item['sequence']
    deadline = time.monotonic() + timeout
    while True:
        raw = client.read(('receipts', item['device_id'], filename))
        if raw is not None:
            rec = receipt(raw, item, before, pending['expected'])
            states = [c.snapshot() for c in clients]
            for state in states:
                probe.validate_snapshot(state)
                require(before['state_version'] <= state['state_version'] <= rec['state_version'], 'unrelated-model-version')
            if (states[0] == states[1] and states[0]['state_version'] == rec['state_version']
                    and states[0]['processed_sequences'] == expected_ack
                    and client.read(('inbox', item['device_id'], filename)) is None):
                after = states[0]
                cases.check(pending['step'], before, after, lab)
                if pending['expected'] == 'applied' and after['data']['history']:
                    events = [h for h in after['data']['history'] if h.get('id') == item['operation_id']]
                    if pending['step'] != 'activate':
                        require(len(events) == 1 and events[0]['actor_user_id'] == client.uid
                                and events[0]['operation'] == item['operation'], 'model-actor-or-operation')
                if replay:
                    require(raw.decode() == pending['receipt'] and probe.digest(after) == pending['after_hash'], 'model-replay-changed')
                return raw.decode(), after
        if time.monotonic() >= deadline:
            raise probe.ProbeError('model-confirmation-timeout-resume-same-lab')
        time.sleep(2)


def before_send(clients, pending):
    """A saved request may be retried only on its original or own committed state."""
    item, before = pending['item'], pending['before']
    client = clients[pending['device']]
    filename = probe.operation_filename(item['sequence'], item['operation_id'])
    for state in [c.snapshot() for c in clients]:
        probe.validate_snapshot(state)
        ack = state['processed_sequences']; old = before['processed_sequences']
        require(all(ack.get(d) == value for d, value in old.items() if d != item['device_id'])
                and not set(ack) - set(old) - {item['device_id']}, 'model-unrelated-sequence-before-upload')
        own = ack.get(item['device_id'], 0)
        require(own in (item['sequence'] - 1, item['sequence']), 'model-sequence-before-upload')
        if own == item['sequence'] - 1:
            require(state == before, 'model-state-before-upload-changed')
        else:
            require(state['state_version'] == before['state_version'] + (pending['expected'] == 'applied'), 'model-version-before-upload')
            raw = client.read(('receipts', item['device_id'], filename))
            if raw is not None:
                receipt(raw, item, before, pending['expected'])
            else:
                require(client.read(('inbox', item['device_id'], filename)) == probe.canonical(item), 'model-ack-without-own-bytes')


def test(lab, clients, store, timeout=90):
    require(lab['verified'] and lab['started'], 'lab-check-and-worker-required')
    require([c.uid for c in clients] == [lab['config']['worker']['device_owners'][d]
                                        for d in lab['config']['worker']['devices']], 'lab-client-identity-changed')
    key = probe.digest([lab['id'], lab['code_hash'], lab['dataset_id']])
    record = store.load()
    if record is None:
        state = snapshot(clients)
        require(state['state_version'] == 0 and not state['processed_sequences']
                and not any(state['data'].values()), 'model-test-requires-empty-new-lab')
        record = dict(binding=key, index=0, last_hash=probe.digest(state), pending=None, captures={})
        store.save(record)
    require(record['binding'] == key, 'model-resume-binding-mismatch')
    while record['index'] < len(cases.STEPS):
        step = cases.STEPS[record['index']]
        if record['pending'] is None:
            state = snapshot(clients)
            require(probe.digest(state) == record['last_hash'], 'model-state-changed-outside-test')
            require(all(not c.pending(d) for c, d in zip(clients, lab['config']['worker']['devices'])), 'model-inbox-not-empty')
            device, expected, body = cases.build(step, state, lab, record['captures'])
            did = lab['config']['worker']['devices'][device]
            item = dict(schema_version=1, device_id=did, sequence=state['processed_sequences'].get(did, 0) + 1,
                        operation_id=cases.ident(lab, 'operation-' + step),
                        client_created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                        base_state_version=state['state_version'], operation=body)
            from worker.engine import parse
            parse(probe.canonical(item), did, item['sequence'], item['operation_id'])
            record['pending'] = dict(step=step, device=device, expected=expected, item=item, before=state, phase='upload')
            store.save(record)  # IDs/seq/bytes and original guards BEFORE any network mutation.
        pending = record['pending']; client = clients[pending['device']]; item = pending['item']
        require(pending['step'] == step and item['operation_id'] == cases.ident(lab, 'operation-' + step), 'model-pending-step-mismatch')
        probe.validate_snapshot(pending['before'])
        expected_device, expected_status, expected_body = cases.build(step, pending['before'], lab, record['captures'])
        require(pending['device'] == expected_device and pending['expected'] == expected_status
                and item['operation'] == expected_body and probe.digest(pending['before']) == record['last_hash']
                and item['device_id'] == lab['config']['worker']['devices'][expected_device]
                and item['sequence'] == pending['before']['processed_sequences'].get(item['device_id'], 0) + 1
                and item['base_state_version'] == pending['before']['state_version'], 'model-pending-payload-mismatch')
        filename = probe.operation_filename(item['sequence'], item['operation_id'])
        if pending['phase'] == 'upload':
            if client.read(('receipts', item['device_id'], filename)) is None:
                before_send(clients, pending)
                client.upload(item)
            raw, after = confirm(lab, clients, pending, timeout)
            pending.update(receipt=raw, after_hash=probe.digest(after), phase='replay' if step in ('finish1', 'stale_product') else 'settle')
            store.save(record)
        if pending['phase'] == 'replay':
            client.upload(item)
            raw, after = confirm(lab, clients, pending, timeout, replay=True)
            pending['phase'] = 'settle'; store.save(record)
        # Also validate a saved settlement after a crash before advancing the index.
        raw, after = confirm(lab, clients, pending, timeout, replay=True)
        record['captures'][step] = item['operation']
        record.update(index=record['index'] + 1, last_hash=probe.digest(after), pending=None)
        store.save(record)
    require(probe.digest(snapshot(clients)) == record['last_hash'], 'model-final-state-changed')
    return dict(test='korbiva-isolated-model-v1', passed=True, steps_completed=record['index'],
                model_version=1, two_account_actors_verified=True, revision_conflicts_rejected=True,
                shared_trip=True, origin_preserving_partial_and_undo=True, restore_keeps_cart=True,
                one_trip_two_finalizations=True, archived_amounts_preserved_on_rename=True,
                applied_and_rejected_replay_verified=True, parallel_mutations_tested=False,
                verification_scope='cloud-only', journal_verified=False, app_write_ready=False,
                old_service_actions=[], client_deletes=0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'show', 'check', 'worker', 'test', 'use-top-level'])
    parser.add_argument('--lab', default=DEFAULT_LAB)
    parser.add_argument('--source-config', default='/etc/korbiva/worker-run.toml')
    parser.add_argument('--user-a', default='Thomas'); parser.add_argument('--user-b', default='Test-User')
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b'); parser.add_argument('--worker-password-file')
    parser.add_argument('--acl-checked', action='store_true')
    parser.add_argument('--enable-writes', action='store_true')
    parser.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args(argv)
    try:
        require(5 <= args.timeout <= 300, 'timeout-out-of-range')
        directory = Path(args.lab).expanduser()
        require(not directory.is_symlink(), 'lab-directory-symlink')
        directory = directory.resolve()
        if args.action == 'use-top-level':
            result = use_top_level(directory)
            print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
        if args.action == 'prepare':
            lab = prepare(config(args.source_config), directory, [args.user_a, args.user_b])
        if args.action == 'test':
            lab = read_lab(directory)
            require(lab['verified'] and lab['started'], 'lab-check-and-worker-required')
            clients = [authenticate(lab, role, path) for role, path in [('A', args.password_file_a), ('B', args.password_file_b)]]
            with probe.Ledger(directory / 'client') as client_store:
                result = test(lab, clients, client_store, args.timeout)
            print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
        with probe.Ledger(directory) as store:
            lab = store.load(); require(lab is not None, 'prepare-lab-first'); validate_lab(lab, directory)
            if args.action in ('prepare', 'show'):
                result = dict(test='korbiva-model-lab-plan', prepared=True, cloud_requests=0,
                              nextcloud_child_folder=lab['child'],
                              nextcloud_relative_mount=lab['config']['nextcloud']['mount'],
                              layout=lab.get('layout', 'nested'),
                              folders=['inbox', 'state', 'receipts'] + [area + '/' + d
                              for area in ['inbox', 'receipts'] for d in lab['config']['worker']['devices']],
                              device_roles=dict(zip(['A', 'B'], lab['config']['worker']['devices'])),
                              verified=lab['verified'], started=lab['started'],
                              next_step='Use the exact displayed relative mount; apply per-device ACLs, then run check --acl-checked',
                              app_write_ready=False, old_service_actions=[])
            elif args.action == 'check':
                require(args.acl_checked, 'operator-acl-review-required')
                clients = [authenticate(lab, role, path) for role, path in [('A', args.password_file_a), ('B', args.password_file_b)]]
                worker = authenticate(lab, 'worker', args.worker_password_file)
                check(lab, clients, worker, args.acl_checked); store.save(lab)
                result = dict(test='korbiva-model-lab-check', passed=True, writes_to_nextcloud=False,
                              three_distinct_uids=True, exact_device_folders=True, operator_acl_review=True,
                              app_write_ready=False, old_service_actions=[])
            elif args.action == 'worker':
                require(args.enable_writes, 'explicit-lab-worker-start-required')
                require(lab['verified'], 'lab-check-required-before-worker')
                worker = authenticate(lab, 'worker', args.worker_password_file)
                result = run_worker(lab, directory, worker, store.save)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except (Exception, KeyboardInterrupt) as error:
        result = dict(test='korbiva-model-lab', passed=False, resume_same_lab=True, app_write_ready=False,
                      error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                      old_service_actions=[], client_deletes=0)
        if isinstance(error, probe.DiagnosticFailure):
            result.update(error_code=error.error_code, failed_stage=error.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 2


if __name__ == '__main__':
    raise SystemExit(main())
