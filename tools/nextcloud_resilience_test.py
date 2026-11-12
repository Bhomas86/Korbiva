#!/usr/bin/env python3
"""Korbiva resilience suite: native WebDAV lock + isolated Tables ID 3 journal.

Requires nextcloud_webdav_lock_test.py and nextcloud_api_check.py in this folder.
Uses only the dedicated shared probe file and the empty shared table ID 3.
No production tables/files are modified. Python standard library only.
"""
import argparse
import concurrent.futures
import getpass
import json
import multiprocessing
import re
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
import xml.etree.ElementTree as ET

import nextcloud_webdav_lock_test as dav

TABLE_ID = 3
FIELD = "korbiva_probe_value"
PREFIX = "KORBIVA_RESILIENCE_"
TABLE_PATHS = {
    ("GET", "tables"), ("GET", "tables/3/columns"),
    ("GET", "tables/3/rows?limit=100&offset=0"),
    ("POST", "tables/3/rows"),
}
HTTP_OK = (200, 201, 204)
TIMEOUT_MAX = 300


def safe_table_request(client, method, suffix, payload=None):
    """Only TABLE_ID=3 and individual rows verified by this test, never others."""
    if (method, suffix) not in TABLE_PATHS:
        if not (re.fullmatch(r"rows/[1-9][0-9]*", suffix)
                and method in ("GET", "PUT", "DELETE")):
            raise RuntimeError("Unerlaubter Tables-Endpunkt")
    if method in ("POST", "PUT") and not isinstance(payload, dict):
        raise RuntimeError("Schreibbody fehlt")
    headers = {"Authorization": client.auth, "OCS-APIRequest": "true",
               "Accept": "application/json", "User-Agent": "Korbiva-Resilience/1"}
    raw = None
    if payload is not None:
        raw = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    url = client.base + "/" + client.tables_prefix + "/" + suffix
    req = urllib.request.Request(url, data=raw, method=method, headers=headers)
    try:
        with client.opener.open(req, timeout=15) as response:
            data = response.read(262145)
            if len(data) > 262144:
                return 0, None
            try:
                return response.status, json.loads(data) if data else None
            except ValueError:
                return response.status, None
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None


def connect_tables(client):
    for prefix in ("apps/tables/api/1", "index.php/apps/tables/api/1"):
        client.tables_prefix = prefix
        status, data = safe_table_request(client, "GET", "tables")
        if status == 404:
            continue
        if status != 200 or not isinstance(data, list):
            raise RuntimeError("Tabellenliste HTTP " + str(status))
        if not any(isinstance(row, dict) and row.get("id") == 3 for row in data):
            raise RuntimeError("Tabelle 3 ist nicht für dieses Konto sichtbar")
        return
    raise RuntimeError("Tables-v1-API nicht erreichbar")


def column_id(client):
    status, cols = safe_table_request(client, "GET", "tables/3/columns")
    if status != 200 or not isinstance(cols, list) or len(cols) != 1:
        raise RuntimeError("Tabelle 3 braucht exakt eine vorhandene Testspalte; HTTP " +
                           str(status))
    col = cols[0]
    if not (isinstance(col, dict) and col.get("tableId") == 3
            and col.get("technicalName") == FIELD
            and col.get("type") == "text" and type(col.get("id")) is int):
        raise RuntimeError("Tabelle 3 enthält nicht die erwartete Testspalte")
    return col["id"]


def cell_value(item, cid):
    if not isinstance(item, dict) or item.get("tableId") != TABLE_ID:
        return None
    for entry in item.get("data", []):
        if (isinstance(entry, dict) and entry.get("columnId") == cid):
            return entry.get("value")
    return None


def all_rows(client):
    status, data = safe_table_request(client, "GET", "tables/3/rows?limit=100&offset=0")
    if status != 200 or not isinstance(data, list) or len(data) >= 100:
        raise RuntimeError("Tabelle 3 nicht vollständig lesbar: HTTP " + str(status))
    if not all(isinstance(r, dict) and r.get("tableId") == TABLE_ID
               and type(r.get("id")) is int for r in data):
        raise RuntimeError("Unbekanntes Tabellenzeilen-Format")
    return data


def ensure_empty(client):
    if all_rows(client):
        raise RuntimeError("Tabelle 3 enthält bereits Zeilen: Sicherheitsabbruch")


