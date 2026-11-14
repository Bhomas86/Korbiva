import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

from tools import model_lab_service_credential as helper
from tools import nextcloud_model_lab as labtool
from tools import nextcloud_worker_inbox_probe as probe


class ServiceCredentialTests(unittest.TestCase):
    def test_metadata_selects_only_fixed_service_and_named_credential(self):
        result = subprocess.CompletedProcess([], 0, b'other:/private/unrelated nextcloud-password:/private/credential\n', b'')
        with patch.object(helper.subprocess, 'run', return_value=result) as run:
            self.assertEqual(helper.source_path(), Path('/private/credential'))
        self.assertEqual(run.call_args.args[0], ['/usr/bin/systemctl', 'show', 'korbiva-worker.service', '--property=LoadCredential', '--value'])

    def test_missing_ambiguous_and_relative_sources_are_rejected(self):
        for value in [b'', b'nextcloud-password:relative', b'nextcloud-password:/one nextcloud-password:/two']:
            with patch.object(helper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, value, b'')):
                with self.assertRaises(probe.ProbeError): helper.source_path()

    def test_existing_private_file_is_used_without_sudo_or_copy(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'credential'; path.write_bytes(b'SECRET\n'); path.chmod(0o600)
            before = path.read_bytes()
            with patch.object(helper, 'source_path', return_value=path), patch.object(helper.subprocess, 'run') as sudo:
                self.assertEqual(helper.load_existing(True), 'SECRET')
            sudo.assert_not_called(); self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(Path(root).iterdir()), [path])

    def test_protected_file_needs_explicit_opt_in_and_never_prints_secret(self):
        stream = io.StringIO()
        with patch.object(helper, 'source_path', return_value=Path('/private/credential')), \
                patch.object(helper.os, 'open', side_effect=PermissionError), \
                patch.object(helper.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, b'SECRET\n')) as sudo, \
                contextlib.redirect_stdout(stream):
            with self.assertRaises(probe.ProbeError): helper.load_existing(False)
            sudo.assert_not_called()
            self.assertEqual(helper.load_existing(True), 'SECRET')
        self.assertEqual(stream.getvalue(), '')
        self.assertEqual(sudo.call_args.args[0], ['sudo', '--', '/usr/bin/cat', '--', '/private/credential'])
        self.assertEqual(sudo.call_args.kwargs['stdout'], subprocess.PIPE)

    def test_invalid_credential_is_not_returned_or_echoed(self):
        for raw in [b'', b'x' * 515, b'SECRET\nsecond', b'SECRET\x00']:
            with self.assertRaises(probe.ProbeError) as error:
                helper.decode(raw)
            self.assertNotIn('SECRET', str(error.exception))

    def test_wrapper_keeps_user_authentication_and_reuses_only_worker_secret(self):
        original = labtool.authenticate; calls = []
        worker = Mock()
        def invoke(arguments):
            calls.append(arguments)
            self.assertEqual(labtool.authenticate({}, 'A'), 'normal-user')
            self.assertIs(labtool.authenticate({'config': {'nextcloud': {'username': 'worker'}}}, 'worker'), worker)
            return 0
        normal = Mock(return_value='normal-user')
        with patch.object(labtool, 'authenticate', normal), patch.object(labtool, 'main', side_effect=invoke), \
                patch.object(helper, 'load_existing', return_value='SECRET') as load, \
                patch.object(probe, 'Client', return_value=worker) as client:
            self.assertEqual(helper.main(['check', '--use-sudo', '--acl-checked']), 0)
            self.assertIs(labtool.authenticate, normal)
        self.assertIs(labtool.authenticate, original)
        load.assert_called_once_with(True)
        self.assertEqual(calls, [['check', '--acl-checked']])
        self.assertEqual(client.call_args.args[-1], 'SECRET')

    def test_wrapper_restores_authentication_after_error(self):
        original = labtool.authenticate
        with patch.object(labtool, 'main', side_effect=RuntimeError('test')):
            with self.assertRaises(RuntimeError): helper.main(['worker', '--enable-writes'])
        self.assertIs(labtool.authenticate, original)
