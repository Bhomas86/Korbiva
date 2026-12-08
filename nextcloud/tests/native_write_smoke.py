#!/usr/bin/env python3
"""Check a prepared quantity test on a specific HTTPS Nextcloud server."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import sys
import urllib.error
import urllib.parse
import uuid

from pilot_smoke import client


def operation(entry, amount):
    return {"operation": {
        "id": uuid.uuid4().hex,
        "entry_id": entry["id"],
        "expected_revision": entry["revision"],
        "quantity": amount,
    }}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--user-a", help="Nextcloud-Benutzername für Konto A")
    parser.add_argument("--user-b", help="Nextcloud-Benutzername für Konto B")
    parser.add_argument("--verify-denied", action="store_true", help="Lesen und Schreiben gegen ein nicht freigegebenes Konto prüfen")
    args = parser.parse_args(argv)
    if args.verify_denied and args.user_b is not None:
        parser.error("--verify-denied prüft nur Konto A.")
    parsed = urllib.parse.urlsplit(args.url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        parser.error("HTTPS-Basisadresse ohne Zugangsdaten, Query oder Fragment erforderlich.")
    base = args.url.rstrip("/")
    name_a, first = client(base, "Konto A", "korbiva", username=args.user_a)
    read, write = "write-test", "write-test/quantity"
    if args.verify_denied:
        first(read, status=403)
        first(write, {"operation": {}}, status=403)
        print("Zugriff ohne Schreibtestgruppe: Lesen und Schreiben mit HTTP 403 gesperrt.")
        return

    name_b, second = client(base, "Konto B", "korbiva", username=args.user_b)
    require(name_a != name_b, "Für diesen Test zwei unterschiedliche Nextcloud-Konten verwenden.")
    start = first(read)
    require(start == second(read), "Die Konten sehen verschiedene Schreibtestbestände.")
    entry = start["entry"]
    amounts = [amount for amount in ("2600", "2700", "2800") if amount != entry["quantity"]]
    operations = [operation(entry, amount) for amount in amounts[:2]]
    gate = Barrier(2, timeout=5)

    def send(request, body):
        gate.wait()
        return request(write, body, status=(200, 409))

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send, request, body) for request, body in zip((first, second), operations)]
        results = [future.result() for future in futures]

    winners = [i for i, result in enumerate(results) if result is not None]
    require(len(winners) == 1, "Erwartet wurden genau eine Bestätigung und ein Konflikt mit HTTP 409.")
    owner = winners[0]
    result = results[owner]
    confirmed = result["entry"]
    require(result["id"] == operations[owner]["operation"]["id"] and result["status"] == "confirmed"
            and confirmed["id"] == entry["id"] and confirmed["revision"] == entry["revision"] + 1
            and confirmed["quantity"] == operations[owner]["operation"]["quantity"],
            "Bestätigte Menge oder Revision stimmt nicht.")
    current = first(read)
    require(current == second(read) and current["entry"] == confirmed, "Die Konten sehen verschiedene bestätigte Daten.")

    winner_client, loser_client = (first, second) if owner == 0 else (second, first)
    require(winner_client(write, operations[owner]) == result, "Die Wiederholung lieferte eine andere Bestätigung.")
    loser_client(write, operations[1 - owner], status=409)
    changed = {"operation": dict(operations[owner]["operation"], quantity="2900")}
    winner_client(write, changed, status=409)
    loser_client(write, operations[owner], status=409)
    require(first(read) == current, "Eine Wiederholung hat den bestätigten Stand verändert.")
    print("Zwei parallele Mengenänderungen: eine bestätigt, eine HTTP 409. Revision genau einmal erhöht.")
    print("Wiederholung, geänderter Inhalt und fremdes Konto geprüft. Beide Konten sehen denselben Stand.")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError, urllib.error.URLError, TimeoutError) as error:
        print(str(error) if type(error) is ValueError else f"Test abgebrochen: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