def create_owned_row(client, cid, marker, lease):
    lease.verify()
    status, data = safe_table_request(client, "POST", "tables/3/rows",
                                      {"data": {str(cid): marker}})
    if status != 200 or not isinstance(data, dict) or data.get("tableId") != 3:
        raise RuntimeError("POST Testzeile nicht bestätigt: HTTP " + str(status) +
                           "; Eintrag möglicherweise trotzdem entstanden")
    row_id = data.get("id")
    if type(row_id) is not int or row_id <= 0:
        raise RuntimeError("POST lieferte keine sichere Zeilen-ID")
    return row_id


def change_owned_row(client, cid, rowid, previous, value, lease):
    lease.verify()
    status, data = safe_table_request(client, "GET", "rows/" + str(rowid))
    if status != 200 or cell_value(data, cid) != previous:
        raise RuntimeError("Nur eindeutig identifizierte Testzeilen ändern")
    lease.verify()
    status, _ = safe_table_request(client, "PUT", "rows/" + str(rowid),
                                   {"data": {str(cid): value}})
    if status != 200:
        raise RuntimeError("PUT Testzeile HTTP " + str(status))


def safe_delete_row(client, cid, item, lease, marker_prefix):
    value = cell_value(item, cid)
    rid = item["id"]
    if not isinstance(value, str) or not value.startswith(marker_prefix):
        raise RuntimeError("Fremde Testzeile – kein DELETE")
    lease.verify()
    status, current = safe_table_request(client, "GET", "rows/" + str(rid))
    if status == 404:
        return
    if status != 200 or cell_value(current, cid) != value:
        raise RuntimeError("Zeile vor dem DELETE verändert – Abbruch")
    lease.verify()
    status, _ = safe_table_request(client, "DELETE", "rows/" + str(rid))
    if status != 200:
        raise RuntimeError("DELETE HTTP " + str(status))


def lock_diagnostics(client, url, own_uid):
    """Read-only Nextcloud file lock diagnostics, never query/print lock-token."""
    body = ('<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:" xmlns:nc="http://nextcloud.org/ns">'
            '<d:prop><nc:lock/><nc:lock-owner-type/><nc:lock-owner/>'
            '<nc:lock-owner-editor/><nc:lock-time/><nc:lock-timeout/>'
            '</d:prop></d:propfind>').encode("utf-8")
    res = dav.request(client, "PROPFIND", url, body, {
        "Depth": "0", "Content-Type": "application/xml; charset=utf-8"
    })
    if res.status != 207:
        return "Sperrmetadaten nicht verfügbar (HTTP " + str(res.status) + ")"
    try:
        root = ET.fromstring(res.body)
    except ET.ParseError:
        return "Sperrmetadaten nicht lesbar"
    props = {}
    for sec in root.iter("{DAV:}propstat"):
        status = sec.find("{DAV:}status")
        if status is None or not status.text or " 200 " not in status.text:
            continue
        elem = sec.find("{DAV:}prop")
        if elem is not None:
            props.update({x.tag: (x.text or "").strip() for x in elem})
    ns = "{http://nextcloud.org/ns}"
    raw_lock = props.get(ns + "lock")
    if raw_lock is None:
        return "Sperre=unbekannt (nc:lock nicht als HTTP 200 geliefert)"
    if raw_lock.lower() in ("", "false", "0"):
        return "Sperre=nein (nc:lock leer/falsch); Typ=entfällt; kein Besitzer"
    if raw_lock.lower() not in ("true", "1"):
        return "Sperre=unbekannt (nc:lock hat unerwarteten Wert)"
    locked = "ja"
    type_ = props.get(ns + "lock-owner-type", "?")
    category = {"0": "Benutzersperre", "1": "App-/Editor-Sperre",
                "2": "Tokenbasierte WebDAV-Sperre"}.get(type_, "unbekannter Typ")
    owner = props.get(ns + "lock-owner", "")
    owner_role = ("eigenes Konto" if owner == own_uid else
                  "anderes Konto" if owner else "nicht ausgewiesen")
    editor = props.get(ns + "lock-owner-editor", "")
    editor = editor if re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", editor) else "nicht angegeben"
    timeout = props.get(ns + "lock-timeout", "?")
    timeout_note = (timeout + " Sek." if timeout.isdecimal() and timeout != "0" else
                    "unbefristet" if timeout == "0" else "unbekannt")
    # Never print lock-owner identifier, raw response or lock-token.
    return ("Sperre=" + locked + "; Typ=" + type_ + " (" + category + ")" +
            "; Besitzer=" + owner_role + "; App=" + editor +
            "; Timeout=" + timeout_note)


