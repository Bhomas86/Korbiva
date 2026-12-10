#!/usr/bin/env python3
"""Check restore and partial purchase in the synthetic native shopping test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import sys
from threading import Barrier
import urllib.error
import urllib.parse
import uuid

from native_write_smoke import require
from pilot_smoke import client


PATH = "shopping-test"


def operation(snapshot, action, **fields):
    trip = snapshot["trip"]
    return {"operation": {
        "id": uuid.uuid4().hex,
        "trip_id": trip["id"],
        "expected_revision": trip["revision"],
        "action": action,
        **fields,
    }}


def confirmed(request, command):
    response = request(PATH, command)
    require(response["id"] == command["operation"]["id"] and response["status"] == "confirmed",
            "Die Auftragsbestätigung stimmt nicht.")
    require(request(PATH, command) == response, "Die Wiederholung lieferte eine andere Bestätigung.")
    return response["snapshot"]


def parallel_requests(first, second, commands, send):
    ready = Barrier(2, timeout=5)

    def submit(request, command):
        ready.wait()
        return send(request, command)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(submit, request, command) for request, command in zip((first, second), commands)]
        return [future.result() for future in futures]


def check_start(first, second, before):
    require(before["sample"] == "start" and len(before["open_entries"]) == 2 and not before["cart"],
            "Der separate Einkaufsstart-Testbestand fehlt.")
    previous = before["trip"]
    require((previous is None and before["trip_count"] == 0)
            or (previous is not None and before["trip_count"] == 1
                and previous["state"] == "active" and previous["revision"] == 1),
            "Der Starttest hat einen unerwarteten Ausgangsstand.")
    store = before["store"]["id"]
    commands = [{"operation": {
        "id": uuid.uuid4().hex, "action": "start", "trip_id": uuid.uuid4().hex, "store_id": store,
    }} for _ in range(2)]
    result, other = parallel_requests(first, second, commands, confirmed)

    require(result == other and result["trip_count"] == 1 and result["trip"]["store_id"] == store
            and result["trip"]["state"] == "active" and result["trip"]["revision"] == 1
            and result["open_entries"] == before["open_entries"] and not result["cart"],
            "Die Startanfragen lieferten verschiedene Sitzungen oder veränderten die Liste.")
    if previous is None:
        require(result["trip"]["id"] in {command["operation"]["trip_id"] for command in commands},
                "Keine der vorgeschlagenen Sitzungs-IDs wurde übernommen.")
    else:
        require(result["trip"] == previous, "Der erneute Start hat die aktive Sitzung ersetzt.")
    second(PATH, commands[0], status=409)
    current = first(PATH)
    require(current["sample"] == "start" and second(PATH) == current
            and all(current[key] == result[key] for key in result), "Die Konten sehen verschiedene bestätigte Daten.")
    print("Zwei Startanfragen bestätigt. Beide Konten sehen dieselbe aktive Sitzung, genau einen Einkauf und zwei offene Posten.")


def check_group(first, second, before):
    trip = before["trip"]
    require(before["sample"] == "start" and trip is not None and trip["state"] == "active"
            and before["trip_count"] == 1 and trip["revision"] in (1, 2),
            "Der Abhaktest setzt den gemeinsam gestarteten Testeinkauf voraus.")
    if trip["revision"] == 1:
        sources = before["open_entries"]
        require(len(sources) == 2 and not before["cart"] and sources[0]["product_id"] == sources[1]["product_id"],
                "Der Testeinkauf muss zwei offene Quellposten für denselben Artikel enthalten.")
        commands = [operation(before, "check_group", product_id=sources[0]["product_id"],
                              expected_sources={entry["entry_id"]: entry["revision"] for entry in sources}) for _ in range(2)]
        replies = parallel_requests(first, second, commands,
                                    lambda request, command: request(PATH, command, status=(200, 409)))
        winners = [index for index, result in enumerate(replies) if result is not None]
        require(len(winners) == 1, "Erwartet wurden genau eine Bestätigung und ein Konflikt mit HTTP 409.")
        winner = winners[0]
        accounts = (first, second)
        receipt = replies[winner]
        require(receipt["id"] == commands[winner]["operation"]["id"] and receipt["status"] == "confirmed",
                "Die Bestätigung gehört nicht zum gesendeten Haken.")
        require(accounts[winner](PATH, commands[winner]) == receipt,
                "Die identische Wiederholung lieferte einen anderen Wagen.")
        end = receipt["snapshot"]
        accounts[1 - winner](PATH, commands[1 - winner], status=409)
        expected = {entry["entry_id"]: (entry["list_scope"], entry["store_id"], entry["unit_id"], entry["quantity"])
                    for entry in sources}
        actual = {item["source_entry_id"]: (item["list_scope"], item["store_id"], item["unit_snapshot"]["id"], item["quantity"])
                  for item in end["cart"]}
        require(actual == expected, "Die Wagenpositionen stimmen nicht mit den Quellposten überein.")
        print("Zwei parallele Haken geprüft. Eine Bestätigung und ein Revisionskonflikt.")
    else:
        end = before
    current = first(PATH)
    cart = end["cart"]
    require(current["sample"] == "start" and second(PATH) == current
            and all(current[key] == end[key] for key in end)
            and current["trip"]["id"] == trip["id"] and current["trip"]["revision"] == 2
            and not current["open_entries"] and len(cart) == 2
            and len({item["source_entry_id"] for item in cart}) == 2
            and len({item["check_order"] for item in cart}) == 1
            and sorted((item["list_scope"], item["quantity"], item["status"]) for item in cart)
                == [("general", "2.1", "checked"), ("store", "1", "checked")],
            "Die Konten sehen verschiedene Daten oder der Wagen enthält doppelte Kaufpositionen.")
    print("Beide Konten sehen zwei Wagenpositionen mit derselben Herkunft und keine offenen Posten.")


def finish(first, second, start):
    trip = start["trip"]
    require(len(start["open_entries"]) == 1 and start["open_entries"][0]["list_scope"] == "general"
            and start["open_entries"][0]["quantity"] == "0.9" and len(start["cart"]) == 3,
            "Der Abschlusstest setzt den abgeschlossenen Teilkauftest voraus.")
    if trip["state"] == "active":
        require(trip["revision"] == 3, "Der aktive Testeinkauf hat eine unerwartete Revision.")
        guards = {
            "expected_sources": {entry["entry_id"]: entry["revision"] for entry in start["open_entries"]},
            "expected_purchases": {item["id"]: item["revision"] for item in start["cart"]},
        }
        archived = confirmed(first, operation(start, "finish", **guards))
        second(PATH, operation(start, "finish", **guards), status=409)
        expected = [dict(purchase, status="archived", revision=purchase["revision"] + 1) for purchase in start["cart"]]
        require(archived["cart"] == expected, "Kaufpositionen oder Revisionen im Archiv stimmen nicht.")
    else:
        archived = start
    require(first(PATH) == second(PATH) == archived and archived["trip"]["id"] == trip["id"]
            and archived["trip"]["state"] == "closed" and archived["trip"]["is_final"] is True
            and archived["trip"]["revision"] == 4 and archived["trip"]["completion_revision"] == 2
            and archived["trip"]["first_completion_ordinal"] == trip["first_completion_ordinal"]
            and archived["open_entries"] == start["open_entries"]
            and all(item["status"] == "archived" for item in archived["cart"]),
            "Archiv, Sitzungs-ID oder Restmenge stimmen nicht.")
    print("Abschluss bestätigt. Drei Positionen im Archiv, 0,9 Stück auf der allgemeinen Liste. Beide Konten sehen denselben Stand.")


def return_partial(first, second, start):
    trip = start["trip"]
    revision = trip["revision"]
    require((revision, trip["state"]) in ((4, "closed"), (5, "active"), (6, "active")),
            "Die Rückgabeprobe setzt den bestätigten Abschluss des Terminal-Testeinkaufs voraus.")
    if revision == 4:
        start = confirmed(first, operation(start, "restore"))
        require(start["trip"]["id"] == trip["id"] and start["trip"]["state"] == "active"
                and start["trip"]["revision"] == 5 and second(PATH) == start,
                "Der archivierte Testeinkauf konnte nicht gemeinsam wieder geöffnet werden.")
    require(len(start["open_entries"]) == 1 and len(start["cart"]) == 3,
            "Der Testeinkauf hat unerwartete Quell- oder Wagenpositionen.")
    source = start["open_entries"][0]
    matches = [item for item in start["cart"] if item["source_entry_id"] == source["entry_id"]]
    require(source["list_scope"] == "general" and len(matches) == 1, "Die ursprüngliche Liste konnte nicht eindeutig zugeordnet werden.")
    purchase = matches[0]
    if revision < 6:
        require(source["quantity"] == "0.9" and purchase["quantity"] == "1.2", "Die Ausgangsmengen für die Rückgabe stimmen nicht.")
        fields = {
            "purchase_id": purchase["id"],
            "expected_purchase_revision": purchase["revision"],
            "expected_sources": {source["entry_id"]: source["revision"]},
            "quantity": "0.4",
        }
        end = confirmed(second, operation(start, "return_partial", **fields))
        first(PATH, operation(start, "return_partial", **fields), status=409)
        expected = dict(purchase, quantity="0.8", returned_quantity="0.4", revision=purchase["revision"] + 1)
        require(end["open_entries"] == [dict(source, quantity="1.3", revision=source["revision"] + 1)]
                and end["cart"] == [expected if item["id"] == purchase["id"] else item for item in start["cart"]],
                "Restmenge, Herkunft oder Wagen stimmen nach der Rückgabe nicht.")
    else:
        end = start
        require(source["quantity"] == "1.3" and purchase["quantity"] == "0.8" and purchase["returned_quantity"] == "0.4",
                "Die bereits gespeicherte Rückgabe stimmt nicht.")
    require(first(PATH) == second(PATH) == end and end["trip"]["id"] == trip["id"]
            and end["trip"]["revision"] == 6 and end["trip"]["state"] == "active",
            "Beide Konten müssen denselben Rückgabestand sehen.")
    print("Teilmenge zurückgelegt. 1,3 Stück in der allgemeinen Liste, 0,8 Stück in der zugehörigen Wagenposition.")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--user-a", help="Nextcloud-Benutzername für Konto A")
    parser.add_argument("--user-b", help="Nextcloud-Benutzername für Konto B")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--start", action="store_true", help="Zwei parallele Starts im eigenen Testbestand prüfen")
    mode.add_argument("--check", action="store_true", help="Zwei parallele Haken nach dem bestätigten Start prüfen")
    mode.add_argument("--finish", action="store_true", help="Den Testeinkauf nach dem Teilkauf abschließen")
    mode.add_argument("--return-partial", action="store_true", help="Den archivierten Testeinkauf öffnen und 0,4 Stück zurücklegen")
    args = parser.parse_args(argv)
    parsed = urllib.parse.urlsplit(args.url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        parser.error("HTTPS-Basisadresse ohne Zugangsdaten, Query oder Fragment erforderlich.")
    base = args.url.rstrip("/")
    options = {"sample": "start"} if args.start or args.check else {}
    name_a, first = client(base, "Konto A", "korbiva", username=args.user_a, **options)
    name_b, second = client(base, "Konto B", "korbiva", username=args.user_b, **options)
    require(name_a != name_b, "Zwei unterschiedliche Nextcloud-Konten verwenden.")
    start = first(PATH)
    require(start == second(PATH), "Die Konten sehen verschiedene Einkaufsstände.")
    if args.start:
        check_start(first, second, start)
        return
    if args.check:
        check_group(first, second, start)
        return
    if args.finish:
        finish(first, second, start)
        return
    if args.return_partial:
        return_partial(first, second, start)
        return
    trip = start["trip"]
    if trip["state"] == "closed":
        require(trip["revision"] == 1 and len(start["open_entries"]) == 2 and len(start["cart"]) == 1,
                "Der vorbereitete Einkauf entspricht nicht der Testvorgabe.")
        restore = operation(start, "restore")
        active = confirmed(first, restore)
        second(PATH, operation(start, "restore"), status=409)
        second(PATH, restore, status=409)
        require(active["trip"]["id"] == trip["id"] and active["trip"]["state"] == "active"
                and active["trip"]["revision"] == 2 and active["cart"][0]["id"] == start["cart"][0]["id"]
                and active["cart"][0]["status"] == "checked" and active["open_entries"] == start["open_entries"]
                and second(PATH) == active, "Wiederherstellung oder Einkaufswagen stimmen nicht.")
        print("Einkauf unter derselben ID wiederhergestellt. Wagen, Wiederholung und Revisionskonflikt geprüft.")
    else:
        active = start

    require(active["trip"]["state"] == "active" and active["trip"]["revision"] in (2, 3),
            "Der Einkauf befindet sich außerhalb des erwarteten Testablaufs.")
    if active["trip"]["revision"] == 2:
        general, store = active["open_entries"]
        require(general["list_scope"] == "general" and store["list_scope"] == "store"
                and general["quantity"] == "2.1" and store["quantity"] == "1", "Die Ausgangsmengen stimmen nicht.")
        partial = operation(active, "partial_purchase", product_id=general["product_id"],
                            expected_sources={entry["entry_id"]: entry["revision"] for entry in (general, store)},
                            amounts={general["entry_id"]: "1.2", store["entry_id"]: "1"})
        end = confirmed(second, partial)
        first(PATH, operation(active, "partial_purchase", **{
            key: partial["operation"][key] for key in ("product_id", "expected_sources", "amounts")
        }), status=409)
        require(end["cart"][0] == active["cart"][0] and end["open_entries"][0]["entry_id"] == general["entry_id"],
                "Der bisherige Wagen oder der Quellposten wurde nicht korrekt übernommen.")
    else:
        end = active

    require(first(PATH) == second(PATH) == end and end["trip"]["id"] == trip["id"] and end["trip"]["revision"] == 3,
            "Beide Konten müssen denselben Endstand sehen.")
    entries = end["open_entries"]
    cart = end["cart"]
    require(len(entries) == 1 and entries[0]["list_scope"] == "general" and entries[0]["quantity"] == "0.9"
            and sorted((item["list_scope"], item["quantity"], item["status"]) for item in cart) == [
                ("general", "1", "checked"), ("general", "1.2", "checked"), ("store", "1", "checked"),
            ], "Restmenge oder Wagen nach dem Teilkauf stimmen nicht.")
    print("Teilkauf bestätigt. 0,9 Stück bleiben in der allgemeinen Liste. Beide Konten sehen drei Wagenpositionen.")


if __name__ == "__main__":
    try:
        run()
    except (ValueError, KeyError, TypeError, IndexError, urllib.error.URLError, TimeoutError) as error:
        print(str(error) if type(error) is ValueError else f"Test abgebrochen: {type(error).__name__}", file=sys.stderr)
        sys.exit(1)
