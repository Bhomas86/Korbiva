#!/usr/bin/env python3
"""Two-account staging inbox/receipt/replay test; no business-data changes."""
import argparse
import concurrent.futures
import datetime
import fcntl
import functools
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import threading
import time
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools.nextcloud_worker_readiness import config, local_state as _local_state, password_file, request, strict
from worker.webdav import NextcloudDav
from worker.processor import operation_filename

DEVICES = ('aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa', 'bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb')
# Six identical GET attempts at most; a locked read never triggers another PUT.
READ_LOCK_DELAYS = (0.25, 0.5, 1.0, 2.0, 4.0)


class ProbeError(Exception):
    pass


class DiagnosticFailure(Exception):
    """Fixed stage labels and exception classes only, never exception messages."""
    def __init__(self, stage, error):
        super().__init__(stage)
        self.stage = stage
        self.error_type = type(error).__name__
        self.error_code = str(error) if isinstance(error, ProbeError) else self.error_type
        self.errno = getattr(error, 'errno', None)


def diagnosed(stage, operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except DiagnosticFailure:
        raise
    except (Exception, KeyboardInterrupt) as error:
        raise DiagnosticFailure(stage, error) from None


def at_stage(stage):
    def decorate(operation):
        @functools.wraps(operation)
        def run(*args, **kwargs):
            return diagnosed(stage, operation, *args, **kwargs)
        return run
    return decorate


def local_state(path):
    return diagnosed('sqlite.read_snapshot', _local_state, path)


def permission_summary(path):
    """Metadata of explicitly selected resources; no paths, names, UIDs or contents."""
    try:
        path = Path(path).expanduser()
        info = path.stat()
        result = dict(exists=True, mode=f'{stat.S_IMODE(info.st_mode):04o}',
                      owned_by_current_user=info.st_uid == os.geteuid(),
                      readable=os.access(path, os.R_OK, effective_ids=True),
                      writable=os.access(path, os.W_OK, effective_ids=True))
        if stat.S_ISDIR(info.st_mode):
            result['searchable'] = os.access(path, os.X_OK, effective_ids=True)
        return result
    except FileNotFoundError:
        return dict(exists=False)
    except Exception as error:
        result = dict(inspectable=False, error_type=type(error).__name__)
        if type(getattr(error, 'errno', None)) is int:
            result['errno'] = error.errno
        return result


def filesystem_summary(args, cfg):
    resources = dict(configuration=permission_summary(args.config))
    if cfg is not None and args.verify_local_db:
        database = Path(cfg['worker']['database'])
        resources.update(database=permission_summary(database), database_parent=permission_summary(database.parent))
    directory = Path(args.run_dir).expanduser()
    resources.update(run_directory=permission_summary(directory), run_record=permission_summary(directory / 'run.json'))
    return resources


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def projection(value):
    return {k: v for k, v in value.items() if k != 'generated_at'}


def validate_snapshot(value):
    from worker.engine import valid_hex32
    arrays = {'stores', 'products', 'units', 'entries', 'trips', 'purchased_entries', 'history', 'presence'}
    if (not isinstance(value, dict) or set(value) != {'schema_version', 'state_version', 'processed_sequences', 'data'}
            or type(value['schema_version']) is not int or value['schema_version'] != 1
            or type(value['state_version']) is not int or value['state_version'] < 0
            or not isinstance(value['processed_sequences'], dict)
            or any(not valid_hex32(d) or type(s) is not int or s < 0 for d, s in value['processed_sequences'].items())
            or not isinstance(value['data'], dict) or set(value['data']) != arrays
            or any(not isinstance(rows, list) for rows in value['data'].values())):
        raise ProbeError('invalid-cloud-snapshot')
    ids = []
    for entry in value['data']['entries']:
        if (not isinstance(entry, dict) or not valid_hex32(entry.get('entry_id'))
                or type(entry.get('revision')) is not int or entry['revision'] < 1
                or type(entry.get('removed')) is not bool):
            raise ProbeError('invalid-cloud-entry')
        ids.append(entry['entry_id'])
    if len(ids) != len(set(ids)):
        raise ProbeError('duplicate-cloud-entry')


@at_stage('sqlite.read_journal')
def journal(path, excluded=()):
    """No candidate sqlite_db(): the live database is ALWAYS opened read-only."""
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=5)
    try:
        db.execute('PRAGMA query_only=ON')
        rows = db.execute('SELECT operation_id,device_id,sequence,payload_sha,status,receipt '
                          'FROM operations ORDER BY operation_id').fetchall()
        prior = [r for r in rows if r[0] not in excluded]
        return digest(prior), {r[0]: r for r in rows if r[0] in excluded}
    finally:
        db.close()


