"""Versioned shopping domain, executed inside the engine's journal transaction.

Activation is explicit and refuses unresolved legacy references. No network or
client-supplied authenticated identity. All revisions are server-owned.
"""
import json
import unicodedata
from datetime import datetime, timezone, timedelta
from decimal import Decimal, localcontext
from worker.engine import DomainRejection, require_id, require_keys, decimal_value as _decimal_value, str_decimal

def decimal_value(value, allow_none=False, allow_negative=False):
    return _decimal_value(value, allow_none=allow_none, allow_negative=allow_negative, internal=True)


TABLES = ('stores', 'products', 'units', 'trips', 'purchased_entries', 'history')


def migrate(db):
    """Additive migration; caller owns transaction, existing journal/entries intact."""
    db.execute('CREATE TABLE IF NOT EXISTS domain_objects (kind TEXT NOT NULL, id TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY(kind,id))')
    db.execute('CREATE TABLE IF NOT EXISTS device_owners (device_id TEXT PRIMARY KEY, uid TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS domain_settings (id INTEGER PRIMARY KEY CHECK(id=1), active INTEGER NOT NULL DEFAULT 0)')
    db.execute('INSERT OR IGNORE INTO domain_settings VALUES(1,0)')
    import uuid
    if not objects(db, 'metadata'):
        put(db, 'metadata', dict(id=uuid.uuid4().hex, record_type='dataset', model_version=1,
                                planning_complete=False, purchases_complete=False))


def active(db):
    return db.execute('SELECT active FROM domain_settings WHERE id=1').fetchone()[0] == 1


def objects(db, kind):
    return [json.loads(x[0]) for x in db.execute('SELECT body FROM domain_objects WHERE kind=? ORDER BY id', (kind,))]


def get(db, kind, ident):
    require_id(ident)
    row = db.execute('SELECT body FROM domain_objects WHERE kind=? AND id=?', (kind, ident)).fetchone()
    if not row:
        raise DomainRejection('ENTITY_NOT_FOUND')
    return json.loads(row[0])


def put(db, kind, obj):
    db.execute('INSERT INTO domain_objects VALUES(?,?,?) ON CONFLICT(kind,id) DO UPDATE SET body=excluded.body',
               (kind, obj['id'], json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False)))


def name(value):
    if not isinstance(value, str):
        raise DomainRejection('INVALID_NAME')
    value = ' '.join(unicodedata.normalize('NFC', value).split())
    if not 1 <= len(value) <= 120 or any(unicodedata.category(c).startswith('C') for c in value):
        raise DomainRejection('INVALID_NAME')
    return value


def revision(obj, expected):
    if type(expected) is not int or expected != obj['revision']:
        raise DomainRejection('VERSION_CONFLICT')


def unique_name(db, kind, value, excluding=None):
    if any(x['id'] != excluding and x['name'].casefold() == value.casefold() for x in objects(db, kind)):
        raise DomainRejection('NAME_EXISTS')


def unit_quantity(db, product_id, unit_id, quantity):
    product = get(db, 'products', product_id)
    if unit_id not in product['unit_ids']:
        raise DomainRejection('UNIT_MISMATCH')
    get(db, 'units', unit_id)
    q = decimal_value(quantity, allow_none=True)
    if q is not None and (q.as_tuple().exponent < -6 or q > Decimal('999999999')):
        raise DomainRejection('INVALID_QUANTITY')
    return q


def convert(db, value, source, target):
    a, b = get(db, 'units', source), get(db, 'units', target)
    if a['compatibility_key'] != b['compatibility_key']:
        raise DomainRejection('UNIT_MISMATCH')
    with localcontext() as ctx:
        ctx.prec = 80
        result = value * Decimal(a['base_factor']) / Decimal(b['base_factor'])
        if result != result.quantize(Decimal('.000000001')) or not 0 < result <= Decimal('999999999000'):
            raise DomainRejection('INVALID_QUANTITY')
    return result


