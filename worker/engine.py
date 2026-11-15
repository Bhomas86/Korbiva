#!/usr/bin/env python3
"""Korbiva Sync API v1: isolated, deterministic SQLite mutation engine.

Pure core logic. No Nextcloud credentials, network, daemon or production deployment.
The WebDAV worker adapter, signed/authenticated writer identity and server receipts
will be integrated and tested separately. Do not use for real household data.
"""
import hashlib
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import sqlite3

HEX32 = re.compile(r"^[0-9a-f]{32}$")
DECIMAL = re.compile(r"^(?:0|[1-9]\d*)(?:\.\d+)?$")
API_FIELDS = {
    "schema_version", "operation_id", "device_id", "sequence",
    "client_created_at", "base_state_version", "operation"
}
APP_ID = 1263684183
LIMIT_BYTES = 16384

class ProtocolError(Exception):
    """Malformed/ambiguous input: don't consume sequence or create receipt."""


class DomainRejection(Exception):
    """Valid envelope and sequence, but invalid business operation."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def valid_hex32(value):
    return isinstance(value, str) and HEX32.fullmatch(value) is not None


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def parse(raw, device, seq, op_id):
    if not isinstance(raw, bytes) or not (0 < len(raw) <= LIMIT_BYTES):
        raise ProtocolError("Auftrag fehlt oder ist zu groß")
    def unique_fields(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Doppelter JSON-Schlüssel")
            obj[key] = value
        return obj
    try:
        obj = json.loads(raw, object_pairs_hook=unique_fields)
    except (ValueError, UnicodeError) as exc:
        raise ProtocolError("Ungültiges oder mehrdeutiges JSON") from exc
    if not isinstance(obj, dict) or set(obj) != API_FIELDS:
        raise ProtocolError("Ungültiger Envelope")
    if (obj["schema_version"] != 1 or type(obj["schema_version"]) is not int or
            type(obj["sequence"]) is not int or
            obj["sequence"] < 1 or obj["sequence"] > 999999999999 or
            type(obj["base_state_version"]) is not int or
            obj["base_state_version"] < 0):
        raise ProtocolError("Ungültige Version oder Sequenz")
    if (not valid_hex32(obj["operation_id"]) or
            not valid_hex32(obj["device_id"]) or
            obj["device_id"] != device or obj["operation_id"] != op_id or
            obj["sequence"] != seq):
        raise ProtocolError("Gerät, Dateiname oder Operation-ID stimmen nicht überein")
    if not isinstance(obj["client_created_at"], str) or len(obj["client_created_at"]) > 40:
        raise ProtocolError("Client-Zeitfeld ungültig")
    if (not isinstance(obj["operation"], dict) or
            not isinstance(obj["operation"].get("type"), str)):
        raise ProtocolError("Fachoperation fehlt")
    return obj


def decimal_value(value, allow_none=False, allow_negative=False, internal=False):
    if value is None and allow_none:
        return None
    if not isinstance(value, str) or len(value)>64 or not DECIMAL.fullmatch(
            value.lstrip("-") if allow_negative else value):
        raise DomainRejection("INVALID_QUANTITY")
    try:
        d = Decimal(value)
    except InvalidOperation as exc:
        raise DomainRejection("INVALID_QUANTITY") from exc
    if not d.is_finite() or d.as_tuple().exponent < -9 or abs(d) > Decimal("999999999000" if internal else "1000000000"):
        raise DomainRejection("INVALID_QUANTITY")
    if not allow_negative and d <= 0:
        raise DomainRejection("INVALID_QUANTITY")
    return d


def str_decimal(d):
    if d is None:
        return None
    text = format(d, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def sqlite_db(path):
    original = Path(path).expanduser()
    if original.is_symlink():
        raise ProtocolError("Datenbank darf kein Symlink sein")
    path = original.resolve()
    if path.suffix != ".sqlite3":
        raise ProtocolError("Dateiname muss .sqlite3 enden")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    existing = path.exists()
    db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
    db.execute("PRAGMA busy_timeout=10000")
    db.execute("PRAGMA foreign_keys=ON")
    prior, = db.execute("PRAGMA application_id").fetchone()
    if existing and prior != APP_ID:
        db.close()
        raise ProtocolError("Keine Korbiva Worker-v1 SQLite-Datei")
    db_version, = db.execute("PRAGMA user_version").fetchone()
    if existing and db_version != 1:
        db.close()
        raise ProtocolError("Unbekannte Worker-SQLite-Schemaversion")
    if not existing:
        db.execute("PRAGMA application_id=" + str(APP_ID))
        db.execute("PRAGMA user_version=1")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS metadata (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        state_version INTEGER NOT NULL);
      INSERT OR IGNORE INTO metadata VALUES (1,0);
      CREATE TABLE IF NOT EXISTS devices (
        device_id TEXT PRIMARY KEY,
        processed_sequence INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS operations (
        operation_id TEXT PRIMARY KEY,
        device_id TEXT NOT NULL,
        sequence INTEGER NOT NULL,
        payload_sha TEXT NOT NULL,
        status TEXT NOT NULL,
        receipt TEXT NOT NULL,
        UNIQUE(device_id,sequence));
      CREATE TABLE IF NOT EXISTS entries (
        entry_id TEXT PRIMARY KEY,
        product_id TEXT NOT NULL,
        list_scope TEXT NOT NULL,
        store_id TEXT,
        quantity TEXT,
        unit_id TEXT,
        revision INTEGER NOT NULL,
        removed INTEGER NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS entries_current
        ON entries(product_id,list_scope,store_id,unit_id,removed);
    """)
    # Additive, idempotent migration; no alteration of old entries or receipts.
    from worker.domain import migrate
    db.execute("BEGIN IMMEDIATE")
    try:
        migrate(db)
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK"); db.close(); raise
    return db


