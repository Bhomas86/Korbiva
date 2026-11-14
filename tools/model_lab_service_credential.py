#!/usr/bin/env python3
"""Reuse the existing service credential in memory, without printing/copying it."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'worker', 'diagnose'])
    parser.add_argument('--use-sudo', action='store_true', help='Nur falls nötig: einzelnen geschützten Credential-Lesezugriff über sudo erlauben')
    args, forwarded = parser.parse_known_args(argv)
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
    original = labtool.authenticate
    def authenticate(lab, role, password_path=None):
        if role != 'worker':
            return original(lab, role, password_path)
        if password_path is not None:
            raise probe.ProbeError('service-helper-does-not-use-custom-password-file')
        secret = probe.diagnosed('worker.read_existing_service_credential', load_existing, args.use_sudo, path)
        try:
            client = probe.diagnosed('worker.ocs_existing_service_credential', probe.Client,
                                     lab['config'], lab['config']['nextcloud']['username'], secret)
        finally:
            del secret
        client.label = role
        return client
    labtool.authenticate = authenticate
    try:
        return labtool.main([args.action, *forwarded])
    finally:
        labtool.authenticate = original


if __name__ == '__main__':
    raise SystemExit(main())
