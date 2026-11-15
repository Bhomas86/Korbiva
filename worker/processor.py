"""Nextcloud Files -> SQLite -> confirmed state + receipts protocol (API v1).

Single-writer orchestration with injectable transport, no service or credentials.
No inbox removal before verified state AND verified per-operation receipts.
The SQLite journal makes crashes during publication idempotently recoverable.
"""
import datetime
import re

from worker.engine import ProtocolError, canonical, process, state

DEVICE = re.compile(r"^[0-9a-f]{32}$")
OPERATION_FILE = re.compile(r"^([0-9]{12})_([0-9a-f]{32})\.json$")
MAX_OPERATIONS_PER_DEVICE = 100
MAX_DEVICES = 20


class SyncError(Exception):
    pass


def operation_filename(sequence, operation_id):
    if type(sequence) is not int or not 1 <= sequence <= 999_999_999_999:
        raise SyncError("Ungültige Sequenznummer")
    if not isinstance(operation_id, str) or not DEVICE.fullmatch(operation_id):
        raise SyncError("Ungültige Operation-ID")
    return f"{sequence:012d}_{operation_id}.json"


def checked_devices(devices):
    if len(devices) != len(set(devices)) or len(devices) > MAX_DEVICES:
        raise SyncError("Zu viele oder doppelte Device-Ordner")
    if not all(isinstance(x, str) and DEVICE.fullmatch(x) for x in devices):
        raise SyncError("Unerwarteter Device-Ordner")
    return sorted(devices)


def checked_files(names):
    if len(names) != len(set(names)) or len(names) > MAX_OPERATIONS_PER_DEVICE:
        raise SyncError("Zu viele oder doppelte Auftragsdateien")
    parsed = []
    for filename in names:
        m = OPERATION_FILE.fullmatch(filename) if isinstance(filename, str) else None
        if not m or int(m[1]) < 1:
            raise SyncError("Unerwartete Datei im Eingangsordner")
        parsed.append((int(m[1]), m[2], filename))
    return sorted(parsed)


def cloud_state_is_not_newer(transport, db, remote_state=None):
    """Reject stale DB or same-version conflicting projections before writes."""
    remote = remote_state
    if remote is None:
        return
    if not isinstance(remote, dict) or type(remote.get("schema_version")) is not int or remote["schema_version"] != 1:
        raise SyncError("Cloud-Zustand ungültig, keine Übernahme")
    remote_version = remote.get("state_version")
    if type(remote_version) is not int or remote_version < 0:
        raise SyncError("Cloud-Versionsnummer ungültig")
    local = state(db)
    if remote_version > local["state_version"]:
        raise SyncError("Cloud ist neuer als lokale SQLite; Backup wiederherstellen")
    if remote_version == local["state_version"]:
        # Rejected operations advance processed_sequences without incrementing
        # state_version. A crash between their COMMIT and snapshot publication
        # leaves an older cloud ACK but the same state_version. This is safe
        # only when business data match exactly and every remote ACK <= local.
        if remote.get("data") != local["data"]:
            raise SyncError("Snapshot-Konflikt bei gleicher Version")
        cloud_ack = remote.get("processed_sequences")
        if not isinstance(cloud_ack, dict):
            raise SyncError("Cloud-Sequenzen fehlen")
        local_ack = local["processed_sequences"]
        for device, seq in cloud_ack.items():
            if (not isinstance(device, str) or not DEVICE.fullmatch(device)
                    or type(seq) is not int or seq < 0
                    or seq > local_ack.get(device, -1)):
                raise SyncError("Cloud-Sequenz neuer oder unzulässig")
        if set(remote) != {"schema_version", "state_version", "generated_at",
                           "processed_sequences", "data"}:
            raise SyncError("Unbekannte Cloud-Snapshot-Felder")


def snapshot_for(db, clock):
    result = state(db)
    now = clock()
    if now.tzinfo is None or now.utcoffset() is None:
        raise SyncError("Snapshot-Zeit ohne Zeitzone")
    result["generated_at"] = now.astimezone(
        datetime.timezone.utc
    ).isoformat(timespec="seconds").replace("+00:00", "Z")
    return result


def run_once(db, transport, clock=lambda: datetime.datetime.now(datetime.timezone.utc)):
    """One bounded run: process, publish/verify state+receipts, then delete.

    transport methods: list_devices(), list_operations(device),
    read_operation(device,filename), read_state(), publish_state(bytes),
    publish_receipt(device,filename,bytes),
    delete_processed(device,filename,expected_bytes).
    All publication methods must verify GET readback before returning.
    Delete must verify full payload and use ETag-precondition.
    """
    remote_state = transport.read_state()
    cloud_state_is_not_newer(transport, db, remote_state=remote_state)
    pending = []
    for device in checked_devices(transport.list_devices()):
        for seq, opid, filename in checked_files(transport.list_operations(device)):
            raw = transport.read_operation(device, filename)
            if not isinstance(raw, bytes) or len(raw) > 16384:
                raise SyncError("Auftrag nicht gelesen oder zu groß")
            pending.append((seq, device, opid, filename, raw))
    pending.sort(key=lambda r: (r[0], r[1], r[2]))
    outcome = {"applied": 0, "rejected": 0, "duplicate": 0, "gaps": 0}
    acknowledged = []
    blocked = set()
    for seq, device, opid, filename, raw in pending:
        if device in blocked:
            outcome["gaps"] += 1
            continue
        try:
            rec, disposition = process(db, raw, device, seq, opid)
        except ProtocolError as exc:
            raise SyncError("Ungültiger oder widersprüchlicher Auftrag in " +
                            device + "/" + filename) from exc
        if disposition == "GAP":
            blocked.add(device)
            outcome["gaps"] += 1
            continue
        if disposition == "DUPLICATE":
            outcome["duplicate"] += 1
        else:
            outcome[rec["status"]] += 1
        acknowledged.append((device, filename, raw, rec))
    # Never rewrite current.json on an idle poll: Nextcloud creates versions
    # on PUT and an unmodified daemon would otherwise write ~29,000/day.
    from worker.domain import expire_presence
    expire_presence(db, clock())
    projection = state(db)
    remote_projection = (
        {k: v for k, v in remote_state.items() if k != "generated_at"}
        if isinstance(remote_state, dict) else None
    )
    published = remote_projection != projection
    if published:
        snapshot = snapshot_for(db, clock)
        transport.publish_state(canonical(snapshot))
    for device, filename, raw, rec in acknowledged:
        transport.publish_receipt(device, filename, canonical(rec))
    cleaned = 0
    for device, filename, raw, rec in acknowledged:
        if transport.delete_processed(device, filename, raw):
            cleaned += 1
    return {"state_version": projection["state_version"],
            "snapshot_published": published, "cleaned": cleaned, **outcome}
