"""Offline AP10a domain tests, actual durable engine/journal, no DAV access."""
import json
import tempfile
import unittest
from pathlib import Path
from worker.engine import sqlite_db, process, canonical, state


def ident(n): return f'{n:032x}'


class DomainTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.sqlite3'
        self.db=sqlite_db(self.path);self.seq={};self.op=1000
        self.unit=ident(1);self.product=ident(2);self.store=ident(3);self.other=ident(4)
        self.send('unit.create',id=self.unit,name='Liter',symbol='l',compatibility_key='volume',base_factor='1')
        self.send('product.create',id=self.product,name='Milch',unit_ids=[self.unit],default_unit_id=self.unit)
        for store,name in [(self.store,'Markt'),(self.other,'Anderer Markt')]: self.send('store.create',id=store,name=name)
        self.send('catalog.activate',expected_state_version=4)
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def send(self,kind,device=90,**fields):
        device=ident(device);seq=self.seq.get(device,0)+1;self.seq[device]=seq;self.op+=1;opid=ident(self.op)
        raw=canonical(dict(schema_version=1,device_id=device,sequence=seq,operation_id=opid,client_created_at='2026-11-13T00:00:00Z',base_state_version=0,operation=dict(type=kind,**fields)))
        self.last=(raw,device,seq,opid)
        r,_=process(self.db,*self.last)
        return r
    def data(self,kind):return state(self.db)['data'][kind]
    def add(self,qty='2',scope='general',store=None):
        eid=ident(self.op+10000)
        r=self.send('entry.add',entry_id=eid,product_id=self.product,list_scope=scope,store_id=store,quantity=qty,unit_id=self.unit)
        self.assertEqual(r['status'],'applied',r);return eid
    def start(self,store=None):
        tid=ident(self.op+20000);r=self.send('trip.start',trip_id=tid,store_id=store or self.store);self.assertEqual(r['status'],'applied',r);return tid
    def trip(self,tid):return next(t for t in self.data('trips') if t['id']==tid)
    def open(self,tid):
        store=self.trip(tid)['store_id']
        return {e['entry_id']:e['revision'] for e in self.data('entries') if not e['removed'] and (e['list_scope']=='general' or e['store_id']==store)}
    def live(self,tid):return [p for p in self.data('purchased_entries') if p['trip_id']==tid and p['status']!='cancelled']
    def buy(self,tid,amounts=None):
        return self.send('trip.check_group' if amounts is None else 'trip.buy_partial',trip_id=tid,expected_revision=self.trip(tid)['revision'],product_id=self.product,source_revisions=self.open(tid),**({} if amounts is None else dict(source_amounts=amounts)))
    def finish(self,tid):
        return self.send('trip.finish',trip_id=tid,expected_revision=self.trip(tid)['revision'],open_source_revisions=self.open(tid),purchase_revisions={p['id']:p['revision'] for p in self.live(tid)})
    def test_unused_product_unit_can_be_unchecked_but_history_stays_protected(self):
        extra=ident(45)
        self.send('unit.create',id=extra,name='Gramm',symbol='g',compatibility_key='mass',base_factor='0.001')
        r=self.send('product.units.set',id=self.product,expected_revision=1,unit_ids=[self.unit,extra],default_unit_id=self.unit)
        self.assertEqual(r['status'],'applied',r)
        r=self.send('product.units.set',id=self.product,expected_revision=2,unit_ids=[self.unit],default_unit_id=self.unit)
        self.assertEqual(r['status'],'applied',r)
        self.add();t=self.start();self.buy(t);self.finish(t)
        before=self.data('purchased_entries')
        r=self.send('product.units.set',id=self.product,expected_revision=3,unit_ids=[extra],default_unit_id=extra)
        self.assertEqual(r['status'],'rejected',r)
        self.assertEqual(before,self.data('purchased_entries'))

    def test_rename_persists_and_does_not_rewrite_historical_amounts(self):
        self.add();t=self.start();self.buy(t);self.finish(t);before=self.live(t)
        self.send('product.rename',id=self.product,expected_revision=1,name='Vollmilch')
        self.assertEqual(self.live(t),before);self.db.close();self.db=sqlite_db(self.path)
        self.assertEqual(self.data('products')[0]['name'],'Vollmilch')
    def test_unspecified_duplicate_and_mixed_quantity_never_implies_one(self):
        self.add(None);self.add(None);self.assertEqual(len(self.data('entries')),1)
        self.assertIsNone(self.data('entries')[0]['quantity']);self.add('3');self.add(None)
        self.assertEqual(self.data('entries')[0]['quantity'],'3')
    def test_two_devices_start_same_store_share_one_trip(self):
        self.add();a=self.start();r=self.send('trip.start',device=91,trip_id=ident(500),store_id=self.store)
        self.assertEqual(r['status'],'applied');self.assertEqual([t['id'] for t in self.data('trips')],[a])
    def test_empty_and_wrong_store_cannot_start(self):
        self.add(scope='store',store=self.other)
        r=self.send('trip.start',trip_id=ident(600),store_id=self.store)
        self.assertEqual(r['code'],'EMPTY_TRIP')
    def test_partial_buy_keeps_sources_and_group_undo_preserves_new_open_amount(self):
        a=self.add('2');b=self.add('1','store',self.store);t=self.start()
        self.assertEqual(self.buy(t,{a:'1',b:'1'})['status'],'applied')
        self.add('1');ps=self.live(t)
        r=self.send('trip.undo_group',trip_id=t,expected_revision=self.trip(t)['revision'],product_id=self.product,purchase_revisions={p['id']:p['revision'] for p in ps})
        self.assertEqual(r['status'],'applied',r)
        opened=[e for e in self.data('entries') if not e['removed']]
        self.assertEqual({e['list_scope']:e['quantity'] for e in opened},{'general':'3','store':'1'})
    def test_group_conflict_rolls_back_all_sources_and_consumes_sequence(self):
        a=self.add('2');self.add('1','store',self.store);t=self.start();before=self.data('entries')
        r=self.send('trip.check_group',trip_id=t,expected_revision=1,product_id=self.product,source_revisions={a:1})
        self.assertEqual(r['code'],'GROUP_CHANGED');self.assertEqual(self.data('entries'),before);self.assertEqual(self.live(t),[])
    def test_invalid_second_partial_source_rolls_back_first(self):
        a=self.add('2');b=self.add('1','store',self.store);t=self.start();before=self.data('entries')
        r=self.buy(t,{a:'1',b:'100'})
        self.assertEqual(r['code'],'INVALID_QUANTITY');self.assertEqual(self.data('entries'),before);self.assertEqual(self.live(t),[])
    def test_finish_conflicts_if_another_device_adds_open_item(self):
        self.add();t=self.start();self.buy(t);old=self.open(t);self.add()
        r=self.send('trip.finish',trip_id=t,expected_revision=self.trip(t)['revision'],open_source_revisions=old,purchase_revisions={p['id']:p['revision'] for p in self.live(t)})
        self.assertEqual(r['code'],'SOURCE_CHANGED');self.assertFalse(self.trip(t)['is_final'])
    def test_restore_same_session_retains_cart_and_completion_ordinal(self):
        self.add();t=self.start();self.buy(t);self.assertEqual(self.finish(t)['status'],'applied')
        first=self.trip(t)['first_completion_ordinal'];r=self.send('trip.restore',trip_id=t,expected_revision=self.trip(t)['revision'])
        self.assertEqual(r['status'],'applied');self.assertTrue(all(p['status']=='checked' for p in self.live(t)))
        self.finish(t);self.assertEqual(self.trip(t)['first_completion_ordinal'],first);self.assertEqual(len(self.data('trips')),1)
    def test_new_store_session_permanently_blocks_old_restore_even_if_empty_ended(self):
        self.add();a=self.start();self.buy(a);self.finish(a);eid=self.add();b=self.start()
        e=next(e for e in self.data('entries') if e['entry_id']==eid)
        self.send('entry.remove',entry_id=eid,expected_revision=e['revision'])
        self.send('trip.end_empty',trip_id=b,expected_revision=self.trip(b)['revision'])
        self.assertEqual(self.send('trip.restore',trip_id=a,expected_revision=self.trip(a)['revision'])['code'],'RESTORE_NEWER_STORE_TRIP')
    def test_three_newer_global_completions_block_restore(self):
        self.add();a=self.start();self.buy(a);self.finish(a)
        for _ in range(3):
            self.add();b=self.start(self.other);self.buy(b);self.finish(b)
        self.assertEqual(self.send('trip.restore',trip_id=a,expected_revision=self.trip(a)['revision'])['code'],'RESTORE_TOO_OLD')
    def test_partial_return_to_selected_source_only(self):
        self.add('2');self.add('1','store',self.store);t=self.start();self.buy(t)
        p=next(p for p in self.live(t) if p['list_scope']=='general')
        r=self.send('trip.return_partial',trip_id=t,expected_revision=self.trip(t)['revision'],purchase_revisions={p['id']:p['revision']},source_amounts={p['id']:'1'})
        self.assertEqual(r['status'],'applied',r);self.assertEqual([e['quantity'] for e in self.data('entries') if not e['removed']],['1'])
        self.assertEqual(sum(p['status']!='cancelled' for p in self.live(t)),2)
    def test_purchase_replay_after_restart_never_duplicates_cart(self):
        self.add();t=self.start();self.buy(t);last=self.last;before=self.live(t)
        self.db.close();self.db=sqlite_db(self.path);r,kind=process(self.db,*last)
        self.assertEqual(kind,'DUPLICATE');self.assertEqual(self.live(t),before)
    def test_activation_rejects_unknown_legacy_references_and_keeps_data(self):
        path=Path(self.tmp.name)/'legacy.sqlite3';db=sqlite_db(path)
        try:
            db.execute('INSERT INTO entries VALUES(?,?,?,?,?,?,1,0)',(ident(700),ident(701),'general',None,'2',self.unit))
            raw=canonical(dict(schema_version=1,device_id=ident(90),sequence=1,operation_id=ident(800),client_created_at='x',base_state_version=0,operation=dict(type='catalog.activate',expected_state_version=0)))
            r,_=process(db,raw,ident(90),1,ident(800))
            self.assertEqual(r['code'],'ENTITY_NOT_FOUND');self.assertEqual(len(state(db)['data']['entries']),1)
        finally:db.close()
    def test_transfer_split_explicit_merge_and_undo(self):
        a=self.add('3');before=self.data('entries')
        r=self.send('entry.move',entry_id=a,expected_revision=1,destination_scope='store',store_id=self.store,mode='split',target_duplicate='ask',split_amount='1',new_entry_id=ident(850))
        self.assertEqual(r['status'],'applied',r);old=self.last[3]
        self.assertEqual({e['list_scope']:e['quantity'] for e in self.data('entries') if not e['removed']},{'general':'2','store':'1'})
        self.assertEqual(self.send('planning.undo',operation_id=old)['status'],'applied')
        self.assertEqual([(e['list_scope'],e['quantity']) for e in self.data('entries') if not e['removed']],[('general','3')])
    def test_undo_cannot_overwrite_later_change_or_other_devices_change(self):
        a=self.add('2');original=self.last[3]
        self.assertEqual(self.send('planning.undo',device=91,operation_id=original)['code'],'PERMISSION_DENIED')
        self.send('entry.quantity.set',entry_id=a,expected_revision=1,unit_id=self.unit,quantity='5')
        self.assertEqual(self.send('planning.undo',operation_id=original)['code'],'VERSION_CONFLICT')
    def test_remove_last_open_item_ends_empty_session_automatically(self):
        a=self.add();t=self.start();self.send('entry.remove',entry_id=a,expected_revision=1)
        self.assertEqual(self.trip(t)['state'],'ended_empty');self.assertFalse(self.trip(t)['is_final'])
    def test_catalog_malformed_input_is_rejected_and_connection_remains_usable(self):
        r=self.send('product.create',id=ident(870),name='Bad',unit_ids=[{}],default_unit_id={})
        self.assertEqual(r['status'],'rejected');self.assertFalse(self.db.in_transaction)
        self.assertEqual(self.send('product.rename',id=self.product,expected_revision=1,name='Neu')['status'],'applied')
    def test_unit_conversion_exact_and_incompatible_units_preserved_separately(self):
        small=ident(880);other=ident(881)
        self.send('unit.create',id=small,name='Milliliter',symbol='ml',compatibility_key='volume',base_factor='0.001')
        self.send('unit.create',id=other,name='Gramm',symbol='g',compatibility_key='mass',base_factor='1')
        self.send('product.units.set',id=self.product,expected_revision=1,unit_ids=[self.unit,small,other],default_unit_id=self.unit)
        self.add('1')
        r=self.send('entry.add',entry_id=ident(882),product_id=self.product,list_scope='general',store_id=None,quantity='250',unit_id=small)
        self.assertEqual(r['status'],'applied');self.assertEqual(self.data('entries')[0]['quantity'],'1.25')
        r=self.send('entry.add',entry_id=ident(883),product_id=self.product,list_scope='general',store_id=None,quantity='5',unit_id=other)
        self.assertEqual(r['status'],'applied');self.assertEqual(len([e for e in self.data('entries') if not e['removed']]),2)
    def test_two_real_connections_competing_finish_commit_only_one_finalization(self):
        import threading
        self.add();t=self.start();self.buy(t)
        op=dict(type='trip.finish',trip_id=t,expected_revision=self.trip(t)['revision'],open_source_revisions=self.open(t),purchase_revisions={p['id']:p['revision'] for p in self.live(t)})
        barrier=threading.Barrier(2);results=[]
        def finish(n):
            db=sqlite_db(self.path)
            try:
                device=ident(n);opid=ident(n+10000)
                raw=canonical(dict(schema_version=1,operation_id=opid,device_id=device,sequence=1,client_created_at='x',base_state_version=0,operation=op))
                barrier.wait(timeout=5);results.append(process(db,raw,device,1,opid)[0]['status'])
            finally:db.close()
        threads=[threading.Thread(target=finish,args=(n,)) for n in (92,93)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=10);self.assertFalse(thread.is_alive())
        self.assertCountEqual(results,['applied','rejected']);self.assertEqual(self.trip(t)['completion_revision'],1)
    def test_two_newer_completions_do_not_block_restore(self):
        self.add();a=self.start();self.buy(a);self.finish(a)
        for _ in range(2):
            self.add();b=self.start(self.other);self.buy(b);self.finish(b)
        self.assertEqual(self.send('trip.restore',trip_id=a,expected_revision=self.trip(a)['revision'])['status'],'applied')
    def test_unknown_active_product_and_nonpositive_quantities_rejected(self):
        for q in ['0','-1','1.0000001']:
            r=self.send('entry.add',entry_id=ident(900),product_id=self.product,list_scope='general',store_id=None,quantity=q,unit_id=self.unit)
            self.assertEqual(r['code'],'INVALID_QUANTITY')
        r=self.send('entry.add',entry_id=ident(900),product_id=ident(999),list_scope='general',store_id=None,quantity='1',unit_id=self.unit)
        self.assertEqual(r['code'],'ENTITY_NOT_FOUND')
    def test_migration_keeps_existing_journal_and_receipt_byte_identity(self):
        db=sqlite_db(Path(self.tmp.name)/'migration.sqlite3')
        try:
            operation=dict(type='entry.add',entry_id=ident(950),product_id=self.product,list_scope='general',store_id=None,quantity='2',unit_id=self.unit)
            def send(n,op):
                raw=canonical(dict(schema_version=1,device_id=ident(90),sequence=n,operation_id=ident(960+n),client_created_at='x',base_state_version=0,operation=op))
                return process(db,raw,ident(90),n,ident(960+n))[0]
            original=send(1,operation);journal=db.execute('SELECT * FROM operations').fetchone()
            send(2,dict(type='unit.create',id=self.unit,name='Liter',symbol='l',compatibility_key='volume',base_factor='1'))
            send(3,dict(type='product.create',id=self.product,name='Milch',unit_ids=[self.unit],default_unit_id=self.unit))
            result=send(4,dict(type='catalog.activate',expected_state_version=3))
            self.assertEqual(result['status'],'applied');self.assertEqual(db.execute('SELECT * FROM operations WHERE sequence=1').fetchone(),journal)
            self.assertEqual(state(db)['data']['entries'][0]['quantity'],'2')
            self.assertTrue(any(x.get('record_type')=='dataset' for x in state(db)['data']['history']))
        finally:db.close()
    def test_large_internal_total_is_not_rounded_or_lost_on_later_merge(self):
        self.add('999999999');self.add('999999999');self.add('0.1')
        self.assertEqual(self.data('entries')[0]['quantity'],'1999999998.1')
    def test_undo_return_preserves_original_purchase_quantity_and_unit_snapshot(self):
        self.add('3');t=self.start();self.buy(t);p=self.live(t)[0]
        self.send('trip.return_partial',trip_id=t,expected_revision=self.trip(t)['revision'],purchase_revisions={p['id']:p['revision']},source_amounts={p['id']:'1'})
        after=self.live(t)[0]
        self.assertEqual((after['original_quantity'],after['returned_quantity'],after['quantity']),('3','1','2'))
        self.assertEqual(after['unit_snapshot'],p['unit_snapshot'])
    def test_actor_is_bound_by_operator_not_client_operation(self):
        from worker.domain import configure_owners
        configure_owners(self.db,{ident(90):'uid-a'})
        self.add();t=self.start();self.buy(t)
        self.assertEqual(self.live(t)[0]['checked_by'],'uid-a')
        self.assertTrue(all(e['actor_user_id']=='uid-a' for e in self.data('history') if e.get('record_type')=='operation' and e['operation']['type'].startswith('trip.')))
        with self.assertRaises(ValueError):configure_owners(self.db,{ident(90):'uid-b'})
        self.assertFalse(self.db.in_transaction)
    def test_fixture_generated_by_core_contains_nonempty_confirmed_domain(self):
        from worker.tests.generate_domain_fixture import generate
        data=generate()['data']
        for kind in ['products','stores','units','entries','trips','purchased_entries','history']:self.assertTrue(data[kind],kind)
        self.assertEqual(data['trips'][0]['state'],'closed')
    def test_finish_twice_keeps_one_archive_and_reports_conflict(self):
        self.add();t=self.start();self.buy(t);revision=self.trip(t)['revision'];opens=self.open(t);purchases={p['id']:p['revision'] for p in self.live(t)}
        self.finish(t)
        r=self.send('trip.finish',device=91,trip_id=t,expected_revision=revision,open_source_revisions=opens,purchase_revisions=purchases)
        self.assertEqual(r['code'],'VERSION_CONFLICT');self.assertEqual(self.trip(t)['completion_revision'],1)
    def test_client_cannot_spoof_actor_or_mutate_unit_factor(self):
        r=self.send('entry.add',entry_id=ident(990),product_id=self.product,list_scope='general',store_id=None,quantity='1',unit_id=self.unit,actor_user_id='forged-user')
        self.assertEqual(r['code'],'INVALID_OPERATION')
        r=self.send('unit.update',id=self.unit,base_factor='2')
        self.assertEqual(r['code'],'UNSUPPORTED_OPERATION');self.assertEqual(self.data('units')[0]['base_factor'],'1')
    def test_explicit_cross_list_merge_is_atomic_and_guards_every_source(self):
        a=self.add('2');b=self.add('1','store',self.store)
        op=dict(entry_id=ident(1100),product_id=self.product,list_scope='store',store_id=self.store,quantity='1',unit_id=self.unit)
        before=self.data('entries')
        r=self.send('entry.add',**op,merge_source_revisions={a:99})
        self.assertEqual(r['code'],'SOURCE_CHANGED');self.assertEqual(self.data('entries'),before)
        r=self.send('entry.add',**op,merge_source_revisions={a:1})
        self.assertEqual(r['status'],'applied',r)
        current=[e for e in self.data('entries') if not e['removed']]
        self.assertEqual([(e['list_scope'],e['quantity']) for e in current],[('store','4')])
    def test_copy_into_same_list_requires_explicit_merge_and_adds_once(self):
        a=self.add('2')
        fields=dict(entry_id=a,expected_revision=1,destination_scope='general',store_id=None,mode='copy',target_duplicate='ask',split_amount=None,new_entry_id=ident(1110))
        self.assertEqual(self.send('entry.move',**fields)['code'],'TARGET_DUPLICATE')
        self.assertEqual(self.send('entry.move',**dict(fields,target_duplicate='merge'))['status'],'applied')
        self.assertEqual(self.data('entries')[0]['quantity'],'4')
    def test_incompatible_units_remain_separate_in_same_list(self):
        other=ident(1120)
        self.send('unit.create',id=other,name='Gramm',symbol='g',compatibility_key='mass',base_factor='1')
        self.send('product.units.set',id=self.product,expected_revision=1,unit_ids=[self.unit,other],default_unit_id=self.unit)
        self.add('2')
        r=self.send('entry.add',entry_id=ident(1121),product_id=self.product,list_scope='general',store_id=None,quantity='100',unit_id=other)
        self.assertEqual(r['status'],'applied',r);self.assertEqual(len(self.data('entries')),2)
    def test_return_cannot_silently_resurrect_source_moved_after_partial_buy(self):
        a=self.add('3');t=self.start();self.buy(t,{a:'1'});p=self.live(t)[0]
        e=next(e for e in self.data('entries') if e['entry_id']==a)
        self.send('entry.move',entry_id=a,expected_revision=e['revision'],destination_scope='store',store_id=self.other,mode='move',target_duplicate='merge',split_amount=None,new_entry_id=ident(1300))
        before=self.data('entries')
        r=self.send('trip.undo_group',trip_id=t,expected_revision=self.trip(t)['revision'],product_id=self.product,purchase_revisions={p['id']:p['revision']})
        self.assertEqual(r['code'],'SOURCE_CHANGED');self.assertEqual(self.data('entries'),before)
    def test_same_verified_user_can_undo_from_another_device(self):
        from worker.domain import configure_owners
        configure_owners(self.db,{ident(90):'uid-a',ident(91):'uid-a'})
        self.add();operation=self.last[3]
        self.assertEqual(self.send('planning.undo',device=91,operation_id=operation)['status'],'applied')
