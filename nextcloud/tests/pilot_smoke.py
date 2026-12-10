#!/usr/bin/env python3
"""Exercise the isolated list on an explicitly selected HTTPS Nextcloud server."""
import argparse
import base64
import getpass
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def client(base, label, app="korbiva_pilot", *, username=None, sample=None):
    name = (input(f"Nextcloud-Benutzername ({label}): ") if username is None else username).strip()
    if not name or ':' in name or not name.isprintable():
        raise ValueError(f"{label}: gültige Zugangsdaten erforderlich")
    password = getpass.getpass(f"App-Passwort ({name}): ")
    if not password:
        raise ValueError(f"{label}: gültige Zugangsdaten erforderlich")
    token = base64.b64encode(f"{name}:{password}".encode()).decode()
    opener = urllib.request.build_opener(NoRedirect())
    prefix = f"{base}/ocs/v2.php/apps/{app}/api/v1"
    parameters = {"format": "json"}
    if sample is not None:
        parameters["sample"] = sample
    query = urllib.parse.urlencode(parameters)

    def request(endpoint, body=None, *, status=200):
        expected = (status,) if isinstance(status, int) else status
        headers = {"Authorization": f"Basic {token}", "OCS-APIRequest": "true", "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(f"{prefix}/{endpoint}?{query}", data=data, headers=headers)
        try:
            with opener.open(request, timeout=15) as result:
                if result.status not in expected:
                    raise ValueError(f"{label}, {endpoint}: unerwartet HTTP {result.status}")
                raw = result.read(131073)
        except urllib.error.HTTPError as error:
            if error.code in expected and error.code != 200:
                return None
            raise ValueError(f"{label}, {endpoint}: HTTP {error.code}") from None
        if len(raw) > 131072:
            raise ValueError(f"{label}, {endpoint}: Antwort zu groß")
        envelope = json.loads(raw)["ocs"]
        if envelope["meta"]["status"] != "ok":
            raise ValueError(f"{label}, {endpoint}: OCS-Fehler")
        return envelope["data"]

    return name, request


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-denied", action="store_true", help="Nur die Zugriffsverweigerung für ein Konto prüfen")
    mode.add_argument("--read-only", action="store_true", help="Eine bestehende Liste für ein Konto lesen")
    args = parser.parse_args(argv)
    parsed = urllib.parse.urlsplit(args.url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        parser.error("HTTPS-Basisadresse ohne Zugangsdaten, Query oder Fragment erforderlich.")
    base = args.url.rstrip("/")
    name_a, first = client(base, "Konto A")
    if args.verify_denied:
        for endpoint in ("version", "list"):
            first(endpoint, status=403)
        # Empty batch cannot change anything even if the group check regresses.
        first("checks", {"operations": []}, status=403)
        print("Zugriff ohne Gruppenmitgliedschaft: Lesen und Schreiben mit HTTP 403 gesperrt.")
        return
    if args.read_only:
        snapshot = first("list")
        checked = sum(item["checked"] is True for item in snapshot["items"])
        print(f"Pilotliste Version {snapshot['version']}: {checked} von {len(snapshot['items'])} Artikeln abgehakt.")
        return
    name_b, second = client(base, "Konto B")
    if name_a == name_b:
        raise ValueError("Für den Abgleich zwei verschiedene Konten verwenden.")
    start = first("list")
    if start != second("list") or len(start["items"]) != 8:
        raise ValueError("Beide Konten müssen dieselbe isolierte Liste mit acht Artikeln sehen.")
    operations = [
        {"id": uuid.uuid4().hex, "item": item["id"], "expected_revision": item["revision"],
         "checked": not item["checked"]}
        for item in start["items"]
    ]
    tick = time.perf_counter()
    result = first("checks", {"operations": operations})
    confirmed_ms = round((time.perf_counter() - tick) * 1000)
    if len(result["results"]) != 8 or any(item["status"] != "confirmed" for item in result["results"]):
        raise ValueError("Acht Bestätigungen erwartet. Parallelzugriffe während der Messung vermeiden.")
    version_b = second("version")
    observed_ms = round((time.perf_counter() - tick) * 1000)
    visible = second("list")
    expected = {operation["item"]: operation["checked"] for operation in operations}
    if (version_b["version"] != result["version"] or visible["version"] != result["version"]
            or {item["id"]: item["checked"] for item in visible["items"]} != expected):
        raise ValueError("Konto B sieht die erwarteten Änderungen noch nicht.")
    if first("checks", {"operations": operations}) != result:
        raise ValueError("Die identische Übertragung hat nicht dieselben Bestätigungen geliefert.")
    print(f"Acht Bestätigungen in einem Auftrag: {confirmed_ms} ms.")
    print(f"Version für das zweite Konto abrufbar nach {observed_ms} ms. Inhalte und Wiederholung bestätigt.")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError, urllib.error.URLError, TimeoutError) as error:
        # Never print a network exception, which may contain a private URL or response.
        print(str(error) if type(error) is ValueError else f"Test abgebrochen: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
