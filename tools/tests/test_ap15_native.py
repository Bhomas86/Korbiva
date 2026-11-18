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
