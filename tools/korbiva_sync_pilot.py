#!/usr/bin/env python3
"""Korbiva WebDAV -> single-writer SQLite -> WebDAV pilot.

Requires Python 3.11+ and nextcloud_api_check.py in the same directory.
No production Tables, user files, locks, or server databases are modified.
Only a dedicated, pre-created and pre-shared Korbiva-Pilot folder is used.
"""
import argparse
import concurrent.futures
import contextlib
import fcntl
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

from nextcloud_api_check import Client, normalize_url, unwrap

NS = {"d": "DAV:", "oc": "http://owncloud.org/ns"}
FILENAME = re.compile(r"^([0-9]{12})_([0-9a-f]{32})\.json$")
UID = re.compile(r"^[a-zA-Z0-9_.@-]{1,90}$")
FOLDER = re.compile(r"^[A-Za-z0-9_-]{3,48}$")
HEX = re.compile(r"^[0-9a-f]{32}$")
MAX_RESPONSE = 256 * 1024
MAX_OPERATION = 4096
PROPFIND = (b'<?xml version="1.0"?>'
            b'<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">'
            b'<d:prop><d:resourcetype/><d:getetag/><d:getcontentlength/>'
            b'<oc:fileid/></d:prop></d:propfind>')


class PilotError(Exception):
    pass


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def safe_child(root, *parts):
    if not FOLDER.fullmatch(root) or not all(
            (part in ("inbox", "a", "b", "state", "current.json")
             or FILENAME.fullmatch(part)) for part in parts):
        raise PilotError("Ungültiger Pilot-Pfad")
    return "/".join((root,) + parts)


def file_url(client, uid, relpath):
    if not UID.fullmatch(uid):
        raise PilotError("Unzulässige Nextcloud-Benutzerkennung")
    return (client.base + "/remote.php/dav/files/" +
            urllib.parse.quote(uid, safe="") + "/" +
            "/".join(urllib.parse.quote(p, safe="") for p in relpath.split("/")))


def request(client, url, method="GET", body=None, extra=None):
    if not url.startswith(client.base + "/remote.php/dav/files/"):
        raise PilotError("Anfrage außerhalb WebDAV-Bereich")
    headers = {
        "Authorization": client.auth,
        "User-Agent": "Korbiva-Standalone-Pilot/1",
        "Accept": "application/xml, application/json;q=0.8, */*;q=0.1",
    }
    if extra:
        headers.update(extra)
    if body is not None and len(body) > MAX_RESPONSE:
        raise PilotError("Zu großer WebDAV-Request")
    if body is not None and method in ("PUT", "PROPFIND"):
        headers["Content-Type"] = ("application/xml; charset=utf-8"
                                   if method == "PROPFIND" else "application/json")
    req = urllib.request.Request(url, method=method, headers=headers, data=body)
    try:
        with client.opener.open(req, timeout=15) as resp:
            payload = resp.read(MAX_RESPONSE + 1)
            if len(payload) > MAX_RESPONSE:
                raise PilotError("WebDAV-Antwort zu groß")
            return resp.status, payload, dict(resp.headers.items())
    except urllib.error.HTTPError as exc:
        # Deliberately do not read/print potentially sensitive response bodies.
        return exc.code, b"", {}
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise PilotError("Verbindungsfehler bei " + method) from exc


def logged_in_uid(client, label):
    status, payload, _ = client.request("ocs/v2.php/cloud/user?format=json")
    data = unwrap(payload)
    if status != 200 or not isinstance(data, dict):
        raise PilotError(label + ": Nextcloud-Anmeldung HTTP " + str(status))
    uid = data.get("id")
    if not isinstance(uid, str) or not UID.fullmatch(uid):
        raise PilotError(label + ": ungültige Nextcloud-Benutzerkennung")
    return uid


