#!/usr/bin/env python3
"""Korbiva: read-only Nextcloud Tables API smoke test (stdlib only)."""
import argparse
import base64
import getpass
import json
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request

LIMIT = 2 * 1024 * 1024

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def normalize_url(url):
    p = urllib.parse.urlsplit(url.strip())
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise ValueError("Vollständige HTTPS-Basisadresse ohne Zugangsdaten oder ?Parameter erforderlich.")
    path = p.path.rstrip("/")
    if path.endswith("/index.php"):
        path = path[:-10]
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, "", ""))

class Client:
    def __init__(self, base, username, password):
        self.base = base
        self.auth = "Basic " + base64.b64encode((username + ":" + password).encode("utf-8")).decode()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl.create_default_context()), NoRedirect()
        )

    def request(self, path, method="GET", authorized=True):
        headers = {"Accept": "application/json", "User-Agent": "Korbiva-API-Check/1.0"}
        if authorized:
            headers["Authorization"] = self.auth
        if path.startswith("ocs/") or "/apps/tables/" in path:
            headers["OCS-APIRequest"] = "true"
        if method == "PROPFIND":
            headers.update({"Depth": "0", "Accept": "application/xml"})
        req = urllib.request.Request(self.base + "/" + path.lstrip("/"),
                                     headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=12) as resp:
                body = resp.read(LIMIT + 1)
                if len(body) > LIMIT:
                    return (resp.status, None, "Antwort zu groß")
                if method == "PROPFIND":
                    return (resp.status, None, "")
                try:
                    return (resp.status, json.loads(body), "")
                except (ValueError, UnicodeDecodeError):
                    return (resp.status, None, "Kein JSON (HTML/Proxy?)")
        except urllib.error.HTTPError as e:
            # Do not dump error body; it could contain sensitive data.
            return (e.code, None, "HTTP-Fehler/Weiterleitung")
        except urllib.error.URLError:
            return (0, None, "DNS/Verbindung/TLS fehlgeschlagen")
        except TimeoutError:
            return (0, None, "Zeitüberschreitung")

def unwrap(value):
    if isinstance(value, dict) and isinstance(value.get("ocs"), dict):
        return value["ocs"].get("data")
    return value

def list_payload(value, keys):
    value = unwrap(value)
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        for key in keys + ("data",):
            if isinstance(value.get(key), list):
                return value[key]
    return None

def report(name, result):
    status, _, error = result
    ok = 200 <= status < 300 and not error
    print(("OK" if ok else "FEHLER") + "  " + name + ": " +
          (str(status) if status else "keine Antwort") + ((" / " + error) if error else ""))
    return ok

def main():
    ap = argparse.ArgumentParser(description="Read-only API check for Korbiva")
    ap.add_argument("--url", help="Nextcloud HTTPS-Basisadresse")
    ap.add_argument("--user", help="Nextcloud-Benutzername")
    ap.add_argument("--table-id", type=int, help="Optional: zu prüfende Tabelle")
    ap.add_argument("--shares", action="store_true", help="Freigaben lesen")
    ap.add_argument("--dav", action="store_true", help="WebDAV PROPFIND ohne Schreibzugriff")
    args = ap.parse_args()
    try:
        base = normalize_url(args.url or input("Nextcloud-HTTPS-Adresse: "))
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    user = args.user or input("Nextcloud-Benutzername: ").strip()
    if not user or ":" in user:
        print("Ungültiger Benutzername", file=sys.stderr)
        return 2
    pwd = getpass.getpass("App-Passwort (unsichtbar): ")
    if not pwd:
        return 2
    client = Client(base, user, pwd)
    del pwd
    print("\nKORBIVA: NUR-LESENDE API-PRÜFUNG\n")
    state = client.request("status.php", authorized=False)
    if report("Nextcloud status.php", state) and isinstance(state[1], dict):
        print("      Version:", state[1].get("versionstring", "unbekannt"))
    caps = client.request("ocs/v2.php/cloud/capabilities?format=json")
    if report("OCS Capabilities", caps):
        data = unwrap(caps[1])
        c = data.get("capabilities", {}) if isinstance(data, dict) else {}
        if isinstance(c, dict):
            tables_info = c.get("tables", {})
            files = c.get("files", {})
            if isinstance(tables_info, dict):
                print("      Tables:", tables_info.get("version", "keine Versionsangabe"))
            if isinstance(files, dict):
                print("      Files-Locking:", files.get("locking", "nicht gemeldet"))

    prefix = "apps/tables/api/1"
    result = client.request(prefix + "/tables")
    if result[0] == 404:
        alt = client.request("index.php/" + prefix + "/tables")
        if alt[0] != 404:
            prefix = "index.php/" + prefix
            result = alt
    if not report("Tables v1 - Tabellen auflisten", result):
        if result[0] in (401, 403):
            print("      Benutzer/App-Passwort oder Tables-Freigaben prüfen.")
        return 1

    tables = list_payload(result[1], ("tables",))
    if tables is None:
        print("      Unbekanntes JSON-Format; Inhalt wird aus Datenschutzgründen nicht angezeigt.")
        return 1
    print("      Sichtbare Tabellen:", len(tables))
    ids = [x["id"] for x in tables if isinstance(x, dict) and type(x.get("id")) is int]
    if ids:
        print("      Tabellen-IDs:", ", ".join(map(str, ids[:30])))
    tid = args.table_id if args.table_id is not None else (ids[0] if ids else None)
    if tid is None:
        print("      Keine sichtbaren Tabellen; weitere Prüfung übersprungen.")
        return 0
    if args.table_id is None:
        print("      Exemplarische Prüfung der Tabelle #" + str(tid))

    report("Tabellenschema", client.request(prefix + "/tables/" + str(tid) + "/scheme"))
    cols = client.request(prefix + "/tables/" + str(tid) + "/columns")
    if report("Tabellenspalten", cols):
        entries = list_payload(cols[1], ("columns",))
        if entries is not None:
            print("      Spaltenzahl:", len(entries))
    rows = client.request(prefix + "/tables/" + str(tid) + "/rows?limit=1&offset=0")
    if report("Tabellenzeilen (max. 1)", rows):
        entries = list_payload(rows[1], ("rows",))
        if entries is not None:
            print("      Gelesene Zeilen:", len(entries), "(Inhalt nicht angezeigt)")

    if args.shares:
        shares = client.request(prefix + "/tables/" + str(tid) + "/shares")
        if report("Freigaben (nur lesen)", shares):
            entries = list_payload(shares[1], ("shares",))
            if entries is not None:
                print("      Freigaben:", len(entries), "(Empfänger verborgen)")
        if shares[0] == 403:
            print("      Leseberechtigung und Manage-Recht sind verschieden.")
    if args.dav:
        report("WebDAV PROPFIND Depth:0", client.request("remote.php/dav/", method="PROPFIND"))

    print("\nKeine POST-, PUT-, DELETE-, LOCK- oder UNLOCK-Anfragen durchgeführt.")
    print("Kein Passwort, Tabelleninhalt oder Benutzername wird ausgegeben.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
