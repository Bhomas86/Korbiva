#!/usr/bin/env python3
"""Explicit foreground worker activation/resume for the verified single S10 plan."""
import argparse
import contextlib
import copy
import json
from pathlib import Path
import signal
import sqlite3
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from tools import ap11_phone_worker as previous_worker
from tools import ap12_single_device_cloud as cloud
from tools import ap12_single_device_diagnose as diagnosis
from tools import ap12_single_device_provision as provision
from tools import ap12_single_device_verify as verification
from tools import model_lab_service_credential as credential
from tools import nextcloud_worker_inbox_probe as probe
from worker import domain, engine, processor, service

BINDING_FILES = tuple(dict.fromkeys((*prep.CODE_FILES, 'tools/ap11_lab_prepare.py',
    'tools/ap11_phone_worker.py', 'tools/ap12_single_device.py', 'tools/ap12_single_device_cloud.py',
    'tools/ap12_single_device_diagnose.py', 'tools/ap12_single_device_provision.py',
    'tools/ap12_single_device_verify.py', 'tools/ap12_single_device_worker.py',
    'tools/model_lab_service_credential.py', 'tools/nextcloud_worker_inbox_probe.py',
    'tools/nextcloud_t09.py', 'tools/nextcloud_acl_audit.py', *provision.NATIVE_FILES)))


def approved(directory):
    directory, original, plan, cfg = cloud.load_plan(directory)
    raw, acceptance = prep.private_json(directory / 'provision/run.json')
    evidence_raw, evidence = prep.private_json(directory / 'fresh-acl-verification/run.json')
    verifier_hash = prep.digest(Path(verification.__file__).read_bytes())
    source = prep.digest(b''.join((REPO / p).read_bytes() for p in provision.NATIVE_FILES)
                         + Path(provision.__file__).read_bytes())
    prep.require(acceptance.get('binding') == prep.digest(prep.json_bytes([plan,
                 evidence['result']['groupfolder_id'], source]))
                 and acceptance.get('phase') == 'verified'
                 and acceptance.get('accepted_existing_verified_folders') is True
                 and acceptance.get('phone_acl_verified') is True
                 and acceptance.get('verifier_code_hash') == verifier_hash, 'verified-single-phone-provision-required')
    result = evidence.get('result', {})
    checks = evidence.get('checks', [])
    prep.require(evidence.get('plan_binding') == prep.digest(prep.json_bytes(plan))
                 and evidence.get('verifier_code_hash') == verifier_hash
                 and result.get('passed') is True and result.get('local_provision_record_accepted') is True
                 and result.get('admin_all_directories_readable') is True
                 and bool(checks) and all(c.get('passed') is True for c in checks),
                 'bound-independent-acl-verification-required')
    prep.require(acceptance['native']['directory_ids'] == verification.checked_targets(evidence['native_after']),
                 'accepted-phone-directory-ids-mismatch')
    code_hash = prep.digest(b''.join((REPO / p).read_bytes() for p in BINDING_FILES))
    binding = prep.digest(prep.json_bytes([plan, cfg, prep.digest(raw), prep.digest(evidence_raw), code_hash]))
    return directory, original, plan, cfg, acceptance, result['groupfolder_id'], binding