def require_keys(op, *fields):
    if set(op) != {"type", *fields}:
        raise DomainRejection("INVALID_OPERATION")


def require_id(value):
    if not valid_hex32(value):
        raise DomainRejection("INVALID_OPERATION")
    return value


def require_unit(value):
    if value is not None and not valid_hex32(value):
        raise DomainRejection("INVALID_OPERATION")
    return value


def require_revision(value):
    if type(value) is not int or value <= 0:
        raise DomainRejection("INVALID_OPERATION")


def execute(db, op):
    kind = op["type"]
    from worker import domain
    if kind.startswith("trip."):
        return domain.session(db, op)
    if kind.startswith(("store.", "product.", "unit.", "catalog.")):
        return domain.execute(db, op)
    if domain.active(db) and kind == "planning.undo":
        return domain.undo_planning(db, op)
    if domain.active(db) and kind == "entry.move":
        return domain.transfer(db, op)
    if domain.active(db) and kind in ("entry.add", "entry.quantity.set", "entry.quantity.adjust"):
        return domain.entry(db, op)
    if kind == "entry.add":
        require_keys(op, "entry_id", "product_id", "list_scope",
                     "store_id", "quantity", "unit_id")
        rid, product = require_id(op["entry_id"]), require_id(op["product_id"])
        scope, store = op["list_scope"], op["store_id"]
        if scope not in ("general", "store") or (
                scope == "general" and store is not None) or (
                scope == "store" and not valid_hex32(store)):
            raise DomainRejection("INVALID_OPERATION")
        unit = require_unit(op["unit_id"])
        qty = decimal_value(op["quantity"], allow_none=True)
        if qty is not None and unit is None:
            raise DomainRejection("INVALID_OPERATION")
        prior = db.execute(
            "SELECT entry_id,quantity,unit_id,revision FROM entries "
            "WHERE product_id=? AND list_scope=? AND store_id IS ? AND removed=0",
            (product, scope, store)).fetchall()
        if prior:
            if len(prior) != 1:
                raise DomainRejection("MULTIPLE_ACTIVE_ENTRIES")
            entry, prev_qty, prev_unit, rev = prior[0]
            if prev_qty is None or qty is None or prev_unit != unit:
                raise DomainRejection("MERGE_REQUIRES_CONFIRMATION")
            total = decimal_value(prev_qty) + qty
            db.execute("UPDATE entries SET quantity=?,revision=? WHERE entry_id=?",
                       (str_decimal(total), rev+1, entry))
            return rev+1
        if db.execute("SELECT 1 FROM entries WHERE entry_id=?", (rid,)).fetchone():
            raise DomainRejection("ENTRY_ID_EXISTS")
        db.execute("INSERT INTO entries(entry_id,product_id,list_scope,"
                   "store_id,quantity,unit_id,revision) VALUES (?,?,?,?,?,?,1)",
                   (rid, product, scope, store, str_decimal(qty), unit))
        return 1
    if kind in ("entry.quantity.adjust", "entry.quantity.set", "entry.remove"):
        names = {"entry.quantity.adjust":("entry_id","delta","unit_id"),
                 "entry.quantity.set":("entry_id","quantity","unit_id","expected_revision"),
                 "entry.remove":("entry_id","expected_revision")}
        require_keys(op, *names[kind])
        rid = require_id(op["entry_id"])
        row = db.execute("SELECT quantity,unit_id,revision,removed "
                         "FROM entries WHERE entry_id=?", (rid,)).fetchone()
        if row is None:
            raise DomainRejection("ENTITY_NOT_FOUND")
        quantity, unit, revision, removed = row
        if removed:
            raise DomainRejection("ENTITY_REMOVED")
        if kind == "entry.quantity.adjust":
            if quantity is None or op["unit_id"] != unit:
                raise DomainRejection("UNIT_MISMATCH")
            delta = decimal_value(op["delta"], allow_negative=True)
            new_qty = decimal_value(quantity) + delta
            if new_qty <= 0:
                raise DomainRejection("INVALID_QUANTITY")
            db.execute("UPDATE entries SET quantity=?,revision=? WHERE entry_id=?",
                       (str_decimal(new_qty),revision+1,rid))
        else:
            require_revision(op["expected_revision"])
            if revision != op["expected_revision"]:
                raise DomainRejection("VERSION_CONFLICT")
            if kind == "entry.quantity.set":
                value = decimal_value(op["quantity"], allow_none=True)
                unit_new = require_unit(op["unit_id"])
                if value is not None and unit_new is None:
                    raise DomainRejection("INVALID_OPERATION")
                db.execute("UPDATE entries SET quantity=?,unit_id=?,revision=? "
                           "WHERE entry_id=?",
                           (str_decimal(value),unit_new,revision+1,rid))
            else:
                db.execute("UPDATE entries SET removed=1,revision=? "
                           "WHERE entry_id=?", (revision+1,rid))
        return revision+1
    raise DomainRejection("UNSUPPORTED_OPERATION")