class Client:
    def __init__(self, cfg, user, secret):
        base = cfg['nextcloud']['url'].rstrip('/')
        ocs = request(base + '/ocs/v2.php/cloud/user?format=json', user, secret)['ocs']
        if ocs['meta']['status'] != 'ok' or ocs['meta']['statuscode'] not in (100, 200):
            raise ProbeError('ocs-not-confirmed')
        self.uid = ocs['data']['id']
        self.dav = NextcloudDav(base, self.uid, secret, mount=cfg['nextcloud']['mount'])

    def read(self, parts):
        role = parts[0] if parts[0] in ('state', 'receipts', 'inbox') else 'unknown'
        for attempt in range(len(READ_LOCK_DELAYS) + 1):
            status, body, _ = diagnosed(self.stage('read_' + role), self.dav._req, 'GET', parts)
            if status != 423 or attempt == len(READ_LOCK_DELAYS):
                break
            time.sleep(READ_LOCK_DELAYS[attempt])
        if status == 404:
            return None
        if status != 200:
            raise DiagnosticFailure(self.stage('read_' + role), ProbeError('read-not-confirmed-http-' + str(status)))
        return body

    def snapshot(self):
        raw = self.read(('state', 'current.json'))
        if raw is None:
            raise ProbeError('snapshot-missing')
        return projection(strict(raw))

    def pending(self, device):
        return diagnosed(self.stage('list_inbox'), self.dav.list_operations, device)

    def stage(self, action):
        label = getattr(self, 'label', 'unknown')
        if label not in ('A', 'B'):
            label = 'unknown'
        return 'account_' + label + '.' + action

    def upload(self, item):
        parts = ('inbox', item['device_id'], operation_filename(item['sequence'], item['operation_id']))
        raw = canonical(item)
        start = time.monotonic()
        event = getattr(self, 'upload_event', None)
        if event is not None:
            event.set()
        status, _, _ = diagnosed(self.stage('create_inbox_file'), self.dav._req,
                                 'PUT', parts, raw, {'If-None-Match': '*'})
        end = time.monotonic()
        if status == 201:
            return dict(result='created', start=start, end=end)
        # Create-only ACLs may return 403 instead of 412 for an existing file.
        if status in (403, 412) and self.read(parts) == raw:
            return dict(result='existing_identical', start=start, end=end)
        raise ProbeError('upload-not-confirmed')