def execute(db, op):
    kind = op['type']
    if kind == 'store.logo.set':
        from worker.store_logos import execute as set_logo
        return set_logo(db, op)
    if kind in ('store.create', 'unit.create', 'product.create'):
        table = {'store.create':'stores', 'unit.create':'units', 'product.create':'products'}[kind]
        extra = {'stores':(), 'units':('symbol','compatibility_key','base_factor'), 'products':('unit_ids','default_unit_id')}[table]
        require_keys(op, 'id', 'name', *extra)
        ident, label = require_id(op['id']), name(op['name'])
        if any(x['id'] == ident for x in objects(db, table)):
            raise DomainRejection('ENTITY_EXISTS')
        unique_name(db, table, label)
        obj = dict(op); del obj['type']; obj.update(name=label, revision=1)
        if table == 'units':
            obj['symbol'] = name(op['symbol']); obj['compatibility_key'] = name(op['compatibility_key'])
            factor = decimal_value(op['base_factor'])
            if factor.as_tuple().exponent < -6:
                raise DomainRejection('INVALID_QUANTITY')
            obj['base_factor'] = str_decimal(factor)
        if table == 'products':
            ids = op['unit_ids']
            if not isinstance(ids, list) or not ids or len(ids)>100 or any(not isinstance(x,str) for x in ids) or len(set(ids))!=len(ids) or op['default_unit_id'] not in ids:
                raise DomainRejection('INVALID_OPERATION')
            for ident in ids:
                get(db, 'units', ident)
            obj['unit_ids'] = sorted(ids)
        put(db, table, obj)
        return 1
    if kind in ('store.rename', 'product.rename', 'product.units.set'):
        table = 'stores' if kind == 'store.rename' else 'products'
        fields = ('unit_ids','default_unit_id') if kind == 'product.units.set' else ('name',)
        require_keys(op, 'id', 'expected_revision', *fields)
        obj = get(db, table, op['id']); revision(obj, op['expected_revision'])
        if fields == ('name',):
            obj['name'] = name(op['name']); unique_name(db, table, obj['name'], obj['id'])
        else:
            ids = op['unit_ids']
            used = {u for (u,) in db.execute('SELECT unit_id FROM entries WHERE product_id=?',(obj['id'],))}
            used.update(p['unit_snapshot']['id'] for p in objects(db,'purchased_entries') if p['product_id']==obj['id'])
            if not isinstance(ids, list) or not ids or len(ids)>100 or any(not isinstance(x,str) for x in ids) or len(set(ids))!=len(ids) or not used <= set(ids) or op['default_unit_id'] not in ids:
                raise DomainRejection('INVALID_OPERATION')
            for ident in ids: get(db, 'units', ident)
            obj.update(unit_ids=sorted(ids), default_unit_id=op['default_unit_id'])
        obj['revision'] += 1; put(db, table, obj)
        return obj['revision']
    if kind == 'catalog.activate':
        require_keys(op, 'expected_state_version')
        version = db.execute('SELECT state_version FROM metadata').fetchone()[0]
        if type(op['expected_state_version']) is not int or op['expected_state_version'] != version:
            raise DomainRejection('VERSION_CONFLICT')
        if active(db): raise DomainRejection('ALREADY_ACTIVE')
        for product, scope, store, qty, unit in db.execute('SELECT product_id,list_scope,store_id,quantity,unit_id FROM entries'):
            unit_quantity(db, product, unit, qty)
            if scope == 'store': get(db, 'stores', store)
        db.execute('UPDATE domain_settings SET active=1 WHERE id=1')
        publish_device_bindings(db)
        return 1
    raise DomainRejection('UNSUPPORTED_OPERATION')


def entries(db):
    cur = db.execute('SELECT * FROM entries ORDER BY entry_id')
    keys = [x[0] for x in cur.description]
    return [dict(zip(keys, row)) for row in cur]


