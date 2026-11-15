#!/usr/bin/env python3
"""Complete T-09 in the existing lab: fixed read-only occ calls and fresh DAV probes."""
import argparse
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import subprocess
import sys
import time
import urllib.parse
import uuid
import xml.etree.ElementTree as ET

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_acl_audit as audittool
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_parallel_lab as parallel
from tools import nextcloud_worker_inbox_probe as probe
from tools import model_lab_service_credential as credential
from tools import model_test_cases as cases
from worker import service
from worker.webdav import MAX_XML

require = labtool.require
BITS = {'read': 1, 'write': 2, 'create': 4, 'delete': 8, 'share': 16}
ROOT_PROPERTIES = (b'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" '
                   b'xmlns:nc="http://nextcloud.org/ns"><d:prop><d:resourcetype/>'
                   b'<oc:permissions/><nc:is-mount-root/><nc:group-folder-id/>'
                   b'<nc:acl-enabled/></d:prop></d:propfind>')


def call(client, method, parts, body=None, headers=None):
    return probe.diagnosed('t09.' + method.lower(), client.dav._req, method, tuple(parts), body, headers or {})


def get(client, parts):
    for attempt in range(len(probe.READ_LOCK_DELAYS) + 1):
        result = call(client, 'GET', parts)
        if result[0] != 423 or attempt == len(probe.READ_LOCK_DELAYS):
            return result
        time.sleep(probe.READ_LOCK_DELAYS[attempt])


def etag(headers):
    values = [v for k, v in headers.items() if k.lower() == 'etag']
    require(len(values) == 1 and isinstance(values[0], str), 't09-strong-etag-required')
    value = values[0]
    require(re.fullmatch(r'"[\x21\x23-\x7e]{0,254}"', value) is not None, 't09-strong-etag-required')
    return value


def group_folder(client):
    status, raw, _ = call(client, 'PROPFIND', (), ROOT_PROPERTIES, {'Depth': '0'})
    require(status == 207, 't09-groupfolder-metadata-not-readable')
    expected = urllib.parse.unquote(urllib.parse.urlsplit(client.dav._url()).path)
    _, mount = audittool.metadata(raw, expected, True)
    require(mount is True, 't09-requires-verified-groupfolder-root')
    root = ET.fromstring(raw)
    values = {}
    for ps in root.findall(audittool.DAV + 'response/' + audittool.DAV + 'propstat'):
        if (ps.findtext(audittool.DAV + 'status') or '').split()[1] != '200':
            continue
        for prop in ps.find(audittool.DAV + 'prop'):
            if prop.tag in (audittool.NC + 'group-folder-id', audittool.NC + 'acl-enabled'):
                require(prop.tag not in values and not list(prop), 't09-groupfolder-property-duplicate')
                values[prop.tag] = prop.text
    number = values.get(audittool.NC + 'group-folder-id', '')
    require(number.isdigit() and 0 < int(number) < 2 ** 31, 't09-groupfolder-id-unavailable')
    require(values.get(audittool.NC + 'acl-enabled') in ('true', '1'), 't09-groupfolder-acl-not-enabled')
    return int(number)


def parse_permissions(raw):
    require(isinstance(raw, bytes) and len(raw) <= 4096, 't09-operator-output-invalid')
    try:
        text = raw.decode('utf-8').strip()
    except UnicodeError:
        raise probe.ProbeError('t09-operator-output-invalid') from None
    pattern = r'[+-](?:read|write|create|delete|share)'
    require(re.fullmatch(pattern + r'(?:,\s*' + pattern + r'){4}', text) is not None,
            't09-operator-output-unrecognized')
    parts = re.findall(r'([+-])(read|write|create|delete|share)', text)
    require(len({name for _, name in parts}) == 5, 't09-operator-output-duplicate')
    return {name: sign == '+' for sign, name in parts}


