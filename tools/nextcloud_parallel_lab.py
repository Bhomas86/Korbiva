#!/usr/bin/env python3
"""T-08: two-account parallel mutations in the existing isolated model lab."""
import argparse
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import time
from decimal import Decimal

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe
from tools import model_test_cases as cases

STEPS = ('units', 'products', 'entries', 'deltas', 'product_names', 'store_names', 'product_units')
CONFLICTS = frozenset(('product_names', 'store_names', 'product_units'))
require = labtool.require


class ParallelLedger(probe.Ledger):
    """A full before-snapshot may exceed the older 64 KiB probe record limit."""
    @probe.at_stage('parallel_record.read')
    def load(self):
        if not self.path.exists() and not self.path.is_symlink():
            return None
        fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                    and not info.st_mode & 0o077 and info.st_size <= 2 * 1024 * 1024,
                    'parallel-record-not-private-or-too-large')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                return probe.strict(stream.read(2 * 1024 * 1024 + 1))
        finally:
            os.close(fd)


def ident(lab, label):
    return cases.ident(lab, 'parallel-v1-' + label)


def binding(lab, clients, predecessor):
    code = hashlib.sha256(Path(__file__).read_bytes()
                          + (REPO / 'tools/nextcloud_worker_inbox_probe.py').read_bytes()).hexdigest()
    return probe.digest([lab['id'], lab['code_hash'], lab['dataset_id'],
                         [c.uid for c in clients], predecessor['last_hash'], code])


def row(state, table, key):
    field = 'entry_id' if table == 'entries' else 'id'
    matches = [x for x in state['data'][table] if x[field] == key]
    require(len(matches) == 1, 'parallel-reference-missing-or-duplicate')
    return matches[0]


def bodies(step, before, lab):
    unit = cases.ident(lab, 'unit')
    product = ident(lab, 'product-A')
    result = []
    for i, role in enumerate(('A', 'B')):
        if step == 'units':
            body = dict(type='unit.create', id=ident(lab, 'unit-' + role),
                        name='Parallel-Testeinheit ' + role, symbol='p' + role.lower(),
                        compatibility_key='volume', base_factor='0.5' if i == 0 else '0.25')
        elif step == 'products':
            body = dict(type='product.create', id=ident(lab, 'product-' + role),
                        name='Parallel-Testprodukt ' + role, unit_ids=[unit], default_unit_id=unit)
        elif step == 'entries':
            body = dict(type='entry.add', entry_id=ident(lab, 'entry-' + role),
                        product_id=ident(lab, 'product-' + role), list_scope='general',
                        store_id=None, quantity='2' if i == 0 else '1', unit_id=unit)
        elif step == 'deltas':
            body = dict(type='entry.quantity.adjust', entry_id=ident(lab, 'entry-A'),
                        delta='1' if i == 0 else '2', unit_id=unit)
        elif step in ('product_names', 'store_names'):
            table = 'products' if step == 'product_names' else 'stores'
            key = product if table == 'products' else cases.ident(lab, 'store4')
            body = dict(type='product.rename' if table == 'products' else 'store.rename',
                        id=key, expected_revision=row(before, table, key)['revision'],
                        name='Parallel-Testname ' + step + ' ' + role)
        elif step == 'product_units':
            body = dict(type='product.units.set', id=product,
                        expected_revision=row(before, 'products', product)['revision'],
                        unit_ids=sorted([unit, ident(lab, 'unit-' + role)]),
                        default_unit_id=ident(lab, 'unit-' + role))
        else:
            raise probe.ProbeError('parallel-step-invalid')
        result.append(body)
    return result


def items_for(step, before, lab):
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    return [dict(schema_version=1, operation_id=ident(lab, step + '-operation-' + role),
                 device_id=device, sequence=before['processed_sequences'].get(device, 0) + 1,
                 client_created_at=now, base_state_version=before['state_version'], operation=body)
            for role, device, body in zip(('A', 'B'), lab['config']['worker']['devices'], bodies(step, before, lab))]


def validate_pending(pending, lab, last_hash, index):
    require(type(index) is int and 0 <= index < len(STEPS), 'parallel-index-invalid')
    require(pending['step'] == STEPS[index] and probe.digest(pending['before']) == last_hash,
            'parallel-pending-before-changed')
    expected = items_for(STEPS[index], pending['before'], lab)
    require(len(pending['items']) == 2, 'parallel-pending-item-count')
    from worker.engine import parse
    for saved, built in zip(pending['items'], expected):
        built['client_created_at'] = saved['client_created_at']
        require(saved == built, 'parallel-pending-payload-changed')
        parse(probe.canonical(saved), saved['device_id'], saved['sequence'], saved['operation_id'])
    require(pending['phase'] in ('upload', 'replay'), 'parallel-pending-phase-invalid')


