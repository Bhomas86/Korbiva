import tempfile
import unittest
from pathlib import Path
from worker.engine import sqlite_db
from worker.bootstrap import initialize_empty
from worker import domain
from worker.processor import SyncError


class BootstrapTests(unittest.TestCase):
    def test_explicit_empty_initialization_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            db=sqlite_db(Path(d)/'state.sqlite3')
            try:
                self.assertTrue(initialize_empty(db));self.assertTrue(domain.active(db))
                version=db.execute('SELECT state_version FROM metadata').fetchone()[0]
                self.assertEqual(len(domain.objects(db,'units')),1)
                self.assertFalse(initialize_empty(db))
                self.assertEqual(db.execute('SELECT state_version FROM metadata').fetchone()[0],version)
            finally:db.close()
    def test_existing_inactive_catalog_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            db=sqlite_db(Path(d)/'state.sqlite3')
            try:
                domain.put(db,'units',dict(id='a'*32,name='Existing'))
                with self.assertRaises(SyncError):initialize_empty(db)
                self.assertFalse(domain.active(db))
            finally:db.close()
