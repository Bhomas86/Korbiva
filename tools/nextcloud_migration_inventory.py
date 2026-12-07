"""Read-only inventory of a local Korbiva worker database before migration."""
import argparse
from collections import Counter
import contextlib
import json
from pathlib import Path
import sqlite3
import sys
import tomllib

from worker.engine import APP_ID, state


DEFAULT_CONFIG = Path('/etc/korbiva-ap15/worker.toml')
KNOWN_OBJECT_KINDS = frozenset({
    'stores', 'products', 'units', 'trips', 'purchased_entries', 'history',
    'metadata', 'entry_lifecycle', 'presence', 'logo_assets',
})
KNOWN_TABLES = frozenset({
    'metadata', 'devices', 'operations', 'entries', 'domain_objects',
    'device_owners', 'domain_settings',
})
TRIP_STATES = ('active', 'closed', 'ended_empty')


class InventoryError(Exception):
    """Fixed, safe operator-facing error label."""


def database_from_config(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 16_384:
        raise InventoryError('worker-config-unavailable')
    with path.open('rb') as source:
        config = tomllib.load(source)
    raw = config.get('worker', {}).get('database')
    if not isinstance(raw, str) or not Path(raw).is_absolute():
        raise InventoryError('worker-database-path-invalid')
    return Path(raw)


def count_unlinked(data):
    ids = {kind: {row['id'] for row in data[kind]}
           for kind in ('stores', 'products', 'units', 'trips')}
    entries = {row['entry_id']: row for row in data['entries']}
    bad_products = sum(
        product['default_unit_id'] not in product['unit_ids']
        or any(unit not in ids['units'] for unit in product['unit_ids'])
        for product in data['products']
    )
    bad_entries = sum(
        row['product_id'] not in ids['products']
        or row['unit_id'] not in ids['units']
        or (row['list_scope'] == 'store' and row['store_id'] not in ids['stores'])
        or (row['list_scope'] == 'general' and row['store_id'] is not None)
        or row['list_scope'] not in ('general', 'store')
        for row in entries.values()
    )
    bad_trips = sum(trip['store_id'] not in ids['stores'] for trip in data['trips'])
    bad_purchases = 0
    for purchase in data['purchased_entries']:
        source = entries.get(purchase['source_entry_id'])
        if (source is None or purchase['trip_id'] not in ids['trips']
                or purchase['product_id'] not in ids['products']
                or source['product_id'] != purchase['product_id']
                or purchase['unit_snapshot']['id'] not in ids['units']):
            bad_purchases += 1
    return dict(products=bad_products, entries=bad_entries, trips=bad_trips, purchases=bad_purchases)


@contextlib.contextmanager
def read_source(database):
    """Open and validate a consistent SQLite read transaction."""
    if not database.is_absolute() or database.is_symlink() or not database.is_file():
        raise InventoryError('existing-database-required')
    with contextlib.closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=5)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if db.execute('PRAGMA application_id').fetchone()[0] != APP_ID:
            raise InventoryError('not-a-korbiva-database')
        if db.execute('PRAGMA user_version').fetchone()[0] != 1:
            raise InventoryError('unsupported-sqlite-schema')
        if db.execute('PRAGMA quick_check(1)').fetchone()[0] != 'ok':
            raise InventoryError('sqlite-integrity-check-failed')
        yield db


def inspect_source(db):
    snapshot = state(db)
    data = snapshot['data']
    meta = [row for row in data['history'] if row.get('record_type') == 'dataset']
    kinds = dict(db.execute('SELECT kind, COUNT(*) FROM domain_objects GROUP BY kind'))
    tables = {name for (name,) in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")
              if not name.startswith('sqlite_')}
    journal = dict(db.execute('SELECT status, COUNT(*) FROM operations GROUP BY status'))
    # The unique device/sequence index makes count == max sufficient when
    # the first sequence is 1. Include devices that only exist in one table.
    per_device = {
        device: (count, minimum, maximum)
        for device, count, minimum, maximum in db.execute(
            'SELECT device_id, COUNT(*), MIN(sequence), MAX(sequence) FROM operations GROUP BY device_id'
        )
    }
    progress = snapshot['processed_sequences']
    mismatches = 0
    for device in progress.keys() | per_device.keys():
        count, minimum, maximum = per_device.get(device, (0, 1, 0))
        if minimum != 1 or count != maximum or progress.get(device, 0) != maximum:
            mismatches += 1
    trips = Counter(row['state'] for row in data['trips'])
    faults = {
        'active_domain': len(meta) == 1 and meta[0].get('model_version') == 1,
        'unlinked_rows': count_unlinked(data),
        'journal_sequences_with_gaps': mismatches,
        'unknown_receipt_status_count': sum(n for k, n in journal.items() if k not in ('applied', 'rejected')),
        'unknown_trip_state_count': sum(n for k, n in trips.items() if k not in TRIP_STATES),
        'unknown_domain_object_count': sum(n for k, n in kinds.items() if k not in KNOWN_OBJECT_KINDS),
        'additional_table_count': len(tables - KNOWN_TABLES),
    }
    counts = {
        **{name: kinds.get(name, 0) for name in sorted(KNOWN_OBJECT_KINDS)},
        'open_entries': sum(not row['removed'] for row in data['entries']),
        'removed_entries': sum(row['removed'] for row in data['entries']),
        'trips_by_state': {key: trips[key] for key in TRIP_STATES},
        'device_bindings': db.execute('SELECT COUNT(*) FROM device_owners').fetchone()[0],
        'journal_entries': sum(journal.values()),
        'journal_rejected': journal.get('rejected', 0),
    }
    consistent = faults['active_domain'] and not any(faults['unlinked_rows'].values()) and not any(
        value for key, value in faults.items() if key not in ('active_domain', 'unlinked_rows')
    )
    return {
        'report_schema': 1,
        'scope': 'local_worker_sqlite_only',
        'state_version': snapshot['state_version'],
        'counts': counts,
        'checks': faults,
        'source_checks_passed': consistent,
        'pending_phone_and_dav_operations': 'not_checked',
        'cloud_writes': 0,
    }


def inventory(database):
    """Report source integrity without a DAV or target connection."""
    with read_source(database) as db:
        return inspect_source(db)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--config', type=Path, default=DEFAULT_CONFIG, help='Worker-TOML (Standard: AP15-Dienst)')
    source.add_argument('--database', type=Path, help='Absoluter Pfad zu einer anderen Worker-Datenbank')
    args = parser.parse_args(argv)
    try:
        report = inventory(args.database if args.database is not None else database_from_config(args.config))
    except InventoryError as error:
        print(json.dumps({'source_checks_passed': False, 'reason': str(error), 'cloud_writes': 0}))
        return 2
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        print(json.dumps({'source_checks_passed': False, 'reason': 'source-could-not-be-read', 'cloud_writes': 0}))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report['source_checks_passed'] else 2


if __name__ == '__main__':
    sys.exit(main())