def process(db, raw, device, seq, op_id):
    """Durable receipt and one semantic mutation in ONE SQLite transaction."""
    item = parse(raw, device, seq, op_id)
    digest = hashlib.sha256(raw).hexdigest()
    db.execute("BEGIN IMMEDIATE")
    try:
        already = db.execute(
            "SELECT payload_sha,receipt FROM operations WHERE operation_id=? "
            "OR (device_id=? AND sequence=?)",
            (op_id,device,seq)).fetchall()
        if already:
            if len(already) != 1 or already[0][0] != digest:
                raise ProtocolError("Widersprüchlicher Replay/Sequenz")
            db.execute("COMMIT")
            return json.loads(already[0][1]), "DUPLICATE"
        last = db.execute(
            "SELECT processed_sequence FROM devices WHERE device_id=?", (device,)
        ).fetchone()
        processed = last[0] if last else 0
        if seq != processed+1:
            db.execute("ROLLBACK")
            return None, "GAP"
        version, = db.execute("SELECT state_version FROM metadata WHERE singleton=1").fetchone()
        # SAVEPOINT protects against any future handler that rejects after partial writes.
        db.execute("SAVEPOINT business_operation")
        try:
            from worker import domain
            before_entries = domain.entries(db)
            before_purchases={p['id'] for p in domain.objects(db,'purchased_entries')}
            owner=db.execute('SELECT uid FROM device_owners WHERE device_id=?',(device,)).fetchone()
            actor=owner[0] if owner else None
            if item['operation']['type']=='planning.undo':
                original=domain.get(db,'history',item['operation'].get('operation_id'))
                if original.get('device_id')!=device and (actor is None or original.get('actor_user_id')!=actor):
                    raise DomainRejection('PERMISSION_DENIED')
            operation = dict(item["operation"])
            if operation['type']=='entry.add' and 'planning_session_id' in operation:
                require_id(operation.pop('planning_session_id'))
            revision = domain.presence(db, operation, device, actor) if operation['type']=='presence.update' else execute(db, operation)
            for purchase in domain.objects(db,'purchased_entries'):
                if purchase['id'] not in before_purchases:
                    purchase['checked_by']=actor;domain.put(db,'purchased_entries',purchase)
            if operation['type']=='entry.remove' or (operation['type']=='entry.move' and operation.get('mode')=='move'):
                domain.put(db,'entry_lifecycle',dict(id=operation['entry_id'],reason='deleted' if operation['type']=='entry.remove' else 'moved'))
            domain.end_empty_trips(db)
            status, code = "applied", None
            # Server timestamp and device provenance, never an asserted client user.
            from datetime import datetime, timezone
            if domain.active(db) and operation['type'] != 'presence.update':
                before={e['entry_id']:e for e in before_entries}
                after={e['entry_id']:e for e in domain.entries(db)}
                changed={k for k in set(before)|set(after) if before.get(k)!=after.get(k)}
                domain.put(db, "history", dict(id=op_id, record_type="operation", device_id=device,
                actor_user_id=actor, operation=item["operation"], state_version=version+1,
                planning_session_id=item["operation"].get("planning_session_id"),
                planning_capture=item["operation"]["type"]=="entry.add",
                before_entries=[before[k] for k in sorted(changed) if k in before],
                after_entries=[after[k] for k in sorted(changed) if k in after],
                at=datetime.now(timezone.utc).isoformat()))
            db.execute("RELEASE SAVEPOINT business_operation")
            version += 1
            db.execute("UPDATE metadata SET state_version=? WHERE singleton=1",
                       (version,))
        except (DomainRejection, TypeError, KeyError, ValueError, ArithmeticError) as err:
            db.execute("ROLLBACK TO SAVEPOINT business_operation")
            db.execute("RELEASE SAVEPOINT business_operation")
            status, code, revision = "rejected", err.code if isinstance(err, DomainRejection) else "INVALID_OPERATION", None
        receipt = {
            "schema_version":1,"device_id":device, "sequence":seq,
            "operation_id":op_id, "status":status,
            "state_version":version, "object_revision":revision,
            "code":code, "message":None
        }
        db.execute("INSERT INTO operations VALUES (?,?,?,?,?,?)",
                   (op_id,device,seq,digest,status,canonical(receipt).decode("utf-8")))
        db.execute("INSERT INTO devices(device_id,processed_sequence) VALUES (?,?) "
                   "ON CONFLICT(device_id) DO UPDATE SET processed_sequence=excluded.processed_sequence",
                   (device,seq))
        db.execute("COMMIT")
        return receipt, "NEW"
    except Exception:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def state(db):
    version, = db.execute("SELECT state_version FROM metadata WHERE singleton=1").fetchone()
    ack = dict(db.execute("SELECT device_id,processed_sequence FROM devices"))
    rows = db.execute(
        "SELECT entry_id,product_id,list_scope,store_id,quantity,unit_id,revision,removed "
        "FROM entries ORDER BY entry_id").fetchall()
    from worker.domain import objects, active
    return {
        "schema_version":1,
        "state_version":version,
        "processed_sequences":ack,
        # generated_at must be supplied by the worker's publication adapter.
        "data":{
            "stores":objects(db,"stores"),"products":objects(db,"products"),"units":objects(db,"units"),
            "entries":[{
                "entry_id":entry, "product_id":product, "list_scope":scope,
                "store_id":store, "quantity":quantity, "unit_id":unit,
                "revision":rev, "removed":bool(removed),
            } for entry,product,scope,store,quantity,unit,rev,removed in rows],
            "trips":objects(db,"trips"),"purchased_entries":objects(db,"purchased_entries"),"history":((objects(db,"metadata") if active(db) else []) + objects(db,"history")),"presence":objects(db,"presence"),
        }
    }


def receipt(db, device, seq, op_id):
    row = db.execute("SELECT receipt FROM operations WHERE "
                     "device_id=? AND sequence=? AND operation_id=?",
                     (device,seq,op_id)).fetchone()
    return json.loads(row[0]) if row else None
