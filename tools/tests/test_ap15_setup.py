import contextlib
import io
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from tools.ap15_setup import main


class SetupTests(unittest.TestCase):
    def test_preview_and_decline_never_create_journal_or_apply(self):
        for preview in (True,False):
            with self.subTest(preview=preview), tempfile.TemporaryDirectory() as d:
                calls=[]
                def adapter(action,value):
                    calls.append(action)
                    return dict(nextcloud='34.0.5',groupfolders='22.0.6',authorized=True)
                answers=['https://example.invalid','members','writer','operator','Synthetic']+([] if preview else ['nein'])
                out=io.StringIO();journal=Path(d)/'not-created'
                with patch('tools.ap15_setup.check_server',return_value='https://example.invalid'), patch('tools.ap15_setup.NativeAdapter',return_value=adapter), patch('builtins.input',side_effect=answers), patch('tools.ap15_setup.getpass.getpass',return_value='PRIVATE'), patch('tools.ap15_setup.authenticate') as auth, contextlib.redirect_stdout(out):
                    argv=['--journal-directory',str(journal)]+(['--preview'] if preview else [])
                    self.assertEqual(main(argv),0)
                    self.assertEqual(calls,['accounts'])
                    self.assertFalse(journal.exists())
                    self.assertNotIn('PRIVATE',out.getvalue())
                    auth.assert_called_once_with('https://example.invalid','writer','PRIVATE')
