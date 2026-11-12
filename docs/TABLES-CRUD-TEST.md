# Korbiva – isolierter Schreibtest ausschließlich auf Tabelle 3

**Status (12.11.2026):** Testwerkzeug vorbereitet; der **Live-Schreibtest auf Nextcloud wurde noch nicht ausgeführt**. Die mit zwei Konten getestete Tabelle **ID 3** ist derzeit leer und hat keine Spalten. Die existierenden Tabellen **1 und 2** werden ausdrücklich nicht angesprochen.

## Schutzmaßnahmen

- Das Skript [`tools/nextcloud_crud_test.py`](../tools/nextcloud_crud_test.py) benutzt nur die Python-Standardbibliothek und den bereits vorhandenen [`nextcloud_api_check.py`](../tools/nextcloud_api_check.py).
- Ohne `--execute` werden ausschließlich lesende Vorprüfungen durchgeführt.
- Mit `--execute` ist zusätzlich die Eingabe **JA** erforderlich.
- Vor einem Schreibvorgang müssen **beide Konten** Tabelle 3 sehen. Sie muss keine Zeilen enthalten und darf nur **0 oder genau 1 passende Testspalte** besitzen. Andere Strukturen führen zum sicheren Abbruch.
- Ist noch keine Spalte vorhanden, legt das Besitzerkonto auf **Tabelle 3** einmalig die Textspalte **Korbiva Testwert** mit `technicalName=korbiva_probe_value` an. **Diese Spalte verbleibt für weitere Tests**.
- Zwei temporäre Zeilen erhalten jeweils eine zufällige, eindeutig markierte Kennung (Präfix `KORBIVA_API_PROBE_`). Die Löschfunktion fragt Zeile, Tabellenzugehörigkeit und Marker vor jedem Löschversuch nochmals ab. Sie löscht **keine unmarkierte Zeile**.
- Konten und App-Passwörter werden verdeckt im Terminal abgefragt. Keine Zugangsdaten im Quellcode, in Kommandozeilenargumenten oder in Ausgaben.
- **Kein** automatischer Schreibtest an anderen Tabellen. Keine produktiven Daten verändern.
- Der Test nutzt offizielle Tables-v1-Endpunkte mit JSON-Body (Spalten anlegen `POST /tables/3/columns`, Zeilen anlegen `POST /tables/3/rows`, `PUT/DELETE /rows/{id}`). Diese Form ist im Tables-2.4.0-Quellcode und OpenAPI überprüft.

## Auf deinem Nextcloud-LXC starten

Vom bisherigen Arbeitsverzeichnis `~/Korbiva/tools` (die Datei liegt auf einem **noch nicht gemergten Testbranch**):

```bash
git fetch origin test/nextcloud-tables3-crud
git show FETCH_HEAD:tools/nextcloud_crud_test.py > nextcloud_crud_test.py
python3 nextcloud_crud_test.py --execute
```

Der Befehl übernimmt nur die einzelne Testdatei in dein vorhandenes `tools`-Verzeichnis. Du musst **nicht den Git-Branch wechseln** und nichts in `main` mergen.

Gib dann ein:
- Deine übliche **HTTPS-Nextcloud-Adresse**.
- Erstes Konto: **Besitzer von Tabelle 3** (bei dir Thomas) und dessen App-Passwort.
- Zweites Konto: **Test-User** und dessen anderes App-Passwort.
- Einmal zur ausdrücklichen Freigabe **JA**.

Wenn du zunächst nur das Lesen/den Sicherheitscheck prüfen willst, lasse `--execute` weg.

## Prüfschritte

1. Beide Accounts: `GET /tables` (Tabelle 3 sichtbar), `GET /tables/3/columns`, `GET /tables/3/rows` (leer).
2. Thomas: Falls nötig, **eine Test-Textspalte erstellen**. Beide müssen sie unter derselben Spalten-ID sehen.
3. **Runde 1:** Thomas legt eine temporäre Zeile an → Test-User liest sie → Test-User ändert sie → Thomas sieht die Änderung → Test-User löscht sie.
4. **Runde 2:** Test-User legt eine neue Zeile an → Thomas liest sie → Thomas ändert sie → Test-User sieht die Änderung → Thomas löscht sie.
5. Wenn ein Testschritt scheitert, versucht das Skript, **ausschließlich die gerade erstellte und eindeutig verifizierte Testzeile** zu entfernen. Gelingt das nicht, wird die Zeilen-ID für eine gezielte manuelle Prüfung ausgegeben.

## Ergebnisauswertung

- **200 und danach bestätigte Lesewerte** für alle Mutationen: CRUD-Zugriff für beide Accounts **nacheinander** auf Tabelle 3 bewiesen.
- **403:** Meist fehlen für `Test-User` die separaten Tabellenfreigabe-Rechte **Erstellen/Bearbeiten/Löschen**. Die Freigabe gegebenenfalls nur für Tabelle 3 anpassen und erneut testen.
- **400:** Spaltentyp/Payload überprüfen; kein Update an den produktiven Tabellen vornehmen.
- **Unerwartete Antwort oder nicht-leere Testtabelle:** Sicherheitsabbruch; erst Inhalt von Tabelle 3 ansehen und beurteilen.
- **Kein** Nachweis eines atomaren parallelen Updates, einer clientseitigen Zwei-Flag-Sperre oder einer gegenseitigen WebDAV-Dateisperre. Diese Tests brauchen eine weitere, gesonderte Freigabe für eine geeignete **Testdatei** und ggf. zusätzliche technische Testspalten.

## Offline-Sicherheitstests

```bash
python3 -m unittest discover -s tools/tests -p 'test_nextcloud_crud_test.py' -v
```

Im Entwicklungsbranch läuft zusätzlich ein CI-Workflow mit denselben ungefährlichen Mocktests. Das ist **kein Ersatz für den Live-Test**. Die Get-/Post-/Put-/Delete-Formate orientieren sich an [Nextcloud Tables v2.4.0](https://github.com/nextcloud/tables/blob/v2.4.0/appinfo/routes.php) und [Api1Controller](https://github.com/nextcloud/tables/blob/v2.4.0/lib/Controller/Api1Controller.php).
