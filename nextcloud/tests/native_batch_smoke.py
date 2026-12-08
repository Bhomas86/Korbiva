#!/usr/bin/env python3
"""Check batched quantity changes on an isolated native Nextcloud test dataset."""
import argparse
import sys
import time
import urllib.error
import urllib.parse
import uuid

from pilot_smoke import client


PATH = "write-test/batch"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def desired(entry):
    return "3" if entry["quantity"] == "2" else "2"


def operation(entry):
    return {
        "id": uuid.uuid4().hex,
        "entry_id": entry["id"],
        "expected_revision": entry["revision"],
        "quantity": desired(entry),
    }


def send(request, operations):
    return request(PATH, {"operations": operations})


def verify(results, operations, *, conflict_index=None):
    rows = results["results"]
    check(len(rows) == len(operations), "Die Anzahl der Bestätigungen stimmt nicht.")
    for i, (row, op) in enumerate(zip(rows, operations)):
        status = "revision_conflict" if i == conflict_index else "confirmed"
        check(row["id"] == op["id"] and row["status"] == status, "Unerwartete Antwort auf einen Stapelauftrag.")
        entry = row["entry"]
        check(entry["id"] == op["entry_id"] and entry["revision"] == op["expected_revision"] + 1
              and (i == conflict_index or entry["quantity"] == op["quantity"]),
              "Posten, Menge oder Revision der Bestätigung stimmen nicht.")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--user-a", help="Nextcloud-Benutzername für Konto A")
    parser.add_argument("--user-b", help="Nextcloud-Benutzername für Konto B")
    args = parser.parse_args(argv)
    parsed = urllib.parse.urlsplit(args.url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        parser.error("HTTPS-Basisadresse ohne Zugangsdaten, Query oder Fragment erforderlich.")
    base = args.url.rstrip("/")
    name_a, first = client(base, "Konto A", "korbiva", username=args.user_a)
    name_b, second = client(base, "Konto B", "korbiva", username=args.user_b)
    check(name_a != name_b, "Zwei unterschiedliche Nextcloud-Konten verwenden.")
    start = first(PATH)
    check(start == second(PATH) and len(start["entries"]) == 8, "Beide Konten müssen dieselben acht Stapel-Testposten sehen.")
    single = first("write-test")
    operations = [operation(entry) for entry in start["entries"]]
    started = time.perf_counter()
    result = send(first, operations)
    elapsed = round((time.perf_counter() - started) * 1000)
    verify(result, operations)
    check(send(first, operations) == result, "Die Wiederholung lieferte andere Bestätigungen.")
    current = second(PATH)
    check(current["entries"] == [row["entry"] for row in result["results"]],
          "Das zweite Konto sieht die bestätigten Ergebnisse nicht vollständig.")

    parallel = [operation(entry) for entry in current["entries"]]
    winner = operation(current["entries"][0])
    winner["quantity"] = "4"
    advance = send(second, [winner])
    verify(advance, [winner])
    mixed = send(first, parallel)
    verify(mixed, parallel, conflict_index=0)
    check(send(first, parallel) == mixed, "Die Wiederholung des gemischten Stapels weicht ab.")
    expected = [advance["results"][0]["entry"]] + [row["entry"] for row in mixed["results"][1:]]
    seen = first(PATH)
    check(seen == second(PATH) and seen["entries"] == expected, "Beide Konten müssen denselben Endstand sehen.")
    check(first("write-test") == single, "Der Einzel-Schreibtest wurde durch den Stapel verändert.")
    print(f"Acht Mengenänderungen in einer Anfrage bestätigt: {elapsed} ms.")
    print("Gemischter Stapel: 7 bestätigt, 1 Revisionskonflikt. Wiederholung und zweites Konto geprüft.")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError, urllib.error.URLError, TimeoutError) as error:
        print(str(error) if type(error) is ValueError else f"Test abgebrochen: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