def oracle(pending, state, clients):
    """Independent observable-state oracle, including either partial commit order.

    This never calls the server reducer. Only the fourteen saved operations can
    explain changes; unrelated catalogs, archive, trips and old history are exact.
    """
    probe.validate_snapshot(state)
    before, items, step = pending['before'], pending['items'], pending['step']
    expected_ack = dict(before['processed_sequences'])
    done = []
    for item in items:
        base = before['processed_sequences'].get(item['device_id'], 0)
        ack = state['processed_sequences'].get(item['device_id'], 0)
        require(type(ack) is int and ack in (base, item['sequence']), 'parallel-unrelated-sequence')
        done.append(ack == item['sequence'])
        if ack or item['device_id'] in expected_ack:
            expected_ack[item['device_id']] = ack
    require(state['processed_sequences'] == expected_ack, 'parallel-unrelated-sequence')
    old_history = {x['id']: x for x in before['data']['history']}
    history = {x['id']: x for x in state['data']['history']}
    require(len(history) == len(state['data']['history'])
            and all(history.get(k) == v for k, v in old_history.items()), 'parallel-old-history-changed')
    events = {k: v for k, v in history.items() if k not in old_history}
    applied = [i for i, item in enumerate(items) if item['operation_id'] in events]
    require(set(events) == {items[i]['operation_id'] for i in applied}
            and all(done[i] for i in applied), 'parallel-unrelated-history')
    require(len(applied) == (min(1, sum(done)) if step in CONFLICTS else sum(done)),
            'parallel-unexpected-applied-count')
    require(state['state_version'] == before['state_version'] + len(applied), 'parallel-unrelated-version')
    order = sorted(applied, key=lambda i: events[items[i]['operation_id']]['state_version'])
    expected = copy.deepcopy(before)
    revisions = {}
    for offset, i in enumerate(order, 1):
        item, event = items[i], events[items[i]['operation_id']]
        body = item['operation']; kind = body['type']
        old_entries = copy.deepcopy(expected['data']['entries'])
        if kind in ('unit.create', 'product.create'):
            table = 'units' if kind == 'unit.create' else 'products'
            value = {k: v for k, v in body.items() if k != 'type'}
            value['revision'] = 1
            expected['data'][table].append(value); revision = 1
        elif kind == 'entry.add':
            value = {k: v for k, v in body.items() if k != 'type'}
            value.update(revision=1, removed=False)
            expected['data']['entries'].append(value); revision = 1
        elif kind == 'entry.quantity.adjust':
            value = row(expected, 'entries', body['entry_id'])
            value['quantity'] = str(Decimal(value['quantity']) + Decimal(body['delta']))
            value['revision'] += 1; revision = value['revision']
        else:
            table = 'stores' if kind == 'store.rename' else 'products'
            value = row(expected, table, body['id'])
            if kind == 'product.units.set':
                value.update(unit_ids=sorted(body['unit_ids']), default_unit_id=body['default_unit_id'])
            else:
                value['name'] = body['name']
            value['revision'] += 1; revision = value['revision']
        revisions[i] = revision
        old = {x['entry_id']: x for x in old_entries}
        new = {x['entry_id']: x for x in expected['data']['entries']}
        changed = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
        timestamp = event.get('at')
        require(isinstance(timestamp, str) and len(timestamp) <= 80, 'parallel-history-timestamp')
        require(datetime.datetime.fromisoformat(timestamp).tzinfo is not None, 'parallel-history-timestamp')
        wanted = dict(id=item['operation_id'], record_type='operation', device_id=item['device_id'],
                      actor_user_id=clients[i].uid, operation=body,
                      state_version=before['state_version'] + offset, planning_session_id=None,
                      planning_capture=kind == 'entry.add', at=timestamp,
                      before_entries=[old[k] for k in changed if k in old],
                      after_entries=[new[k] for k in changed if k in new])
        require(event == wanted, 'parallel-history-actor-or-operation-mismatch')
    for table, rows in expected['data'].items():
        if table == 'history':
            continue
        key = 'entry_id' if table == 'entries' else 'id'
        require(sorted(rows, key=lambda x: x[key]) == sorted(state['data'][table], key=lambda x: x[key]),
                'parallel-business-state-mismatch')
    return done, applied, revisions


def paths(item, area):
    return (area, item['device_id'], probe.operation_filename(item['sequence'], item['operation_id']))


