"""Isolated load and real WAL backup/restore qualification; never live resources."""
import concurrent.futures
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from worker import engine
from worker.processor import SyncError, cloud_state_is_not_newer


A, B, ENTRY, PRODUCT, UNIT = [f'{n:032x}' for n in range(1, 6)]


def command(device, seq, number, operation):
    opid = f'{number:032x}'
    raw = engine.canonical(dict(schema_version=1, device_id=device, sequence=seq,
                               operation_id=opid, client_created_at='2026-11-14T00:00:00Z',
                               base_state_version=0, operation=operation))
    return raw, device, seq, opid


def add():
    return dict(type='entry.add', entry_id=ENTRY, product_id=PRODUCT, list_scope='general',
                store_id=None, quantity='1', unit_id=UNIT)


def adjust():
    return dict(type='entry.quantity.adjust', entry_id=ENTRY, delta='0.001', unit_id=UNIT)


def journal(db):
    return db.execute('SELECT * FROM operations ORDER BY operation_id').fetchall()


class QualificationTests(unittest.TestCase):
    def test_thousand_deltas_two_connections_and_all_replays_are_exactly_once(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'load.sqlite3'
            db = engine.sqlite_db(path)
            engine.process(db, *command(A, 1, 100, add())); db.close()
            barrier = threading.Barrier(2)

            def writer(device, first_seq, first_id):
                connection = engine.sqlite_db(path)
                try:
                    barrier.wait(timeout=10)
                    for index in range(500):
                        item = command(device, first_seq + index, first_id + index, adjust())
                        receipt, disposition = engine.process(connection, *item)
                        if receipt['status'] != 'applied' or disposition != 'NEW':
                            raise AssertionError('Delta nicht angewandt')
                        repeated, disposition = engine.process(connection, *item)
                        if repeated != receipt or disposition != 'DUPLICATE':
                            raise AssertionError('Replay nicht identisch')
                finally:
                    connection.close()

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                jobs = [pool.submit(writer, A, 2, 1000), pool.submit(writer, B, 1, 2000)]
                for job in jobs:
                    job.result(timeout=60)
            db = engine.sqlite_db(path)
            try:
                state = engine.state(db)
                self.assertEqual(state['data']['entries'][0]['quantity'], '2')
                self.assertEqual(state['data']['entries'][0]['revision'], 1001)
                self.assertEqual(state['state_version'], 1001)
                self.assertEqual(state['processed_sequences'], {A: 501, B: 500})
                self.assertEqual(len(journal(db)), 1001)
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            finally:
                db.close()

    def test_backup_of_active_wal_preserves_snapshot_and_journal_after_source_advances(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); path = root / 'source.sqlite3'
            writer = engine.sqlite_db(path)
            try:
                engine.process(writer, *command(A, 1, 100, add()))
                for seq in range(2, 102):
                    engine.process(writer, *command(A, seq, 1000 + seq, adjust()))
                expected_state = engine.state(writer); expected_journal = journal(writer)
                # Source remains open, WAL has committed pages: no unsafe file copy.
                reader = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
                backup = sqlite3.connect(root / 'backup.sqlite3')
                try:
                    reader.execute('PRAGMA query_only=ON'); reader.backup(backup)
                finally:
                    reader.close(); backup.close()
                engine.process(writer, *command(A, 102, 5000, adjust()))
                restored = engine.sqlite_db(root / 'backup.sqlite3')
                try:
                    self.assertEqual(engine.state(restored), expected_state)
                    self.assertEqual(journal(restored), expected_journal)
                    self.assertEqual(restored.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
                    self.assertGreater(engine.state(writer)['state_version'], expected_state['state_version'])
                    # Restored old copy must never overwrite a newer remote snapshot.
                    newer_cloud = dict(engine.state(writer), generated_at='2026-11-14T00:00:00Z')
                    with self.assertRaises(SyncError):
                        cloud_state_is_not_newer(None, restored, newer_cloud)
                finally:
                    restored.close()
            finally:
                writer.close()

    def test_restore_replay_uses_original_receipt_bytes_without_reapplying(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); db = engine.sqlite_db(root / 'source.sqlite3')
            item = command(A, 1, 100, add())
            receipt, _ = engine.process(db, *item)
            target = sqlite3.connect(root / 'restore.sqlite3')
            try:
                db.backup(target)
            finally:
                target.close(); db.close()
            restored = engine.sqlite_db(root / 'restore.sqlite3')
            try:
                before = journal(restored)
                result, disposition = engine.process(restored, *item)
                self.assertEqual(disposition, 'DUPLICATE'); self.assertEqual(result, receipt)
                self.assertEqual(journal(restored), before)
                self.assertEqual(json.loads(before[0][-1]), receipt)
                self.assertEqual(engine.state(restored)['state_version'], 1)
            finally:
                restored.close()
