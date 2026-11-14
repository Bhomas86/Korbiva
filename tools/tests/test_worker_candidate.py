import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from tools import nextcloud_worker_candidate as probe
from worker.engine import sqlite_db,canonical,process


class CandidateTests(unittest.TestCase):
    def test_candidate_migration_preserves_original_and_clone_journal(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'original.sqlite3';db=sqlite_db(source);db.close()
            before=source.read_bytes();target=Path(root)/'copy';target.mkdir()
            result=probe.migration_probe(source,target)
            self.assertTrue(result['projection_preserved']);self.assertTrue(result['journal_preserved'])
            self.assertEqual(source.read_bytes(),before)
    def test_real_legacy_shape_with_six_operations_is_preserved_without_catalog_guessing(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'legacy.sqlite3';db=sqlite_db(source)
            for n in range(6):
                device=f'{90:032x}';opid=f'{200+n:032x}'
                raw=canonical(dict(schema_version=1,device_id=device,sequence=n+1,operation_id=opid,client_created_at='x',base_state_version=n,
                    operation=dict(type='entry.add',entry_id=f'{300+n:032x}',product_id=f'{400+n:032x}',list_scope='general',store_id=None,quantity='1',unit_id=f'{500+n:032x}')))
                process(db,raw,device,n+1,opid)
            for table in ['domain_objects','domain_settings','device_owners']:db.execute('DROP TABLE '+table)
            db.close();before=source.read_bytes();target=Path(root)/'copy';target.mkdir()
            result=probe.migration_probe(source,target)
            self.assertEqual(result['state_version'],6);self.assertEqual(result['entries'],6);self.assertEqual(result['journal_operations'],6)
            self.assertEqual(result['unresolved_products'],6);self.assertFalse(result['model_active'])
            self.assertTrue(result['journal_preserved']);self.assertEqual(source.read_bytes(),before)
    def test_synthetic_checks_run_without_live_configuration_or_network(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertTrue(all(probe.synthetic_probe(root).values()))
    def test_existing_destination_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/'a.sqlite3';destination=Path(root)/'b.sqlite3'
            db=sqlite_db(source);db.close();destination.write_bytes(b'preserve-me')
            with self.assertRaises(ValueError):probe.copy_database(source,destination)
            self.assertEqual(destination.read_bytes(),b'preserve-me')
    def test_foreign_or_missing_database_is_not_repaired(self):
        with tempfile.TemporaryDirectory() as root:
            missing=Path(root)/'missing.sqlite3'
            with self.assertRaises(ValueError):probe.copy_database(missing,Path(root)/'copy.sqlite3')
            self.assertFalse(missing.exists())
    def test_errors_do_not_echo_private_paths_or_config(self):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):code=probe.main(['--config','/private/SECRET-CONFIG-DO-NOT-ECHO'])
        self.assertEqual(code,2);self.assertNotIn('SECRET-CONFIG',output.getvalue());self.assertEqual(json.loads(output.getvalue())['cloud_requests'],0)