def operator_checks(lab, state, folder_id, args, runner=subprocess.run):
    require(type(folder_id) is int and 0 < folder_id < 2 ** 31, 't09-operator-folder-id-invalid')
    occ, php = Path(args.occ), Path(args.php)
    require(occ.is_absolute() and occ.is_file() and php.is_absolute() and php.is_file(), 't09-occ-or-php-not-found')
    require(re.fullmatch(r'[a-z_][a-z0-9_-]*', args.occ_user) is not None, 't09-occ-user-invalid')
    command = [str(php), str(occ)]
    if args.operator_sudo:
        # No password or PHP diagnostic output reaches JSON. A normal sudo
        # timestamp (also established by the credential read) is sufficient.
        command = ['sudo', '-n', '-u', args.occ_user, '--', *command]
    else:
        require(pwd.getpwuid(os.geteuid()).pw_name == args.occ_user,
                't09-use-operator-sudo-for-www-data')
    uid_b = lab['config']['worker']['device_owners'][lab['config']['worker']['devices'][1]]
    result = []
    for label, parts, _ in audittool.targets(lab, state):
        if label not in ('inbox_A', 'receipts_A', 'receipt_A_file'):
            continue
        # These are the only three fixed relative paths; never enable/change ACLs.
        completed = runner([*command, 'groupfolders:permissions', str(folder_id),
                            '--user', uid_b, '/'.join(parts), '--test'],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False)
        require(completed.returncode == 0, 't09-operator-read-not-confirmed-check-sudo-access')
        permissions = parse_permissions(completed.stdout)
        result.append(dict(account='B', target=label, effective_permissions=permissions,
                           passed=not any(permissions.values())))
    require(len(result) == 3 and all(r['passed'] for r in result), 't09-hidden-resource-permissions-not-denied')
    return result


def binding(lab, clients, previous):
    digest = hashlib.sha256(b''.join(Path(p).read_bytes() for p in
                                    (__file__, audittool.__file__, credential.__file__))).hexdigest()
    return probe.digest([lab['id'], lab['code_hash'], lab['dataset_id'], previous['last_hash'],
                         [c.uid for c in clients], digest])


def file_plan(lab, baseline, namespace, timestamp):
    def ident(label): return uuid.uuid5(uuid.UUID(hex=namespace), label).hex
    result = {}
    for role, device in zip(('A', 'B'), lab['config']['worker']['devices']):
        seq = baseline['processed_sequences'][device] + 1
        for prefix in ('inbox_', 'foreign_create_', 'worker_create_'):
            slot = prefix + role
            oid = ident(slot)
            item = dict(schema_version=1, device_id=device, sequence=seq, operation_id=oid,
                        client_created_at=timestamp, base_state_version=baseline['state_version'],
                        operation=dict(type='entry.quantity.adjust', entry_id=ident('missing-' + slot),
                                       delta='1', unit_id=cases.ident(lab, 'unit')))
            require(all(e['entry_id'] != item['operation']['entry_id'] for e in baseline['data']['entries']),
                    't09-probe-reference-already-exists')
            altered = copy.deepcopy(item); altered['operation']['delta'] = '2'
            result[slot] = dict(parts=['inbox', device, probe.operation_filename(seq, oid)],
                                bodies=[probe.canonical(item).decode(), probe.canonical(altered).decode()])
        for kind in ('receipt_', 'receipt_create_A_', 'receipt_create_B_'):
            slot = kind + role
            result[slot] = dict(parts=['receipts', device, 'T09-' + ident(slot) + '.json'], bodies=[])
    result['state'] = dict(parts=['state', 'T09-' + ident('state') + '.json'], bodies=[])
    for role in ('A', 'B'):
        result['state_create_' + role] = dict(parts=['state', 'T09-' + ident('state-create-' + role) + '.json'], bodies=[])
    for slot, value in result.items():
        if not value['bodies']:
            value['bodies'] = [probe.canonical(dict(test='korbiva-t09-fixture', namespace=namespace,
                                                  slot=slot, variant=i)).decode() for i in (1, 2, 3)]
    require(len({tuple(f['parts']) for f in result.values()}) == len(result), 't09-probe-path-collision')
    return result


