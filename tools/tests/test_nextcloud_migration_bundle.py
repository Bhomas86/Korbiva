import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import unittest

from tools.nextcloud_migration_bundle import InventoryError, package, save_private
from worker.domain import put
from worker.engine import canonical, state
from worker.tests import test_domain

PHP = os.environ.get('AP15_PHP_BIN') or shutil.which('php')
VERIFIER = Path(__file__).resolve().parents[2] / 'nextcloud/tests/verify_migration_bundle.php'


class MigrationBundleTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_domain.DomainTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        f = self.fixture
        for _ in range(5):
            f.add()
            trip = f.start()
            f.buy(trip)
            f.finish(trip)
        put(f.db, 'logo_assets', {'id': 'e' * 64, 'png_base64': 'synthetic'})
        self.version = state(f.db)['state_version']
        self.output = f.path.with_name('export.json')

    def test_exact_tables_retain_hidden_categories_and_history(self):
        raw, counts = package(self.fixture.path, self.version)
        outer = json.loads(raw)
        self.assertEqual(hashlib.sha256(outer['payload'].encode()).hexdigest(), outer['sha256'])
        tables = json.loads(outer['payload'])['tables']
        self.assertEqual(counts['trips_by_state']['closed'], 5)
        self.assertEqual(counts['purchased_entries'], 5)
        self.assertEqual(counts['entry_lifecycle'], 5)
        self.assertEqual(counts['logo_assets'], 1)
        self.assertEqual(len(tables['entries']), 5)
        self.assertEqual(len(tables['operations']), counts['journal_entries'])
        originals = self.fixture.db.execute('SELECT kind,id,body FROM domain_objects ORDER BY kind,id').fetchall()
        self.assertEqual([(r['kind'], r['id'], r['body']) for r in tables['domain_objects']], originals)
        self.assertEqual(package(self.fixture.path, self.version)[0], raw)

    def test_source_version_and_extra_columns_are_checked(self):
        with self.assertRaisesRegex(InventoryError, 'source-version-changed'):
            package(self.fixture.path, self.version - 1)
        self.fixture.db.execute('ALTER TABLE operations ADD COLUMN future_format INTEGER')
        with self.assertRaisesRegex(InventoryError, 'unexpected-source-columns'):
            package(self.fixture.path, self.version)

    def test_package_is_private_and_never_replaces_existing_file(self):
        raw, _ = package(self.fixture.path, self.version)
        save_private(self.output, raw)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o600)
        with self.assertRaisesRegex(InventoryError, 'transfer-file-already-exists'):
            save_private(self.output, b'replacement')
        self.assertEqual(self.output.read_bytes(), raw)

    @unittest.skipUnless(PHP, 'PHP runtime unavailable')
    def test_php_recomputes_counts_and_rejects_modified_data(self):
        raw, counts = package(self.fixture.path, self.version)
        save_private(self.output, raw)
        command = [PHP, '-n', str(VERIFIER), str(self.output)]
        accepted = subprocess.run(command, capture_output=True, check=True)
        self.assertEqual(json.loads(accepted.stdout)['counts'], counts)
        outer = json.loads(raw)
        outer['payload'] = outer['payload'].replace('Milch', 'Käse')
        self.output.write_bytes(canonical(outer))
        bad_hash = subprocess.run(command, capture_output=True)
        self.assertEqual(bad_hash.returncode, 2)
        self.assertEqual(json.loads(bad_hash.stdout)['reason'], 'transfer-checksum-mismatch')
        payload = json.loads(outer['payload'])
        payload['counts']['purchased_entries'] -= 1
        outer['payload'] = canonical(payload).decode()
        outer['sha256'] = hashlib.sha256(outer['payload'].encode()).hexdigest()
        self.output.write_bytes(canonical(outer))
        bad_count = subprocess.run(command, capture_output=True)
        self.assertEqual(bad_count.returncode, 2)
        self.assertEqual(json.loads(bad_count.stdout)['reason'], 'transfer-counts-mismatch')

    @unittest.skipUnless(PHP, 'PHP runtime unavailable')
    def test_php_rehearsal_persists_and_compares_every_row(self):
        self.fixture.add('2.1')
        raw, _ = package(self.fixture.path, state(self.fixture.db)['state_version'])
        command = [PHP, '-n', str(VERIFIER.with_name('migration_rehearsal_test.php'))]
        tested = subprocess.run(command, input=raw, capture_output=True)
        self.assertEqual(tested.returncode, 0, tested.stderr.decode())
