"""Export a complete, private rehearsal package from a Korbiva worker database."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from tools.nextcloud_migration_inventory import InventoryError, inspect_source, read_source
from worker.engine import canonical


FORMAT = 'korbiva-worker-transfer-v1'
MAX_BYTES = 32 * 1024 * 1024

# Keys and fields deliberately come from the supported SQLite schema, not
# from database text or user input. Do not silently drop extra columns.
TABLES = {
    'metadata': ('singleton', 'state_version'),
    'devices': ('device_id', 'processed_sequence'),
    'operations': ('operation_id', 'device_id', 'sequence', 'payload_sha', 'status', 'receipt'),
    'entries': ('entry_id', 'product_id', 'list_scope', 'store_id', 'quantity', 'unit_id', 'revision', 'removed'),
    'domain_objects': ('kind', 'id', 'body'),
    'device_owners': ('device_id', 'uid'),
    'domain_settings': ('id', 'active'),
}


def package(database, expected_version):
    with read_source(database) as db:
        report = inspect_source(db)
        if not report['source_checks_passed']:
            raise InventoryError('source-checks-failed')
        if report['state_version'] != expected_version:
            raise InventoryError('source-version-changed')
        tables = {}
        for table, columns in TABLES.items():
            present = {row[1] for row in db.execute(f'PRAGMA table_info({table})')}
            if present != set(columns):
                raise InventoryError('unexpected-source-columns')
            order = 'kind, id' if table == 'domain_objects' else columns[0]
            rows = db.execute(f'SELECT {", ".join(columns)} FROM {table} ORDER BY {order}').fetchall()
            tables[table] = [dict(zip(columns, row, strict=True)) for row in rows]
    plain = canonical({
        'source_version': report['state_version'],
        'counts': report['counts'],
        'tables': tables,
    })
    envelope = canonical({
        'format': FORMAT,
        'sha256': hashlib.sha256(plain).hexdigest(),
        'payload': plain.decode(),
    })
    if len(envelope) > MAX_BYTES:
        raise InventoryError('transfer-size-limit')
    return envelope, report['counts']


def save_private(path, raw):
    if not path.is_absolute() or path.parent.is_symlink() or not path.parent.is_dir():
        raise InventoryError('existing-private-directory-required')
    if path.parent.stat().st_mode & 0o077:
        raise InventoryError('private-directory-permissions-required')
    # Publish atomically by making a hard link. Unlike rename this refuses
    # to replace an existing package, even when two exports race.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.korbiva-transfer-', delete=False) as out:
            temporary = Path(out.name)
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        os.link(temporary, path)
    except FileExistsError as exc:
        raise InventoryError('transfer-file-already-exists') from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--expected-version', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        raw, counts = package(args.database, args.expected_version)
        save_private(args.output, raw)
    except InventoryError as error:
        print(json.dumps({'exported': False, 'reason': str(error), 'cloud_writes': 0}))
        return 2
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError):
        print(json.dumps({'exported': False, 'reason': 'transfer-could-not-be-created', 'cloud_writes': 0}))
        return 2
    print(json.dumps({
        'exported': True, 'source_version': args.expected_version, 'bytes': len(raw),
        'counts': counts, 'cloud_writes': 0,
    }, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
