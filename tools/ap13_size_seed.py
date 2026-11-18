"""Prepare synthetic history locally; the ordinary v2 worker publishes it later.

No network, credentials, ACL changes, reset or backup. This is a size/readback
test, NOT a phone upload benchmark. Existing phone sequences stay untouched.
"""
import argparse
import contextlib
import datetime
import json
from pathlib import Path
import sqlite3
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worker import domain, engine
from worker.partitioned_service import read_config
from worker.partitioned_snapshot import project
from worker.processor import snapshot_for
from worker.service import WriterLock
from worker.snapshot_resources import CURRENT_MAX_BYTES, RESOURCE_MAX_BYTES

NAMESPACE = uuid.UUID("09a7dfb2-c8b6-4c1f-b3c2-f7935fe29ec7")
TARGET = 1280 * 1024


def ident(label):
    return uuid.uuid5(NAMESPACE, label).hex


DEVICE = ident("local-size-seed-actor")
STORE, PRODUCT, UNIT = (ident(k) for k in ("store", "product", "unit"))


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def measure(db):
    full = snapshot_for(db, now)
    current, resources = project(full)
    sizes = {p: len(raw) for p, raw in resources.items()}
    current_size = len(engine.canonical(current))
    if current_size > CURRENT_MAX_BYTES or any(n > RESOURCE_MAX_BYTES for n in sizes.values()):
        raise ValueError("projection-size-limit")
    return dict(state_version=full["state_version"], full_bytes=len(engine.canonical(full)),
                current_bytes=current_size, resource_bytes=sizes,
                closed_test_trips=sum(t["store_id"] == STORE and t["state"] == "closed"
                                      for t in full["data"]["trips"]))


def generate(db, target=TARGET, progress=None):
    if not domain.active(db):
        raise ValueError("active-dataset-required")
    if db.execute("SELECT 1 FROM device_owners WHERE device_id=?", (DEVICE,)).fetchone():
        raise ValueError("synthetic-actor-must-not-be-a-real-device")
    before = measure(db)
    commands = []
    row = db.execute("SELECT processed_sequence FROM devices WHERE device_id=?", (DEVICE,)).fetchone()
    seq = row[0] if row else 0

    def send(kind, **fields):
        nonlocal seq
        seq += 1
        opid = ident("operation-" + str(seq))
        raw = engine.canonical(dict(schema_version=1, device_id=DEVICE, sequence=seq,
            operation_id=opid, client_created_at=now().isoformat(), base_state_version=0,
            operation=dict(type=kind, **fields)))
        rec, disposition = engine.process(db, raw, DEVICE, seq, opid)
        if disposition != "NEW" or rec["status"] != "applied":
            raise ValueError("synthetic-operation-rejected-" + str(rec and rec.get("code")))
        commands.append((raw, DEVICE, seq, opid))
        if progress and len(commands) % 100 == 0:
            progress(dict(event="ap13-size-operations", completed=len(commands)))

    entities = [
        ("units", "unit.create", dict(id=UNIT, name="AP13 Lasttest Einheit", symbol="LT",
             compatibility_key="ap13-lasttest", base_factor="1")),
        ("products", "product.create", dict(id=PRODUCT, name="AP13 Lasttest Artikel",
             unit_ids=[UNIT], default_unit_id=UNIT)),
        ("stores", "store.create", dict(id=STORE, name="AP13 Lasttest Markt")),
    ]
    for table, kind, fields in entities:
        existing = next((x for x in domain.objects(db, table) if x["id"] == fields["id"]), None)
        if existing is None:
            send(kind, **fields)
        elif any(existing.get(k) != v for k, v in fields.items()):
            raise ValueError("synthetic-entity-was-edited")

    for _ in range(600):
        trips = [t for t in domain.objects(db, "trips") if t["store_id"] == STORE]
        active = [t for t in trips if t["state"] == "active"]
        size = measure(db) if len(trips) % 10 == 0 or active else None
        if not active and size and size["full_bytes"] >= target and size["closed_test_trips"] >= 4:
            return commands, before, size
        if len(active) > 1:
            raise ValueError("multiple-synthetic-active-trips")
        if active:
            trip = active[0]
        else:
            pending = [e for e in domain.opened(db, STORE)
                       if e["product_id"] == PRODUCT and e["store_id"] == STORE]
            if not pending:
                send("entry.add", entry_id=ident("entry-" + str(seq + 1)), product_id=PRODUCT,
                     list_scope="store", store_id=STORE, quantity="3", unit_id=UNIT)
            tid = ident("trip-" + str(seq + 1))
            send("trip.start", trip_id=tid, store_id=STORE)
            trip = domain.get(db, "trips", tid)
        pending = [e for e in domain.opened(db, STORE) if e["product_id"] == PRODUCT]
        if pending:
            send("trip.check_group", trip_id=trip["id"], expected_revision=trip["revision"],
                 product_id=PRODUCT, source_revisions={e["entry_id"]: e["revision"] for e in pending})
            trip = domain.get(db, "trips", trip["id"])
        purchases = [p for p in domain.objects(db, "purchased_entries")
                     if p["trip_id"] == trip["id"] and p["status"] != "cancelled"]
        send("trip.finish", trip_id=trip["id"], expected_revision=trip["revision"],
             open_source_revisions={e["entry_id"]: e["revision"] for e in domain.opened(db, STORE)},
             purchase_revisions={p["id"]: p["revision"] for p in purchases})
        if progress and len(trips) % 25 == 0:
            progress(dict(event="ap13-size-preview", test_trips=len(trips) + (not active)))
    raise ValueError("synthetic-trip-limit")


