import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from tools.ap15_native import NativeAdapter
from tools.ap15_provision import ProvisionError


class NativeAdapterTests(unittest.TestCase):
    def test_each_request_is_a_new_php_process_and_only_stdin_has_user_values(self):
        with tempfile.TemporaryDirectory() as root:
            adapter=NativeAdapter(root)
            with patch('tools.ap15_native.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"result":true}')) as run:
                for _ in range(2): self.assertTrue(adapter('verify',{'worker':'synthetic-private-uid'}))
                self.assertEqual(run.call_count,2)
                for call in run.call_args_list:
                    self.assertNotIn('synthetic-private-uid',' '.join(call.args[0]))
                    self.assertEqual(json.loads(call.kwargs['input'])['value']['worker'],'synthetic-private-uid')
                    self.assertNotIn('shell',call.kwargs)
    def test_error_does_not_echo_native_output_and_unknown_envelope_is_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            for result in [SimpleNamespace(returncode=1,stdout='PRIVATE'),SimpleNamespace(returncode=0,stdout='{}')]:
                with patch('tools.ap15_native.subprocess.run',return_value=result), self.assertRaises(ProvisionError) as caught:
                    NativeAdapter(root)('verify',{})
                self.assertNotIn('PRIVATE',str(caught.exception))

    def test_zero_exit_bootstrap_text_gets_clear_error_but_valid_member_name_is_accepted(self):
        with tempfile.TemporaryDirectory() as root:
            api=NativeAdapter(root)
            text='Cannot write into config directory. config_is_read_only PRIVATE'
            with patch('tools.ap15_native.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=text)),self.assertRaisesRegex(ProvisionError,'^nextcloud-config-not-writable$'):
                api('accounts',{})
            with patch('tools.ap15_native.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"result":["config_is_read_only"]}')):
                self.assertEqual(api('members',{}),['config_is_read_only'])

    def test_root_drops_identity_without_sudo_source_logging_and_non_root_retains_sudo(self):
        with tempfile.TemporaryDirectory() as root:
            api=NativeAdapter(root)
            for uid in (0,1000):
                with patch('tools.ap15_native.os.geteuid',return_value=uid),patch('tools.ap15_native.Path.is_file',return_value=True),patch('tools.ap15_native.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='{"result":true}')) as run:
                    self.assertTrue(api('accounts',{}))
                    self.assertEqual(run.call_args.args[0][:4],['/usr/sbin/runuser','-u','www-data','--'] if uid==0 else ['sudo','-u','www-data','/usr/bin/php'])