class Dav:
    def __init__(self, client, uid, root):
        if not FOLDER.fullmatch(root):
            raise PilotError("Pilotordner: 3–48 Zeichen, A-Z a-z 0-9 _ -")
        self.client, self.uid, self.root = client, uid, root

    def url(self, *parts):
        return file_url(self.client, self.uid, safe_child(self.root, *parts))

    def get(self, *parts):
        return request(self.client, self.url(*parts))

    def stat(self, *parts):
        status, body, _ = request(self.client, self.url(*parts),
                                  "PROPFIND", PROPFIND, {"Depth": "0"})
        if status != 207:
            raise PilotError("PROPFIND " + "/".join(parts) +
                             " HTTP " + str(status))
        entries = parse_propfind(body)
        if len(entries) != 1:
            raise PilotError("PROPFIND unerwartete Antwort")
        return entries[0]

    def list_files(self, device):
        status, body, _ = request(self.client, self.url("inbox", device),
                                  "PROPFIND", PROPFIND, {"Depth": "1"})
        if status != 207:
            raise PilotError("inbox/" + device + " nicht lesbar HTTP " + str(status))
        entries = parse_propfind(body)
        files = []
        for entry in entries:
            if entry["folder"]:
                continue
            path = urllib.parse.urlsplit(entry["href"]).path
            name = urllib.parse.unquote(path.rstrip("/").rsplit("/", 1)[-1])
            if not FILENAME.fullmatch(name):
                raise PilotError("Unbekannte Datei in inbox/" + device +
                                 " (keine fremden Dateien löschen)")
            if entry["size"] is None or entry["size"] > MAX_OPERATION:
                raise PilotError("Testauftrag zu groß oder Größe unbekannt")
            files.append(name)
        if len(files) > 100:
            raise PilotError("Über 100 offene Testaufträge – Sicherheitsabbruch")
        if len(files) != len(set(files)):
            raise PilotError("Doppelte PROPFIND-Einträge")
        return sorted(files)

    def create_command(self, device, filename, data):
        if device not in ("a", "b") or not FILENAME.fullmatch(filename):
            raise PilotError("Ungültiger Auftragsname")
        if len(data) > MAX_OPERATION:
            raise PilotError("Auftrag zu groß")
        status, _, _ = request(self.client, self.url("inbox", device, filename),
                                "PUT", data, {"If-None-Match": "*"})
        if status != 201:
            raise PilotError("WebDAV muss Datei erstmalig anlegen: HTTP " + str(status))
        return status

    def publish(self, raw):
        status, _, _ = request(self.client, self.url("state", "current.json"),
                                "PUT", raw)
        if status not in (200, 201, 204):
            raise PilotError("Snapshot-Publikation fehlgeschlagen HTTP " + str(status))
        code, received, _ = self.get("state", "current.json")
        if code != 200 or received != raw:
            raise PilotError("Snapshot nicht identisch zurückgelesen – keine Bereinigung")

    def cleanup(self, device, filename, expected):
        # Re-read and verify full payload before conditional delete.
        url = self.url("inbox", device, filename)
        status, content, head = request(self.client, url)
        if status == 404:
            return True
        if status != 200 or content != expected:
            raise PilotError("Auftragsdatei wurde verändert; DELETE untersagt")
        etag = next((v for k, v in head.items() if k.lower() == "etag"), None)
        if not etag or not (etag.startswith('"') and etag.endswith('"')):
            print("WARN  Kein nutzbarer ETag – Auftrag bleibt zur Sicherheit liegen")
            return False
        status, _, _ = request(self.client, url, "DELETE", extra={"If-Match": etag})
        if status not in (200, 204):
            print("WARN  DELETE nicht bestätigt (HTTP " + str(status) +
                  "); Auftrag bleibt/retry später")
            return False
        return True


def parse_propfind(data):
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise PilotError("PROPFIND-XML ungültig") from exc
    if root.tag != "{DAV:}multistatus":
        raise PilotError("PROPFIND liefert kein DAV multistatus")
    found = []
    for elem in root.findall("d:response", NS):
        href = elem.findtext("d:href", default="", namespaces=NS)
        props = {}
        for section in elem.findall("d:propstat", NS):
            code = section.findtext("d:status", default="", namespaces=NS)
            if " 200 " not in code:
                continue
            p = section.find("d:prop", NS)
            if p is not None:
                for child in p:
                    props[child.tag] = child
        def prop_text(tag):
            x = props.get(tag)
            return x.text.strip() if x is not None and x.text else None
        resource = props.get("{DAV:}resourcetype")
        folder = (resource is not None and
                  resource.find("{DAV:}collection") is not None)
        sz = prop_text("{DAV:}getcontentlength")
        if sz is not None and not sz.isdigit():
            raise PilotError("Ungültige Dateigröße")
        found.append({
            "href": href, "folder": folder,
            "fileid": prop_text("{http://owncloud.org/ns}fileid"),
            "size": int(sz) if sz is not None else None,
        })
    return found


