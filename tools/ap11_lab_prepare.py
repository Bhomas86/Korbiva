#!/usr/bin/env python3
"""Inspect/back up the existing AP11 lab; rehearse new code on a COPY only."""
import argparse
import contextlib
import copy
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import stat
import sys
import tomllib
import uuid

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from worker import domain, engine

# Reviewed source fingerprint from both 875e244059346bb142f38814adfef5a3afee76f5
# and 5ec6e0b649b1f825d1335423e491b6479698ea46. Never rewrite the old manifest.
LEGACY_CODE_HASH = '229449b5c7fddd62ac0b3339e4af385bb31074beeabda7570f3406d8adee82ee'
CODE_FILES = ('worker/engine.py', 'worker/domain.py', 'worker/processor.py',
              'worker/service.py', 'worker/webdav.py', 'tools/model_test_cases.py',
              'tools/nextcloud_model_lab.py')
TABLES = {'metadata', 'devices', 'operations', 'entries', 'domain_objects',
          'device_owners', 'domain_settings'}


class PreparationError(Exception):
    def __init__(self, code, **details):
        super().__init__(code)
        self.details = details


def require(ok, code):
    if not ok:
        raise PreparationError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def private_json(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and info.st_mode & 0o077 == 0 and info.st_size <= 4 * 1024 * 1024,
                'private-record-required')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read()
    finally:
        os.close(fd)
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, 'duplicate-json-key')
            result[key] = value
        return result
    return raw, json.loads(raw, object_pairs_hook=unique)


@contextlib.contextmanager
def existing_lock(path):
    # Do not create directories/lockfiles or remove someone else's lock.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        require(stat.S_ISREG(os.fstat(fd).st_mode), 'invalid-lock-file')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PreparationError('lab-or-client-running') from exc
        yield
    finally:
        os.close(fd)


def database_manifest(db):
    require(db.execute('PRAGMA application_id').fetchone()[0] == engine.APP_ID,
            'wrong-database-application')
    require(db.execute('PRAGMA user_version').fetchone()[0] == 1, 'unsupported-db-schema')
    require(db.execute('PRAGMA quick_check').fetchall() == [('ok',)], 'database-integrity-failed')
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(tables == TABLES, 'unexpected-database-tables')
    require(domain.active(db), 'active-domain-model-required')
    markers = domain.objects(db, 'metadata')
    require(len(markers) == 1, 'dataset-marker-not-unique')
    hashes = {}
    for table in sorted(TABLES):
        count = len(db.execute('PRAGMA table_info("' + table + '")').fetchall())
        rows = db.execute('SELECT * FROM "' + table + '" ORDER BY ' + ','.join(str(i+1) for i in range(count))).fetchall()
        hashes[table] = digest(repr(rows).encode())
    return dict(dataset_id=markers[0]['id'], state_version=engine.state(db)['state_version'],
                processed_sequences=dict(db.execute('SELECT device_id,processed_sequence FROM devices')),
                operation_count=db.execute('SELECT count(*) FROM operations').fetchone()[0],
                table_hashes=hashes)


