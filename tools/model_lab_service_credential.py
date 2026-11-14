#!/usr/bin/env python3
"""Reuse the existing service credential in memory, without printing/copying it."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import urllib.parse

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe

SERVICE = 'korbiva-worker.service'
CREDENTIAL = 'nextcloud-password'
UNIT_OBJECT = '/org/freedesktop/systemd1/unit/korbiva_2dworker_2eservice'


def source_path():
    # LoadCredential is D-Bus a(ss), not a string list. systemctl show can
    # render it as [unprintable]; busctl get-property exposes the typed pairs.
    command = ['/usr/bin/busctl', '--system', '--json=short', 'get-property',
               'org.freedesktop.systemd1', UNIT_OBJECT, 'org.freedesktop.systemd1.Service', 'LoadCredential']
    try:
        result = subprocess.run(command, capture_output=True, timeout=10, check=False)
    except FileNotFoundError:
        raise probe.ProbeError('systemd-busctl-not-available') from None
    if result.returncode != 0:
        raise probe.ProbeError('service-credential-metadata-not-readable')
    if len(result.stdout) > 16384:
        raise probe.ProbeError('service-credential-metadata-too-large')
    try:
        metadata = probe.strict(result.stdout)
    except (ValueError, UnicodeError):
        raise probe.ProbeError('service-credential-metadata-invalid-json') from None
    if (not isinstance(metadata, dict) or set(metadata) != {'type', 'data'}
            or metadata['type'] != 'a(ss)' or not isinstance(metadata['data'], list)):
        raise probe.ProbeError('service-credential-metadata-shape')
    for pair in metadata['data']:
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(v, str) for v in pair):
            raise probe.ProbeError('service-credential-metadata-pair')
    sources = [path for name, path in metadata['data'] if name == CREDENTIAL]
    if not sources:
        raise probe.ProbeError('plain-loadcredential-id-not-found')
    if len(sources) > 1:
        raise probe.ProbeError('plain-loadcredential-id-ambiguous')
    path = Path(sources[0])
    if not path.is_absolute() or any(ord(c) < 32 for c in str(path)):
        raise probe.ProbeError('service-credential-source-invalid')
    return path


def decode(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= 514:
        raise probe.ProbeError('service-credential-size-invalid')
    value = raw.decode('utf-8').rstrip('\r\n')
    if not value or any(ord(c) < 32 for c in value):
        raise probe.ProbeError('service-credential-content-invalid')
    return value


def load_existing(use_sudo=False, path=None):
    path = source_path() if path is None else path
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
                raise probe.ProbeError('service-credential-file-not-private-regular')
            raw = os.read(fd, 515)
        finally:
            os.close(fd)
    except PermissionError:
        if not use_sudo:
            raise probe.ProbeError('service-credential-protected-use-explicit-sudo-option') from None
        # Only this one fixed service credential is read with elevated rights.
        # stdout is captured in memory, never inherited by the terminal/logger.
        # sudo may prompt for the operator's Linux password on the local TTY.
        result = subprocess.run(['sudo', '--', '/usr/bin/cat', '--', str(path)],
                                stdout=subprocess.PIPE, timeout=60, check=False)
        if result.returncode != 0:
            raise probe.ProbeError('service-credential-admin-read-not-confirmed')
        raw = result.stdout
    return decode(raw)


def worker_client(lab, use_sudo, path):
    secret = probe.diagnosed('worker.read_existing_service_credential', load_existing, use_sudo, path)
    try:
        client = probe.diagnosed('worker.ocs_existing_service_credential', probe.Client,
                                 lab['config'], lab['config']['nextcloud']['username'], secret)
    finally:
        del secret
    client.label = 'worker'
    return client


def dav_diagnose(lab, client):
    from worker.webdav import PROPFIND, MAX_XML, _xml_entries, _children
    a, b = lab['config']['worker']['devices']
    targets = [('lab_root', (), False), ('inbox', ('inbox',), True), ('state', ('state',), False),
               ('receipts', ('receipts',), False), ('inbox_A', ('inbox', a), False),
               ('inbox_B', ('inbox', b), False), ('receipts_A', ('receipts', a), False),
               ('receipts_B', ('receipts', b), False)]
    checks = []
    for name, parts, listing in targets:
        row = dict(target=name, method='PROPFIND', passed=False)
        try:
            status, raw, _ = client.dav._req('PROPFIND', parts, PROPFIND,
                                            {'Depth': '1' if listing else '0'}, max_response=MAX_XML)
            row['http_status'] = status
            if status == 207:
                entries = _xml_entries(raw)
                expected = urllib.parse.unquote(urllib.parse.urlsplit(client.dav._url(*parts)).path).rstrip('/')
                if listing:
                    # Expose counts/role visibility, never returned paths/names/content.
                    children = [(urllib.parse.unquote(urllib.parse.urlsplit(href).path).rstrip('/'), folder)
                                for href, folder, _ in entries]
                    row['child_folder_count'] = sum(folder and path != expected for path, folder in children)
                    row['child_file_count'] = sum(not folder for _, folder in children)
                    row['device_A_visible'] = (expected + '/' + a, True) in children
                    row['device_B_visible'] = (expected + '/' + b, True) in children
                    names = _children(entries, expected, required_folder=True)
                    row['expected_device_directories'] = sorted(names) == sorted([a, b])
                    row['passed'] = row['expected_device_directories']
                else:
                    row['passed'] = (len(entries) == 1 and entries[0][1] and
                                     urllib.parse.unquote(urllib.parse.urlsplit(entries[0][0]).path).rstrip('/') == expected)
                if not row['passed']:
                    row['structure_error'] = True
        except Exception as error:
            row['error_type'] = type(error).__name__
        checks.append(row)
    return dict(test='korbiva-model-lab-dav-access', passed=all(r['passed'] for r in checks),
                worker_ocs_authenticated=True, checks=checks, writes_performed=False,
                app_write_ready=False, old_service_actions=[], client_deletes=0)


def client_diagnose(directory):
    """Read only the existing resume record and own account resources, never PUT."""
    from worker.webdav import PROPFIND
    from worker.engine import parse
    lab = labtool.read_lab(directory)
    record_path = directory / 'client' / 'run.json'
    labtool.require(record_path.is_file() and not record_path.is_symlink(), 'model-client-record-missing-do-not-reset')
    with probe.Ledger(directory / 'client') as store:
        record = store.load()
        labtool.require(record is not None, 'model-client-record-missing-do-not-reset')
        expected = probe.digest([lab['id'], lab['code_hash'], lab['dataset_id']])
        labtool.require(record.get('binding') == expected, 'model-resume-binding-mismatch')
        index = record['index']
        labtool.require(type(index) is int and 0 <= index <= len(labtool.cases.STEPS), 'model-client-index-invalid')
        pending = record.get('pending')
        if pending is not None:
            item = pending['item']; owner = pending['device']
            labtool.require(type(owner) is int and owner in (0, 1) and index < len(labtool.cases.STEPS), 'model-pending-device-invalid')
            labtool.require(pending['step'] == labtool.cases.STEPS[index]
                            and item['operation_id'] == labtool.cases.ident(lab, 'operation-' + pending['step'])
                            and item['device_id'] == lab['config']['worker']['devices'][owner], 'model-pending-identity-invalid')
            parse(probe.canonical(item), item['device_id'], item['sequence'], item['operation_id'])
        checks = []
        for number, role in enumerate(['A', 'B']):
            client = labtool.authenticate(lab, role)
            labtool.require(client.uid == lab['config']['worker']['device_owners'][lab['config']['worker']['devices'][number]], 'model-client-identity-changed')
            device = lab['config']['worker']['devices'][number]
            targets = [('snapshot', 'GET', ('state', 'current.json'), [200]),
                       ('own_inbox_folder', 'PROPFIND', ('inbox', device), [207]),
                       ('own_receipts_folder', 'PROPFIND', ('receipts', device), [207])]
            if pending is not None and owner == number:
                filename = probe.operation_filename(item['sequence'], item['operation_id'])
                targets += [('pending_receipt', 'GET', ('receipts', device, filename), [200, 404]),
                            ('pending_inbox_file', 'GET', ('inbox', device, filename), [200, 404])]
            for target, method, parts, accepted in targets:
                row = dict(account=role, target=target, method=method, passed=False)
                try:
                    status, raw, _ = client.dav._req(method, parts, PROPFIND if method == 'PROPFIND' else None,
                                                    {'Depth': '0'} if method == 'PROPFIND' else None)
                    row.update(http_status=status, passed=status in accepted)
                    if target == 'snapshot' and status == 200:
                        state = probe.projection(probe.strict(raw)); probe.validate_snapshot(state)
                        row['state_version'] = state['state_version']
                    if target == 'pending_receipt' and status == 200:
                        value = probe.strict(raw)
                        row['matches_pending_operation'] = all(value.get(k) == item[k] for k in ('device_id', 'sequence', 'operation_id'))
                        row['known_receipt_status'] = value.get('status') in ('applied', 'rejected')
                        row['passed'] = row['matches_pending_operation'] and row['known_receipt_status']
                    if target == 'pending_inbox_file' and status == 200:
                        row['matches_saved_bytes'] = raw == probe.canonical(item)
                        row['passed'] = row['matches_saved_bytes']
                except Exception as error:
                    row.update(passed=False, error_type=type(error).__name__)
                checks.append(row)
    return dict(test='korbiva-model-lab-client-access', passed=all(c['passed'] for c in checks),
                confirmed_steps=index, pending_step=pending['step'] if pending else None, checks=checks,
                writes_performed=False, client_record_changed=False, worker_required=False,
                app_write_ready=False, old_service_actions=[], client_deletes=0)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'worker', 'diagnose', 'dav-diagnose', 'credential-path', 'client-diagnose'])
    parser.add_argument('--lab', default=None)
    parser.add_argument('--use-sudo', action='store_true', help='Nur falls nötig: einzelnen geschützten Credential-Lesezugriff über sudo erlauben')
    args, forwarded = parser.parse_known_args(argv)
    if args.lab is not None:
        forwarded.extend(['--lab', args.lab])
    if args.action == 'client-diagnose':
        try:
            directory = Path(args.lab or labtool.DEFAULT_LAB).expanduser().resolve()
            result = client_diagnose(directory)
        except (Exception, KeyboardInterrupt) as error:
            result = dict(test='korbiva-model-lab-client-access', passed=False, writes_performed=False,
                          error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                          app_write_ready=False, old_service_actions=[])
            if isinstance(error, probe.DiagnosticFailure):
                result.update(error_code=error.error_code, failed_stage=error.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['passed'] else 2
    try:
        path = probe.diagnosed('worker.discover_existing_credential', source_path)
    except probe.DiagnosticFailure as error:
        print(json.dumps(dict(test='korbiva-service-credential-discovery', passed=False,
                              error_code=error.error_code, failed_stage=error.stage,
                              credential_content_read=False, app_write_ready=False, old_service_actions=[])))
        return 2
    if args.action == 'diagnose':
        print(json.dumps(dict(test='korbiva-service-credential-discovery', passed=True,
                              metadata_format='dbus-a(ss)-json', named_source_found=True,
                              credential_content_read=False, app_write_ready=False, old_service_actions=[])))
        return 0
    if args.action == 'credential-path':
        # Explicit local operator request: pathname only, never credential data.
        print(path)
        return 0
    if args.action == 'dav-diagnose':
        try:
            lab = labtool.read_lab(Path(args.lab or labtool.DEFAULT_LAB).expanduser().resolve())
            result = dav_diagnose(lab, worker_client(lab, args.use_sudo, path))
        except (Exception, KeyboardInterrupt) as error:
            result = dict(test='korbiva-model-lab-dav-access', passed=False, writes_performed=False,
                          error_code=str(error) if isinstance(error, probe.ProbeError) else type(error).__name__,
                          app_write_ready=False, old_service_actions=[])
            if isinstance(error, probe.DiagnosticFailure):
                result.update(error_code=error.error_code, failed_stage=error.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result['passed'] else 2
    original = labtool.authenticate
    def authenticate(lab, role, password_path=None):
        if role != 'worker':
            return original(lab, role, password_path)
        if password_path is not None:
            raise probe.ProbeError('service-helper-does-not-use-custom-password-file')
        return worker_client(lab, args.use_sudo, path)
    labtool.authenticate = authenticate
    try:
        return labtool.main([args.action, *forwarded])
    finally:
        labtool.authenticate = original


if __name__ == '__main__':
    raise SystemExit(main())