def opened(db, store):
    return [e for e in entries(db) if not e['removed'] and (e['list_scope']=='general' or e['store_id']==store)]


def session(db, op):
    """Atomic shared sessions and source-preserving purchase allocations."""
    import uuid
    kind = op['type']
    if not active(db): raise DomainRejection('UNSUPPORTED_OPERATION')
    if kind == 'trip.start':
        require_keys(op, 'trip_id', 'store_id')
        ident = require_id(op['trip_id']); store = get(db, 'stores', op['store_id'])
        for t in objects(db, 'trips'):
            if t['store_id']==store['id'] and t['state']=='active':
                # Caller must resolve actual shared ID from the confirmed snapshot.
                return t['revision']
        if any(t['id']==ident for t in objects(db,'trips')): raise DomainRejection('ENTITY_EXISTS')
        if not opened(db,store['id']): raise DomainRejection('EMPTY_TRIP')
        ordinal = max((t['creation_ordinal'] for t in objects(db,'trips')), default=0)+1
        put(db,'trips',dict(id=ident,store_id=store['id'],store_name_fallback=store['name'],state='active',revision=1,
                           creation_ordinal=ordinal,started_at=datetime.now(timezone.utc).isoformat(),first_finished_at=None,finished_at=None,first_completion_ordinal=None,completion_revision=0,is_final=False))
        return 1
    common = ('trip_id','expected_revision')
    fields = {
        'trip.check_group':('product_id','source_revisions'),
        'trip.buy_partial':('product_id','source_revisions','source_amounts'),
        'trip.undo_group':('product_id','purchase_revisions'),
        'trip.return_partial':('purchase_revisions','source_amounts'),
        'trip.finish':('open_source_revisions','purchase_revisions'),
        'trip.restore':(), 'trip.end_empty':(),
    }
    if kind not in fields: raise DomainRejection('UNSUPPORTED_OPERATION')
    require_keys(op,*common,*fields[kind])
    for key in ('source_revisions', 'purchase_revisions', 'open_source_revisions'):
        if key in op:
            value=op[key]
            if not isinstance(value,dict) or any(not isinstance(k,str) or type(v) is not int or v<1 for k,v in value.items()):
                raise DomainRejection('INVALID_OPERATION')
            for ident in value: require_id(ident)
    trip = get(db,'trips',op['trip_id']); revision(trip,op['expected_revision'])
    live = [p for p in objects(db,'purchased_entries') if p['trip_id']==trip['id'] and p['status']!='cancelled']
    sources = opened(db,trip['store_id'])
    def purchase_guard(selected):
        if op['purchase_revisions'] != {p['id']:p['revision'] for p in selected}:
            raise DomainRejection('PURCHASE_CHANGED')
    if kind == 'trip.restore':
        if trip['state']!='closed': raise DomainRejection('TRIP_NOT_CLOSED')
        all_trips = objects(db,'trips')
        if any(t['store_id']==trip['store_id'] and t['creation_ordinal']>trip['creation_ordinal'] for t in all_trips):
            raise DomainRejection('RESTORE_NEWER_STORE_TRIP')
        if sum(t['first_completion_ordinal'] is not None and t['first_completion_ordinal']>trip['first_completion_ordinal'] for t in all_trips)>=3:
            raise DomainRejection('RESTORE_TOO_OLD')
        if any(t['store_id']==trip['store_id'] and t['state']=='active' for t in all_trips): raise DomainRejection('TRIP_ALREADY_ACTIVE')
        trip.update(state='active',is_final=False)
        for p in live: p['status']='checked'; p['revision']+=1; put(db,'purchased_entries',p)
    else:
        if trip['state']!='active': raise DomainRejection('TRIP_NOT_ACTIVE')
        if kind in ('trip.check_group','trip.buy_partial'):
            product = get(db,'products',op['product_id'])
            selected = [e for e in sources if e['product_id']==product['id']]
            if not selected or op['source_revisions']!={e['entry_id']:e['revision'] for e in selected}:
                raise DomainRejection('GROUP_CHANGED')
            amounts = op.get('source_amounts')
            if amounts is not None and (not isinstance(amounts,dict) or not amounts or not set(amounts)<={e['entry_id'] for e in selected}):
                raise DomainRejection('INVALID_OPERATION')
            for e in selected:
                if amounts is not None and e['entry_id'] not in amounts: continue
                qty = decimal_value(e['quantity'],allow_none=True)
                bought = qty if amounts is None else decimal_value(amounts[e['entry_id']], allow_none=True)
                if amounts is not None and ((qty is None)!=(bought is None) or qty is not None and bought>qty): raise DomainRejection('INVALID_QUANTITY')
                remaining = None if qty is None or bought==qty else qty-bought
                db.execute('UPDATE entries SET quantity=?,removed=?,revision=revision+1 WHERE entry_id=?',
                           (str_decimal(remaining),int(remaining is None),e['entry_id']))
                if remaining is None:put(db,'entry_lifecycle',dict(id=e['entry_id'],reason='purchased'))
                unit = get(db,'units',e['unit_id'])
                put(db,'purchased_entries',dict(id=uuid.uuid4().hex,trip_id=trip['id'],product_id=product['id'],
                    product_name_fallback=product['name'],checked_at=datetime.now(timezone.utc).isoformat(),checked_by=None,
                    check_order=db.execute('SELECT state_version FROM metadata').fetchone()[0]+1,source_entry_id=e['entry_id'],list_scope=e['list_scope'],store_id=e['store_id'],
                    quantity=str_decimal(bought),original_quantity=str_decimal(bought),returned_quantity='0',unit_snapshot=unit,revision=1,status='checked'))
        elif kind in ('trip.undo_group','trip.return_partial'):
            if kind=='trip.undo_group':
                get(db,'products',op['product_id'])
                selected=[p for p in live if p['product_id']==op['product_id']]
                if not selected: raise DomainRejection('ENTITY_NOT_FOUND')
                purchase_guard(selected)
                amounts={p['id']:p['quantity'] for p in selected}
            else:
                amounts=op['source_amounts']
                if not isinstance(amounts,dict) or not amounts or not set(amounts)<={p['id'] for p in live}: raise DomainRejection('INVALID_OPERATION')
                selected=[p for p in live if p['id'] in amounts]; purchase_guard(selected)
            for p in selected:
                qty=decimal_value(p['quantity'],allow_none=True)
                returned=decimal_value(amounts[p['id']],allow_none=True)
                if (qty is None)!=(returned is None) or (qty is not None and returned>qty): raise DomainRejection('INVALID_QUANTITY')
                origin=next((e for e in entries(db) if e['entry_id']==p['source_entry_id']),None)
                lifecycle=next((e for e in objects(db,'entry_lifecycle') if e['id']==p['source_entry_id']),None)
                if origin is None or origin['product_id']!=p['product_id'] or (origin['list_scope'],origin['store_id'])!=(p['list_scope'],p['store_id']):raise DomainRejection('SOURCE_CHANGED')
                if origin['removed'] and (lifecycle is None or lifecycle['reason']!='purchased'):raise DomainRejection('SOURCE_CHANGED')
                if get(db,'units',origin['unit_id'])['compatibility_key']!=p['unit_snapshot']['compatibility_key']:raise DomainRejection('SOURCE_CHANGED')
                if not origin['removed'] and (origin['quantity'] is None)!=(returned is None):raise DomainRejection('SOURCE_CHANGED')
                targets=[e for e in entries(db) if not e['removed'] and e['product_id']==p['product_id'] and e['list_scope']==p['list_scope'] and e['store_id']==p['store_id'] and (e['quantity'] is None and returned is None or e['quantity'] is not None and returned is not None and get(db,'units',e['unit_id'])['compatibility_key']==p['unit_snapshot']['compatibility_key'])]
                if len(targets)>1: raise DomainRejection('AMBIGUOUS_MERGE')
                if targets:
                    e=targets[0]
                    if (e['quantity'] is None)!=(returned is None): raise DomainRejection('AMBIGUOUS_MERGE')
                    total=None if returned is None else Decimal(e['quantity'])+convert(db,returned,p['unit_snapshot']['id'],e['unit_id'])
                    if total is not None and total>Decimal('999999999000'):raise DomainRejection('INVALID_QUANTITY')
                    db.execute('UPDATE entries SET quantity=?,revision=revision+1 WHERE entry_id=?',(str_decimal(total),e['entry_id']))
                else:
                    # Fresh source post avoids reviving a deliberately deleted/reused historical row.
                    db.execute('INSERT INTO entries VALUES(?,?,?,?,?,?,1,0)',(uuid.uuid4().hex,p['product_id'],p['list_scope'],p['store_id'],str_decimal(returned),p['unit_snapshot']['id']))
                p['returned_quantity']=str_decimal(Decimal(p['returned_quantity'])+(returned or Decimal(0)))
                p['quantity']=str_decimal(None if qty is None else qty-returned)
                p['status']='cancelled' if qty is None or qty==returned else 'checked'
                p['revision']+=1; put(db,'purchased_entries',p)
        elif kind=='trip.finish':
            if not live: raise DomainRejection('NO_PURCHASES')
            if op['open_source_revisions']!={e['entry_id']:e['revision'] for e in sources}: raise DomainRejection('SOURCE_CHANGED')
            purchase_guard(live)
            if trip['first_completion_ordinal'] is None:
                trip['first_completion_ordinal']=max((t['first_completion_ordinal'] or 0 for t in objects(db,'trips')),default=0)+1
            trip.update(state='closed',is_final=True,completion_revision=trip['completion_revision']+1,finished_at=datetime.now(timezone.utc).isoformat())
            if trip['first_finished_at'] is None:trip['first_finished_at']=trip['finished_at']
            for p in live: p['status']='archived';p['revision']+=1;put(db,'purchased_entries',p)
        elif kind=='trip.end_empty':
            if sources or live: raise DomainRejection('TRIP_NOT_EMPTY')
            trip.update(state='ended_empty',is_final=False)
    trip['revision']+=1;put(db,'trips',trip)
    return trip['revision']


