"""Cross-language examples produced by real worker transactions, synthetic only."""
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid
from unittest.mock import patch
from worker.tests.test_domain import DomainTests, ident
from worker.domain import configure_owners
from worker.engine import state, process, canonical


def generate():
    case = DomainTests(); case.setUp()
    try:
        device = ident(92)
        configure_owners(case.db, {device: 'native-test-user'})
        case.add('2'); case.add('1', 'store', case.store); trip = case.start()
        def snapshot():
            result = state(case.db)
            result['generated_at'] = '2026-11-15T12:00:00Z'
            return result
        initial = snapshot(); events = []
        def apply(operation):
            sequence = len(events) + 1
            envelope = dict(schema_version=1, operation_id=ident(9000+sequence), device_id=device,
                sequence=sequence, client_created_at='2026-11-15T12:00:00Z',
                base_state_version=state(case.db)['state_version'], operation=operation)
            receipt, _ = process(case.db, canonical(envelope), device, sequence, envelope['operation_id'])
            events.append(dict(request=envelope, receipt=receipt, snapshot=snapshot()))
        entry = next(e for e in case.data('entries') if e['list_scope']=='general')
        apply(dict(type='entry.quantity.adjust', entry_id=entry['entry_id'], delta='1', unit_id=case.unit))
        apply(dict(type='entry.quantity.set', entry_id=entry['entry_id'], quantity='9', unit_id=case.unit, expected_revision=1))
        apply(dict(type='trip.check_group', trip_id=trip, expected_revision=case.trip(trip)['revision'],
                   product_id=case.product, source_revisions=case.open(trip)))
        apply(dict(type='trip.finish', trip_id=trip, expected_revision=case.trip(trip)['revision'],
                   open_source_revisions=case.open(trip), purchase_revisions={p['id']:p['revision'] for p in case.live(trip)}))
        apply(dict(type='trip.restore', trip_id=trip, expected_revision=case.trip(trip)['revision']))
        return dict(schema_version=1, device_id=device, actor_uid='native-test-user', initial=initial, events=events)
    finally:
        case.tearDown()


if __name__ == '__main__':
    # Deterministic identities; all resulting data are explicitly artificial.
    values = iter(range(100_000, 101_000))
    with patch('uuid.uuid4', side_effect=lambda: uuid.UUID(int=next(values))):
        result = generate()
    Path('contracts/sync-v1/native-worker-scenarios.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