class Ledger:
    """Private, fsynced resume record and exclusive lock; never stores secrets."""
    @at_stage('run_record.open_directory_and_lock')
    def __init__(self, directory):
        self.directory = Path(directory).expanduser()
        if self.directory.is_symlink():
            raise ProbeError('run-directory-symlink')
        self.directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        info = self.directory.stat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ProbeError('run-directory-not-private')
        self.lock = os.open(self.directory / 'run.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            os.close(self.lock)
            raise
        self.path = self.directory / 'run.json'

    def __enter__(self):
        return self

    def __exit__(self, *args):
        os.close(self.lock)

    @at_stage('run_record.read')
    def load(self):
        if not self.path.exists() and not self.path.is_symlink():
            return None
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > 65536:
                raise ProbeError('run-record-not-private')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                return strict(stream.read(65537))
        finally:
            os.close(fd)

    @at_stage('run_record.write')
    def save(self, value):
        temporary = self.directory / ('save-' + uuid.uuid4().hex)
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        try:
            with os.fdopen(fd, 'wb', closefd=False) as stream:
                stream.write(canonical(value)); stream.flush(); os.fsync(fd)
            os.replace(temporary, self.path)
            directory_fd = os.open(self.directory, os.O_DIRECTORY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            os.close(fd)
            if temporary.exists():
                temporary.unlink()


def binding(cfg, clients):
    return digest([cfg['nextcloud']['url'], cfg['nextcloud']['mount'], cfg['worker']['database'],
                   [c.uid for c in clients], list(DEVICES)])


def preflight(cfg, clients):
    if len({c.uid for c in clients}) != 2:
        raise ProbeError('two-distinct-uids-required')
    if set(cfg['worker']['devices']) != set(DEVICES) or len(cfg['worker']['devices']) != 2:
        raise ProbeError('unexpected-device-configuration')
    for device, client in zip(DEVICES, clients):
        owner = cfg['worker'].get('device_owners', {}).get(device)
        if owner is not None and owner != client.uid:
            raise ProbeError('device-owner-mismatch')
    if cfg['safety'].get('allow_writes') is not True or not any('test' in p.lower() for p in cfg['nextcloud']['mount'].split('/')):
        raise ProbeError('writable-test-configuration-required')


def prepare(cfg, clients, store, verify_local_db=True):
    current = store.load()
    key = binding(cfg, clients)
    if current is not None:
        if current.get('binding') != key:
            raise ProbeError('resume-binding-mismatch')
        validate_record(current)
        if verify_local_db and current.get('journal_hash') is None:
            raise ProbeError('local-journal-baseline-not-available')
        return current
    if any(c.pending(d) for c, d in zip(clients, DEVICES)):
        raise ProbeError('inbox-not-empty')
    before = clients[0].snapshot()
    validate_snapshot(before)
    if any(c.snapshot() != before for c in clients):
        raise ProbeError('initial-snapshot-not-identical')
    if any(before['data'][k] for k in before['data'] if k != 'entries'):
        raise ProbeError('legacy-test-only')
    prior_hash = None; journal_count = None
    if verify_local_db:
        local, summary = local_state(cfg['worker']['database'])
        if summary['integrity'] != 'ok' or local != before:
            raise ProbeError('initial-snapshot-not-identical')
        prior_hash, _ = journal(cfg['worker']['database'])
        after, after_summary = local_state(cfg['worker']['database'])
        if after != before or after_summary != summary:
            raise ProbeError('initial-database-moving')
        journal_count = summary['journal_operations']
    used = {e['entry_id'] for e in before['data']['entries']}
    items = []
    for device in DEVICES:
        entry = uuid.uuid4().hex
        if entry in used:
            raise ProbeError('test-id-collision')
        used.add(entry)
        items.append(dict(schema_version=1, operation_id=uuid.uuid4().hex, device_id=device,
                          sequence=before['processed_sequences'].get(device, 0) + 1,
                          client_created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
                          base_state_version=before['state_version'], operation=dict(type='entry.quantity.set',
                          entry_id=entry, quantity=None, unit_id=None, expected_revision=1)))
    record = dict(binding=key, phase='initial', items=items, data_hash=digest(before['data']),
                  version=before['state_version'], ack=before['processed_sequences'],
                  journal_count=journal_count, journal_hash=prior_hash)
    validate_record(record)
    store.save(record)  # durable IDs, sequences and exact payload BEFORE any PUT
    return record


def validate_record(record):
    from worker.engine import parse
    if record.get('phase') not in ('initial', 'replay', 'done') or len(record.get('items', [])) != 2:
        raise ProbeError('invalid-resume-record')
    for device, item in zip(DEVICES, record['items']):
        parse(canonical(item), device, item['sequence'], item['operation_id'])
        op = item['operation']
        if (set(op) != {'type', 'entry_id', 'quantity', 'unit_id', 'expected_revision'} or
                op['type'] != 'entry.quantity.set' or op['quantity'] is not None or op['unit_id'] is not None or
                op['expected_revision'] != 1 or item['sequence'] != record['ack'].get(device, 0) + 1 or
                item['base_state_version'] != record['version']):
            raise ProbeError('unsafe-resume-operation')
    if len({i['operation']['entry_id'] for i in record['items']}) != 2:
        raise ProbeError('invalid-resume-targets')


def check_safe_resume(cfg, clients, record, verify_local_db=True):
    """Detect other writers or changed targets before sending a saved operation."""
    if not verify_local_db:
        expected_ack = dict(record['ack'])
        expected_ack.update({i['device_id']: i['sequence'] for i in record['items']})
        targets = {i['operation']['entry_id'] for i in record['items']}
        for client, item in zip(clients, record['items']):
            remote = client.snapshot()
            validate_snapshot(remote)
            if remote['state_version'] != record['version'] or digest(remote['data']) != record['data_hash']:
                raise ProbeError('cloud-business-state-changed')
            if targets & {e['entry_id'] for e in remote['data']['entries']}:
                raise ProbeError('test-target-now-exists')
            ack = remote['processed_sequences']
            if any(d not in ack for d in record['ack']) or any(
                    not record['ack'].get(d, 0) <= s <= expected_ack.get(d, -1) for d, s in ack.items()):
                raise ProbeError('cloud-sequence-not-compatible')
            filename = operation_filename(item['sequence'], item['operation_id'])
            if any(name != filename for name in client.pending(item['device_id'])):
                raise ProbeError('unrelated-pending-operation')
            raw = client.read(('receipts', item['device_id'], filename))
            if raw is not None:
                validate_receipt(strict(raw), item, record['version'])
            elif ack.get(item['device_id'], 0) == item['sequence']:
                pending = client.read(('inbox', item['device_id'], filename))
                if pending != canonical(item):
                    raise ProbeError('ack-without-own-operation-evidence')
        return
    state, summary = local_state(cfg['worker']['database'])
    if summary['integrity'] != 'ok' or state['state_version'] != record['version'] or digest(state['data']) != record['data_hash']:
        raise ProbeError('business-state-changed')
    opids = [i['operation_id'] for i in record['items']]
    previous_hash, own = journal(cfg['worker']['database'], opids)
    if previous_hash != record['journal_hash'] or summary['journal_operations'] != record['journal_count'] + len(own):
        raise ProbeError('unrelated-journal-change')
    for client, item in zip(clients, record['items']):
        device = item['device_id']
        if any(e['entry_id'] == item['operation']['entry_id'] for e in state['data']['entries']):
            raise ProbeError('test-target-now-exists')
        filename = operation_filename(item['sequence'], item['operation_id'])
        if any(name != filename for name in client.pending(device)):
            raise ProbeError('unrelated-pending-operation')
        if item['operation_id'] in own:
            row = own[item['operation_id']]
            if row[1:5] != (device, item['sequence'], hashlib.sha256(canonical(item)).hexdigest(), 'rejected'):
                raise ProbeError('journal-operation-mismatch')
            validate_receipt(strict(row[5]), item, record['version'])
    expected_ack = dict(record['ack'])
    for item in record['items']:
        if item['operation_id'] in own:
            expected_ack[item['device_id']] = item['sequence']
    if state['processed_sequences'] != expected_ack:
        raise ProbeError('unexpected-device-sequence')
    for client in clients:
        remote = client.snapshot()
        if remote.get('schema_version') != 1 or remote.get('state_version') != record['version'] or digest(remote.get('data')) != record['data_hash']:
            raise ProbeError('cloud-business-state-changed')
        remote_ack = remote.get('processed_sequences')
        if not isinstance(remote_ack, dict) or any(
                type(seq) is not int or not record['ack'].get(device, 0) <= seq <= expected_ack.get(device, -1)
                for device, seq in remote_ack.items()) or any(
                device not in remote_ack for device in record['ack']):
            raise ProbeError('cloud-sequence-not-compatible')


def validate_receipt(receipt, item, version):
    expected = dict(schema_version=1, device_id=item['device_id'], sequence=item['sequence'],
                    operation_id=item['operation_id'], status='rejected', state_version=version,
                    object_revision=None, code='ENTITY_NOT_FOUND', message=None)
    if canonical(receipt) != canonical(expected):
        raise ProbeError('receipt-not-expected-rejection')


def upload_pair(clients, items):
    barrier = threading.Barrier(2)
    def send(client, item):
        barrier.wait(timeout=10)
        return client.upload(item)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send, c, i) for c, i in zip(clients, items)]
        # Observe BOTH futures, including when just one upload failed/was ambiguous.
        results = []; errors = []
        for future in futures:
            try:
                results.append(future.result())
            except Exception as error:
                errors.append(error)
        if errors:
            raise errors[0]
    return dict(created=sum(r['result'] == 'created' for r in results),
                request_intervals_overlap=max(r['start'] for r in results) < min(r['end'] for r in results))


