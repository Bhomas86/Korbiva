#!/usr/bin/env python3
"""Reuse the existing service credential in memory, without printing/copying it."""
import argparse
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe

SERVICE = 'korbiva-worker.service'
CREDENTIAL = 'nextcloud-password'


def source_path():
    result = subprocess.run(['/usr/bin/systemctl', 'show', SERVICE, '--property=LoadCredential', '--value'],
                            capture_output=True, timeout=10, check=False)
    if result.returncode != 0:
        raise probe.ProbeError('service-credential-metadata-not-readable')
    if len(result.stdout) > 16384:
        raise probe.ProbeError('service-credential-metadata-too-large')
    entries = shlex.split(result.stdout.decode('utf-8'))
    sources = [entry.split(':', 1)[1] for entry in entries if entry.startswith(CREDENTIAL + ':')]
    if len(sources) != 1:
        raise probe.ProbeError('plain-loadcredential-source-not-unique')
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


def load_existing(use_sudo=False):
    path = source_path()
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
    parser.add_argument('action', choices=['check', 'worker'])
    parser.add_argument('--use-sudo', action='store_true', help='Nur falls nötig: einzelnen geschützten Credential-Lesezugriff über sudo erlauben')
    args, forwarded = parser.parse_known_args(argv)
    original = labtool.authenticate
    def authenticate(lab, role, password_path=None):
        if role != 'worker':
            return original(lab, role, password_path)
        if password_path is not None:
            raise probe.ProbeError('service-helper-does-not-use-custom-password-file')
        secret = probe.diagnosed('worker.read_existing_service_credential', load_existing, args.use_sudo)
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