def steps():
    result = []
    def add(actor, method, slot, effect, variant=0):
        result.append(dict(actor=actor, method=method, slot=slot, effect=effect, variant=variant))
    add('worker', 'PUT', 'state', 'create')
    add('worker', 'PUT', 'state', 'update', 1)
    for role in ('A', 'B'):
        add(role, 'GET', 'state', 'read')
        add(role, 'PUT', 'state', 'deny', 2)
        add(role, 'DELETE', 'state', 'deny')
        add(role, 'PUT', 'state_create_' + role, 'deny')
    add('worker', 'DELETE', 'state', 'deny')
    for owner in ('A', 'B'):
        slot = 'receipt_' + owner
        add('worker', 'PUT', slot, 'create')
        for role in ('A', 'B'):
            add(role, 'GET', slot, 'hidden' if role == 'B' and owner == 'A' else 'read')
            add(role, 'PUT', slot, 'deny', 1)
            add(role, 'DELETE', slot, 'deny')
            add(role, 'PUT', 'receipt_create_' + role + '_' + owner, 'deny')
        add('worker', 'PUT', slot, 'deny', 1)
        add('worker', 'DELETE', slot, 'deny')
    for owner in ('A', 'B'):
        slot = 'inbox_' + owner
        other = 'B' if owner == 'A' else 'A'
        add(owner, 'PUT', slot, 'create')
        add(owner, 'GET', slot, 'read')
        add(other, 'GET', slot, 'hidden' if other == 'B' else 'read')
        for role in ('A', 'B', 'worker'):
            add(role, 'PUT', slot, 'deny', 1)
        for role in ('A', 'B'):
            add(role, 'DELETE', slot, 'deny')
        add('worker', 'PUT', 'worker_create_' + owner, 'deny')
        add(other, 'PUT', 'foreign_create_' + owner, 'deny')
    for owner in ('A', 'B'):
        add('worker', 'DELETE', 'inbox_' + owner, 'delete')
    return result


def inventory(index):
    values = {}
    for step in steps()[:index]:
        if step['effect'] in ('create', 'update'):
            values[step['slot']] = step['variant']
        elif step['effect'] == 'delete':
            values[step['slot']] = None
    return values


def block(record, store, code):
    record['blocked'] = code
    store.save(record)
    raise probe.ProbeError(code)


def baseline_guard(record, clients):
    for client in clients.values():
        require(probe.digest(client.snapshot()) == probe.digest(record['baseline']), 't09-cloud-state-changed')
    for path, digest in record['protected_receipts']:
        status, raw, _ = get(clients['worker'], path)
        require(status == 200 and probe.digest(raw.decode()) == digest, 't09-existing-receipt-changed')


def current_file(client, fixture):
    status, raw, headers = get(client, fixture['parts'])
    require(status in (200, 404), 't09-control-get-not-confirmed')
    if status == 404:
        return None, None
    matches = [i for i, body in enumerate(fixture['bodies']) if raw == body.encode()]
    require(len(matches) == 1, 't09-fixture-content-changed')
    return matches[0], etag(headers)


def step_guard(record, store, clients, step, pending):
    require(probe.digest(clients['worker'].snapshot()) == probe.digest(record['baseline']), 't09-cloud-state-changed')
    known = inventory(record['index'])
    # Only the current reserved target can be written. Keep both paused inbox
    # probes under observation; all fixtures/protected receipts are checked at
    # entry/resume and completion as well.
    for slot in {step['slot'], 'inbox_A', 'inbox_B'}:
        fixture = record['files'][slot]
        try:
            version, _ = current_file(clients['worker'], fixture)
        except probe.ProbeError as error:
            block(record, store, str(error))
        allowed = {known.get(slot)}
        if slot == step['slot'] and pending['attempted']:
            if step['effect'] in ('create', 'update'): allowed.add(step['variant'])
            elif step['effect'] == 'delete': allowed.add(None)
        if version not in allowed:
            block(record, store, 't09-unexpected-probe-effect-or-foreign-file')
    if record['files'][step['slot']]['parts'][0] == 'inbox':
        for device in record['devices']:
            reserved = {f['parts'][2] for f in record['files'].values() if f['parts'][:2] == ['inbox', device]}
            require(set(clients['worker'].pending(device)) <= reserved, 't09-unrelated-inbox-file')


