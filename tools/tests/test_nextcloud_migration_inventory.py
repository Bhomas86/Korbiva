import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools.nextcloud_migration_inventory import InventoryError, inventory, main
from worker.domain import put
from worker.engine import state
from worker.tests import test_domain
from worker.tests.test_domain import ident


class MigrationInventoryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_domain.DomainTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)

    def test_inventory_includes_closed_and_open_purchases_without_exposing_data(self):
        f = self.fixture
        for _ in range(5):
            f.add()
            trip = f.start()
            f.buy(trip)
            f.finish(trip)
        f.add()
        f.start()
        put(f.db, 'logo_assets', {'id': 'a' * 64, 'png_base64': 'PRIVATE_LOGO'})
        before = state(f.db)
        report = inventory(f.path)
        self.assertTrue(report['source_checks_passed'])
        self.assertEqual(report['state_version'], before['state_version'])
        self.assertEqual(report['counts']['trips_by_state'], {'active': 1, 'closed': 5, 'ended_empty': 0})
        self.assertEqual(report['counts']['purchased_entries'], 5)
        self.assertEqual(report['counts']['entry_lifecycle'], 5)
        self.assertEqual(report['counts']['logo_assets'], 1)
        self.assertEqual(report['counts']['open_entries'], 1)
        self.assertEqual(report['counts']['removed_entries'], 5)
        self.assertEqual(report['pending_phone_and_dav_operations'], 'not_checked')
        self.assertEqual(report['cloud_writes'], 0)
        encoded = json.dumps(report)
        for private in ('Milch', 'Markt', 'PRIVATE_LOGO', f.product, str(f.path)):
            self.assertNotIn(private, encoded)
        self.assertEqual(before, state(f.db))

    def test_incomplete_or_unknown_data_is_reported_without_revealing_keys(self):
        f = self.fixture
        f.add()
        f.db.execute("UPDATE entries SET product_id=?", (ident(12345),))
        f.db.execute("DELETE FROM operations WHERE sequence=1")
        put(f.db, 'PRIVATE_EXTRA_KIND', {'id': ident(5678)})
        f.db.execute('CREATE TABLE private_extra_table (id INTEGER)')
        report = inventory(f.path)
        self.assertFalse(report['source_checks_passed'])
        self.assertEqual(report['checks']['unlinked_rows']['entries'], 1)
        self.assertEqual(report['checks']['journal_sequences_with_gaps'], 1)
        self.assertEqual(report['checks']['unknown_domain_object_count'], 1)
        self.assertEqual(report['checks']['additional_table_count'], 1)
        self.assertNotIn('private_extra', json.dumps(report).lower())

    def test_uncommitted_database_changes_are_not_counted(self):
        f = self.fixture
        f.add()
        f.db.execute('BEGIN IMMEDIATE')
        try:
            f.db.execute("UPDATE metadata SET state_version=999 WHERE singleton=1")
            f.db.execute("UPDATE entries SET removed=1")
            report = inventory(f.path)
            self.assertEqual(report['counts']['open_entries'], 1)
            self.assertNotEqual(report['state_version'], 999)
        finally:
            f.db.execute('ROLLBACK')

    def test_cli_selects_database_from_config_without_printing_private_config(self):
        f = self.fixture
        config = f.path.with_suffix('.toml')
        config.write_text('[nextcloud]\nurl = "https://private.invalid"\n[worker]\ndatabase = '
                          + json.dumps(str(f.path)) + '\n')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(['--config', str(config)]), 0)
        self.assertNotIn('private.invalid', output.getvalue())
        self.assertTrue(json.loads(output.getvalue())['source_checks_passed'])

    def test_rejects_missing_or_foreign_database_without_creating_files(self):
        with tempfile.TemporaryDirectory() as d:
            location = Path(d) / 'other.sqlite3'
            with self.assertRaisesRegex(InventoryError, 'existing-database-required'):
                inventory(location)
            self.assertFalse(location.exists())
            location.touch()
            with self.assertRaisesRegex(InventoryError, 'not-a-korbiva-database'):
                inventory(location)
            self.assertEqual(location.stat().st_size, 0)