def entry(db, op):
    kind=op['type']
    if kind=='entry.add':
        merge_sources=op.get('merge_source_revisions')
        if merge_sources is not None:
            if not isinstance(merge_sources,dict) or any(not isinstance(k,str) or type(v) is not int or v<1 for k,v in merge_sources.items()):raise DomainRejection('INVALID_OPERATION')
            expected={e['entry_id']:e['revision'] for e in entries(db) if not e['removed'] and e['product_id']==op.get('product_id') and (e['list_scope'],e['store_id'])!=(op.get('list_scope'),op.get('store_id'))}
            if not expected or expected!=merge_sources:raise DomainRejection('SOURCE_CHANGED')
            import uuid
            source_rows=[e for e in entries(db) if e['entry_id'] in expected]
            incoming=get(db,'units',op['unit_id'])
            for source in source_rows:
                if source['quantity'] is not None and op['quantity'] is not None and get(db,'units',source['unit_id'])['compatibility_key']!=incoming['compatibility_key']:
                    raise DomainRejection('AMBIGUOUS_MERGE')
            clean={k:v for k,v in op.items() if k!='merge_source_revisions'}
            result=entry(db,clean)
            for e in source_rows:
                other=dict(clean,entry_id=uuid.uuid4().hex,quantity=e['quantity'],unit_id=e['unit_id'])
                result=entry(db,other)
                db.execute('UPDATE entries SET removed=1,revision=revision+1 WHERE entry_id=?',(e['entry_id'],))
            return result
        require_keys(op,'entry_id','product_id','list_scope','store_id','quantity','unit_id')
        ident=require_id(op['entry_id']); scope=op['list_scope']; store=op['store_id']
        if scope not in ('general','store') or (scope=='general' and store is not None): raise DomainRejection('INVALID_OPERATION')
        if scope=='store': get(db,'stores',store)
        qty=unit_quantity(db,op['product_id'],op['unit_id'],op['quantity'])
        if any(e['entry_id']==ident for e in entries(db)): raise DomainRejection('ENTRY_ID_EXISTS')
        prior=[e for e in entries(db) if not e['removed'] and e['product_id']==op['product_id'] and e['list_scope']==scope and e['store_id']==store]
        incoming=get(db,'units',op['unit_id'])
        prior=[e for e in prior if e['quantity'] is None or qty is None or get(db,'units',e['unit_id'])['compatibility_key']==incoming['compatibility_key']]
        if len(prior)>1: raise DomainRejection('AMBIGUOUS_MERGE')
        if prior:
            e=prior[0]; old=decimal_value(e['quantity'],allow_none=True)
            if old is None: total=qty; unit=op['unit_id']
            elif qty is None: total=old;unit=e['unit_id']
            else: total=old+convert(db,qty,op['unit_id'],e['unit_id']);unit=e['unit_id']
            if total is not None and total>Decimal('999999999000'):raise DomainRejection('INVALID_QUANTITY')
            db.execute('UPDATE entries SET quantity=?,unit_id=?,revision=revision+1 WHERE entry_id=?',(str_decimal(total),unit,e['entry_id']))
            return e['revision']+1
        db.execute('INSERT INTO entries VALUES(?,?,?,?,?,?,1,0)',(ident,op['product_id'],scope,store,str_decimal(qty),op['unit_id']))
        return 1
    if kind in ('entry.quantity.set','entry.quantity.adjust'):
        fields=('quantity','expected_revision') if kind.endswith('set') else ('delta',)
        require_keys(op,'entry_id','unit_id',*fields)
        rows=[e for e in entries(db) if e['entry_id']==require_id(op['entry_id'])]
        if not rows: raise DomainRejection('ENTITY_NOT_FOUND')
        e=rows[0]
        if e['removed']:raise DomainRejection('ENTITY_REMOVED')
        if kind.endswith('set'):
            if type(op['expected_revision']) is not int or e['revision']!=op['expected_revision']:raise DomainRejection('VERSION_CONFLICT')
            qty=unit_quantity(db,e['product_id'],op['unit_id'],op['quantity'])
        else:
            if e['quantity'] is None or e['unit_id']!=op['unit_id']:raise DomainRejection('UNIT_MISMATCH')
            qty=Decimal(e['quantity'])+decimal_value(op['delta'],allow_negative=True)
            if not 0<qty<=Decimal('999999999000') or qty.as_tuple().exponent < -9:raise DomainRejection('INVALID_QUANTITY')
        db.execute('UPDATE entries SET quantity=?,unit_id=?,revision=revision+1 WHERE entry_id=?',(str_decimal(qty),op['unit_id'],e['entry_id']))
        return e['revision']+1
    raise DomainRejection('UNSUPPORTED_OPERATION')