def local_guard(db, directory, original, plan, cfg, activation):
    # Reuse the established full backup/journal guard with ALL four historical owners.
    selected = copy.deepcopy(original)
    selected['config']['worker']['device_owners'] = plan['existing_owners']
    current = previous_worker.local_guard(db, directory, selected, plan, cfg, activation is not None)
    owners = dict(db.execute('SELECT device_id,uid FROM device_owners'))
    baseline = plan['original']; device, uid = next(iter(plan['proposed_phone'].items()))
    combined = dict(plan['existing_owners'], **{device: uid})
    if owners == plan['existing_owners']:
        prep.require(current == baseline, 'unbound-original-database-changed')
    else:
        prep.require(activation is not None and owners == combined
                     and current['state_version'] >= plan['rehearsal']['state_version'], 'unexpected-activation-owner-set')
        marker = domain.objects(db, 'metadata')[0]
        prep.require(marker.get('device_owners') == combined and marker.get('client_protocol') == 1,
                     'published-database-owner-marker-mismatch')
    prep.require(all(current['processed_sequences'].get(d, -1) == n
                 for d, n in baseline['processed_sequences'].items()), 'historical-device-ack-changed')
    prep.require(set(current['processed_sequences']) <= set(plan['existing_owners']) | {device}, 'unknown-device-ack')
    with contextlib.closing(sqlite3.connect((directory / 'backup.sqlite3').as_uri() + '?mode=ro', uri=True)) as backup:
        old_ids = {r[0] for r in backup.execute('SELECT operation_id FROM operations')}
    additional = [r for r in db.execute('SELECT operation_id,device_id,sequence FROM operations') if r[0] not in old_ids]
    ack = current['processed_sequences'].get(device, 0)
    prep.require(all(r[1] == device for r in additional) and len(additional) == ack
                 and sorted(r[2] for r in additional) == list(range(1, ack + 1)), 'non-single-device-journal-progress')
    if activation is not None:
        prep.require(current['state_version'] >= activation.get('last_confirmed_version', baseline['state_version'])
                     and ack >= activation.get('last_confirmed_sequence', 0), 'activation-confirmed-state-rollback')
    return current


class SingleDeviceTransport:
    """Observe all known inboxes but permit processing only the explicit new device."""
    def __init__(self, dav, plan):
        self.dav = dav; self.plan = plan; self.device = next(iter(plan['proposed_phone']))
        self.allowed = set(plan['existing_owners']) | {self.device}

    def list_devices(self):
        found = self.dav.list_devices()
        prep.require(len(found) == len(set(found)) and self.device in found and set(found) <= self.allowed,
                     'visible-inbox-set-changed')
        for device in found:
            if device != self.device:
                prep.require(not self.dav.list_operations(device), 'historical-inbox-not-empty-do-not-reset')
        return [self.device]

    def own(self, device):
        prep.require(device == self.device, 'foreign-device-transport-operation-forbidden')

    def verify_folder(self, *parts): return self.dav.verify_folder(*parts)
    def list_operations(self, device):
        self.own(device); return self.dav.list_operations(device)
    def read_operation(self, device, filename):
        self.own(device); return self.dav.read_operation(device, filename)
    def publish_receipt(self, device, filename, raw):
        self.own(device); return self.dav.publish_receipt(device, filename, raw)
    def delete_processed(self, device, filename, raw):
        self.own(device); return self.dav.delete_processed(device, filename, raw)

    def validate_snapshot(self, remote):
        prep.require(isinstance(remote, dict) and type(remote.get('state_version')) is int
                     and remote['state_version'] >= self.plan['original']['state_version'], 'cloud-state-below-prepared-baseline')
        markers = [r for r in remote.get('data', {}).get('history', []) if r.get('record_type') == 'dataset']
        prep.require(len(markers) == 1 and markers[0].get('id') == self.plan['original']['dataset_id'], 'cloud-dataset-changed')
        ack = remote.get('processed_sequences', {})
        prep.require(isinstance(ack, dict) and set(ack) <= self.allowed
                     and all(ack.get(d, -1) == n for d, n in self.plan['original']['processed_sequences'].items()),
                     'historical-cloud-ack-changed')

    def read_state(self):
        remote = self.dav.read_state(); self.validate_snapshot(remote); return remote
    def publish_state(self, raw):
        self.validate_snapshot(probe.strict(raw)); return self.dav.publish_state(raw)


def cloud_guard(transport, db, directory, plan):
    remote = transport.read_state()
    processor.cloud_state_is_not_newer(transport, db, remote_state=remote)
    local_ack = engine.state(db)['processed_sequences']
    prep.require(all(type(n) is int and n >= 0 and n <= local_ack.get(d, -1)
                 for d, n in remote['processed_sequences'].items()), 'cloud-ack-newer-than-local')
    if remote['state_version'] == plan['original']['state_version']:
        with contextlib.closing(sqlite3.connect((directory / 'backup.sqlite3').as_uri() + '?mode=ro', uri=True)) as backup:
            prep.require(probe.projection(remote) == engine.state(backup), 'cloud-baseline-projection-changed')
    return remote