def await_confirmation(cfg, clients, record, timeout, verify_local_db=True):
    deadline = time.monotonic() + timeout
    while True:
        ready = True; receipts = []
        for client, item in zip(clients, record['items']):
            filename = operation_filename(item['sequence'], item['operation_id'])
            raw = client.read(('receipts', item['device_id'], filename))
            if raw is None:
                ready = False
            else:
                validate_receipt(strict(raw), item, record['version']); receipts.append(raw.decode())
            if client.read(('inbox', item['device_id'], filename)) is not None:
                ready = False
        if ready:
            check_safe_resume(cfg, clients, record, verify_local_db)
            expected = dict(record['ack'])
            expected.update({i['device_id']: i['sequence'] for i in record['items']})
            snapshots = [c.snapshot() for c in clients]
            for snapshot in snapshots:
                validate_snapshot(snapshot)
            complete = (snapshots[0] == snapshots[1] and snapshots[0]['processed_sequences'] == expected
                        and snapshots[0]['state_version'] == record['version']
                        and digest(snapshots[0]['data']) == record['data_hash'])
            if verify_local_db:
                local, summary = local_state(cfg['worker']['database'])
                complete = (complete and local == snapshots[0]
                            and summary['journal_operations'] == record['journal_count'] + 2)
            if complete:
                return receipts
        if time.monotonic() >= deadline:
            raise ProbeError('confirmation-timeout-resume-same-run')
        time.sleep(2)


