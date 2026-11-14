"""Actual process death across journal/publication boundaries on temporary disks."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from worker.engine import sqlite_db,state
from worker.processor import run_once
from worker.tests.crash_harness import DiskDav
from worker.tests.test_processor import A,B,ITEM_A,operation


class ProcessCrashTests(unittest.TestCase):
    def recover(self,point):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'.korbiva-crash-test').touch()
            for area in ['inbox','receipts']:
                for device in [A,B]:(root/area/device).mkdir(parents=True)
            (root/'state').mkdir()
            filename,payload=operation(A,1,ITEM_A)
            (root/'inbox'/A/filename).write_bytes(payload)
            result=subprocess.run([sys.executable,'-m','worker.tests.crash_harness',str(root),point],cwd=Path(__file__).resolve().parents[2],capture_output=True,timeout=15)
            self.assertEqual(result.returncode,-signal.SIGKILL,result.stderr.decode())
            db=sqlite_db(root/'worker.sqlite3')
            try:
                before=state(db)
                self.assertEqual(before['state_version'],0 if point=='before_commit' else 1)
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                from worker.service import execute
                cfg={'worker':{'database':str(root/'worker.sqlite3'),'devices':[A,B],'poll_seconds':3},'safety':{'test_only':True,'allow_writes':True}}
                result=execute(cfg,'once',enable_writes=True,transport=DiskDav(root))
                self.assertEqual(state(db)['state_version'],1)
                self.assertEqual(len(state(db)['data']['entries']),1)
                self.assertEqual(db.execute('SELECT count(*) FROM operations').fetchone()[0],1)
                receipt=json.loads((root/'receipts'/A/filename).read_bytes())
                self.assertEqual(receipt['status'],'applied');self.assertEqual(receipt['state_version'],1)
                self.assertFalse((root/'inbox'/A/filename).exists())
                cloud=json.loads((root/'current.json').read_bytes());cloud.pop('generated_at')
                self.assertEqual(cloud,state(db))
                # Exact replay after recovery still cannot create another business commit.
                (root/'inbox'/A/filename).write_bytes(payload)
                run_once(db,DiskDav(root));self.assertEqual(state(db)['state_version'],1)
            finally:db.close()
    def test_sigkill_before_commit_rolls_back_partial_business_write(self):self.recover('before_commit')
    def test_sigkill_after_commit_republishes_from_durable_journal(self):self.recover('after_commit')
    def test_sigkill_after_snapshot_repairs_receipt_before_cleanup(self):self.recover('after_snapshot')
    def test_sigkill_after_receipt_keeps_exactly_once_cleanup_replay(self):self.recover('after_receipt')