def transfer(db, op):
    require_keys(op,'entry_id','expected_revision','destination_scope','store_id','mode','target_duplicate','split_amount','new_entry_id')
    ident=require_id(op['entry_id']);new_id=require_id(op['new_entry_id'])
    source=next((e for e in entries(db) if e['entry_id']==ident and not e['removed']),None)
    if source is None:raise DomainRejection('ENTITY_NOT_FOUND')
    if type(op['expected_revision']) is not int or op['expected_revision']!=source['revision']:raise DomainRejection('VERSION_CONFLICT')
    scope,store,mode=op['destination_scope'],op['store_id'],op['mode']
    if scope not in ('general','store') or (scope=='general' and store is not None) or mode not in ('move','copy','split') or op['target_duplicate'] not in ('ask','merge'):
        raise DomainRejection('INVALID_OPERATION')
    if scope=='store':get(db,'stores',store)
    if (scope,store)==(source['list_scope'],source['store_id']) and mode!='copy':raise DomainRejection('INVALID_OPERATION')
    qty=decimal_value(source['quantity'],allow_none=True)
    if mode=='split':
        amount=decimal_value(op['split_amount'])
        if qty is None or amount>=qty:raise DomainRejection('INVALID_QUANTITY')
    else:
        if op['split_amount'] is not None:raise DomainRejection('INVALID_OPERATION')
        amount=qty
    target=[e for e in entries(db) if not e['removed'] and e['product_id']==source['product_id'] and e['list_scope']==scope and e['store_id']==store]
    if target and op['target_duplicate']=='ask':raise DomainRejection('TARGET_DUPLICATE')
    entry(db,dict(type='entry.add',entry_id=new_id,product_id=source['product_id'],list_scope=scope,store_id=store,quantity=str_decimal(amount),unit_id=source['unit_id']))
    if mode=='move':db.execute('UPDATE entries SET removed=1,revision=revision+1 WHERE entry_id=?',(ident,))
    elif mode=='split':db.execute('UPDATE entries SET quantity=?,revision=revision+1 WHERE entry_id=?',(str_decimal(qty-amount),ident))
    return db.execute('SELECT revision FROM entries WHERE entry_id=?',(ident,)).fetchone()[0]


