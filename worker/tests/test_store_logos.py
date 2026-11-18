import base64
import hashlib
import struct
import unittest
import zlib
from worker import domain
from worker.engine import DomainRejection, canonical, state
from worker.processor import run_once, snapshot_for
from worker.partitioned_transport import PartitionedTransport
from worker.store_logos import png, enable
from worker.tests import test_domain
from worker.tests.test_partitioned_snapshot import ResourceDav, CLOCK


def image(size=32):
    def chunk(kind, data): return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\0\xff\0\xff'*size)*size))+chunk(b'IEND',b'')


class LogoTests(unittest.TestCase):
    def setUp(self):
        self.case=test_domain.DomainTests(); self.case.setUp(); self.db=self.case.db
    def tearDown(self): self.case.tearDown()
    def send(self, raw=None, revision=1):
        return self.case.send('store.logo.set',id=self.case.store,expected_revision=revision,
                              website='https://example.invalid',png_base64=base64.b64encode(raw or image()).decode())
    def test_reference_only_and_replay_never_changes_image_or_revision(self):
        self.assertEqual(self.send()['status'],'applied')
        store=domain.get(self.db,'stores',self.case.store)
        digest=hashlib.sha256(image()).hexdigest()
        self.assertEqual(store['logo'],dict(path='catalog/logo-'+digest+'.png',bytes=len(image()),sha256=digest))
        self.assertNotIn('png_base64',store)
        from worker.engine import process
        before=state(self.db)
        self.assertEqual(process(self.db,*self.case.last)[1],'DUPLICATE')
        self.assertEqual(state(self.db),before)
        self.assertEqual(self.send(revision=1)['code'],'VERSION_CONFLICT')
    def test_invalid_png_and_payload_roll_back_business_rows(self):
        before=domain.get(self.db,'stores',self.case.store)
        for bad in [b'html',image(65),image()+b'tail',image()[:-1],b'x'*8193]:
            self.assertEqual(self.send(bad)['status'],'rejected')
            self.assertEqual(domain.get(self.db,'stores',self.case.store),before)
            self.assertFalse(domain.objects(self.db,'logo_assets'))
        with self.assertRaises(DomainRejection): png(image().replace(b'IDAT',b'iDAT'))
    def test_publish_verifies_image_before_catalog_and_idle_does_not_write(self):
        dav=ResourceDav(); dav.snapshot=canonical(snapshot_for(self.db,CLOCK))
        self.send()
        result=run_once(self.db,PartitionedTransport(dav,self.db,CLOCK),CLOCK)
        self.assertTrue(result['snapshot_published'])
        events=dav.events
        logo=domain.get(self.db,'stores',self.case.store)['logo']['path']
        self.assertLess(events.index('PUT '+logo),events.index('PUT catalog/current.json'))
        self.assertEqual(dav.resources[logo],image())
        before=list(events)
        self.assertFalse(run_once(self.db,PartitionedTransport(dav,self.db,CLOCK),CLOCK)['snapshot_published'])
        self.assertEqual(events,before)
    def test_capability_is_explicit_idempotent_and_preserves_dataset_identity(self):
        domain.configure_owners(self.db,{test_domain.ident(90):'synthetic-owner'})
        from worker.partitioned_snapshot import project
        import json
        learning_before=json.loads(project(snapshot_for(self.db,CLOCK))[1]['archive/index.json'])['learning_generation']
        before=state(self.db); marker=domain.objects(self.db,'metadata')[0]
        enable(self.db); first=state(self.db)
        self.assertEqual(first['state_version'],before['state_version']+1)
        self.assertEqual(domain.objects(self.db,'metadata')[0]['id'],marker['id'])
        self.assertIn('store.logo.v1',domain.objects(self.db,'metadata')[0]['capabilities'])
        self.assertEqual(json.loads(project(snapshot_for(self.db,CLOCK))[1]['archive/index.json'])['learning_generation'],learning_before)
        domain.configure_owners(self.db,{test_domain.ident(90):'synthetic-owner'})
        enable(self.db); self.assertEqual(state(self.db),first)
    def test_crash_after_logo_put_preserves_manifest_inbox_and_replays_once(self):
        from worker.processor import operation_filename, SyncError
        dav=ResourceDav(); before=canonical(snapshot_for(self.db,CLOCK)); dav.snapshot=before
        self.send(); raw,device,seq,opid=self.case.last
        name=operation_filename(seq,opid); dav.inbox[device][name]=raw
        dav.fail_on='resource-put'
        with self.assertRaises(SyncError): run_once(self.db,PartitionedTransport(dav,self.db,CLOCK),CLOCK)
        self.assertEqual(dav.snapshot,before); self.assertIn(name,dav.inbox[device]); self.assertFalse(dav.receipts)
        result=run_once(self.db,PartitionedTransport(dav,self.db,CLOCK),CLOCK)
        self.assertEqual(result['duplicate'],1); self.assertEqual(result['cleaned'],1)
        self.assertEqual(domain.get(self.db,'stores',self.case.store)['revision'],2)


if __name__=='__main__': unittest.main()
