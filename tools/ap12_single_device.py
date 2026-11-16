#!/usr/bin/env python3
"""Back up an already advanced domain lab and rehearse ONE additive phone binding.

Local preparation only: no credentials, DAV, ACL changes, original DB commits,
worker starts, or service changes. The resulting config remains write-disabled.
"""
import argparse
import contextlib
import copy
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tomllib
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import ap11_lab_prepare as prep
from worker import domain, engine, service

CODE_FILES = (*prep.CODE_FILES, 'tools/ap12_single_device.py', 'tools/ap11_lab_prepare.py')


def prepare(lab_path, service_config, output, device, uid, expected_version, expected_owners):
    prep.require(engine.valid_hex32(device), 'invalid-new-device-id')
    prep.require(isinstance(uid, str) and uid.strip() == uid and 0 < len(uid) <= 512
                 and not any(ord(c) < 32 for c in uid), 'invalid-account-uid')
    lab_path = Path(lab_path).expanduser()
    info = lab_path.stat()
    prep.require(not lab_path.is_symlink() and stat.S_ISDIR(info.st_mode)
                 and info.st_uid == os.getuid() and not info.st_mode & 0o077,
                 'private-existing-lab-required')
    lab_path = lab_path.resolve()
    database = lab_path / 'worker.sqlite3'
    prep.require(database.is_file() and not database.is_symlink(), 'existing-database-required')
    source = Path(service_config).expanduser()
    prep.require(source.is_file() and not source.is_symlink(), 'existing-service-config-required')
    service_raw = source.read_bytes()
    legacy_service = tomllib.loads(service_raw.decode())
    with contextlib.ExitStack() as locks:
        locks.enter_context(prep.existing_lock(lab_path / 'run.lock'))
        locks.enter_context(prep.existing_lock(Path(str(database) + '.worker-lock')))
        raw, lab = prep.private_json(lab_path / 'run.json')
        prep.require(lab.get('schema_version') == 1 and lab.get('code_hash') == prep.LEGACY_CODE_HASH
                     and lab.get('verified') is True and lab.get('started') is True,
                     'verified-existing-lab-required')
        cfg = lab['config']
        prep.require(cfg['safety'] == dict(test_only=True, allow_writes=True), 'test-lab-only')
        child = 'Fachtest-' + uuid.UUID(hex=lab['id']).hex[:12]
        layout = lab.get('layout', 'nested')
        prep.require(layout in ('nested', 'top-level') and lab['child'] == child, 'lab-target-invalid')
        expected_mount = child if layout == 'top-level' else lab['source_mount'] + '/' + child
        prep.require(cfg['nextcloud']['mount'] == expected_mount
                     and cfg['worker']['database'] == str(database), 'lab-path-binding-mismatch')
        prep.require(Path(legacy_service['worker']['database']).expanduser().resolve() != database
                     and legacy_service['nextcloud']['mount'] != cfg['nextcloud']['mount'],
                     'service-and-lab-must-remain-separated')
        prep.require(all(legacy_service['nextcloud'][k] == cfg['nextcloud'][k] for k in ('url', 'username')),
                     'service-credential-account-mismatch')
        records = {'run.json': raw}
        for relative in ('client/run.json', 'acl-live/run.json'):
            path = lab_path / relative
            if path.exists() or path.is_symlink():
                prep.require(not path.parent.is_symlink(), 'client-directory-symlink')
                locks.enter_context(prep.existing_lock(path.parent / 'run.lock'))
                content, record = prep.private_json(path)
                prep.require(record.get('pending') is None, 'unresolved-client-operation')
                records[relative] = content
        with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True)) as db:
            db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            before = prep.database_manifest(db)
            owners = dict(db.execute('SELECT device_id,uid FROM device_owners'))
            prep.require(before['dataset_id'] == lab['dataset_id'], 'existing-dataset-mismatch')
            prep.require(before['state_version'] == expected_version and len(owners) == expected_owners,
                         'observed-baseline-changed')
            original_owners = cfg['worker']['device_owners']
            prep.require(original_owners and all(owners.get(d) == u for d, u in original_owners.items()),
                         'historical-owner-rebinding')
            prep.require(set(before['processed_sequences']) <= set(owners), 'unknown-historical-device-sequence')
            prep.require(uid in owners.values() and uid != lab.get('worker_uid'), 'existing-phone-account-required')
            prep.require(device not in owners and device not in before['processed_sequences'],
                         'new-device-must-be-unused')
            output = Path(output).expanduser()
            prep.require(output.is_absolute() and not output.is_symlink() and not output.exists(),
                         'fresh-absolute-output-required')
            resolved = output.resolve()
            prep.require(not resolved.is_relative_to(lab_path) and not resolved.is_relative_to(REPO)
                         and not any(p.lower() in ('files', 'nextcloud', 'webdav') for p in resolved.parts),
                         'output-must-be-outside-lab-git-and-sync')
            parent = output.parent.stat()
            prep.require(output.parent.is_dir() and not output.parent.is_symlink()
                         and parent.st_uid == os.getuid(), 'owned-existing-output-parent-required')
            output.mkdir(mode=0o700)
            for relative, content in records.items():
                dest = output / relative
                if dest.parent != output: dest.parent.mkdir(mode=0o700)
                prep.write_private(dest, content)
            prep.write_private(output / 'service-config.toml', service_raw)
            for name in ('backup.sqlite3', 'rehearsal.sqlite3'):
                target = output / name
                prep.write_private(target, b'')
                with contextlib.closing(sqlite3.connect(target)) as copied:
                    db.backup(copied)
                    prep.require(prep.database_manifest(copied) == before, 'backup-verification-failed')
            combined = dict(owners, **{device: uid})
            after = prep.rehearse(output / 'rehearsal.sqlite3', before, combined, allow_owner_additions=True)
            with contextlib.closing(sqlite3.connect(output / 'rehearsal.sqlite3')) as changed:
                rows = lambda conn: conn.execute("SELECT kind,id,body FROM domain_objects WHERE kind != 'metadata' ORDER BY kind,id").fetchall()
                prep.require(rows(db) == rows(changed), 'shopping-data-changed-in-rehearsal')
            candidate = copy.deepcopy(cfg)
            candidate['safety']['allow_writes'] = False
            candidate['worker']['devices'] = [device]
            candidate['worker']['device_owners'] = {device: uid}
            sections = []
            for section, values in candidate.items():
                sections.append('[' + section + ']')
                for key, value in values.items():
                    if key != 'device_owners': sections.append(key + ' = ' + json.dumps(value))
                if section == 'worker':
                    sections += ['[worker.device_owners]', json.dumps(device) + ' = ' + json.dumps(uid)]
            prep.write_private(output / 'worker.toml', ('\n'.join(sections) + '\n').encode())
            prep.require(service.read_config(output / 'worker.toml') == candidate, 'candidate-config-invalid')
            manifest = dict(schema_version=1, purpose='single-device-addition-local-preparation',
                            source_code_hash=prep.digest(b''.join((REPO / p).read_bytes() for p in CODE_FILES)),
                            original_manifest_sha256=prep.digest(raw), original=before, rehearsal=after,
                            existing_owners=owners, proposed_phone={device: uid}, candidate=candidate,
                            backup_sha256=prep.digest((output / 'backup.sqlite3').read_bytes()),
                            cloud_checked=False, phone_acl_verified=False, deployment_performed=False,
                            required_next=['exact cloud/database match and empty visible inboxes',
                                           'new folders and per-user effective ACLs',
                                           'code-bound restart/recovery plan before activation'])
            prep.write_private(output / 'preparation.json', prep.json_bytes(manifest))
            for name in ('backup.sqlite3', 'rehearsal.sqlite3'):
                with (output / name).open('rb') as f: os.fsync(f.fileno())
            prep.write_private(output / 'READY.json', prep.json_bytes(dict(local_preparation_complete=True,
                               backup_verified=True, rehearsal_passed=True, app_write_ready=False)))
            fd = os.open(output, os.O_DIRECTORY)
            try: os.fsync(fd)
            finally: os.close(fd)
    return dict(test='ap12-single-device-preparation', passed=True, state_version=before['state_version'],
                existing_device_bindings=len(owners), proposed_new_devices=1,
                backup_verified=True, rehearsal_passed=True, rehearsal_version=after['state_version'],
                original_dataset_and_data_preserved=True, old_service_changed=False,
                cloud_requests=0, cloud_checked=False, phone_acl_verified=False,
                deployment_performed=False, app_write_ready=False)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lab', default='~/.local/state/korbiva/model-lab')
    p.add_argument('--service-config', default='/etc/korbiva/worker-run.toml')
    p.add_argument('--output', required=True)
    p.add_argument('--expected-version', required=True, type=int)
    p.add_argument('--expected-owners', required=True, type=int)
    args = p.parse_args(argv)
    try:
        uid = input('Verifizierte OCS-Konto-UID aus der neuen App: ').strip()
        device = input('Neue Gerätekennung aus der neuen App: ').strip()
        result = prepare(args.lab, args.service_config, args.output, device, uid,
                         args.expected_version, args.expected_owners)
    except (Exception, KeyboardInterrupt) as exc:
        result = dict(test='ap12-single-device-preparation', passed=False,
                      error_code=str(exc) if isinstance(exc, prep.PreparationError) else type(exc).__name__,
                      deployment_performed=False, app_write_ready=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