def get_lock_timeout(client, url):
    """Use Nextcloud's actual lock-timeout property; zero means infinite."""
    body = ('<?xml version="1.0"?><d:propfind xmlns:d="DAV:" '
            'xmlns:nc="http://nextcloud.org/ns"><d:prop>'
            '<nc:lock/><nc:lock-timeout/><nc:lock-owner-type/>'
            '</d:prop></d:propfind>').encode()
    response = dav.request(client, "PROPFIND", url, body, {
        "Content-Type": "application/xml", "Depth": "0"
    })
    if response.status != 207:
        raise RuntimeError("Sperr-Metadaten nicht lesbar HTTP " + str(response.status))
    try:
        root = ET.fromstring(response.body)
    except ET.ParseError as exc:
        raise RuntimeError("Sperr-Metadaten: unlesbares XML") from exc
    value = None
    for section in root.iter("{DAV:}propstat"):
        st = section.find("{DAV:}status")
        if st is None or not st.text or " 200 " not in st.text:
            continue
        item = section.find("{DAV:}prop")
        if item is None:
            continue
        timeout = item.find("{http://nextcloud.org/ns}lock-timeout")
        if timeout is not None and timeout.text:
            raw = timeout.text.strip()
            if re.fullmatch(r"[0-9]+", raw):
                value = int(raw)
    return value


def refresh(client, url, token):
    """RFC 4918 refresh: LOCK with no body, token in If, new Timeout."""
    result = dav.request(client, "LOCK", url, None, {
        "If": "(" + token + ")", "Timeout": "Second-120"
    })
    return result.status


class Lease:
    """Fail closed on every Tables write by validating token via LOCK refresh."""

    def __init__(self, client, url, label):
        self.client, self.url, self.label = client, url, label
        self.token = None

    def __enter__(self):
        status, token = dav.acquire(self.client, self.url)
        if status not in (200, 201) or not token:
            raise RuntimeError(self.label + ": LOCK fehlgeschlagen HTTP " + str(status))
        self.token = token
        return self

    def verify(self):
        if not self.token:
            raise RuntimeError("Kein aktives Sperrtoken")
        status = refresh(self.client, self.url, self.token)
        if status not in (200, 204):
            raise RuntimeError("Fail-closed: LOCK-Refresh HTTP " + str(status))
        return True

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.token:
            token, self.token = self.token, None
            status = dav.release(self.client, self.url, token)
            if status not in (200, 204):
                raise RuntimeError("UNLOCK fehlgeschlagen HTTP " + str(status) +
                                   "; Sperre möglicherweise verblieben")
        return False


