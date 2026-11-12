#!/usr/bin/env python3
"""Isolated native WebDAV LOCK test on a user-created shared probe file.

Requires tools/nextcloud_api_check.py in same directory. Standard library only.
Never uses X-User-Lock: the aim is to test token-owned exclusive WebDAV locks.
No Tables requests or modifications.
"""
import argparse
import getpass
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
import nextcloud_api_check as core

DAV = "{DAV:}"
OC = "{http://owncloud.org/ns}"
NC = "{http://nextcloud.org/ns}"
MARKER = "KORBIVA_LOCK_PROBE_V1"
MAX_RESPONSE = 256 * 1024
LOCK_XML = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:lockinfo xmlns:d="DAV:">'
    '<d:lockscope><d:exclusive/></d:lockscope>'
    '<d:locktype><d:write/></d:locktype>'
    '<d:owner><d:href>Korbiva-Probe</d:href></d:owner>'
    '</d:lockinfo>'
).encode("utf-8")
PROPFIND_XML = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns" '
    'xmlns:nc="http://nextcloud.org/ns">'
    '<d:prop><oc:fileid/><d:resourcetype/><d:getetag/>'
    '<nc:lock/><nc:lock-owner-type/></d:prop></d:propfind>'
).encode("utf-8")


@dataclass
class Result:
    status: int
    headers: dict
    body: bytes


def safe_relative_path(value):
    value = value.strip().strip("/")
    if not value or len(value) > 250 or "\\" in value or "?" in value or "#" in value:
        raise ValueError("Ungültiger relativer Dateipfad")
    parts = value.split("/")
    if any(x in ("", ".", "..") or any(ord(c) < 32 for c in x) for x in parts):
        raise ValueError("Unsicherer relativer Dateipfad")
    return "/".join(urllib.parse.quote(part, safe="") for part in parts)