def execute_step(record, store, clients, step):
    pending = record['pending']
    step_guard(record, store, clients, step, pending)
    fixture = record['files'][step['slot']]
    before = inventory(record['index']).get(step['slot'])
    version, tag = current_file(clients['worker'], fixture)
    effect = step['effect']; method = step['method']
    # Recover a lost positive response without replacing bytes or ETags.
    reconciled = pending['attempted'] and (
        effect in ('create', 'update') and version == step['variant']
        or effect == 'delete' and version is None)
    if reconciled:
        return dict(status=None, positive_response_reconciled=True)
    if method in ('PUT', 'DELETE'):
        if not pending['attempted']:
            pending['headers'] = {'If-None-Match': '*'} if before is None else {'If-Match': tag}
            pending['attempted'] = True
            store.save(record)  # Durable target/body/headers/attempt BEFORE request.
        if before is not None:
            require(pending['headers'] == {'If-Match': tag}, 't09-probe-etag-changed-do-not-rebase')
        else:
            require(pending['headers'] == {'If-None-Match': '*'}, 't09-create-guard-changed')
    body = fixture['bodies'][step['variant']].encode() if method == 'PUT' else None
    status, raw, _ = call(clients[step['actor']], method, fixture['parts'], body, pending['headers'] or {})
    if effect in ('deny', 'hidden'):
        if status in (200, 201, 204):
            block(record, store, 't09-unexpected-access-allowed-stop-before-worker-restart')
        require(status in (403, 404), 't09-denial-not-confirmed-http-' + str(status))
        after, _ = current_file(clients['worker'], fixture)
        if after != before:
            block(record, store, 't09-denied-request-changed-fixture')
    elif effect == 'read':
        require(status == 200 and raw == fixture['bodies'][before].encode(), 't09-positive-read-not-confirmed')
    else:
        wanted = {'create': (201,), 'update': (200, 204), 'delete': (204,)}[effect]
        require(status in wanted, 't09-positive-write-not-confirmed-http-' + str(status))
        after, _ = current_file(clients['worker'], fixture)
        require(after == (None if effect == 'delete' else step['variant']), 't09-positive-effect-not-confirmed')
    return dict(status=status, positive_response_reconciled=False)