def lock_race(a, b, ua, ub, rounds):
    print("\n[1] Paralleler exklusiver Sperrerwerb: " + str(rounds) + " Runden")
    for number in range(1, rounds + 1):
        barrier = threading.Barrier(3)
        def contender(c, u):
            barrier.wait(timeout=10)
            return dav.acquire(c, u)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fa = pool.submit(contender, a, ua)
            fb = pool.submit(contender, b, ub)
            barrier.wait(timeout=10)
            try:
                ar = fa.result(timeout=25)
                br = fb.result(timeout=25)
            except (TimeoutError, threading.BrokenBarrierError) as exc:
                raise RuntimeError("Gleichzeitige LOCK-Aufrufe zeitlich nicht auswertbar") from exc
        good = ((ar[0] in (200, 201) and ar[1] and br[0] == 423) or
                (br[0] in (200, 201) and br[1] and ar[0] == 423))
        print("  Runde " + str(number) + ": LOCK Thomas HTTP " +
              str(ar[0]) + " (Token " + ("ja" if ar[1] else "nein") +
              "), Test-User HTTP " + str(br[0]) + " (Token " +
              ("ja" if br[1] else "nein") + ")")
        # Always release every granted lock before reporting. Never print tokens.
        incomplete = []
        for label, client, url, (status, token) in (
            ("Thomas", a, ua, ar), ("Test-User", b, ub, br)
        ):
            if status in (200, 201):
                if not token:
                    incomplete.append(label + ": LOCK ohne Token")
                else:
                    released = dav.release(client, url, token)
                    print("    UNLOCK " + label + ": HTTP " + str(released))
                    if released not in (200, 204):
                        incomplete.append(label + ": UNLOCK HTTP " + str(released))
        if incomplete or not good:
            # Diagnostic only. Do not retry LOCK/UNLOCK or force-unlock.
            print("    Diagnose Thomas:   " + lock_diagnostics(a, ua, dav.current_uid(a)))
            print("    Diagnose Test-User: " + lock_diagnostics(b, ub, dav.current_uid(b)))
            if incomplete:
                raise RuntimeError("Runde " + str(number) +
                                   ": Sperre nicht sicher bereinigt: " +
                                   ", ".join(incomplete) +
                                   "; keine weiteren Schreibtests durchführen")
            raise RuntimeError("Runde " + str(number) + ": Lock-Exklusivität " +
                               "NICHT bestätigt; weitere Tests gestoppt")
        # A successful UNLOCK response alone does not verify server state.
        state_a, state_b = dav.props(a, ua)[1], dav.props(b, ub)[1]
        if state_a is not False or state_b is not False:
            print("    Diagnose Thomas:   " + lock_diagnostics(a, ua, dav.current_uid(a)))
            print("    Diagnose Test-User: " + lock_diagnostics(b, ub, dav.current_uid(b)))
            raise RuntimeError("Runde " + str(number) +
                               ": Datei trotz bestätigtem UNLOCK weiterhin gesperrt")
    print("PASS  Genau ein exklusiver Inhaber, Gegenkonto HTTP 423 in allen Runden")


def refresh_test(a, b, ua, ub):
    print("\n[2] Sperre verlängern und gegen zweite Anfrage verteidigen")
    for holder, other, hurl, ourl, name in (
        (a, b, ua, ub, "Thomas"), (b, a, ub, ua, "Test-User")
    ):
        with Lease(holder, hurl, name) as lease:
            status = refresh(holder, hurl, lease.token)
            if status not in (200, 204):
                raise RuntimeError(name + ": LOCK-Refresh fehlgeschlagen HTTP " + str(status))
            competing, token = dav.acquire(other, ourl)
            if token:
                release_code = dav.release(other, ourl, token)
                if release_code not in (200, 204):
                    raise RuntimeError("Unerwarteter Zweitlock; UNLOCK fehlgeschlagen")
            if competing != 423:
                raise RuntimeError("Nach Refresh keine Exklusivität: HTTP " + str(competing))
            print("PASS ", name + ": Token-Refresh erfolgreich, zweiter LOCK 423")


def expiry_test(a, b, ua, ub, max_wait):
    print("\n[3] Sperrablauf und Wiedererwerb")
    result = dav.request(a, "LOCK", ua, dav.LOCK_XML, {
        "Depth": "0", "Timeout": "Second-5", "Content-Type": "application/xml"
    })
    token = dav.lock_token(result) if result.status in (200, 201) else None
    if not token:
        raise RuntimeError("Kurzer LOCK nicht möglich: HTTP " + str(result.status))
    acquired_other = None
    expired = False
    try:
        server_timeout = get_lock_timeout(a, ua)
        if server_timeout in (None, 0) or server_timeout > max_wait - 5:
            print("SKIP  Serverseitiger Timeout:", server_timeout,
                  "Sekunden (0=unbegrenzt). Kein sicherer Kurz-Ablauftest.")
            return "SKIP"
        # We only wait if the server itself confirms a short finite lease.
        print("      Serverseitiger Sperr-Timeout:", server_timeout, "Sekunden")
        delay = server_timeout + 2
        time.sleep(delay)
        until = time.monotonic() + 3
        while True:
            code, candidate = dav.acquire(b, ub)
            if code in (200, 201):
                acquired_other = candidate
                if not acquired_other:
                    raise RuntimeError("Wiedererwerb ohne Token – manuelle Sperrprüfung")
                expired = True
                break
            if code != 423 or time.monotonic() >= until:
                raise RuntimeError("Sperre nach Ablauf nicht freigegeben: HTTP " + str(code))
            time.sleep(0.4)
        print("PASS  Alte Sperre abgelaufen, anderer Nutzer hat neue Sperre erhalten")
        return "PASS"
    finally:
        if acquired_other:
            status = dav.release(b, ub, acquired_other)
            if status not in (200, 204):
                raise RuntimeError("UNLOCK nach Wiedererwerb fehlgeschlagen")
        if not expired:
            status = dav.release(a, ua, token)
            if status not in (200, 204):
                raise RuntimeError("Ursprünglichen Testlock nicht sicher entfernt: HTTP " +
                                   str(status))