def end_empty_trips(db):
    if not active(db):return
    for t in objects(db,'trips'):
        if t['state']=='active' and not opened(db,t['store_id']) and not any(p['trip_id']==t['id'] and p['status']=='checked' for p in objects(db,'purchased_entries')):
            t.update(state='ended_empty',is_final=False,revision=t['revision']+1);put(db,'trips',t)


def undo_planning(db,op):
    require_keys(op,'operation_id')
    old=get(db,'history',op['operation_id'])
    if old['operation']['type'] not in ('entry.add','entry.quantity.set','entry.quantity.adjust','entry.remove','entry.move'):
        raise DomainRejection('NOT_UNDOABLE')
    if any(x.get('operation',{}).get('type')=='planning.undo' and x['operation']['operation_id']==old['id'] for x in objects(db,'history')):
        raise DomainRejection('NOT_UNDOABLE')
    before={e['entry_id']:e for e in old['before_entries']};after={e['entry_id']:e for e in old['after_entries']}
    current={e['entry_id']:e for e in entries(db)}
    changed={k for k in set(before)|set(after) if before.get(k)!=after.get(k)}
    for k in changed:
        if current.get(k)!=after.get(k):raise DomainRejection('VERSION_CONFLICT')
    for k in changed:
        e=before.get(k)
        rev=current[k]['revision']+1
        if e is None: db.execute('UPDATE entries SET removed=1,revision=? WHERE entry_id=?',(rev,k))
        else:db.execute('UPDATE entries SET product_id=?,list_scope=?,store_id=?,quantity=?,unit_id=?,removed=?,revision=? WHERE entry_id=?',
                        (e['product_id'],e['list_scope'],e['store_id'],e['quantity'],e['unit_id'],e['removed'],rev,k))
    return max((current[k]['revision']+1 for k in changed),default=1)