def run(cfg, expected_mount, apply=False, progress=None):
    if cfg["nextcloud"]["mount"] != expected_mount:
        raise ValueError("unexpected-mount")
    path = Path(cfg["worker"]["database"]).expanduser()
    if path.is_symlink() or not path.is_file():
        raise ValueError("existing-database-required")
    if DEVICE in cfg["worker"]["devices"]:
        raise ValueError("synthetic-actor-collides-with-visible-device")
    # Same lock as the worker; even preview refuses a running writer.
    with WriterLock(path), contextlib.closing(sqlite3.connect(
            path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
        if source.execute("PRAGMA application_id").fetchone()[0] != engine.APP_ID:
            raise ValueError("wrong-database")
        with contextlib.closing(sqlite3.connect(":memory:", isolation_level=None)) as preview:
            source.backup(preview)  # RAM-only preflight, no backup file
            month = now().strftime("%Y-%m")
            preview_progress = (lambda value: progress(dict(value, phase="preview"))) if progress else None
            commands, before, after = generate(preview, progress=preview_progress)
        if not apply:
            return dict(mode="preview", operations=len(commands), before=before, after=after, cloud_writes=0)
        with contextlib.closing(engine.sqlite_db(path)) as db:
            if measure(db) != before or now().strftime("%Y-%m") != month:
                raise ValueError("source-changed-since-preview")
            # Follow-up commands need purchase UUIDs from the real engine,
            # not UUIDs allocated only in the RAM preview.
            apply_progress = (lambda value: progress(dict(value, phase="apply"))) if progress else None
            actual, _, result = generate(db, progress=apply_progress)
            if result["full_bytes"] < TARGET:
                raise ValueError("target-not-reached")
            return dict(mode="applied", operations=len(actual), before=before, after=result,
                        cloud_writes=0, next_step="start-normal-ap13-worker")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--expected-mount", required=True)
    parser.add_argument("--enable-writes", action="store_true")
    args = parser.parse_args()
    try:
        emit = lambda value: print(json.dumps(value), flush=True)
        emit(run(read_config(args.config), args.expected_mount, args.enable_writes, emit))
        return 0
    except Exception as error:
        # No tracebacks/config/URLs/household data in copyable reports.
        report = dict(event="ap13-size-stopped", error_class=type(error).__name__)
        if isinstance(error, ValueError) and str(error).startswith(("synthetic-", "projection-", "active-", "unexpected-", "existing-", "multiple-", "wrong-", "source-", "apply-", "target-")):
            report["error_code"] = str(error)
        print(json.dumps(report), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