def verify_folders(owner, guest):
    """Read-only; all known paths must already exist. No MKCOL."""
    paths = [(), ("inbox",), ("inbox", "a"), ("inbox", "b"),
             ("state",)]
    for parts in paths:
        one, two = owner.stat(*parts), guest.stat(*parts)
        if not one["folder"] or not two["folder"]:
            raise PilotError("Es wird ein Nextcloud-Ordner erwartet: " +
                             "/".join(parts))
        if not one["fileid"] or one["fileid"] != two["fileid"]:
            raise PilotError("Beide Konten sehen unterschiedliche Ordner: " +
                             "/".join(parts))
    print("OK   Beide Konten sehen denselben Pilotordner und Unterordner")


def valid_command(device, filename, data):
    if not isinstance(data, bytes) or len(data) > MAX_OPERATION:
        raise PilotError("Auftragsgröße ungültig")
    try:
        obj = json.loads(data)
    except (ValueError, UnicodeDecodeError) as exc:
        raise PilotError("Auftrag enthält kein gültiges JSON") from exc
    m = FILENAME.fullmatch(filename)
    if not m or not isinstance(obj, dict) or set(obj) != {
            "schema", "device", "seq", "op_id", "type", "item_id", "name"}:
        raise PilotError("Auftragsformat nicht zulässig")
    if (type(obj["schema"]) is not int or obj["schema"] != 1 or
            obj["device"] != device or type(obj["seq"]) is not int or
            obj["seq"] != int(m[1])):
        raise PilotError("Auftragskopf widerspricht Dateipfad")
    if not 1 <= obj["seq"] <= 999_999_999_999:
        raise PilotError("Sequenznummer ungültig")
    if (not isinstance(obj["op_id"], str) or obj["op_id"] != m[2] or
            not isinstance(obj["item_id"], str) or
            not HEX.fullmatch(obj["item_id"])):
        raise PilotError("Auftrags-ID oder Artikel-ID ungültig")
    if obj["type"] != "add" or not isinstance(obj["name"], str) or not (
            1 <= len(obj["name"].strip()) <= 80):
        raise PilotError("Dieser Pilot unterstützt nur 'add' mit Artikelnamen")
    if any(ord(x) < 32 for x in obj["name"]):
        raise PilotError("Artikel enthält Steuerzeichen")
    return obj


def new_command(device, seq, item_name):
    op_id = uuid.uuid4().hex
    obj = {
        "schema": 1, "device": device, "seq": seq,
        "op_id": op_id, "type": "add",
        "item_id": uuid.uuid4().hex, "name": item_name
    }
    filename = f"{seq:012d}_{op_id}.json"
    data = canonical(obj)
    valid_command(device, filename, data)
    return filename, data