def configure_owners(db, owners):
    """Trusted operator input ONLY, after ACL/OCS verification; never wire input."""
    if not isinstance(owners,dict):raise ValueError('Gerätezuordnung ungültig')
    for device,owner in owners.items():
        require_id(device)
        if not isinstance(owner,str) or not owner.strip() or len(owner)>512 or any(unicodedata.category(c).startswith('C') for c in owner):
            raise ValueError('UID ungültig')
    db.execute('BEGIN IMMEDIATE')
    try:
        for device,owner in owners.items():
            prior=db.execute('SELECT uid FROM device_owners WHERE device_id=?',(device,)).fetchone()
            if prior and prior[0]!=owner:raise ValueError('Geräteidentität darf nicht neu gebunden werden')
            db.execute('INSERT OR IGNORE INTO device_owners VALUES(?,?)',(device,owner))
        # Explicit operator configuration publishes the trusted binding. This is
        # versioned; adding metadata must never alter a same-version snapshot.
        if publish_device_bindings(db):
            db.execute('UPDATE metadata SET state_version=state_version+1 WHERE singleton=1')
        db.execute('COMMIT')
    except Exception:
        db.execute('ROLLBACK');raise


def publish_device_bindings(db):
    owners = dict(db.execute('SELECT device_id,uid FROM device_owners ORDER BY device_id'))
    if not owners or not active(db): return False
    marker = objects(db, 'metadata')[0]
    # A bounded, prospectively captured cohort, never a claim that imported history is complete.
    # Preserve the watermark on restart/new bindings; record it only in this versioned transaction.
    since = marker.get('learning_since_version')
    if type(since) is not int or since < 1:
        since = db.execute('SELECT state_version FROM metadata WHERE singleton=1').fetchone()[0] + 1
    capabilities = ['presence.v1', 'learning.cohort.v1'] + (['store.logo.v1'] if 'store.logo.v1' in marker.get('capabilities', []) else [])
    updated = dict(marker, client_protocol=1, capabilities=capabilities,
                   device_owners=owners, learning_since_version=since)
    if updated == marker: return False
    put(db, 'metadata', updated)
    return True


