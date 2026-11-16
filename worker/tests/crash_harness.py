"""Disk-only fake cloud for SIGKILL tests; never creates a network connection."""
import json
import os
from pathlib import Path
import signal
import sys
from worker import engine
from worker.processor import run_once


class DiskDav:
    def __init__(self,root,crash=None):
        self.root=Path(root);self.crash=crash
        if not (self.root/'.korbiva-crash-test').is_file():raise ValueError('Kein isolierter Crash-Testordner')
    def stop(self,point):
        if self.crash==point:os.kill(os.getpid(),signal.SIGKILL)
    def verify_folder(self,*parts):
        if not self.root.joinpath(*parts).is_dir():raise ValueError('Testordner fehlt')
    def list_devices(self):return sorted(p.name for p in (self.root/'inbox').iterdir())
    def list_operations(self,device):return sorted(p.name for p in (self.root/'inbox'/device).iterdir())
    def read_operation(self,device,filename):return (self.root/'inbox'/device/filename).read_bytes()
    def read_state(self):
        p=self.root/'current.json'
        return json.loads(p.read_bytes()) if p.exists() else None
    def publish_state(self,raw):
        self.stop('after_commit')
        (self.root/'current.json').write_bytes(raw)
        self.stop('after_snapshot')
    def publish_receipt(self,device,filename,raw):
        (self.root/'receipts'/device/filename).write_bytes(raw)
        self.stop('after_receipt')
    def delete_processed(self,device,filename,expected_bytes):
        p=self.root/'inbox'/device/filename
        if p.read_bytes()!=expected_bytes:raise ValueError('Testdatei verändert')
        p.unlink();return True


def main():
    root,point=sys.argv[1:]
    dav=DiskDav(root,point)
    if point=='before_commit':
        original=engine.execute
        def execute(db,op):
            result=original(db,op);os.kill(os.getpid(),signal.SIGKILL);return result
        engine.execute=execute
    from worker import service
    cfg={'worker':{'database':str(Path(root)/'worker.sqlite3'),'devices':dav.list_devices(),'poll_seconds':3},'safety':{'test_only':True,'allow_writes':True}}
    service.execute(cfg,'run',enable_writes=True,transport=dav)


if __name__=='__main__':main()
