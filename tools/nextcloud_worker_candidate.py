#!/usr/bin/env python3
"""Test candidate code on a temporary backup and synthetic data, never live writes."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys
import tempfile

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from tools.nextcloud_worker_readiness import config,local_state
from worker import engine,domain


def copy_database(source,destination):
    source=Path(source)
    if not source.is_file() or source.is_symlink():raise ValueError('source')
    if Path(destination).exists():raise ValueError('destination-exists')
    db=sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA application_id').fetchone()[0]!=engine.APP_ID:raise ValueError('database-identity')
        target=sqlite3.connect(destination)
        try:db.backup(target)
        finally:target.close()
    finally:db.close()


def journal(path):
    db=sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)
    try:return db.execute('SELECT operation_id,device_id,sequence,payload_sha,status,receipt FROM operations ORDER BY operation_id').fetchall()
    finally:db.close()


def migration_probe(source,directory):
    copy=Path(directory)/'existing-copy.sqlite3'
    copy_database(source,copy)
    before,summary=local_state(copy);prior=journal(copy)
    db=engine.sqlite_db(copy)
    try:
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('integrity')
        if engine.state(db)!=before:raise ValueError('projection-changed')
        if journal(copy)!=prior:raise ValueError('journal-changed')
        products={o['id'] for o in domain.objects(db,'products')};units={o['id'] for o in domain.objects(db,'units')};stores={o['id'] for o in domain.objects(db,'stores')}
        entries=before['data']['entries']
        return dict(state_version=summary['state_version'],entries=summary['entries'],journal_operations=summary['journal_operations'],integrity='ok',projection_preserved=True,journal_preserved=True,
                    model_active=domain.active(db),unresolved_products=len({e['product_id'] for e in entries}-products),
                    unresolved_units=len({e['unit_id'] for e in entries if e['unit_id'] is not None}-units),
                    missing_unit_references=sum(e['unit_id'] is None for e in entries),
                    unresolved_stores=len({e['store_id'] for e in entries if e['store_id'] is not None}-stores))
    finally:db.close()


def synthetic_probe(directory):
    def ident(n):return f'{n:032x}'
    db=engine.sqlite_db(Path(directory)/'synthetic.sqlite3');sequences={};number=1000
    def send(kind,device=90,expected='applied',**fields):
        nonlocal number
        key=ident(device);seq=sequences.get(key,0)+1;sequences[key]=seq;number+=1;opid=ident(number)
        raw=engine.canonical(dict(schema_version=1,device_id=key,sequence=seq,operation_id=opid,client_created_at='2026-11-14T00:00:00Z',base_state_version=engine.state(db)['state_version'],operation=dict(type=kind,**fields)))
        result,_=engine.process(db,raw,key,seq,opid)
        if result['status']!=expected:raise ValueError('synthetic-operation')
        return result,(raw,key,seq,opid)
    def objects(k):return domain.objects(db,k)
    try:
        unit,product,store,trip=map(ident,[1,2,3,4])
        send('unit.create',id=unit,name='Testliter',symbol='l',compatibility_key='volume',base_factor='1')
        send('product.create',id=product,name='Testmilch',unit_ids=[unit],default_unit_id=unit)
        send('store.create',id=store,name='Isolierter Testmarkt')
        send('catalog.activate',expected_state_version=3)
        _,replay=send('entry.add',entry_id=ident(20),product_id=product,list_scope='general',store_id=None,quantity='2',unit_id=unit)
        send('entry.add',entry_id=ident(21),product_id=product,list_scope='store',store_id=store,quantity='1',unit_id=unit)
        send('trip.start',trip_id=trip,store_id=store)
        send('trip.check_group',trip_id=trip,expected_revision=1,product_id=product,source_revisions={ident(20):1,ident(21):1})
        guard={p['id']:p['revision'] for p in objects('purchased_entries')}
        send('trip.finish',trip_id=trip,expected_revision=2,open_source_revisions={},purchase_revisions=guard)
        result,_=send('trip.finish',device=91,expected='rejected',trip_id=trip,expected_revision=2,open_source_revisions={},purchase_revisions=guard)
        if result['code']!='VERSION_CONFLICT':raise ValueError('finish-conflict')
        send('trip.restore',trip_id=trip,expected_revision=3)
        if any(p['status']!='checked' for p in objects('purchased_entries')):raise ValueError('restore-cart')
        send('trip.undo_group',trip_id=trip,expected_revision=4,product_id=product,purchase_revisions={p['id']:p['revision'] for p in objects('purchased_entries')})
        opened=[e for e in engine.state(db)['data']['entries'] if not e['removed']]
        if {e['list_scope']:e['quantity'] for e in opened}!={'general':'2','store':'1'}:raise ValueError('undo-origin')
        send('product.rename',id=product,expected_revision=1,name='Neue Testmilch')
        result,_=send('product.rename',device=91,expected='rejected',id=product,expected_revision=1,name='Veralteter Testname')
        if result['code']!='VERSION_CONFLICT' or objects('products')[0]['name']!='Neue Testmilch':raise ValueError('rename-conflict')
        version=engine.state(db)['state_version'];_,kind=engine.process(db,*replay)
        if kind!='DUPLICATE' or engine.state(db)['state_version']!=version:raise ValueError('replay')
        if not any(row.get('record_type')=='dataset' and row.get('model_version')==1 for row in engine.state(db)['data']['history']):raise ValueError('model-marker')
        return dict(model_marker=True,source_preserving_undo=True,restore_keeps_cart=True,duplicate_finish_rejected=True,catalog_revision_conflict=True,replay_once=True)
    finally:db.close()


def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--config',default='/etc/korbiva/worker-run.toml');args=ap.parse_args(argv)
    report=dict(test='korbiva-candidate-preview',live_database_open_mode='ro',cloud_requests=0,service_actions=[],app_write_ready=False)
    try:
        if not Path(engine.__file__).resolve().is_relative_to(REPO/'worker'):raise ValueError('candidate-import')
        cfg=config(args.config)
        with tempfile.TemporaryDirectory(prefix='korbiva-candidate-') as directory:
            report['copied_database']=migration_probe(cfg['worker']['database'],directory)
            report['synthetic_checks']=synthetic_probe(directory)
        report['temporary_copies_removed']=True
    except Exception as error:
        report['error_type']=type(error).__name__;print(json.dumps(report,ensure_ascii=False,indent=2));return 2
    print(json.dumps(report,ensure_ascii=False,indent=2));return 0


if __name__=='__main__':raise SystemExit(main())
