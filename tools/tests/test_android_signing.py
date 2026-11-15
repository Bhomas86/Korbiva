import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from tools import android_signing_setup as signing
from tools import verify_android_release as release

class SigningTests(unittest.TestCase):
    def test_real_encrypted_key_backup_and_secret_publication_without_secret_output(self):
        with tempfile.TemporaryDirectory() as root:
            keydir = Path(root) / 'private'
            password = 'synthetic-only-test-password-12345'
            with patch.object(signing.getpass, 'getpass', return_value=password):
                public = signing.setup(keydir)
            self.assertEqual(64, len(public['certificate_sha256']))
            self.assertNotIn(password, json.dumps(public))
            backup = Path(root) / 'restored.p12'; shutil.copyfile(keydir / 'korbiva-release.p12', backup)
            real = subprocess.run; calls = []
            def runner(command, **kwargs):
                if command[0] != 'gh': return real(command, **kwargs)
                calls.append((command, kwargs))
                if command[1:3] == ['variable', 'list']:
                    return subprocess.CompletedProcess(command, 0, '[]', '')
                return subprocess.CompletedProcess(command, 0, b'', b'')
            with patch.object(signing.getpass, 'getpass', return_value=password), patch.object(signing.subprocess, 'run', side_effect=runner):
                with self.assertRaises(ValueError): signing.setup(keydir, True)
                result = signing.setup(keydir, True, backup=backup)
            self.assertTrue(result['published_secrets'])
            secret_calls = [(cmd, kw) for cmd, kw in calls if cmd[1:3] == ['secret', 'set']]
            self.assertEqual(4, len(secret_calls))
            self.assertTrue(all('input' in kw and password not in ' '.join(cmd) for cmd, kw in secret_calls))
    def test_existing_key_directory_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as root, patch.object(signing.getpass, 'getpass', return_value='synthetic-long-test-pass'):
            with self.assertRaises(ValueError): signing.setup(root)

class ReleaseVerificationTests(unittest.TestCase):
    def fixture(self, root):
        Path(root, 'release.properties').write_text('versionName=0.2.1-beta.1\nversionCode=1001\n')
        output = Path(root, 'output'); output.mkdir(); (output / 'korbiva.apk').write_bytes(b'synthetic apk')
        (output / 'signature.txt').write_text('Signer #1 certificate SHA-256 digest: ' + 'a' * 64)
        return output
    def test_package_and_signer_are_verified_before_any_release_can_be_published(self):
        with tempfile.TemporaryDirectory() as root:
            output = self.fixture(root); prior = os.getcwd(); os.chdir(root)
            try:
                env = dict(ANDROID_HOME='/sdk', GH_REPO='owner/repo', GITHUB_SHA='f' * 40, ANDROID_SIGNING_CERT_SHA256='a' * 64)
                def check(command, **kwargs):
                    return "package: name='de.korbiva.app' versionCode='1001' versionName='0.2.1-beta.1'" if 'aapt' in command[0] else '[[]]'
                with patch.dict(os.environ, env), patch.object(release.subprocess, 'check_output', side_effect=check):
                    release.verify(output)
                    self.assertEqual(1001, json.loads((output / 'build-info.json').read_text())['version_code'])
                    (output / 'signature.txt').write_text('Signer #1 certificate SHA-256 digest: ' + 'b' * 64)
                    with self.assertRaises(ValueError): release.verify(output)
                with patch.dict(os.environ, env), patch.object(release.subprocess, 'check_output', return_value="package: name='de.korbiva.app.review' versionCode='1001' versionName='0.2.1-beta.1'"):
                    with self.assertRaises(ValueError): release.verify(output)
            finally: os.chdir(prior)