def abandoned_owner_test(a, b, ua, ub):
    print("\n[4] Simulierter Client-Abbruch ohne UNLOCK")
    # We deliberately keep the token in a supervisor variable for safe cleanup.
    with Lease(a, ua, "Thomas") as lease:
        code, extra = dav.acquire(b, ub)
        if extra:
            dav.release(b, ub, extra)
        if code != 423:
            raise RuntimeError("Nach gedachtem Absturz anderer LOCK nicht blockiert: HTTP " +
                               str(code))
        print("PASS  Sperre bleibt ohne UNLOCK für andere Konten aktiv")
        print("      Test-Harness führt jetzt kontrolliertes UNLOCK aus")
    with Lease(b, ub, "Test-User"):
        print("PASS  Nach Aufräumen kann Gegenkonto wieder sperren")
    print("INFO  Das simuliert KEINEN echten Prozessabsturz oder einen Stromausfall")



def child_lock_then_wait(pipe, base, auth, url):
    """Isolated worker; never print the token or credentials."""
    try:
        client = dav.core.Client(base, "", "")
        client.auth = auth
        pipe.send(dav.acquire(client, url))
        pipe.close()
        while True:
            time.sleep(5)
    except BaseException:
        try:
            pipe.send((0, None))
            pipe.close()
        except BaseException:
            pass


def killed_process_test(a, b, ua, ub):
    """Real client-process termination, parent retains token strictly in memory."""
    print("\n[5] Tatsächlich beendeter Testprozess mit Sperre")
    try:
        ctx = multiprocessing.get_context("fork")
    except ValueError:
        print("SKIP  Separater Linux-Fork-Prozess hier nicht verfügbar")
        return "SKIP"
    recv, send = ctx.Pipe(duplex=False)
    child = ctx.Process(target=child_lock_then_wait,
                        args=(send, a.base, a.auth, ua), daemon=True)
    token = None
    child.start()
    send.close()
    try:
        if not recv.poll(18):
            raise RuntimeError("Unterprozess antwortet nicht; Testdatei auf Lock prüfen")
        code, token = recv.recv()
        if code not in (200, 201) or not token:
            raise RuntimeError("LOCK des Unterprozesses fehlgeschlagen: HTTP " + str(code))
        child.terminate()
        child.join(timeout=8)
        if child.is_alive():
            child.kill()
            child.join(timeout=5)
        if child.is_alive():
            raise RuntimeError("Test-Unterprozess ließ sich nicht beenden")
        print("      Sperrhalter-Prozess beendet; Testserver läuft unverändert")
        denied, extra = dav.acquire(b, ub)
        if extra:
            status = dav.release(b, ub, extra)
            if status not in (200, 204):
                raise RuntimeError("Unerwarteten Gegenlock nicht entfernt")
        if denied != 423:
            raise RuntimeError("Sperre überlebte den Prozessabbruch NICHT: HTTP " +
                               str(denied))
        print("PASS  Nach Prozessende ist die Datei weiter gesperrt (HTTP 423)")
    finally:
        if child.is_alive():
            child.terminate()
            child.join(timeout=5)
        recv.close()
        if token:
            status = dav.release(a, ua, token)
            if status not in (200, 204):
                raise RuntimeError("Überwachungsprozess konnte Sperre nicht lösen: HTTP " +
                                   str(status))
    with Lease(b, ub, "Test-User"):
        print("PASS  Mit gesichertem Token freigegeben; anderes Konto kann neu sperren")
    print("INFO  Bei einem echten App-Absturz OHNE gesicherten Token kann ein")
    print("      unbefristeter Lock bestehen bleiben; dies ist kein Recovery-Nachweis")
    return "PASS"


