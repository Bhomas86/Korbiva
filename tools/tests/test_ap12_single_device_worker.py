import contextlib
import copy
import fcntl
import json
from pathlib import Path
import sqlite3
import unittest
from unittest.mock import patch

from tools import ap11_lab_prepare as prep
from tools import ap12_single_device_worker as start
from tools import ap12_single_device_provision as provisioning
from tools.tests import test_ap12_single_device_verify as fixtures
from worker import domain, engine, service


class SingleWorkerTests(unittest.TestCase):
    setUp = fixtures.FreshVerificationTests.setUp
    save_manifest = fixtures.FreshVerificationTests.save_manifest
    advanced = fixtures.FreshVerificationTests.advanced
    run_prepare = fixtures.FreshVerificationTests.run_prepare
    url = staticmethod(fixtures.FreshVerificationTests.url)
    ready = fixtures.FreshVerificationTests.ready
    interrupted = fixtures.FreshVerificationTests.interrupted
    inspect = fixtures.FreshVerificationTests.inspect
    acl_runner = fixtures.FreshVerificationTests.acl_runner

    def remote_check(self, client, plan, baseline, folder):
        self.assertEqual(7, folder)
        prep.require(client.snapshot() == baseline, 'synthetic-remote-mismatch')

    def ready_worker(self):
        self.interrupted(); fixtures.FreshVerificationTests.invoke(self)
        self.remote = copy.deepcopy(self.snapshot); self.remote['generated_at']='2026-11-16T00:00:00Z'
        self.inboxes={d:{} for d in self.visible}; self.receipts={}; self.publications=[]; self.cycles=[]
        self.dav.verify_folder=lambda *parts:True
        self.dav.read_state=lambda:copy.deepcopy(self.remote)
        self.dav.list_operations=lambda d:list(self.inboxes.get(d,{}))
        self.dav.read_operation=lambda d,f:self.inboxes[d][f]
        def publish(raw):
            self.remote=json.loads(raw);self.publications.append(raw)
        self.dav.publish_state=publish
        self.dav.publish_receipt=lambda d,f,raw:self.receipts.__setitem__((d,f),raw)
        def delete(d,f,raw):
            self.assertEqual(raw,self.inboxes[d][f]);del self.inboxes[d][f];return True
        self.dav.delete_processed=delete

    def worker_inspect(self,payload):
        result=self.inspect(payload)
        result['new_targets']['inbox']['empty']=not self.inboxes[self.new]
        result['new_targets']['receipts']['empty']=not self.receipts
        return result

    def checker(self,original,plan,folder):
        return provisioning.effective_checks(original,plan,folder,self.acl_runner)

    def once(self,cfg,mode,**kwargs):
        callback=kwargs['on_cycle']
        def completed(result):
            callback(result);self.cycles.append(result);service.STOP.set()
        return service.execute(cfg,mode,**dict(kwargs,on_cycle=completed))

    def launch(self,execute=None,inspector=None,checker=None):
        return start.run(self.output,enable_writes=True,factory=lambda cfg:self.client,
                         inspector=inspector or self.worker_inspect,checker=checker or self.checker,
                         group_folder=lambda client:7,execute=execute or self.once,service_config=self.service)

    def add_command(self):
        from worker.processor import operation_filename
        op_id='c'*32
        store=self.snapshot['data']['stores'][0]
        value=dict(schema_version=1,operation_id=op_id,device_id=self.new,sequence=1,
                   client_created_at='2026-11-16T00:00:00Z',base_state_version=self.remote['state_version'],
                   operation=dict(type='store.rename',id=store['id'],expected_revision=store['revision'],name='Synthetic S10 rename'))
        raw=engine.canonical(value);filename=operation_filename(1,op_id)
        self.inboxes[self.new][filename]=raw
        return value,raw,filename

    def test_preview_never_reads_credentials_or_starts_activation(self):
        self.ready_worker();before=self.database.read_bytes()
        result=start.preview(self.output)
        self.assertTrue(result['passed']);self.assertEqual(1,result['active_phone_inboxes'])
        self.assertEqual(4,result['preserved_original_bindings']);self.assertEqual(0,result['cloud_requests'])
        self.assertEqual(before,self.database.read_bytes());self.assertFalse((self.output/'activation').exists())

    def test_real_service_adds_only_new_owner_and_publishes_same_dataset_without_reset(self):
        self.ready_worker();original=(self.lab/'run.json').read_bytes();old_service=self.service.read_bytes()
        baseline_version=self.before['state_version']
        result=self.launch();self.assertEqual('run',result['mode'])
        self.assertEqual(baseline_version+1,self.remote['state_version'])
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            current=prep.database_manifest(db)
            self.assertEqual(5,db.execute('SELECT count(*) FROM device_owners').fetchone()[0])
            self.assertEqual(self.before['dataset_id'],current['dataset_id'])
            self.assertEqual(self.before['operation_count'],current['operation_count'])
            self.assertEqual(self.before['processed_sequences'],current['processed_sequences'])
        self.assertEqual(original,(self.lab/'run.json').read_bytes());self.assertEqual(old_service,self.service.read_bytes())
        self.assertFalse(json.loads((self.output/'preparation.json').read_text())['candidate']['safety']['allow_writes'])
        version=self.remote['state_version'];publications=len(self.publications)
        self.launch();self.assertEqual(version,self.remote['state_version']);self.assertEqual(publications,len(self.publications))

    def test_write_flag_and_accepted_acl_report_are_required(self):
        self.ready_worker()
        with self.assertRaisesRegex(prep.PreparationError,'explicit-enable-writes-required'):start.run(self.output)
        path=self.output/'provision/run.json';record=json.loads(path.read_text());record['phone_acl_verified']=False
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(prep.PreparationError,'verified-single-phone-provision-required'):start.preview(self.output)

    def test_old_service_change_stops_before_any_database_commit(self):
        self.ready_worker();self.service.write_text(self.service.read_text()+'\n# changed\n')
        with self.assertRaisesRegex(prep.PreparationError,'separate-service-config-changed'):self.launch()
        self.assertFalse((self.output/'activation').exists())

    def test_unknown_or_pending_historical_inbox_is_not_ignored_or_processed(self):
        self.ready_worker();self.visible.append('f'*32)
        with self.assertRaisesRegex(prep.PreparationError,'visible-inbox-set-changed'):self.launch()
        self.visible.pop();self.inboxes['a'*32]['pending.json']=b'synthetic'
        with self.assertRaisesRegex(prep.PreparationError,'historical-inbox-not-empty-do-not-reset'):self.launch()
        self.assertFalse((self.output/'activation/run.json').exists())

    def test_first_start_pending_new_inbox_blocks_before_binding(self):
        self.ready_worker();self.add_command()
        with self.assertRaisesRegex(prep.PreparationError,'first-start-inbox-not-empty'):self.launch()
        self.assertFalse((self.output/'activation/run.json').exists())

    def test_crash_before_commit_resumes_same_plan(self):
        self.ready_worker()
        def crash(*a,**k):raise RuntimeError('synthetic before COMMIT')
        with self.assertRaises(RuntimeError):self.launch(execute=crash)
        self.assertEqual('resume',start.preview(self.output)['action'])
        self.launch();self.assertEqual(self.before['state_version']+1,self.remote['state_version'])

    def test_crash_after_owner_commit_before_cloud_publication_does_not_bump_twice(self):
        self.ready_worker()
        def crash(cfg,mode,**kwargs):
            with service.WriterLock(cfg['worker']['database']):
                with contextlib.closing(service.sqlite_db(cfg['worker']['database'])) as db:
                    domain.configure_owners(db,cfg['worker']['device_owners'])
            raise RuntimeError('synthetic after binding COMMIT')
        with self.assertRaises(RuntimeError):self.launch(execute=crash)
        version=start.preview(self.output)['state_version']
        self.assertEqual(self.before['state_version'],self.remote['state_version'])
        self.launch();self.assertEqual(version,self.remote['state_version'])

    def test_committed_s10_operation_replays_after_crash_with_same_sequence_and_bytes(self):
        self.ready_worker();self.launch();item,raw,filename=self.add_command()
        def crash(cfg,mode,**kwargs):
            with service.WriterLock(cfg['worker']['database']):
                with contextlib.closing(service.sqlite_db(cfg['worker']['database'])) as db:
                    receipt,_=engine.process(db,raw,self.new,1,item['operation_id'])
                    self.assertEqual('applied',receipt['status'])
            raise RuntimeError('synthetic after S10 COMMIT before publication')
        with self.assertRaises(RuntimeError):self.launch(execute=crash)
        self.assertEqual(raw,self.inboxes[self.new][filename])
        self.launch();self.assertEqual(1,self.cycles[-1]['duplicate'])
        self.assertEqual(1,self.remote['processed_sequences'][self.new]);self.assertFalse(self.inboxes[self.new])
        self.assertIn((self.new,filename),self.receipts)
        self.assertEqual('resume',start.preview(self.output)['action'])

    def test_canonical_writer_lock_is_held_before_actual_sqlite_factory(self):
        self.ready_worker();original=service.sqlite_db;calls=[]
        def audited(path):
            with Path(str(self.database.resolve())+'.worker-lock').open('rb') as fd:
                with self.assertRaises(BlockingIOError):fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            calls.append(path);return original(path)
        with patch.object(service,'sqlite_db',audited):self.launch()
        self.assertEqual([str(self.database)],calls)

    def test_database_change_in_lock_handover_is_rejected_before_initialization(self):
        self.ready_worker()
        def race(cfg,mode,**kwargs):
            with sqlite3.connect(self.database) as db:db.execute('UPDATE metadata SET state_version=99')
            return self.once(cfg,mode,**kwargs)
        with self.assertRaisesRegex(prep.PreparationError,'database-changed-before-first-activation'):self.launch(execute=race)
        with sqlite3.connect(self.database) as db:self.assertEqual(4,db.execute('SELECT count(*) FROM device_owners').fetchone()[0])

    def test_changed_acl_or_admin_visibility_stops_before_activation_record(self):
        self.ready_worker()
        with self.assertRaisesRegex(prep.PreparationError,'effective-phone-acl-changed'):
            self.launch(checker=lambda *args:[dict(passed=False)])
        def hidden(payload):
            result=self.worker_inspect(payload);result['admin_all_directories_readable']=False;return result
        with self.assertRaisesRegex(prep.PreparationError,'effective-admin-or-parent-rights-changed'):
            self.launch(inspector=hidden)
        self.assertFalse((self.output/'activation/run.json').exists())

    def test_historical_ack_or_journal_tampering_blocks_resume(self):
        self.ready_worker();self.launch()
        with sqlite3.connect(self.database) as db:db.execute("UPDATE operations SET payload_sha='changed' WHERE operation_id=(SELECT operation_id FROM operations LIMIT 1)")
        with self.assertRaisesRegex(prep.PreparationError,'original-journal-changed'):start.preview(self.output)

    def test_historical_device_ack_must_stay_exact_on_resume(self):
        self.ready_worker();self.launch()
        with sqlite3.connect(self.database) as db:
            db.execute('UPDATE devices SET processed_sequence=processed_sequence+1 WHERE device_id=(SELECT device_id FROM devices LIMIT 1)')
        with self.assertRaisesRegex(prep.PreparationError,'historical-device-ack-changed'):start.preview(self.output)

    def test_changed_native_folder_identity_prevents_first_owner_commit(self):
        self.ready_worker()
        def changed(payload):
            result=self.worker_inspect(payload);result['new_targets']['inbox']['cache_id']=999;return result
        with self.assertRaisesRegex(prep.PreparationError,'accepted-phone-folder-identity-or-first-start-emptiness-changed'):
            self.launch(inspector=changed)
        self.assertFalse((self.output/'activation/run.json').exists())

    def test_cloud_ahead_or_changed_dataset_stops_before_first_binding(self):
        from worker import processor
        self.ready_worker();self.remote['state_version']+=1
        with self.assertRaises(processor.SyncError):self.launch()
        self.remote['state_version']-=1
        marker=next(r for r in self.remote['data']['history'] if r.get('record_type')=='dataset')
        marker['id']='f'*32
        with self.assertRaisesRegex(prep.PreparationError,'cloud-dataset-changed'):self.launch()
        self.assertFalse((self.output/'activation/run.json').exists())

    def test_transport_rejects_foreign_write_and_cloud_dataset_rollback(self):
        self.ready_worker();_,_,plan,_,_,_,_=start.approved(self.output)
        transport=start.SingleDeviceTransport(self.dav,plan)
        for action in (lambda:transport.publish_receipt('a'*32,'file',b'x'),
                       lambda:transport.delete_processed('a'*32,'file',b'x'),
                       lambda:transport.read_operation('a'*32,'file')):
            with self.assertRaisesRegex(prep.PreparationError,'foreign-device-transport-operation-forbidden'):action()
        self.remote['state_version']=0
        with self.assertRaisesRegex(prep.PreparationError,'cloud-state-below-prepared-baseline'):transport.read_state()


if __name__=='__main__':unittest.main()
