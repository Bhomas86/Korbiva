#!/usr/bin/env python3
"""Isolated Korbiva CRUD test for Nextcloud Tables ID 3 only (stdlib).

Requires the existing tools/nextcloud_api_check.py from main.
No secrets in CLI flags; only temporary, uniquely tagged test rows may be deleted.
"""
import base64
import getpass
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import nextcloud_api_check as core

TABLE_ID = 3
FIELD = "korbiva_probe_value"
MARK = "KORBIVA_API_PROBE_"


def do(client, method, suffix, data=None):
    """Explicit allowlist; never touch tables 1/2."""
    allowed = {
        ("GET", "tables"),
        ("GET", "tables/3/columns"),
        ("GET", "tables/3/rows?limit=100&offset=0"),
        ("POST", "tables/3/columns"),
        ("POST", "tables/3/rows"),
    }
    if (method, suffix) not in allowed:
        if not (suffix.startswith("rows/") and suffix[5:].isdigit()
                and int(suffix[5:]) > 0 and method in ("GET", "PUT", "DELETE")):
            raise ValueError("Test erlaubt ausschließlich Tabelle 3.")
    body = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {
        "Authorization": client.auth,
        "OCS-APIRequest": "true",
        "Accept": "application/json",
        "User-Agent": "Korbiva-CRUD-Probe/1.0"
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    path = client.prefix + "/" + suffix
    req = urllib.request.Request(client.base + "/" + path, headers=headers,
                                 data=body, method=method)
    try:
        with client.opener.open(req, timeout=15) as response:
            raw = response.read(2 * 1024 * 1024 + 1)
            if len(raw) > 2 * 1024 * 1024:
                return 0, None
            try:
                decoded = json.loads(raw) if raw else None
            except ValueError:
                return response.status, None
            return response.status, decoded
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None


def connect(base, username, password):
    client = core.Client(base, username, password)
    client.prefix = "apps/tables/api/1"
    first = do(client, "GET", "tables")
    if first[0] == 404:
        client.prefix = "index.php/apps/tables/api/1"
        first = do(client, "GET", "tables")
    code, info = first
    table_list = info if isinstance(info, list) else None
    if code != 200 or table_list is None:
        raise RuntimeError("Tabellenliste nicht abrufbar: HTTP " + str(code))
    if not any(type(t) is dict and t.get("id") == TABLE_ID for t in table_list):
        raise RuntimeError("Tabelle 3 für dieses Konto nicht sichtbar")
    return client


def columns(client):
    code, value = do(client, "GET", "tables/3/columns")
    if code != 200 or not isinstance(value, list):
        raise RuntimeError("Spalten nicht abrufbar: HTTP " + str(code))
    if not value:
        return None
    if len(value) != 1:
        raise RuntimeError("Tabelle 3 hat mehrere Spalten: Sicherheitsstopp")
    col = value[0]
    if not (isinstance(col, dict) and col.get("tableId") == 3
            and col.get("technicalName") == FIELD and col.get("type") == "text"
            and col.get("subtype") in (None, "", "line")
            and type(col.get("id")) is int and col["id"] > 0):
        raise RuntimeError("Unbekannte Spalte in Tabelle 3: Sicherheitsstopp")
    return col["id"]


def empty(client):
    code, rows = do(client, "GET", "tables/3/rows?limit=100&offset=0")
    if code != 200 or not isinstance(rows, list):
        raise RuntimeError("Zeilen von Tabelle 3 nicht lesbar: HTTP " + str(code))
    if rows:
        raise RuntimeError("Tabelle 3 ist nicht leer: keine fremden Daten verändern")


def row(client, row_id):
    code, value = do(client, "GET", "rows/" + str(row_id))
    return code, value


def value_of(value, column_id):
    if not isinstance(value, dict) or value.get("tableId") != 3:
        return None
    for cell in value.get("data", []):
        if isinstance(cell, dict) and cell.get("columnId") == column_id:
            return cell.get("value")
    return None


def read_matching(client, row_id, column_id, marker):
    code, data = row(client, row_id)
    return code == 200 and value_of(data, column_id) == marker


def cleanup(row_id, column_id, markers, clients):
    if row_id is None:
        return True
    for client in clients:
        code, data = row(client, row_id)
        if code == 404:
            return True
        if code != 200 or value_of(data, column_id) not in markers:
            continue
        status, _ = do(client, "DELETE", "rows/" + str(row_id))
        if status in (200, 404):
            print("OK   Temporäre eigene Testzeile sicher entfernt")
            return True
    print("WARNUNG: Testzeile " + str(row_id) + " nicht entfernt.")
    print("         Nur die markierte Zeile in Tabelle 3 kontrollieren.")
    return False


def test_cross(creator, editor, col_id, label):
    marker = MARK + uuid.uuid4().hex
    before, after = marker + "_created", marker + "_updated"
    row_id = None
    good = True
    print("\n" + label)
    try:
        code, created = do(creator, "POST", "tables/3/rows",
                           {"data": {str(col_id): before}})
        if code != 200:
            print("FEHLER Anlegen:", "HTTP", code)
            return False
        if not isinstance(created, dict) or created.get("tableId") != TABLE_ID:
            print("FEHLER Unerwartete Antwort beim Anlegen; Zeilen manuell prüfen")
            return False
        row_id = created.get("id")
        if type(row_id) is not int or row_id <= 0:
            print("FEHLER Neue Zeilen-ID fehlt; Zeilen manuell prüfen")
            row_id = None
            return False
        print("OK   Angelegt: eigene Testzeile", row_id)
        if not read_matching(creator, row_id, col_id, before):
            print("FEHLER Ersteller kann den Wert nicht zurücklesen")
            return False
        if not read_matching(editor, row_id, col_id, before):
            print("FEHLER Zweites Konto kann die Testzeile nicht lesen")
            return False
        print("OK   Beide Konten können den Wert lesen")
        code, _ = do(editor, "PUT", "rows/" + str(row_id),
                     {"data": {str(col_id): after}})
        if code != 200 or not read_matching(creator, row_id, col_id, after):
            print("FEHLER Kontoübergreifendes Ändern:", "HTTP", code)
            good = False
        else:
            print("OK   Änderung durch zweites Konto bestätigt")
        code, current = row(creator, row_id)
        if code != 200 or value_of(current, col_id) not in (before, after):
            print("FEHLER Fremder/unerwarteter Zeileninhalt – kein Löschen")
            return False
        code, _ = do(editor, "DELETE", "rows/" + str(row_id))
        if code != 200:
            print("FEHLER Kontoübergreifendes Löschen: HTTP", code)
            good = False
        elif row(creator, row_id)[0] != 404:
            print("FEHLER Gelöschte Zeile noch vorhanden")
            good = False
        else:
            print("OK   Zweites Konto hat eigene Testzeile gelöscht")
            row_id = None
        return good
    finally:
        if row_id is not None:
            cleanup(row_id, col_id, (before, after), (creator, editor))


def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--execute", action="store_true",
                   help="Schreibzugriffe erst nach zusätzlicher JA-Bestätigung")
    args = p.parse_args()
    print("KORBIVA – CRUD-TEST NUR AUF TABELLE 3")
    base = core.normalize_url(input("Nextcloud-HTTPS-Adresse: "))
    a_name = input("Besitzerkonto (Thomas): ").strip()
    a_pass = getpass.getpass("App-Passwort Besitzerkonto: ")
    b_name = input("Zweites Konto (Test-User): ").strip()
    b_pass = getpass.getpass("App-Passwort zweites Konto: ")
    if not a_name or not b_name or a_name == b_name or not a_pass or not b_pass:
        raise RuntimeError("Zwei unterschiedliche gültige Konten erforderlich")
    a = connect(base, a_name, a_pass)
    b = connect(base, b_name, b_pass)
    del a_pass, b_pass
    print("OK   Beide Konten sehen Tabelle 3")
    c1, c2 = columns(a), columns(b)
    if c1 != c2:
        raise RuntimeError("Unterschiedliche Spaltenansichten – Abbruch")
    empty(a)
    empty(b)
    print("OK   Tabelle 3 enthält keine Zeilen")
    if not args.execute:
        print("VORPRÜFUNG ONLY: keine Änderungen. --execute aktiviert Schreibtest.")
        return 0
    print("Eine Testspalte kann angelegt werden. Testzeilen werden wieder gelöscht.")
    if input("Zum Ausführen exakt JA eingeben: ").strip() != "JA":
        print("Keine Änderungen vorgenommen")
        return 0
    if c1 is None:
        code, _ = do(a, "POST", "tables/3/columns", {
            "title": "Korbiva Testwert", "technicalName": FIELD,
            "type": "text", "subtype": "line", "mandatory": False,
            "description": "Nur für Korbiva API-Test in Tabelle 3"
        })
        if code != 200:
            print("FEHLER Testspalte anlegen: HTTP", code)
            print("Alternativ Textspalte mit technicalName", FIELD, "manuell anlegen.")
            return 1
        c1, c2 = columns(a), columns(b)
        if c1 is None or c1 != c2:
            raise RuntimeError("Neue Testspalte nicht für beide Konten verifiziert")
        print("OK   Testspalte angelegt, beide Konten sehen sie")
    else:
        print("OK   Bereits vorhandene Testspalte verwendet")
    t1 = test_cross(a, b, c1, "Test 1: Besitzer erstellt, zweites Konto ändert/löscht")
    t2 = test_cross(b, a, c1, "Test 2: Zweites Konto erstellt, Besitzer ändert/löscht")
    print("\nERGEBNIS:", "alle Tests erfolgreich" if t1 and t2 else
          "mindestens ein Schritt fehlgeschlagen (Freigaberechte prüfen)")
    print("Die harmlose Testspalte verbleibt in Tabelle 3 für weitere Prüfungen.")
    return 0 if t1 and t2 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError) as exc:
        print("ABBRUCH:", exc)
        sys.exit(2)