def classify_rows(client, cid, op):
    """Only the current operation's 0/1 journal and 0/1 item may exist."""
    items = all_rows(client)
    states = {"intent": [], "done": [], "data": []}
    expected = {op + ":J:INTENT": "intent", op + ":J:DONE": "done",
                op + ":D": "data"}
    for entry in items:
        value = cell_value(entry, cid)
        if value not in expected:
            raise RuntimeError("Fremde oder nicht zugehörige Zeile in Tabelle 3 – Abbruch")
        states[expected[value]].append(entry)
    if len(states["intent"]) + len(states["done"]) > 1 or len(states["data"]) > 1:
        raise RuntimeError("Doppelte Journal- oder Datenzeile: Konflikt entdeckt")
    return states


def advance(client, url, cid, op, cutoff=None):
    """Idempotent single-table journal; all reads and writes inside same lock."""
    with Lease(client, url, "Transaktion") as lease:
        state = classify_rows(client, cid, op)
        if not state["intent"] and not state["done"]:
            create_owned_row(client, cid, op + ":J:INTENT", lease)
        if cutoff == "after_intent":
            return "INTERRUPTED"
        state = classify_rows(client, cid, op)
        if not state["data"]:
            create_owned_row(client, cid, op + ":D", lease)
        if cutoff == "after_data":
            return "INTERRUPTED"
        state = classify_rows(client, cid, op)
        if state["intent"]:
            old = state["intent"][0]
            change_owned_row(client, cid, old["id"],
                             op + ":J:INTENT", op + ":J:DONE", lease)
        state = classify_rows(client, cid, op)
        if len(state["done"]) != 1 or len(state["data"]) != 1 or state["intent"]:
            raise RuntimeError("Journal fehlt oder mehr als ein Datensatz vorhanden")
        return "DONE"


def clean_op(client, url, cid, op):
    """All cleanup under the same lock, only current op markers are deleted."""
    with Lease(client, url, "Aufräumen") as lease:
        for item in all_rows(client):
            safe_delete_row(client, cid, item, lease, op + ":")
        if all_rows(client):
            raise RuntimeError("Testtabelle nach Aufräumen nicht leer")


def journal_test(a, b, ua, ub, cid, run_id):
    print("\n[6] Tabellen-Journal: Wiederaufnahme, Replay, Dublettenschutz")
    scenarios = [
        ("Abbruch nach Intent", "after_intent", a, b, ua, ub),
        ("Unklare Antwort nach Daten-POST", "after_data", b, a, ub, ua),
        ("Erneuter Aufruf nach Commit", None, a, b, ua, ub),
    ]
    for i, (name, cutoff, first, second, first_url, second_url) in enumerate(scenarios, 1):
        op = PREFIX + run_id + "_" + str(i)
        print("      Fall " + str(i) + ": " + name)
        try:
            state = advance(first, first_url, cid, op, cutoff)
            if cutoff and state != "INTERRUPTED":
                raise RuntimeError("Fehler-Injektion wurde nicht ausgelöst")
            if advance(second, second_url, cid, op) != "DONE":
                raise RuntimeError("Wiederaufnahme nicht abgeschlossen")
            if advance(first, first_url, cid, op) != "DONE":
                raise RuntimeError("Idempotenter Replay fehlgeschlagen")
            # Count and verify one durable row, one finalized journal, no duplicates.
            rows = classify_rows(first, cid, op)
            if len(rows["data"]) != 1 or len(rows["done"]) != 1:
                raise RuntimeError("Dublette oder unvollständige Transaktion")
            print("PASS  Ein Datenobjekt, ein DONE-Journal, Wiederholung erzeugt keine Dublette")
        finally:
            try:
                clean_op(first, first_url, cid, op)
            except RuntimeError as err:
                print("WARNUNG: Aufräumen nicht abgeschlossen:", err)
                print("         Nur markierte Einträge mit Prefix", op, "prüfen")
                raise
    ensure_empty(a)
    ensure_empty(b)
    print("PASS  Testtabelle 3 wieder ohne Zeilen")