def guard(pending, clients):
    for client in clients:
        oracle(pending, client.snapshot(), clients)
    for i, (client, item) in enumerate(zip(clients, pending['items'])):
        filename = paths(item, 'inbox')[2]
        require(set(client.pending(item['device_id'])) <= {filename}, 'parallel-unrelated-inbox-file')
        raw = client.read(paths(item, 'inbox'))
        require(raw is None or raw == probe.canonical(item), 'parallel-inbox-bytes-differ')
        existing = client.read(paths(item, 'receipts'))
        if existing is not None:
            state = client.snapshot()
            done, applied, revisions = oracle(pending, state, clients)
            require(done[i], 'parallel-receipt-without-confirmed-ack')
            receipt(existing, item, state, pending['before'], i in applied, revisions.get(i))
            if pending['phase'] == 'replay':
                require(existing.decode('utf-8') == pending['receipts'][i], 'parallel-receipt-bytes-changed')


def receipt(raw, item, state, before, applied, revision):
    require(raw is not None, 'parallel-receipt-missing')
    expected = dict(schema_version=1, device_id=item['device_id'], sequence=item['sequence'],
                    operation_id=item['operation_id'], status='applied' if applied else 'rejected',
                    state_version=next(h['state_version'] for h in state['data']['history']
                                       if h['id'] == item['operation_id']) if applied else before['state_version'] + 1,
                    object_revision=revision if applied else None,
                    code=None if applied else 'VERSION_CONFLICT', message=None)
    require(probe.strict(raw) == expected, 'parallel-receipt-mismatch')


def confirm(pending, clients, timeout):
    deadline = time.monotonic() + timeout
    while True:
        states = [c.snapshot() for c in clients]
        checked = [oracle(pending, s, clients) for s in states]
        raw = [c.read(paths(item, 'receipts')) for c, item in zip(clients, pending['items'])]
        if states[0] == states[1] and all(checked[0][0]) and all(x is not None for x in raw):
            state = states[0]; _, applied, revisions = checked[0]
            for i, (item, payload) in enumerate(zip(pending['items'], raw)):
                receipt(payload, item, state, pending['before'], i in applied, revisions.get(i))
            if all(c.read(paths(item, 'inbox')) is None for c, item in zip(clients, pending['items'])):
                require(all(not c.pending(item['device_id']) for c, item in zip(clients, pending['items'])),
                        'parallel-unrelated-inbox-file')
                return state, [r.decode('utf-8') for r in raw]
        if time.monotonic() >= deadline:
            raise probe.ProbeError('parallel-confirmation-timeout-resume-same-lab')
        time.sleep(2)


def predecessor_ready(lab, original):
    key = probe.digest([lab['id'], lab['code_hash'], lab['dataset_id']])
    require(original is not None and original.get('binding') == key
            and original.get('index') == len(cases.STEPS) and original.get('pending') is None,
            'parallel-requires-completed-28-step-lab')


def execute(lab, clients, original, store, timeout=90):
    predecessor_ready(lab, original)
    devices = lab['config']['worker']['devices']
    require(lab['verified'] and lab['started'] and len({c.uid for c in clients}) == 2
            and [c.uid for c in clients] == [lab['config']['worker']['device_owners'][d] for d in devices],
            'parallel-client-identity-changed')
    key = binding(lab, clients, original)
    record = store.load()
    if record is None:
        state = labtool.snapshot(clients)
        require(probe.digest(state) == original['last_hash'], 'parallel-predecessor-state-changed')
        cases.check('archive_store_name', state, state, lab)
        require(all(not c.pending(d) for c, d in zip(clients, devices)), 'parallel-inbox-not-empty')
        record = dict(binding=key, index=0, last_hash=original['last_hash'], pending=None, stages=[])
        store.save(record)
    require(record.get('binding') == key, 'parallel-resume-binding-mismatch')
    require(type(record['index']) is int and 0 <= record['index'] <= len(STEPS)
            and len(record['stages']) == record['index'], 'parallel-index-invalid')
    while record['index'] < len(STEPS):
        if record['pending'] is None:
            state = labtool.snapshot(clients)
            require(probe.digest(state) == record['last_hash'], 'parallel-state-changed-outside-test')
            require(all(not c.pending(d) for c, d in zip(clients, devices)), 'parallel-inbox-not-empty')
            step = STEPS[record['index']]
            record['pending'] = dict(step=step, before=state, items=items_for(step, state, lab),
                                     phase='upload', attempted=False, overlap_observed=False)
            store.save(record)  # Immutable IDs/seq/bytes/guards BEFORE any PUT.
        pending = record['pending']
        validate_pending(pending, lab, record['last_hash'], record['index'])
        guard(pending, clients)
        if pending['phase'] == 'upload':
            first = not pending['attempted']
            pending['attempted'] = True; store.save(record)
            evidence = probe.upload_pair(clients, pending['items'])
            if first:
                pending['overlap_observed'] = evidence['created'] == 2 and evidence['request_intervals_overlap']
                store.save(record)
            after, receipts = confirm(pending, clients, timeout)
            pending.update(after_hash=probe.digest(after), receipts=receipts, phase='replay')
            store.save(record)
        guard(pending, clients)
        probe.upload_pair(clients, pending['items'])
        after, receipts = confirm(pending, clients, timeout)
        require(probe.digest(after) == pending['after_hash'] and receipts == pending['receipts'],
                'parallel-replay-changed')
        record['stages'].append(dict(stage=pending['step'],
                                     initial_request_intervals_overlap=pending['overlap_observed'],
                                     business_outcome_verified=True, byte_identical_receipts_on_replay=True))
        record.update(index=record['index'] + 1, last_hash=probe.digest(after), pending=None)
        store.save(record)
    require(record['pending'] is None, 'parallel-unexpected-pending-after-completion')
    final = labtool.snapshot(clients)
    require(probe.digest(final) == record['last_hash'], 'parallel-final-state-changed')
    overlap = all(x['initial_request_intervals_overlap'] for x in record['stages'])
    return dict(test='korbiva-model-lab-parallel', passed=overlap, stages_completed=len(STEPS),
                logical_operations=14, business_outcomes_verified=True,
                initial_upload_overlap_verified=overlap, parallel_mutations_tested=overlap,
                delta_result='5', separate_second_entry_quantity='1', revision_conflicts_rejected=3,
                actor_uids_verified=True, archive_preserved=True, replay_verified=True,
                stages=record['stages'], resume_same_lab=True, verification_scope='cloud-only',
                journal_verified=False, app_write_ready=False, old_service_actions=[], client_deletes=0)


