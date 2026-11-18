import unittest
from tools.ap15_preflight import identifier, check_accounts, SetupError


class PreflightTests(unittest.TestCase):
    def test_account_matrix_is_strict_and_each_failure_actionable(self):
        good={k:True for k in ('group_exists','worker_exists','worker_enabled','admin_exists','admin_enabled','admin_authorized')}
        check_accounts(good)
        for key in good:
            with self.subTest(key=key), self.assertRaises(SetupError):
                check_accounts(dict(good, **{key:False}))
        for bad in (dict(good, worker_enabled=1),dict(good, extra=True),[],{}):
            with self.assertRaises(SetupError): check_accounts(bad)

    def test_identifiers_are_exact_and_cannot_inject_terminal_output(self):
        self.assertEqual(identifier('synthetic-user'), 'synthetic-user')
        for bad in ('', ' typo', 'typo ', 'name\nOK', '\x1b[31m', 'x'*513):
            with self.assertRaises(SetupError): identifier(bad)