def concurrent_journal_test(a, b, ua, ub, cid, run_id):
    """Two devices submit identical logical operation concurrently, with LOCK retry."""
    print("\n[7] Parallele identische Tabellenoperation, Sperr-Warteversuch")
    op = PREFIX + run_id + "_RACE"
    gate = threading.Barrier(3)

    def worker(client, url):
        gate.wait(timeout=12)
        for attempt in range(24):
            try:
                return advance(client, url, cid, op)
            except RuntimeError as exc:
                # Only retry a strictly documented busy-lock, not failed writes
                # or ambiguous HTTP results.
                if "LOCK fehlgeschlagen HTTP 423" not in str(exc):
                    raise
                time.sleep(0.08 + min(attempt * 0.04, 0.4))
        raise RuntimeError("Sperre nicht innerhalb begrenzter Versuche verfügbar")

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fa, fb = pool.submit(worker, a, ua), pool.submit(worker, b, ub)
            gate.wait(timeout=12)
            sa, sb = fa.result(timeout=45), fb.result(timeout=45)
        if (sa, sb) != ("DONE", "DONE"):
            raise RuntimeError("Parallele Transaktionen nicht beide abgeschlossen")
        state = classify_rows(a, cid, op)
        if len(state["data"]) != 1 or len(state["done"]) != 1:
            raise RuntimeError("Gleiche Operation wurde doppelt geschrieben")
        print("PASS  Beide Clients DONE; exakt ein Eintrag und ein Journal")
    finally:
        try:
            clean_op(a, ua, cid, op)
        except RuntimeError as exc:
            print("WARNUNG: Einträge zur Operation", op,
                  "nicht bereinigt:", exc)
            raise
    ensure_empty(a)
    ensure_empty(b)