def diagnose(lab, clients, original, store):
    predecessor_ready(lab, original)
    record = store.load()
    require(record is not None and record['binding'] == binding(lab, clients, original),
            'parallel-record-missing-or-binding-changed')
    pending = record['pending']
    result = dict(test='korbiva-parallel-lab-diagnose', passed=True, stages_completed=record['index'],
                  pending_stage=pending['step'] if pending else None, checks=[], writes_performed=False,
                  client_record_changed=False, app_write_ready=False, old_service_actions=[])
    if pending:
        validate_pending(pending, lab, record['last_hash'], record['index'])
    for i, client in enumerate(clients):
        state = client.snapshot()
        if pending:
            oracle(pending, state, clients)
        else:
            require(probe.digest(state) == record['last_hash'], 'parallel-final-state-changed')
        entry = dict(account='AB'[i], state_version=state['state_version'])
        if pending:
            item = pending['items'][i]
            payload = client.read(paths(item, 'receipts')); inbox = client.read(paths(item, 'inbox'))
            entry.update(receipt_present=payload is not None, inbox_present=inbox is not None,
                         inbox_matches_saved_bytes=inbox is None or inbox == probe.canonical(item))
            require(entry['inbox_matches_saved_bytes'], 'parallel-inbox-bytes-differ')
        result['checks'].append(entry)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('test', 'diagnose'))
    parser.add_argument('--lab', default=labtool.DEFAULT_LAB)
    parser.add_argument('--password-file-a'); parser.add_argument('--password-file-b')
    parser.add_argument('--timeout', type=int, default=90)
    args = parser.parse_args(argv)
    try:
        require(5 <= args.timeout <= 300, 'timeout-out-of-range')
        directory = Path(args.lab).expanduser()
        require(not directory.is_symlink(), 'lab-directory-symlink')
        directory = directory.resolve()
        lab = labtool.read_lab(directory)
        # Same device IDs: exclude the original client and another parallel run.
        require((directory / 'client' / 'run.json').is_file(), 'parallel-requires-completed-28-step-lab')
        with probe.Ledger(directory / 'client') as prior_store:
            original = prior_store.load(); predecessor_ready(lab, original)
            if args.action == 'diagnose':
                require((directory / 'parallel' / 'run.json').is_file(), 'parallel-record-missing')
            with ParallelLedger(directory / 'parallel') as store:
                clients = [labtool.authenticate(lab, role, path) for role, path in
                           [('A', args.password_file_a), ('B', args.password_file_b)]]
                action = execute if args.action == 'test' else diagnose
                result = action(lab, clients, original, store, args.timeout) if args.action == 'test' else action(lab, clients, original, store)
    except (Exception, KeyboardInterrupt) as error:
        result = dict(test='korbiva-model-lab-parallel', passed=False, resume_same_lab=True,
                      error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                      app_write_ready=False, old_service_actions=[], client_deletes=0)
        if isinstance(error, probe.DiagnosticFailure):
            result.update(error_code=error.error_code, failed_stage=error.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