def check_native(detail, acceptance, resuming):
    targets = detail.get('new_targets', {})
    prep.require(detail.get('passed') is True and set(targets) == {'inbox', 'receipts'}, 'native-phone-folder-inspection-required')
    prep.require(all(row.get('exists') is True and row.get('is_directory') is True
                     and row.get('cache_id') == acceptance['native']['directory_ids'][area]
                     and (resuming or row.get('empty') is True) for area, row in targets.items()),
                 'accepted-phone-folder-identity-or-first-start-emptiness-changed')
    prep.require(detail.get('admin_all_directories_readable') is True
                 and detail.get('admin_directories_missing_read') == 0
                 and detail.get('unsafe_parent_permission_rows') == 0, 'effective-admin-or-parent-rights-changed')


def preview(directory):
    directory, original, plan, cfg, acceptance, folder_id, binding = approved(directory)
    path = directory / 'activation/run.json'
    activation = prep.private_json(path)[1] if path.exists() else None
    prep.require(activation is None or activation.get('binding') == binding, 'activation-code-or-plan-binding-changed')
    database = Path(cfg['worker']['database'])
    with prep.existing_lock(database.parent / 'run.lock'), prep.existing_lock(Path(str(database.resolve()) + '.worker-lock')):
        with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            current = local_guard(db, directory, original, plan, cfg, activation)
    return dict(test='ap12-single-device-worker-preview', passed=True, state_version=current['state_version'],
                action='resume' if activation else 'first-start', active_phone_inboxes=1,
                preserved_original_bindings=len(plan['existing_owners']), cloud_requests=0,
                deployment_performed=False, app_write_ready=False)