def execute(cfg, clients, store, timeout=90, verify_local_db=True):
    preflight(cfg, clients)
    record = prepare(cfg, clients, store, verify_local_db)
    check_safe_resume(cfg, clients, record, verify_local_db)
    if record['phase'] == 'done':
        receipts = await_confirmation(cfg, clients, record, timeout, verify_local_db)
        if receipts != record['receipts']:
            raise ProbeError('receipt-bytes-changed-on-replay')
        replay = record['report']['replay_uploads']
    if record['phase'] == 'initial':
        record['initial_uploads'] = upload_pair(clients, record['items'])
        receipts = await_confirmation(cfg, clients, record, timeout, verify_local_db)
        record.update(phase='replay', receipts=receipts)
        store.save(record)
    if record['phase'] != 'done':
        check_safe_resume(cfg, clients, record, verify_local_db)
        replay = upload_pair(clients, record['items'])
        receipts = await_confirmation(cfg, clients, record, timeout, verify_local_db)
    if receipts != record['receipts']:
        raise ProbeError('receipt-bytes-changed-on-replay')
    result = dict(test='korbiva-live-inbox-replay', passed=True, app_write_ready=False,
                  two_distinct_uids=True, initial_uploads=record['initial_uploads'], replay_uploads=replay,
                  rejected_receipts=2, rejection_code='ENTITY_NOT_FOUND',
                  journal_operations_added=2 if verify_local_db else None, journal_verified=verify_local_db,
                  business_data_preserved=True, state_version=record['version'],
                  byte_identical_receipts_on_replay=True, inboxes_empty=True,
                  snapshots_identical_for_both_accounts=True,
                  sqlite_cloud_identical_for_both_accounts=True if verify_local_db else None,
                  live_database_open_mode='ro' if verify_local_db else 'not_opened',
                  verification_scope='cloud-and-local-sqlite' if verify_local_db else 'cloud-only',
                  service_actions=[], client_deletes=0)
    record.update(phase='done', report=result); store.save(record)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='/etc/korbiva/worker-run.toml')
    parser.add_argument('--run-dir', default='~/.local/state/korbiva/live-inbox-probe')
    parser.add_argument('--user-a', default='Thomas'); parser.add_argument('--user-b', default='Test-User')
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b')
    parser.add_argument('--timeout', type=int, default=90)
    parser.add_argument('--verify-local-db', action='store_true', help='Optionaler zusätzlicher SQLite-/Journalvergleich; braucht vorhandenes lokales Leserecht')
    args = parser.parse_args(argv)
    cfg = None
    upload_event = threading.Event()
    try:
        if not 5 <= args.timeout <= 300:
            raise ProbeError('timeout-out-of-range')
        cfg = diagnosed('configuration.read', config, args.config)
        if args.verify_local_db:
            diagnosed('preflight.local_database', local_state, cfg['worker']['database'])
        with Ledger(args.run_dir) as store:
            store.load()  # an unreadable existing resume record must not trigger login prompts
            clients = []
            for user, path, label in [(args.user_a, args.password_file_a, 'A'), (args.user_b, args.password_file_b, 'B')]:
                secret = diagnosed('account_' + label + '.read_local_password', password_file,
                                   path, 'App-Passwort Konto ' + label + ' (unsichtbar): ')
                try:
                    client = diagnosed('account_' + label + '.ocs', Client, cfg, user, secret)
                    client.label = label
                    client.upload_event = upload_event
                    clients.append(client)
                finally:
                    del secret
            result = diagnosed('probe.execute', execute, cfg, clients, store, args.timeout,
                               verify_local_db=args.verify_local_db)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 0
    except (Exception, KeyboardInterrupt) as error:
        result = dict(test='korbiva-live-inbox-replay', passed=False, app_write_ready=False,
                      resume_same_run=True, service_actions=[], client_deletes=0,
                      error_code=str(error) if isinstance(error, ProbeError) else type(error).__name__)
        if isinstance(error, DiagnosticFailure):
            result.update(error_code=error.error_code, error_type=error.error_type,
                          failed_stage=error.stage)
            if type(error.errno) is int:
                result['errno'] = error.errno
        result['upload_attempted_this_invocation'] = upload_event.is_set()
        result['filesystem'] = filesystem_summary(args, cfg)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return 2


if __name__ == '__main__':
    raise SystemExit(main())