def confirmed_uid(client, label):
    """Identify which account failed before touching the shared test file."""
    try:
        return dav.current_uid(client)
    except RuntimeError as exc:
        status = str(exc)
        if "HTTP 401" in status:
            raise RuntimeError(
                label + ": HTTP 401 – Anmeldung abgewiesen. "
                "Nextcloud-App-Passwort und Benutzerkennung prüfen; "
                "keine LOCK-/Tabellenanfragen ausgeführt."
            ) from exc
        raise RuntimeError(label + ": " + status) from exc


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--execute", action="store_true",
                   help="Schreibtest erst nach zusätzlicher JA-Bestätigung")
    p.add_argument("--lock-diagnostics", action="store_true",
                   help="Nur lesen: Lock-Typ, Besitzerrolle und Timeout beider Konten")
    p.add_argument("--race-only", action="store_true",
                   help="Nur EINEN parallelen LOCK-Rennen-Test nach Vorprüfung ausführen")
    p.add_argument("--race-rounds", type=int, default=12)
    p.add_argument("--expiry-max-wait", type=int, default=90)
    args = p.parse_args()
    # LIVE SAFETY STOP (2026-11-12):
    # Two simultaneous native LOCK calls to the same file each returned 200 + token.
    # One UNLOCK returned 500 and left a token-owned lock active. Therefore the
    # mutual-exclusion prerequisite of the Tables journal is not satisfied.
    # Do not permit another write test while server-side exclusivity is unresolved.
    if args.execute:
        raise RuntimeError(
            "Schreibtests vorläufig gesperrt: beide gleichzeitigen WebDAV-LOCKs "
            "wurden mit HTTP 200 bestätigt, danach UNLOCK HTTP 500. "
            "Die Sperre ist nicht exklusiv. Nur --lock-diagnostics verwenden."
        )
    if not 1 <= args.race_rounds <= 50:
        raise ValueError("--race-rounds nur 1 bis 50")
    if not 10 <= args.expiry_max_wait <= TIMEOUT_MAX:
        raise ValueError("--expiry-max-wait nur 10 bis 300 Sekunden")
    print("KORBIVA – UMFASSENDER SPERR- UND WIEDERANLAUFTEST")
    base = dav.core.normalize_url(input("Nextcloud-HTTPS-Adresse: "))
    an = input("Besitzerkonto (Thomas): ").strip()
    ap = getpass.getpass("App-Passwort Thomas: ")
    bn = input("Zweites Konto (Test-User): ").strip()
    bp = getpass.getpass("App-Passwort Test-User: ")
    if not an or not bn or an == bn or not ap or not bp:
        raise ValueError("Zwei verschiedene Konten und App-Passwörter erforderlich")
    a, b = dav.core.Client(base, an, ap), dav.core.Client(base, bn, bp)
    del ap, bp
    ua_name = confirmed_uid(a, "Thomas")
    print("OK   Thomas: Nextcloud-Anmeldung bestätigt")
    ub_name = confirmed_uid(b, "Test-User")
    print("OK   Test-User: Nextcloud-Anmeldung bestätigt")
    if ua_name == ub_name:
        raise RuntimeError("Gleiche Nextcloud-Identität – Abbruch")
    def_file = "korbiva-lock-probe.txt"
    path_a = input("Dateipfad Thomas [" + def_file + "]: ").strip() or def_file
    path_b = input("Dateipfad Test-User [" + def_file + "]: ").strip() or def_file
    ua = dav.dav_url(a, ua_name, path_a)
    ub = dav.dav_url(b, ub_name, path_b)
    ida, lock_a = dav.props(a, ua)
    idb, lock_b = dav.props(b, ub)
    if ida != idb:
        raise RuntimeError("Verschiedene Datei-IDs: keine gemeinsame Sperrdatei")
    if args.lock_diagnostics:
        print("LOCK-DIAGNOSE – NUR LESEND für gemeinsame Datei-ID " + str(ida))
        print("Thomas:   " + lock_diagnostics(a, ua, ua_name))
        print("Test-User: " + lock_diagnostics(b, ub, ub_name))
        print("Keine LOCK-, UNLOCK-, PUT-, POST- oder DELETE-Anfragen gesendet.")
        return 0
    if lock_a is not False or lock_b is not False:
        print("SPERRDIAGNOSE Thomas:   " + lock_diagnostics(a, ua, ua_name))
        print("SPERRDIAGNOSE Test-User: " + lock_diagnostics(b, ub, ub_name))
        raise RuntimeError("Sperrstatus aktiv oder unklar; kein LOCK/PUT durchgeführt.")
    dav.get_probe(a, ua)
    dav.get_probe(b, ub)
    connect_tables(a)
    connect_tables(b)
    col_a, col_b = column_id(a), column_id(b)
    if col_a != col_b:
        raise RuntimeError("Unterschiedliche Testspalten-IDs")
    ensure_empty(a)
    ensure_empty(b)
    print("OK   Gemeinsame Testdatei-ID", ida, "und leere Tabelle 3, Testspalte", col_a)
    if not args.execute:
        print("NUR VORPRÜFUNG: keine LOCKs, POSTs, PUTs oder DELETEs gesendet")
        print("Für den vollständigen Test bitte --execute verwenden")
        return 0
    print("Wird getestet: LOCK-Rennen, Refresh, kurzer Ablauf falls möglich,")
    print("  simulierter App-Abbruch und idempotente Tables-Transaktionen.")
    print("Die Testdatei bleibt unverändert, Testzeilen werden gezielt gelöscht.")
    if input("Zum Testen exakt JA eingeben: ").strip() != "JA":
        print("Abbruch ohne Änderungen")
        return 0
    run_id = uuid.uuid4().hex[:14]
    lock_race(a, b, ua, ub, 1 if args.race_only else args.race_rounds)
    if args.race_only:
        print("ENDE: Ein einzelner LOCK-Rennen-Test abgeschlossen;")
        print("      keine Refresh-, Abbruch- oder Tabellen-Schreibtests gestartet.")
        return 0
    refresh_test(a, b, ua, ub)
    expiry_result = expiry_test(a, b, ua, ub, args.expiry_max_wait)
    abandoned_owner_test(a, b, ua, ub)
    process_result = killed_process_test(a, b, ua, ub)
    journal_test(a, b, ua, ub, col_a, run_id)
    concurrent_journal_test(a, b, ua, ub, col_a, run_id)
    print("\nGESAMTERGEBNIS:")
    print("PASS LOCK-Rennen, Refresh, Abbruchsimulation, Journal-Replay, Paralleloperation")
    print(process_result, "Kontrollierter Abbruch eines echten Clientprozesses")
    print(expiry_result, "Automatischer LOCK-Ablauf")
    print("NICHT GETESTET: echter Stromausfall, Netzpartition, nicht-kooperierende")
    print("  Tables-Clients und echte atomare Transaktionen über mehrere Tabellen.")
    print("Es wurden keine produktiven Tabellen oder Dateien verändert.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, threading.BrokenBarrierError) as exc:
        print("\nABBRUCH / SICHERHEITSSTOPP:", exc)
        sys.exit(2)
