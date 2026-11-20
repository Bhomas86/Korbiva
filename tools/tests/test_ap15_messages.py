import io
import ssl
import unittest
import urllib.error
from unittest.mock import patch
from tools.ap15_preflight import validate_address,check_server,authenticate,SetupError
from tools.ap15_setup import main


class Reply:
    status=200
    def __init__(self,body):self.body=body
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def read(self,n):return self.body[:n]


class MessagesTests(unittest.TestCase):
    def test_http_is_rejected_before_accounts_or_password_or_network(self):
        with patch('builtins.input',return_value='http://example.invalid'),patch('tools.ap15_setup.NativeAdapter') as native,patch('tools.ap15_setup.getpass.getpass') as secret,patch('urllib.request.build_opener') as network,patch('sys.stdout',new_callable=io.StringIO) as out:
            self.assertEqual(main(['--preview','--journal-directory','unused']),1)
            self.assertIn('HTTP ist nicht erlaubt',out.getvalue())
            native.assert_not_called();secret.assert_not_called();network.assert_not_called()
    def test_invalid_addresses_and_valid_origin(self):
        for value in ('https://u:p@example.invalid','https://example.invalid/path','https://example.invalid?secret=x','bad','https://example.invalid:bad'):
            with self.subTest(value=value),self.assertRaises(SetupError):validate_address(value)
        self.assertEqual(validate_address('https://example.invalid/'),'https://example.invalid')
    def test_network_tls_timeout_and_wrong_site_have_distinct_messages(self):
        for error,text in ((urllib.error.URLError('PRIVATE'),'nicht erreichbar'),(urllib.error.URLError(ssl.SSLCertVerificationError('PRIVATE')),'Zertifikat'),(TimeoutError('PRIVATE'),'nicht rechtzeitig')):
            with patch('urllib.request.build_opener') as opener:
                opener.return_value.open.side_effect=error
                with self.assertRaises(SetupError) as caught:check_server('https://example.invalid')
                self.assertIn(text,str(caught.exception));self.assertNotIn('PRIVATE',str(caught.exception))
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=Reply(b'<html>PRIVATE</html>')
            with self.assertRaises(SetupError) as caught:check_server('https://example.invalid')
            self.assertIn('keine gültige Nextcloud',str(caught.exception))
    def test_auth_denied_and_identity_mismatch_do_not_echo_secrets(self):
        for reply in (urllib.error.HTTPError('https://example.invalid',401,'PRIVATE',{},None),Reply(b'{"ocs":{"meta":{"statuscode":100},"data":{"id":"different"}}}')):
            with patch('urllib.request.build_opener') as opener:
                if isinstance(reply,Exception):opener.return_value.open.side_effect=reply
                else:opener.return_value.open.return_value=reply
                with self.assertRaises(SetupError) as caught:authenticate('https://example.invalid','writer','PRIVATE')
                self.assertNotIn('PRIVATE',str(caught.exception))