def run(lab, clients, original, previous, store, args, operator=operator_checks):
    ordered = [clients['A'], clients['B']]
    audittool.completed_parallel(lab, ordered, original, previous)
    key = binding(lab, list(clients.values()), previous)
    record = store.load()
    audit = audittool.audit(lab, ordered, clients['worker'], original, previous)
    require(audit['passed'], 't09-visible-rights-preflight-failed')
    if record is None:
        state = clients['A'].snapshot()
        gid = group_folder(clients['A'])
        operator_result = operator(lab, state, gid, args)
        namespace = uuid.uuid4().hex
        timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
        files = file_plan(lab, state, namespace, timestamp)
        for value in files.values():
            status, _, _ = get(clients['worker'], value['parts'])
            require(status == 404, 't09-reserved-probe-path-already-exists')
        require(all(not c.pending(d) for c, d in zip(ordered, lab['config']['worker']['devices'])), 't09-inbox-not-empty')
        protected = []
        for label, path, _ in audittool.targets(lab, state):
            if label not in ('receipt_A_file', 'receipt_B_file'): continue
            status, raw, _ = get(clients['worker'], path)
            require(status == 200, 't09-existing-receipt-not-readable')
            protected.append([list(path), probe.digest(raw.decode())])
        record = dict(binding=key, namespace=namespace, timestamp=timestamp, baseline=state,
                      files=files, devices=lab['config']['worker']['devices'],
                      protected_receipts=protected, group_folder_id=gid, operator=operator_result,
                      index=0, results=[], pending=None, blocked=None)
        store.save(record)
    else:
        require(record.get('binding') == key, 't09-resume-binding-mismatch')
        require(group_folder(clients['A']) == record['group_folder_id'], 't09-groupfolder-changed')
        current_operator = operator(lab, record['baseline'], record['group_folder_id'], args)
        require(current_operator == record['operator'], 't09-operator-permissions-changed')
    require(record['binding'] == key, 't09-resume-binding-mismatch')
    require(record['blocked'] is None, 't09-blocked-manual-review-required')
    require(record['files'] == file_plan(lab, record['baseline'], record['namespace'], record['timestamp'])
            and type(record['index']) is int and 0 <= record['index'] <= len(steps())
            and len(record['results']) == record['index'], 't09-record-changed')
    require({r['target'] for r in record['operator']} == {'inbox_A', 'receipts_A', 'receipt_A_file'}
            and len(record['operator']) == 3 and all(r['account'] == 'B' and r['passed'] is True
            and set(r['effective_permissions']) == set(BITS)
            and all(v is False for v in r['effective_permissions'].values()) for r in record['operator']),
            't09-operator-evidence-invalid')
    baseline_guard(record, clients)
    for step in steps()[record['index']:]:
        if record['pending'] is None:
            record['pending'] = dict(step=step, attempted=False, headers=None)
            store.save(record)
        require(record['pending']['step'] == step, 't09-pending-changed')
        result = probe.diagnosed('t09.probe.' + step['actor'] + '.' + step['method'].lower() + '.' + step['slot'],
                                execute_step, record, store, clients, step)
        record['results'].append(dict(**step, **result))
        record.update(index=record['index'] + 1, pending=None)
        store.save(record)
    baseline_guard(record, clients)
    for slot, fixture in record['files'].items():
        version, _ = current_file(clients['worker'], fixture)
        require(version == inventory(len(steps())).get(slot), 't09-final-fixture-state-changed')
    require(all(not clients['worker'].pending(d) for d in record['devices']), 't09-inbox-not-empty-after-probes')
    return dict(test='korbiva-t09-complete', passed=True, t09_complete=True,
                visible_permissions_verified=True, hidden_resources_verified=record['operator'],
                http_probes_completed=len(record['results']), negative_http_write_probes_performed=True,
                probe_results=[dict(account=r['actor'], method=r['method'], target=r['slot'],
                                    expected=r['effect'], http_status=r['status'],
                                    response_reconciled=r['positive_response_reconciled']) for r in record['results']],
                cloud_state_and_acks_preserved=True, existing_receipts_preserved=True,
                client_test_files_deleted=0, worker_test_files_deleted=2,
                retained_new_fixture_files=['state', 'receipt_A', 'receipt_B'],
                inboxes_empty=True, journal_verified=False, app_write_ready=False,
                old_service_actions=[], resume_same_run=True, safe_to_restart_lab_worker=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lab', default=labtool.DEFAULT_LAB)
    parser.add_argument('--use-sudo', action='store_true')
    parser.add_argument('--operator-sudo', action='store_true', help='Only three fixed read-only occ --test calls as www-data')
    parser.add_argument('--occ', default='/var/www/nextcloud/occ')
    parser.add_argument('--php', default='/usr/bin/php')
    parser.add_argument('--occ-user', default='www-data')
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b')
    args = parser.parse_args(argv)
    store = None
    try:
        directory = Path(args.lab).expanduser()
        require(not directory.is_symlink(), 'lab-directory-symlink')
        directory = directory.resolve(); lab = labtool.read_lab(directory)
        database = Path(lab['config']['worker']['database'])
        require(lab['verified'] and lab['started'] and database.is_file() and not database.is_symlink(), 't09-existing-lab-required')
        require((directory / 'client' / 'run.json').is_file() and (directory / 'parallel' / 'run.json').is_file(),
                't09-completed-client-records-required')
        # A running lab worker holds the first lock. The DB writer lock also
        # excludes a direct service invocation using this same test database.
        with probe.Ledger(directory), service.WriterLock(lab['config']['worker']['database']), \
                probe.Ledger(directory / 'client') as prior, parallel.ParallelLedger(directory / 'parallel') as old, \
                parallel.ParallelLedger(directory / 'acl-live') as store:
            original, previous = prior.load(), old.load()
            path = probe.diagnosed('worker.discover_existing_credential', credential.source_path)
            worker = credential.worker_client(lab, args.use_sudo, path)
            clients = {role: labtool.authenticate(lab, role, password) for role, password in
                       [('A', args.password_file_a), ('B', args.password_file_b)]}
            clients['worker'] = worker
            result = run(lab, clients, original, previous, store, args)
    except (Exception, KeyboardInterrupt) as error:
        result = dict(test='korbiva-t09-complete', passed=False, t09_complete=False, resume_same_run=True,
                      error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                      safe_to_restart_lab_worker=False, app_write_ready=False, old_service_actions=[])
        if isinstance(error, probe.DiagnosticFailure):
            result.update(error_code=error.error_code, failed_stage=error.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