def presence(db, op, device, actor):
    """Advisory foreground lease, authenticated only by operator/ACL binding."""
    import uuid
    require_keys(op, 'trip_id', 'active', 'initials')
    if not active(db) or actor is None:
        raise DomainRejection('PERMISSION_DENIED')
    trip = get(db, 'trips', op['trip_id'])
    if type(op['active']) is not bool:
        raise DomainRejection('INVALID_OPERATION')
    initials = op['initials']
    if not isinstance(initials, str) or not 1 <= len(initials) <= 4 or not initials.isalpha():
        raise DomainRejection('INVALID_OPERATION')
    if op['active'] and trip['state'] != 'active':
        raise DomainRejection('TRIP_NOT_ACTIVE')
    # One foreground trip per installation. Never edit another device's lease.
    for row in objects(db, 'presence'):
        if row['device_id'] == device:
            db.execute('DELETE FROM domain_objects WHERE kind=? AND id=?', ('presence', row['id']))
    if op['active']:
        now = datetime.now(timezone.utc)
        ident = uuid.uuid5(uuid.UUID(objects(db, 'metadata')[0]['id']), device + ':' + trip['id']).hex
        put(db, 'presence', dict(id=ident, trip_id=trip['id'], device_id=device, actor_user_id=actor,
            initials=initials.upper(), active=True, last_seen_at=now.isoformat(),
            expires_at=(now + timedelta(seconds=45)).isoformat()))
    return None


def expire_presence(db, now):
    """Server maintenance is versioned, idempotent, no client ACK/receipt changes."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Presence-Zeit ohne Zeitzone')
    db.execute('BEGIN IMMEDIATE')
    try:
        expired = []
        for row in objects(db, 'presence'):
            trip = get(db, 'trips', row['trip_id'])
            if datetime.fromisoformat(row['expires_at']) <= now or trip['state'] != 'active':
                expired.append(row['id'])
        for ident in expired:
            db.execute('DELETE FROM domain_objects WHERE kind=? AND id=?', ('presence', ident))
        if expired:
            db.execute('UPDATE metadata SET state_version=state_version+1 WHERE singleton=1')
        db.execute('COMMIT')
        return len(expired)
    except Exception:
        db.execute('ROLLBACK')
        raise
