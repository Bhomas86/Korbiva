#!/usr/bin/env python3
"""Fail closed on signer/package/code mismatch before creating a GitHub release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def verify(output):
    output = Path(output)
    properties = dict(line.split('=', 1) for line in Path('release.properties').read_text().splitlines() if '=' in line)
    code, version = int(properties['versionCode']), properties['versionName']
    sdk = Path(os.environ['ANDROID_HOME']) / 'build-tools/35.0.0'
    badging = subprocess.check_output([str(sdk / 'aapt'), 'dump', 'badging', str(output / 'korbiva.apk')], text=True)
    package = re.search(r"package: name='([^']+)' versionCode='([^']+)' versionName='([^']+)'", badging)
    if not package or package.groups() != ('de.korbiva.app', str(code), version):
        raise ValueError('APK identity/version differs from approved release metadata')
    signature = (output / 'signature.txt').read_text()
    certs = re.findall(r'Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]+)', signature)
    expected = os.environ['ANDROID_SIGNING_CERT_SHA256'].replace(':', '').lower()
    if len(certs) != 1 or certs[0].lower() != expected:
        raise ValueError('Unexpected signing certificate')
    releases = json.loads(subprocess.check_output(['gh', 'api', '--paginate', '--slurp',
                          'repos/' + os.environ['GH_REPO'] + '/releases?per_page=100'], text=True))
    for page in releases:
        for release in page:
            if release.get('draft') or not release['tag_name'].startswith('android-'):
                continue
            with tempfile.TemporaryDirectory() as directory:
                subprocess.run(['gh', 'release', 'download', release['tag_name'], '--pattern', 'build-info.json', '--dir', directory], check=True, capture_output=True)
                prior = json.loads((Path(directory) / 'build-info.json').read_text())
                if prior['application_id'] != 'de.korbiva.app' or prior['certificate_sha256'] != expected or code <= prior['version_code']:
                    raise ValueError('Release code must exceed every published code of this signer/app')
    apk = output / 'korbiva.apk'
    sha = hashlib.sha256(apk.read_bytes()).hexdigest()
    (output / 'korbiva.apk.sha256').write_text(sha + '  korbiva.apk\n')
    (output / 'build-info.json').write_text(json.dumps(dict(application_id='de.korbiva.app', version_name=version,
        version_code=code, certificate_sha256=expected, apk_sha256=sha, commit=os.environ['GITHUB_SHA']), indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--output', required=True); a = p.parse_args(); verify(a.output)
