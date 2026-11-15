#!/usr/bin/env python3
"""One-time local signing setup. Passwords are prompted, never printed or saved."""
import argparse
import base64
import getpass
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess


def setup(directory, publish=False, repo='Bhomas86/Korbiva', backup=None):
    directory = Path(directory).expanduser().resolve()
    project = Path(__file__).resolve().parents[1]
    if directory.is_relative_to(project):
        raise ValueError('Use a private directory outside the repository')
    password = getpass.getpass('Keystore-Passwort aus dem Passwortmanager (verdeckt): ')
    if len(password) < 16:
        raise ValueError('Use a unique password of at least 16 characters')
    environment = dict(os.environ, KORBIVA_SIGN_PASSWORD=password)
    key = directory / 'korbiva-release.p12'
    if not publish:
        if directory.exists():
            raise ValueError('Destination exists; never overwrite a signing key')
        directory.mkdir(mode=0o700, parents=True)
        subprocess.run(['keytool', '-genkeypair', '-storetype', 'PKCS12', '-keystore', str(key),
                        '-alias', 'korbiva', '-keyalg', 'RSA', '-keysize', '4096', '-validity', '10000',
                        '-dname', 'CN=Korbiva', '-storepass:env', 'KORBIVA_SIGN_PASSWORD'],
                       env=environment, check=True, capture_output=True)
        key.chmod(0o600)
    if not key.is_file() or key.is_symlink():
        raise ValueError('Private keystore missing')
    result = subprocess.run(['keytool', '-exportcert', '-rfc', '-keystore', str(key), '-alias', 'korbiva',
                             '-storepass:env', 'KORBIVA_SIGN_PASSWORD'], env=environment, check=True, capture_output=True)
    der = ssl.PEM_cert_to_DER_cert(result.stdout.decode())
    fingerprint = hashlib.sha256(der).hexdigest()
    if publish:
        if backup is None or Path(backup).resolve() == key.resolve() or Path(backup).read_bytes() != key.read_bytes():
            raise ValueError('A separately restored password-manager backup is required')
        prior = subprocess.run(['gh', 'variable', 'list', '--json', 'name,value', '--repo', repo,
                                '--env', 'android-release'], capture_output=True, text=True, check=True)
        existing = {v['name']: v['value'] for v in json.loads(prior.stdout)}
        if existing.get('ANDROID_SIGNING_CERT_SHA256', fingerprint).lower() != fingerprint:
            raise ValueError('Existing release signer differs; do not replace it')
        if getpass.getpass('Dasselbe Passwort zur Bestätigung (verdeckt): ') != password:
            raise ValueError('Password confirmation differs')
        # The operator must configure environment protection in GitHub first.
        for name, value in {'ANDROID_SIGNING_KEYSTORE_BASE64': base64.b64encode(key.read_bytes()),
                            'ANDROID_SIGNING_STORE_PASSWORD': password.encode(),
                            'ANDROID_SIGNING_KEY_PASSWORD': password.encode(),
                            'ANDROID_SIGNING_KEY_ALIAS': b'korbiva'}.items():
            subprocess.run(['gh', 'secret', 'set', name, '--repo', repo, '--env', 'android-release'], input=value, check=True, capture_output=True)
        subprocess.run(['gh', 'variable', 'set', 'ANDROID_SIGNING_CERT_SHA256', '--repo', repo,
                        '--env', 'android-release', '--body', fingerprint], check=True, capture_output=True)
    else:
        (directory / 'public-certificate.pem').write_bytes(result.stdout)
        (directory / 'public-info.json').write_text(json.dumps(dict(alias='korbiva', certificate_sha256=fingerprint), indent=2))
    return dict(passed=True, published_secrets=publish, certificate_sha256=fingerprint,
                backup_required='Save the .p12 file and its password in the password manager; verify recovery before publishing')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('create', 'publish-secrets'))
    p.add_argument('--directory', required=True)
    p.add_argument('--backup-file')
    p.add_argument('--repo', default='Bhomas86/Korbiva')
    a = p.parse_args()
    try:
        print(json.dumps(setup(a.directory, a.action == 'publish-secrets', a.repo, a.backup_file), indent=2))
    except Exception as e:
        print(json.dumps(dict(passed=False, error=type(e).__name__)))
        raise SystemExit(2)
