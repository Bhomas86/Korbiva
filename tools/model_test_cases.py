"""Positive model-v1 scenarios and independent outcome checks, no I/O."""
from decimal import Decimal
import uuid

STEPS = ['unit', 'product', *[f'store{i}' for i in range(5)], 'activate',
         'general', 'store_entry', 'delta_a', 'delta_b', 'rename_product', 'stale_product',
         'rename_store', 'stale_store', 'start_a', 'start_b', 'partial', 'finish1',
         'stale_finish', 'restore', 'return_general', 'undo_group', 'check_group',
         'finish2', 'archive_product_name', 'archive_store_name']


def ident(lab, name):
    return uuid.uuid5(uuid.UUID(hex=lab['id']), name).hex


def trip(state, lab):
    return next(t for t in state['data']['trips'] if t['id'] == ident(lab, 'trip'))


def sources(state, lab):
    return {e['entry_id']: e['revision'] for e in state['data']['entries']
            if not e['removed'] and e['product_id'] == ident(lab, 'product')
            and (e['list_scope'] == 'general' or e['store_id'] == ident(lab, 'store0'))}


def purchases(state, lab):
    return [p for p in state['data']['purchased_entries'] if p['trip_id'] == ident(lab, 'trip')
            and p['status'] != 'cancelled']


def build(step, state, lab, captures):
    unit, product, store_id = [ident(lab, x) for x in ['unit', 'product', 'store0']]
    device = 1 if step in {'store_entry', 'delta_b', 'stale_product', 'stale_store', 'start_b',
                           'stale_finish', 'return_general', 'check_group'} else 0
    expected = 'rejected' if step.startswith('stale_') else 'applied'
    if step == 'unit':
        body = dict(type='unit.create', id=unit, name='Testliter', symbol='l', compatibility_key='volume', base_factor='1')
    elif step == 'product':
        body = dict(type='product.create', id=product, name='Testmilch', unit_ids=[unit], default_unit_id=unit)
    elif step.startswith('store') and step != 'store_entry':
        body = dict(type='store.create', id=ident(lab, step), name='Testmarkt ' + step[-1])
    elif step == 'activate':
        body = dict(type='catalog.activate', expected_state_version=state['state_version'])
    elif step in ('general', 'store_entry'):
        general = step == 'general'
        body = dict(type='entry.add', entry_id=ident(lab, step), product_id=product,
                    list_scope='general' if general else 'store', store_id=None if general else store_id,
                    quantity='2' if general else '1', unit_id=unit)
    elif step in ('delta_a', 'delta_b'):
        body = dict(type='entry.quantity.adjust', entry_id=ident(lab, 'general'),
                    delta='1' if step == 'delta_a' else '2', unit_id=unit)
    elif step in ('rename_product', 'rename_store', 'archive_product_name', 'archive_store_name'):
        is_product = 'product' in step
        rows = state['data']['products' if is_product else 'stores']
        entity = next(x for x in rows if x['id'] == (product if is_product else store_id))
        body = dict(type='product.rename' if is_product else 'store.rename', id=entity['id'],
                    expected_revision=entity['revision'],
                    name=('Testvollmilch' if is_product else 'Testmarkt neu') if step.startswith('rename')
                    else ('Testmilch final' if is_product else 'Testmarkt final'))
    elif step in ('stale_product', 'stale_store'):
        body = dict(captures['rename_product' if step == 'stale_product' else 'rename_store'], name='Veralteter Testname')
    elif step in ('start_a', 'start_b'):
        body = dict(type='trip.start', trip_id=ident(lab, 'trip' if step == 'start_a' else 'second_trip_candidate'), store_id=store_id)
    elif step == 'stale_finish':
        body = dict(captures['finish1'])
    else:
        session = trip(state, lab)
        body = dict(trip_id=session['id'], expected_revision=session['revision'])
        live = purchases(state, lab)
        guards = {p['id']: p['revision'] for p in live}
        if step in ('partial', 'check_group'):
            body.update(type='trip.buy_partial' if step == 'partial' else 'trip.check_group',
                        product_id=product, source_revisions=sources(state, lab))
            if step == 'partial':
                body['source_amounts'] = {ident(lab, 'general'): '1', ident(lab, 'store_entry'): '1'}
        elif step in ('finish1', 'finish2'):
            body.update(type='trip.finish', open_source_revisions=sources(state, lab), purchase_revisions=guards)
        elif step == 'restore':
            body['type'] = 'trip.restore'
        elif step == 'return_general':
            part = next(p for p in live if p['list_scope'] == 'general')
            body.update(type='trip.return_partial', purchase_revisions={part['id']: part['revision']}, source_amounts={part['id']: '1'})
        elif step == 'undo_group':
            body.update(type='trip.undo_group', product_id=product, purchase_revisions=guards)
        else:
            raise ValueError('unknown-test-step')
    return device, expected, body