def write_private(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()


def rehearse(path, before, owners):
    db = engine.sqlite_db(path)  # This path is exclusively the newly created COPY.
    try:
        original_marker = domain.objects(db, 'metadata')[0]
        domain.configure_owners(db, owners)
        after = database_manifest(db)
        require(after['dataset_id'] == before['dataset_id']
                and after['processed_sequences'] == before['processed_sequences']
                and after['operation_count'] == before['operation_count'], 'rehearsal-identity-changed')
        for table in TABLES - {'metadata', 'domain_objects'}:
            require(after['table_hashes'][table] == before['table_hashes'][table], 'rehearsal-journal-or-data-changed')
        marker = domain.objects(db, 'metadata')[0]
        require(all(marker.get(k) == v for k, v in original_marker.items()
                    if k not in {'client_protocol', 'device_owners', 'capabilities'}),
                'rehearsal-original-marker-changed')
        require(marker.get('client_protocol') == 1 and marker.get('device_owners') == owners,
                'rehearsal-binding-not-published')
        require(after['state_version'] in (before['state_version'], before['state_version'] + 1),
                'rehearsal-version-invalid')
        return after
    finally:
        db.close()


def prepare(lab_path, service_config, output=None, cloud_factory=None):
    lab_path = Path(lab_path).expanduser()
    require(not lab_path.is_symlink(), 'lab-directory-symlink')
    info = lab_path.stat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and info.st_mode & 0o077 == 0, 'private-lab-directory-required')
    lab_path = lab_path.resolve()
    with contextlib.ExitStack() as stack:
        stack.enter_context(existing_lock(lab_path / 'run.lock'))
        raw, lab = private_json(lab_path / 'run.json')
        require(lab.get('schema_version') == 1 and lab.get('code_hash') == LEGACY_CODE_HASH,
                'unreviewed-source-binding')
        require(lab.get('verified') is True and lab.get('started') is True, 'existing-started-lab-required')
        cfg = lab['config']
        require(cfg['safety'] == {'test_only': True, 'allow_writes': True}, 'verified-test-lab-required')
        child = 'Fachtest-' + uuid.UUID(hex=lab['id']).hex[:12]
        require(lab['child'] == child, 'lab-child-mismatch')
        layout = lab.get('layout', 'nested')
        require(layout in ('nested', 'top-level'), 'unsupported-lab-layout')
        expected = child if layout == 'top-level' else lab['source_mount'] + '/' + child
        require(cfg['nextcloud']['mount'] == expected, 'lab-target-mismatch')
        source = Path(service_config).expanduser()
        require(source.is_file() and not source.is_symlink(), 'service-config-missing')
        source_raw = source.read_bytes()
        service = tomllib.loads(source_raw.decode('utf-8'))
        database = lab_path / 'worker.sqlite3'
        require(not database.is_symlink() and database.is_file(), 'existing-lab-database-required')
        require(cfg['worker']['database'] == str(database), 'database-path-mismatch')
        require(Path(service['worker']['database']).expanduser().resolve() != database
                and service['nextcloud']['mount'] != cfg['nextcloud']['mount'], 'service-and-lab-must-stay-separated')
        require(service['nextcloud']['url'] == cfg['nextcloud']['url']
                and service['nextcloud']['username'] == cfg['nextcloud']['username'], 'service-credential-account-mismatch')
        stack.enter_context(existing_lock(Path(str(database) + '.worker-lock')))
        records = {'run.json': raw}
        for relative in ('client/run.json', 'acl-live/run.json'):
            record = lab_path / relative
            if record.exists() or record.is_symlink():
                require(not record.parent.is_symlink(), 'client-directory-symlink')
                stack.enter_context(existing_lock(record.parent / 'run.lock'))
                content, value = private_json(record)
                require(value.get('pending') is None, 'unresolved-client-operation')
                records[relative] = content
        uri = database.as_uri() + '?mode=ro'
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
            before = database_manifest(db)
            require(before['dataset_id'] == lab['dataset_id'], 'lab-dataset-mismatch')
            owners = dict(db.execute('SELECT device_id,uid FROM device_owners'))
            require(owners == cfg['worker']['device_owners'] and len(owners) == 2,
                    'existing-device-owners-mismatch')
            require(set(owners) == set(cfg['worker']['devices']), 'configured-device-set-mismatch')
            expected_devices = {uuid.uuid5(uuid.UUID(hex=lab['id']), 'device-' + name).hex for name in ('A', 'B')}
            require(set(owners) == expected_devices and len(set(owners.values())) == 2,
                    'original-two-actor-bindings-required')
            result = dict(test='ap11-existing-lab-preparation', passed=True, action='inspect',
                          service_and_lab_separate=True, database_integrity='ok',
                          state_version=before['state_version'], journal_operations=before['operation_count'],
                          existing_devices=len(owners), dataset_matches=True, cloud_requests=0,
                          credential_content_read=False, original_manifest_changed=False,
                          deployment_performed=False, app_write_ready=False)
            if cloud_factory is not None:
                require(output is None, 'cloud-check-cannot-create-backup')
                client = cloud_factory(lab)
                require(client.uid == lab.get('worker_uid'), 'worker-ocs-identity-mismatch')
                devices = cfg['worker']['devices']
                visible = client.dav.list_devices()
                if sorted(visible) != sorted(devices):
                    details = dict(expected_device_count=len(devices), visible_device_count=len(visible))
                    # Report only validated UUID directory names, never DAV paths or response bodies.
                    if all(isinstance(v, str) and re.fullmatch('[0-9a-f]{32}', v) for v in visible):
                        details.update(missing_expected_devices=sorted(set(devices) - set(visible)),
                                       additional_device_directories=sorted(set(visible) - set(devices)))
                    raise PreparationError('cloud-device-folders-changed', **details)
                snapshot = client.snapshot()
                require(json_bytes(snapshot) == json_bytes(engine.state(db)), 'cloud-snapshot-database-mismatch')
                pending = sum(len(client.dav.list_operations(device)) for device in devices)
                require(pending == 0, 'cloud-inbox-not-empty-do-not-reset')
                result.update(action='cloud-check', cloud_requests=None, cloud_read_only=True, cloud_writes=0, credential_content_read=True,
                              worker_identity_matches=True, cloud_snapshot_matches=True, cloud_inbox_operations=pending)
            if output is None:
                return result
            output = Path(output).expanduser()
            require(output.is_absolute() and not output.is_symlink(), 'absolute-backup-directory-required')
            require(not output.exists(), 'backup-destination-already-exists')
            require(not output.resolve().is_relative_to(lab_path), 'backup-must-be-outside-lab')
            require(not output.resolve().is_relative_to(REPO), 'backup-must-be-outside-git')
            require(not any(p.lower() in ('nextcloud', 'files', 'webdav') for p in output.resolve().parts),
                    'backup-must-be-outside-sync-tree')
            require(output.parent.is_dir() and not output.parent.is_symlink(), 'existing-backup-parent-required')
            output.mkdir(mode=0o700)
            # No partial preparation can be mistaken for completion: READY is written last.
            for relative, content in records.items():
                dest = output / relative
                if dest.parent != output:
                    dest.parent.mkdir(mode=0o700)
                write_private(dest, content)
            write_private(output / 'service-config.toml', source_raw)
            for name in ('backup.sqlite3', 'rehearsal.sqlite3'):
                target = output / name
                write_private(target, b'')
                with contextlib.closing(sqlite3.connect(target)) as copied:
                    db.backup(copied)
                    require(database_manifest(copied) == before, 'backup-verification-failed')
            after = rehearse(output / 'rehearsal.sqlite3', before, owners)
            # Every original domain object except the capability marker must remain exact.
            with contextlib.closing(sqlite3.connect(output / 'rehearsal.sqlite3')) as changed:
                original = db.execute("SELECT kind,id,body FROM domain_objects WHERE kind != 'metadata' ORDER BY kind,id").fetchall()
                updated = changed.execute("SELECT kind,id,body FROM domain_objects WHERE kind != 'metadata' ORDER BY kind,id").fetchall()
                require(original == updated, 'rehearsal-domain-data-changed')
            candidate = copy.deepcopy(cfg); candidate['safety']['allow_writes'] = False
            write_private(output / 'candidate-config.json', json_bytes(candidate))
            manifest = dict(source_code_hash=lab['code_hash'], original_manifest_sha256=digest(raw),
                            target_code_hash=digest(b''.join((REPO / p).read_bytes() for p in CODE_FILES)),
                            original=before, rehearsal=after,
                            backup_sha256=digest((output / 'backup.sqlite3').read_bytes()),
                            new_phone_bindings_added=False, cloud_checked=False,
                            requires=['cloud snapshot/database agreement', 'new app device IDs and verified OCS UIDs',
                                      'effective per-device ACL check', 'explicit controlled start approval'])
            for name in ('backup.sqlite3', 'rehearsal.sqlite3'):
                fd = os.open(output / name, os.O_RDONLY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            write_private(output / 'preparation.json', json_bytes(manifest))
            write_private(output / 'READY.json', json_bytes(dict(complete=True, backup_verified=True,
                          rehearsal_passed=True, deployment_performed=False, app_write_ready=False)))
            fd = os.open(output, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            result.update(action='prepare', backup_verified=True, rehearsal_passed=True,
                          rehearsal_version=after['state_version'], local_backup_directory=str(output))
            return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect', 'prepare', 'cloud-check'))
    parser.add_argument('--lab', default='~/.local/state/korbiva/model-lab')
    parser.add_argument('--service-config', default='/etc/korbiva/worker-run.toml')
    parser.add_argument('--backup-dir')
    parser.add_argument('--use-sudo', action='store_true', help='Nur für cloud-check: vorhandenes Dienst-Credential geschützt lesen')
    args = parser.parse_args(argv)
    try:
        require((args.action == 'prepare') == (args.backup_dir is not None),
                'prepare-requires-backup-dir-inspect-forbids-it')
        require(not args.use_sudo or args.action == 'cloud-check', 'sudo-option-only-for-cloud-check')
        factory = None
        if args.action == 'cloud-check':
            from tools import model_lab_service_credential as credential
            def factory(lab):
                return credential.worker_client(lab, args.use_sudo, credential.source_path())
        result = prepare(args.lab, args.service_config, args.backup_dir, cloud_factory=factory)
    except Exception as exc:
        result = dict(test='ap11-existing-lab-preparation', passed=False,
                      error_code=str(exc) if isinstance(exc, PreparationError) else type(exc).__name__,
                      cloud_requests=None if args.action == 'cloud-check' else 0,
                      deployment_performed=False, app_write_ready=False)
        if isinstance(exc, PreparationError):
            result.update(exc.details)
        if args.action == 'cloud-check':
            from tools import nextcloud_worker_inbox_probe as probe
            if isinstance(exc, probe.DiagnosticFailure):
                result.update(error_code=exc.error_code, failed_stage=exc.stage)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['passed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