def run(directory, enable_writes=False, use_sudo=False, factory=None, inspector=None, checker=None,
        group_folder=None, execute=None, service_config='/etc/korbiva/worker-run.toml'):
    prep.require(enable_writes, 'explicit-enable-writes-required')
    directory, original, plan, cfg, acceptance, folder_id, binding = approved(directory)
    # Keep the separate old service configuration exact, not merely its DB path.
    source = Path(service_config).expanduser()
    prep.require(source.is_file() and not source.is_symlink()
                 and source.read_bytes() == (directory / 'service-config.toml').read_bytes(), 'separate-service-config-changed')
    database = Path(cfg['worker']['database'])
    with probe.Ledger(directory / 'activation') as record, contextlib.ExitStack() as locks:
        activation = record.load()
        prep.require(activation is None or activation.get('binding') == binding, 'activation-code-or-plan-binding-changed')
        resuming = activation is not None
        locks.enter_context(prep.existing_lock(database.parent / 'run.lock'))
        raw, _ = prep.private_json(database.parent / 'run.json')
        prep.require(prep.digest(raw) == plan['original_manifest_sha256'], 'original-lab-plan-changed')
        for relative in ('client/run.json', 'acl-live/run.json'):
            path = database.parent / relative
            if path.exists() or path.is_symlink():
                prep.require(not path.parent.is_symlink(), 'client-directory-symlink')
                locks.enter_context(prep.existing_lock(path.parent / 'run.lock'))
                _, value = prep.private_json(path)
                prep.require(value.get('pending') is None, 'unresolved-client-operation')
        selected = copy.deepcopy(original); selected['config'] = cfg
        client = None; transport = None
        def preflight_local_and_cloud():
            nonlocal client, transport
            with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
                db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
                current = local_guard(db, directory, original, plan, cfg, activation if resuming else None)
                if client is None:
                    client = factory(selected) if factory else credential.worker_client(selected, use_sudo, credential.source_path())
                    prep.require(client.uid == original['worker_uid'], 'worker-ocs-identity-mismatch')
                    transport = SingleDeviceTransport(client.dav, plan)
                remote = cloud_guard(transport, db, directory, plan)
                prep.require((group_folder or provision.t09.group_folder)(client) == folder_id, 'verified-groupfolder-changed')
                service.preflight(transport, cfg['worker']['devices'])
                if not resuming:
                    prep.require(not transport.list_operations(next(iter(plan['proposed_phone']))), 'first-start-inbox-not-empty')
                owner, worker, admin, users = provision.expected_accounts(original, plan)
                payload = dict(apply=False, folder_id=folder_id, mount=cfg['nextcloud']['mount'],
                               device=next(iter(plan['proposed_phone'])), owner=owner, worker=worker, admin=admin,
                               users=users, expected_projection=probe.projection(remote), completed_ids={})
                check_native((inspector or diagnosis.call_native)(payload), acceptance, resuming)
                rows = (checker or provision.effective_checks)(original, plan, folder_id)
                prep.require(bool(rows) and all(row['passed'] for row in rows), 'effective-phone-acl-changed')
                cloud_guard(transport, db, directory, plan)
                return current
        with prep.existing_lock(Path(str(database.resolve()) + '.worker-lock')):
            current = preflight_local_and_cloud()
        if activation is None:
            activation = dict(binding=binding, phase='starting', source_version=current['state_version'])
            record.save(activation)  # Durable BEFORE the first possible binding COMMIT.
        writable = copy.deepcopy(cfg); writable['safety']['allow_writes'] = True
        def cycle(result):
            # The service has completed verified snapshot/receipt publication.
            with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
                seq = engine.state(db)['processed_sequences'].get(next(iter(plan['proposed_phone'])), 0)
            first = 'first_confirmed_version' not in activation
            changed = (activation.get('phase'), activation.get('last_confirmed_version'),
                       activation.get('last_confirmed_sequence')) != ('active', result['state_version'], seq)
            activation.update(phase='active', last_confirmed_version=result['state_version'], last_confirmed_sequence=seq)
            if first: activation['first_confirmed_version'] = result['state_version']
            if first or changed: record.save(activation)
            if first:
                print(json.dumps(dict(test='ap12-single-device-worker-active', passed=True,
                    state_version=result['state_version'], new_phone_binding_published=True,
                    preserved_original_bindings=len(plan['existing_owners']), active_phone_inboxes=1)), flush=True)
        service.STOP.clear()
        previous_signals = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
        original_sqlite_factory = service.sqlite_db
        def guarded_open(path):
            # execute() holds the canonical WriterLock here, before schema initialization
            # or configure_owners. Recheck the original DB to close the handover race.
            prep.require(Path(path).resolve() == database.resolve(), 'unexpected-worker-database')
            preflight_local_and_cloud()
            return original_sqlite_factory(path)
        service.sqlite_db = guarded_open
        for sig in previous_signals: signal.signal(sig, service._stop)
        try:
            return (execute or service.execute)(writable, 'run', enable_writes=True, transport=transport, on_cycle=cycle)
        finally:
            service.sqlite_db = original_sqlite_factory
            for sig, handler in previous_signals.items(): signal.signal(sig, handler)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('preview', 'run'))
    p.add_argument('--plan', default='~/.local/state/korbiva/ap12-s10-preparation-01')
    p.add_argument('--enable-writes', action='store_true')
    p.add_argument('--use-sudo', action='store_true')
    args = p.parse_args(argv)
    try:
        if args.action == 'preview':
            prep.require(not args.enable_writes and not args.use_sudo, 'preview-is-local-read-only')
            result = preview(args.plan)
        else: result = run(args.plan, args.enable_writes, args.use_sudo)
    except Exception as exc:
        result = dict(test='ap12-single-device-worker', passed=False,
                      error_code=str(exc) if isinstance(exc, (prep.PreparationError, probe.ProbeError)) else type(exc).__name__,
                      old_service_changed=False)
        if isinstance(exc, probe.DiagnosticFailure): result.update(failed_stage=exc.stage, error_code=exc.error_code)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get('passed', result.get('mode') == 'run') else 2


if __name__ == '__main__': raise SystemExit(main())