def check(step, before, after, lab):
    """Check observable business outcomes; never derive expectations via reducer."""
    data = after['data']
    if step.startswith('stale_') and data != before['data']:
        raise ValueError('rejection-changed-business-data')
    position = STEPS.index(step)
    if position >= STEPS.index('activate'):
        markers = [h for h in data['history'] if h.get('record_type') == 'dataset']
        if len(markers) != 1 or markers[0]['model_version'] != 1 or markers[0]['planning_complete'] or markers[0]['purchases_complete']:
            raise ValueError('model-marker-or-coverage')
        if markers[0]['id'] != lab['dataset_id']:
            raise ValueError('dataset-changed')
    checkpoints = [('general', {'general': '2'}), ('store_entry', {'general': '2', 'store': '1'}),
                   ('delta_a', {'general': '3', 'store': '1'}), ('delta_b', {'general': '5', 'store': '1'}),
                   ('partial', {'general': '4'}), ('return_general', {'general': '5'}),
                   ('undo_group', {'general': '5', 'store': '1'}), ('check_group', {})]
    expected = {}
    for name, amounts in checkpoints:
        if position >= STEPS.index(name):
            expected = amounts
    opened = {}
    for entry in data['entries']:
        if not entry['removed']:
            opened[entry['list_scope']] = opened.get(entry['list_scope'], Decimal(0)) + Decimal(entry['quantity'])
            if entry['product_id'] != ident(lab, 'product') or entry['unit_id'] != ident(lab, 'unit'):
                raise ValueError('unexpected-open-reference')
            if entry['store_id'] != (ident(lab, 'store0') if entry['list_scope'] == 'store' else None):
                raise ValueError('wrong-open-origin')
    if opened != {k: Decimal(v) for k, v in expected.items()}:
        raise ValueError('open-amount-or-source')
    if position >= STEPS.index('start_a'):
        if len(data['trips']) != 1 or data['trips'][0]['id'] != ident(lab, 'trip'):
            raise ValueError('duplicate-trip')
        session = trip(after, lab)
        closed = (STEPS.index('finish1') <= position < STEPS.index('restore')) or position >= STEPS.index('finish2')
        if session['state'] != ('closed' if closed else 'active'):
            raise ValueError('trip-state')
        if position >= STEPS.index('finish1') and session['first_completion_ordinal'] != 1:
            raise ValueError('completion-counted-twice')
        if position >= STEPS.index('finish2') and session['completion_revision'] != 2:
            raise ValueError('completion-revision')
    expected_cart = {}
    if STEPS.index('partial') <= position < STEPS.index('return_general'):
        expected_cart = {'general': Decimal(1), 'store': Decimal(1)}
    elif STEPS.index('return_general') <= position < STEPS.index('undo_group'):
        expected_cart = {'store': Decimal(1)}
    elif position >= STEPS.index('check_group'):
        expected_cart = {'general': Decimal(5), 'store': Decimal(1)}
    actual_cart = {}
    for purchase in data['purchased_entries']:
        if purchase['status'] != 'cancelled':
            scope = purchase['list_scope']
            actual_cart[scope] = actual_cart.get(scope, Decimal(0)) + Decimal(purchase['quantity'])
            if purchase['unit_snapshot']['id'] != ident(lab, 'unit'):
                raise ValueError('historical-unit-changed')
            archived = (STEPS.index('finish1') <= position < STEPS.index('restore')) or position >= STEPS.index('finish2')
            if purchase['status'] != ('archived' if archived else 'checked'):
                raise ValueError('purchase-status')
    if actual_cart != expected_cart:
        raise ValueError('cart-amount-or-origin')
    if step in ('archive_product_name', 'archive_store_name') and data['purchased_entries'] != before['data']['purchased_entries']:
        raise ValueError('rename-rewrote-archive')
    if position >= STEPS.index('rename_product'):
        name = 'Testmilch final' if position >= STEPS.index('archive_product_name') else 'Testvollmilch'
        if next(p for p in data['products'] if p['id'] == ident(lab, 'product'))['name'] != name:
            raise ValueError('product-name-overwritten')
    if position >= STEPS.index('rename_store'):
        name = 'Testmarkt final' if position >= STEPS.index('archive_store_name') else 'Testmarkt neu'
        if next(s for s in data['stores'] if s['id'] == ident(lab, 'store0'))['name'] != name:
            raise ValueError('store-name-overwritten')