def open_db(path):
    rawpath = Path(path).expanduser()
    if rawpath.is_symlink():
        raise PilotError("SQLite-Datenbank darf kein symbolischer Link sein")
    path = rawpath.resolve()
    if path.suffix != ".sqlite3":
        raise PilotError("SQLite-Datei muss auf .sqlite3 enden")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    existing = path.exists()
    db = sqlite3.connect(str(path), timeout=5, isolation_level=None)
    app_id, = db.execute("PRAGMA application_id").fetchone()
    if existing and app_id != 1263684182:
        db.close()
        raise PilotError("Vorhandene SQLite-Datei ist keine Korbiva-Pilotdatenbank")
    if not existing:
        db.execute("PRAGMA application_id=1263684182")
        db.execute("PRAGMA user_version=1")
    db.execute("PRAGMA busy_timeout=5000")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
      CREATE TABLE IF NOT EXISTS items (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, checked INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS commands (
        device TEXT NOT NULL, seq INTEGER NOT NULL, op_id TEXT NOT NULL UNIQUE,
        sha256 TEXT NOT NULL, version INTEGER NOT NULL UNIQUE,
        PRIMARY KEY(device, seq));
      CREATE TABLE IF NOT EXISTS cursors (
        device TEXT PRIMARY KEY, seq INTEGER NOT NULL);
      INSERT OR IGNORE INTO cursors (device,seq) VALUES ('a',0),('b',0);
    """)
    return db


def verify_remote_snapshot(owner, db):
    """Prevent stale/newly created local DB from overwriting newer cloud state."""
    status, data, _ = owner.get("state", "current.json")
    if status == 404:
        return
    if status != 200 or len(data) > MAX_RESPONSE:
        raise PilotError("Bestätigter Cloud-Datenstand nicht prüfbar: HTTP " +
                         str(status))
    try:
        remote = json.loads(data)
    except (ValueError, UnicodeDecodeError) as exc:
        raise PilotError("Cloud-Snapshot ungültig, kein Überschreiben") from exc
    if not isinstance(remote, dict) or remote.get("schema") != 1:
        raise PilotError("Unbekanntes Cloud-Schema, kein Überschreiben")
    rver = remote.get("version")
    if type(rver) is not int or rver < 0:
        raise PilotError("Cloud-Version unbekannt, kein Überschreiben")
    local = json.loads(database_snapshot(db))
    if rver > local["version"]:
        raise PilotError("Cloud hat neueren Stand als lokale SQLite-DB; "
                         "kein Überschreiben, Datenbank zuerst wiederherstellen")
    if rver == local["version"] and remote != local:
        raise PilotError("Gleiche Version mit abweichendem Inhalt – "
                         "Snapshot-Konflikt; kein Überschreiben")


def database_snapshot(db):
    ack = dict(db.execute("SELECT device,seq FROM cursors"))
    version, = db.execute("SELECT COALESCE(MAX(version),0) FROM commands").fetchone()
    rows = db.execute("SELECT id,name,checked FROM items ORDER BY id").fetchall()
    return canonical({
        "schema": 1, "version": version, "ack": ack,
        "items": [{"id": rid, "name": name, "checked": bool(checked)}
                  for rid, name, checked in rows]
    })


def apply(db, device, filename, raw):
    obj = valid_command(device, filename, raw)
    digest = hashlib.sha256(raw).hexdigest()
    db.execute("BEGIN IMMEDIATE")
    try:
        cursor, = db.execute(
            "SELECT seq FROM cursors WHERE device=?", (device,)).fetchone()
        existing = db.execute(
            "SELECT op_id,sha256 FROM commands WHERE device=? AND seq=?",
            (device, obj["seq"])).fetchone()
        if existing:
            if existing != (obj["op_id"], digest):
                raise PilotError("Widersprüchlicher Replay unter derselben Sequenz")
            db.execute("COMMIT")
            return "DUPLICATE"
        if obj["seq"] != cursor + 1:
            db.execute("ROLLBACK")
            return "GAP"
        version, = db.execute(
            "SELECT COALESCE(MAX(version),0)+1 FROM commands").fetchone()
        db.execute("INSERT INTO items(id,name) VALUES (?,?)",
                   (obj["item_id"], obj["name"].strip()))
        db.execute(
            "INSERT INTO commands(device,seq,op_id,sha256,version) "
            "VALUES (?,?,?,?,?)",
            (device, obj["seq"], obj["op_id"], digest, version))
        db.execute("UPDATE cursors SET seq=? WHERE device=?",
                   (obj["seq"], device))
        db.execute("COMMIT")
        return "APPLIED"
    except (sqlite3.Error, PilotError):
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


@contextlib.contextmanager
def single_writer(path):
    """One worker per host; never expose SQLite in Nextcloud Files."""
    lockpath = str(Path(path).expanduser().resolve()) + ".process-lock"
    Path(lockpath).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(lockpath, "a+b") as fd:
        try:
            fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PilotError("Ein anderer Pilot-Worker verwendet diese Datenbank") from exc
        try:
            yield
        finally:
            fcntl.flock(fd.fileno(), fcntl.LOCK_UN)


def process_inbox(owner, dbpath, fail_after_commit=False):
    """Single writer. Publish verified snapshot BEFORE deleting any inbox file."""
    with single_writer(dbpath):
        db = open_db(dbpath)
        try:
            verify_remote_snapshot(owner, db)
            pending = []
            for device in ("a", "b"):
                for filename in owner.list_files(device):
                    code, raw, _ = owner.get("inbox", device, filename)
                    if code != 200:
                        raise PilotError("Auftrag kann nicht gelesen werden HTTP " + str(code))
                    if len(raw) > MAX_OPERATION:
                        raise PilotError("Auftrag ist zu groß")
                    valid_command(device, filename, raw)
                    pending.append((device, filename, raw))
            # For each device, process only contiguous sequences.
            pending.sort(key=lambda x: (int(FILENAME.fullmatch(x[1])[1]), x[0]))
            counts = {"APPLIED": 0, "DUPLICATE": 0, "GAP": 0}
            for device, filename, raw in pending:
                result = apply(db, device, filename, raw)
                counts[result] += 1
            print("SQLite: neu", counts["APPLIED"], "| bekannt",
                  counts["DUPLICATE"], "| Lücken", counts["GAP"])
            if fail_after_commit:
                # Controlled failure injection; leaves files unchanged on Nextcloud.
                raise PilotError("SIMULIERTER ABBRUCH nach SQLite-COMMIT, "
                                 "vor Snapshot-Publikation (erwartet)")
            raw_snapshot = database_snapshot(db)
            owner.publish(raw_snapshot)
            print("Snapshot veröffentlicht, Version",
                  json.loads(raw_snapshot)["version"],
                  "| Größe", len(raw_snapshot), "Byte")
            clean = 0
            for device, filename, raw in pending:
                # Do not remove a gap entry that was not committed.
                record = json.loads(raw)
                seq, = db.execute(
                    "SELECT seq FROM cursors WHERE device=?",
                    (device,)).fetchone()
                if record["seq"] <= seq:
                    if owner.cleanup(device, filename, raw):
                        clean += 1
            print("Bestätigte Auftragsdateien bereinigt:", clean)
            return counts
        finally:
            db.close()


def prepare(base, owner_name, other_name, folder):
    print("Nextcloud-Konten: Passwort verdeckt eingeben; keine Geheimnisse in Git")
    opw = getpass.getpass("App-Passwort Besitzerkonto: ")
    owner_client = Client(base, owner_name, opw)
    del opw
    gpw = getpass.getpass("App-Passwort zweites Konto: ")
    other_client = Client(base, other_name, gpw)
    del gpw
    ouid = logged_in_uid(owner_client, "Besitzer")
    guid = logged_in_uid(other_client, "Zweites Konto")
    if ouid == guid:
        raise PilotError("Zwei unterschiedliche Nextcloud-Konten erforderlich")
    owner = Dav(owner_client, ouid, folder)
    guest = Dav(other_client, guid, folder)
    verify_folders(owner, guest)
    return owner, guest


def demo(owner, guest, dbpath):
    dbpath = Path(dbpath).expanduser()
    if dbpath.exists():
        raise PilotError("Lokale Pilot-DB existiert bereits. Keine Daten überschreiben; "
                         "nutze '--once' zur Wiederaufnahme.")
    if owner.list_files("a") or owner.list_files("b"):
        raise PilotError("Inbox nicht leer – Test kann vorhandene Daten nicht übernehmen")
    code, _, _ = owner.get("state", "current.json")
    if code != 404:
        raise PilotError("Snapshot existiert oder ist nicht erreichbar (HTTP " +
                         str(code) + "); kein Überschreiben")
    print("VORPRÜFUNG OK: Pilotordner leer, keine Pilot-Datenbank vorhanden")
    print("Es werden zwei isolierte Einkaufsartikel in die neue Pilot-DB geschrieben,")
    print("ein Abbruch simuliert, anschließend der Snapshot in Nextcloud veröffentlicht")
    print("und die zwei eigenen Inbox-Dateien gezielt entfernt.")
    if input("Für den isolierten Pilotversuch exakt JA eingeben: ").strip() != "JA":
        print("Abgebrochen ohne Schreibzugriff")
        return
    a_name, a_raw = new_command("a", 1, "Pilot-Milch")
    b_name, b_raw = new_command("b", 1, "Pilot-Brot")
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        fa = executor.submit(owner.create_command, "a", a_name, a_raw)
        fb = executor.submit(guest.create_command, "b", b_name, b_raw)
        ea = eb = None
        try:
            fa.result(timeout=30)
        except Exception as exc:
            ea = str(exc)
        try:
            fb.result(timeout=30)
        except Exception as exc:
            eb = str(exc)
        if ea or eb:
            raise PilotError("Nicht alle Uploads bestätigt (A: " + str(ea) +
                             ", B: " + str(eb) + "). Keine automatische Bereinigung")
    print("PASS  Zwei verschiedene Geräte-Dateien parallel angelegt (HTTP 201)")
    try:
        process_inbox(owner, dbpath, fail_after_commit=True)
    except PilotError as exc:
        if "SIMULIERTER ABBRUCH" not in str(exc):
            raise
        print("OK    Kontrollierter Abbruch nach SQL-COMMIT")
    process_inbox(owner, dbpath)
    oc, snapshot_a, _ = owner.get("state", "current.json")
    gc, snapshot_b, _ = guest.get("state", "current.json")
    if oc != 200 or gc != 200 or snapshot_a != snapshot_b:
        raise PilotError("Konten sehen keinen identischen bestätigten Datenstand")
    state = json.loads(snapshot_a)
    if (state.get("version") != 2 or state.get("ack") != {"a": 1, "b": 1}
            or sorted(x["name"] for x in state["items"]) !=
            ["Pilot-Brot", "Pilot-Milch"]):
        raise PilotError("Unerwarteter Endzustand nach Wiederanlauf")
    print("PASS  Beide Konten sehen denselben SQLite-basierten Snapshot: 2 Artikel")
    # Replay intentionally reuses exactly the same device, seq, op_id and payload.
    owner.create_command("a", a_name, a_raw)
    print("Replay: identischen Auftrag erneut eingereicht")
    counts = process_inbox(owner, dbpath)
    if counts["APPLIED"] or counts["DUPLICATE"] != 1:
        raise PilotError("Replay nicht als bekannt erkannt")
    sc, newest, _ = guest.get("state", "current.json")
    if sc != 200 or json.loads(newest)["version"] != 2:
        raise PilotError("Replay hat Datenstand verändert oder Publikation versagt")
    print("PASS  Doppelter Upload erkannt, keine doppelte Bestellung/Zeile")
    print("ERFOLG: Separate SQLite-DB außerhalb Nextcloud; keine Tables-Änderungen")
    print("SQLite-Datei:", dbpath.resolve())


def main():
    parser = argparse.ArgumentParser(
        description="Isolierter Korbiva-Pilot, zwei Konten und zentraler SQLite-Worker")
    parser.add_argument("mode", choices=("check", "demo", "once"))
    parser.add_argument("--url", help="Nextcloud-Basisadresse (HTTPS)")
    parser.add_argument("--owner", default="Thomas")
    parser.add_argument("--other", default="Test-User")
    parser.add_argument("--folder", default="Korbiva-Pilot")
    parser.add_argument("--db", default="~/Korbiva-PilotData/pilot.sqlite3")
    args = parser.parse_args()
    os.umask(0o077)  # SQLite, WAL and lock files remain private to this OS user.
    if not UID.fullmatch(args.owner) or not UID.fullmatch(args.other):
        raise PilotError("Ungültige Benutzernamen")
    base = normalize_url(args.url or input("Nextcloud-HTTPS-Adresse: "))
    owner, guest = prepare(base, args.owner, args.other, args.folder)
    if args.mode == "check":
        print("NUR LESEN: keine Schreib-, Lock- oder Löschaktionen")
        for who, dav in (("Thomas", owner), ("Test-User", guest)):
            print(who + ": offene Inbox-Dateien a=" +
                  str(len(dav.list_files("a"))) +
                  ", b=" + str(len(dav.list_files("b"))))
        return 0
    if args.mode == "demo":
        demo(owner, guest, args.db)
    else:
        # Once is a repair/resume mode for data already submitted. It will
        # publish current data and remove only confirmed processed pilot files.
        if input("Eigene Pilot-Eingaben in SQLite übernehmen? JA: ").strip() != "JA":
            print("Abgebrochen")
            return 0
        process_inbox(owner, args.db)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (PilotError, ValueError, sqlite3.Error) as exc:
        print("ABBRUCH:", str(exc), file=sys.stderr)
        sys.exit(2)