def request(client, method, url, body=None, headers=None):
    if not url.startswith(client.base + "/remote.php/dav/files/"):
        raise ValueError("Nur WebDAV-Dateien dieses Nextcloud-Servers erlaubt")
    h = {"Authorization": client.auth, "User-Agent": "Korbiva-DAV-Lock-Probe/1.0"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with client.opener.open(req, timeout=15) as resp:
            data = resp.read(MAX_RESPONSE + 1)
            if len(data) > MAX_RESPONSE:
                return Result(0, {}, b"")
            return Result(resp.status, dict(resp.headers.items()), data)
    except urllib.error.HTTPError as exc:
        # Error body may contain the lock token; never log or display it.
        return Result(exc.code, {}, b"")
    except (urllib.error.URLError, TimeoutError, OSError):
        return Result(0, {}, b"")


def current_uid(client):
    status, payload, _ = client.request("ocs/v2.php/cloud/user?format=json")
    data = core.unwrap(payload)
    uid = data.get("id") if isinstance(data, dict) else None
    if status != 200 or not isinstance(uid, str) or not uid or "/" in uid:
        raise RuntimeError("Nextcloud-Benutzer-ID nicht abrufbar: HTTP " + str(status))
    return uid


def dav_url(client, uid, relative):
    return (client.base + "/remote.php/dav/files/" +
            urllib.parse.quote(uid, safe="") + "/" + safe_relative_path(relative))


def props(client, url):
    res = request(client, "PROPFIND", url, PROPFIND_XML, {
        "Depth": "0", "Content-Type": "application/xml; charset=utf-8"
    })
    if res.status != 207:
        raise RuntimeError("PROPFIND auf Testdatei: HTTP " + str(res.status))
    try:
        root = ET.fromstring(res.body)
    except ET.ParseError as exc:
        raise RuntimeError("PROPFIND lieferte ungültiges XML") from exc
    valid = {}
    for stat in root.iter(DAV + "propstat"):
        status_elem = stat.find(DAV + "status")
        status = (status_elem.text or "").split() if status_elem is not None else []
        if len(status) < 2 or status[1] != "200":
            continue
        prop = stat.find(DAV + "prop")
        if prop is not None:
            valid.update({e.tag: e for e in prop})
    id_elem = valid.get(OC + "fileid")
    fid = (id_elem.text or "").strip() if id_elem is not None else ""
    if not fid.isdecimal() or int(fid) <= 0:
        raise RuntimeError("Server meldet keine eindeutige Datei-ID")
    resource = valid.get(DAV + "resourcetype")
    if resource is None or resource.find(DAV + "collection") is not None:
        raise RuntimeError("Testziel muss eine Datei sein (kein Ordner)")
    lock_elem = valid.get(NC + "lock")
    locked = (lock_elem.text or "").strip().lower() in ("1", "true") if lock_elem is not None else None
    return int(fid), locked


def get_probe(client, url):
    res = request(client, "GET", url)
    if res.status != 200 or res.body.strip() != MARKER.encode():
        raise RuntimeError("Datei nicht lesbar oder kein eindeutiger Korbiva-Testinhalt: HTTP " +
                           str(res.status))
    return res.body


def lock_token(res):
    for key, value in res.headers.items():
        if key.lower() == "lock-token":
            token = value.strip()
            if token.startswith("<") and token.endswith(">") and len(token) > 2:
                return token
    try:
        root = ET.fromstring(res.body)
        for tag in (".//" + DAV + "locktoken/" + DAV + "href", ".//" + NC + "lock-token"):
            href = root.find(tag)
            if href is not None and href.text:
                t = href.text.strip()
                if t and all(c not in t for c in "\r\n<>"):
                    return "<" + t + ">"
    except ET.ParseError:
        pass
    return None


def acquire(client, url):
    res = request(client, "LOCK", url, LOCK_XML, {
        "Depth": "0", "Timeout": "Second-120",
        "Content-Type": "application/xml; charset=utf-8"
    })
    return res.status, lock_token(res) if res.status in (200, 201) else None


def release(client, url, token):
    return request(client, "UNLOCK", url, headers={"Lock-Token": token}).status


def same_content_put(client, url, content):
    return request(client, "PUT", url, content, {
        "Content-Type": "text/plain; charset=utf-8"
    }).status


def run_turn(holder, other, holder_url, other_url, content, holder_label, other_label):
    """One direction: lock, deny other lock and PUT, unlock. Always attempt cleanup."""
    token = None
    extra = None
    print("\nSperrtest:", holder_label, "sperrt; " + other_label + " wird blockiert")
    try:
        status, token = acquire(holder, holder_url)
        print("  LOCK Halter: HTTP", status)
        if status not in (200, 201) or not token:
            if status in (200, 201):
                print("  WARNUNG: LOCK angenommen, aber kein Token erhalten.")
                print("  Datei ggf. manuell entsperren – automatisches UNLOCK nicht möglich.")
            return False

        denied, extra = acquire(other, other_url)
        print("  LOCK anderes Konto: HTTP", denied)
        if denied != 423:
            print("  FEHLER: Zweite exklusive Sperre nicht eindeutig durch 423 abgewiesen.")
            if denied in (200, 201) and not extra:
                print("  WARNUNG: Zweite Sperre möglicherweise aktiv, ohne auslesbaren Token.")
                print("  Dateisperren vor weiterer Nutzung in Nextcloud manuell prüfen.")
            return False

        write = same_content_put(other, other_url, content)
        print("  PUT anderes Konto ohne Token: HTTP", write)
        if write != 423:
            print("  FEHLER: Schreibzugriff nicht eindeutig durch 423 abgewiesen.")
            return False

        print("  OK   Zweite Sperre und Schreibzugriff wurden blockiert")
        return True
    finally:
        # An unexpected successful second LOCK may have created another lock.
        if extra:
            code = release(other, other_url, extra)
            print("  Aufräumen zweites Konto: HTTP", code)
        if token:
            code = release(holder, holder_url, token)
            print("  UNLOCK Halter: HTTP", code)
            if code not in (200, 204):
                print("  WARNUNG: Sperre möglicherweise nicht entfernt.")
                raise RuntimeError("UNLOCK nicht bestätigt. Weitere Tests gestoppt.")


def main():
    parser = argparse.ArgumentParser(
        description="Native WebDAV LOCK two-user test on one dedicated shared probe file")
    parser.add_argument("--execute", action="store_true",
                        help="Nur mit zusätzlicher JA-Bestätigung werden LOCK/PUT/UNLOCK ausgeführt")
    args = parser.parse_args()

    print("KORBIVA – WEB-DAV-SPERRTEST (nur separate freigegebene Testdatei)")
    base = core.normalize_url(input("Nextcloud-HTTPS-Adresse: "))
    name_a = input("Erstes Konto (Dateibesitzer, Thomas): ").strip()
    password_a = getpass.getpass("App-Passwort erstes Konto: ")
    name_b = input("Zweites Konto (Test-User): ").strip()
    password_b = getpass.getpass("App-Passwort zweites Konto: ")
    if not name_a or not name_b or name_a == name_b or not password_a or not password_b:
        raise ValueError("Zwei unterschiedliche Konten/App-Passwörter benötigt")
    a = core.Client(base, name_a, password_a)
    b = core.Client(base, name_b, password_b)
    del password_a, password_b
    uid_a, uid_b = current_uid(a), current_uid(b)
    if uid_a == uid_b:
        raise RuntimeError("Beide Anmeldungen führen zum selben Nextcloud-Konto")

    default_file = "korbiva-lock-probe.txt"
    path_a = input("Relativer Testdateipfad bei Thomas [" + default_file + "]: ").strip() or default_file
    path_b = input("Relativer Testdateipfad bei Test-User [" + default_file + "]: ").strip() or default_file
    url_a, url_b = dav_url(a, uid_a, path_a), dav_url(b, uid_b, path_b)
    id_a, lock_a = props(a, url_a)
    id_b, lock_b = props(b, url_b)
    if id_a != id_b:
        raise RuntimeError("ACHTUNG: Verschiedene Datei-IDs! Es ist NICHT dieselbe Freigabe.")
    if lock_a is True or lock_b is True:
        raise RuntimeError("Datei ist schon gesperrt – erst bestehende Sperre klären.")
    payload_a, payload_b = get_probe(a, url_a), get_probe(b, url_b)
    if payload_a != payload_b:
        raise RuntimeError("Dateiinhalte der beiden Konten stimmen nicht überein")
    print("OK   Beide Konten sehen dieselbe unverwechselbare Testdatei (ID " + str(id_a) + ")")
    if not args.execute:
        print("NUR LESETEST: keine Datei verändert und keine Sperre angelegt.")
        print("Für den Sperrtest mit --execute erneut starten.")
        return 0
    print("Nur die Testdatei wird mit unverändertem Inhalt geschrieben und gesperrt.")
    if input("Für genau diese Datei exakt JA eingeben: ").strip() != "JA":
        print("Abbruch ohne Änderungen")
        return 0

    # Distinguish actual lock enforcement from plain lack of write permissions.
    s_a = same_content_put(a, url_a, payload_a)
    s_b = same_content_put(b, url_b, payload_b)
    print("Schreibrechte OHNE Sperre: Thomas HTTP", s_a, ", Test-User HTTP", s_b)
    if s_a not in (200, 201, 204) or s_b not in (200, 201, 204):
        raise RuntimeError("Nicht beide Konten können ohne Sperre schreiben. Kein aussagekräftiger Sperrtest.")
    # Ensure the harmless same-content PUT did not substitute a different file.
    if props(a, url_a)[0] != id_a or props(b, url_b)[0] != id_a:
        raise RuntimeError("Datei-ID nach PUT geändert – Test abgebrochen")
    get_probe(a, url_a)
    get_probe(b, url_b)

    ok_ab = run_turn(a, b, url_a, url_b, payload_a, "Thomas", "Test-User")
    if not ok_ab:
        print("\nERGEBNIS: FAIL / NICHT NACHGEWIESEN. Keine Freigabe für Korbiva-Schreibsperre.")
        return 1
    ok_ba = run_turn(b, a, url_b, url_a, payload_b, "Test-User", "Thomas")
    if not ok_ba:
        print("\nERGEBNIS: FAIL / NICHT NACHGEWIESEN. Keine Freigabe für Korbiva-Schreibsperre.")
        return 1
    print("\nOK   Gegenseitige exklusive LOCK/PUT-Sperrung in beiden Richtungen bestätigt.")
    print("     Tokenfreigabe (UNLOCK) für beide Prüfungen bestätigt.")
    print("     Noch offen: Ablauf/Crash-Recovery, 2 gleichzeitige Requests und Tables-Journal.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError) as exc:
        print("ABBRUCH:", exc)
        sys.exit(2)
