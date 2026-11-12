# Korbiva – technische Prüfung der Nextcloud-Tables-API

**Stand:** 11.11.2026  
**Prüftyp:** Analyse offizieller Dokumentation, Nextcloud App Store und öffentlich zugänglichen Tables-Quellcodes, **kein Live-Test** gegen die private Nextcloud.  
**Entscheidungsstatus:** historischer technischer Prüfbericht. **Nach diesem Bericht hat der Projektinhaber ausdrücklich entschieden, bei Nextcloud Tables zu bleiben und eine kooperative clientseitige Zwei-Flag-Schreibsperre zu erproben.** Aktuelle Architekturvorgabe: [SCHREIBSPERRE.md](SCHREIBSPERRE.md).

## Kurzfazit

Nextcloud Tables (2.4.0, 29.10.2026; kompatibel mit Nextcloud 34) stellt passende CRUD- und Freigabe-Operationen bereit. Für Korbivas vereinbarte Mehrbenutzer-Garantien reicht die **öffentlich dokumentierte Tables-REST-API allein** aber nicht aus:

- Keine nachgewiesene **atomare Inkrement-Operation** für Mengen.
- Kein nachgewiesenes **Conditional Update** (`If-Match`, erwartete Versionsnummer/Compare-and-Swap) an öffentlichen Row-Update-Endpunkten.
- Keine dokumentierte **transaktionale Gesamtoperation** „Einkauf abschließen“ über mehrere Tabellen/Datensätze.
- Keine dokumentierte **Idempotenzschlüssel-Verarbeitung** zur Deduplizierung von Retries nach Timeout.

**Ursprüngliche technische Empfehlung (inzwischen vom Projektinhaber verworfen):** Ein eigenes Nextcloud-App-Backend mit transaktionalen Endpunkten hätte stärkere Konsistenzgarantien. **Aktueller Beschluss:** Nextcloud Tables ohne eigenes Backend. Die Korbiva-Clients sollen ihre Schreibvorgänge über zwei Flags in einer zentralen Tabellenzeile koordinieren; der Ansatz benötigt Tests und besondere Recovery-/Journalmaßnahmen. Siehe [Schreibsperre](SCHREIBSPERRE.md).

## Versions-/Quellenlage

- App Store, Tables-Releases: https://apps.nextcloud.com/apps/tables/releases  
  Release 2.4.0 vom 29.10.2026, unterstützte Versionen >=33,<37.
- API-Wiki: https://github.com/nextcloud/tables/wiki/API  
  Verweist für Tables >=0.7 auf das OpenAPI-Dokument.
- OpenAPI: https://raw.githubusercontent.com/nextcloud/tables/main/openapi.json
- API-Routen: https://github.com/nextcloud/tables/blob/main/appinfo/routes.php
- REST-Controller: https://github.com/nextcloud/tables/blob/main/lib/Controller/Api1Controller.php
- Zeilen-Service: https://github.com/nextcloud/tables/blob/main/lib/Service/RowService.php
- Mapper: https://github.com/nextcloud/tables/blob/main/lib/Db/Row2Mapper.php

Der Quellcode wurde auf dem GitHub-Standardbranch analysiert. **Zusätzlich wurde der Row-Update-Controller mit dem Release-Tag `v2.4.0` abgeglichen:** Auch dort erwartet `updateRow(int $rowId, ?int $viewId, $data)` weder eine Version noch ein ETag und reicht die Zellwerte unverändert an `RowService::updateSet()` weiter. Vor Implementierung muss die tatsächlich auf dem Zielserver installierte Tables-Version geprüft werden. API-/Verhaltensänderungen bleiben möglich.

Release-Quellcode: https://github.com/nextcloud/tables/blob/v2.4.0/lib/Controller/Api1Controller.php

## API: bestätigte Grundoperationen

Aus den Routes und dem Controller:

| Operation | Methode | Tabellen-Route nach `/apps/tables` | Bewertung |
| --- | --- | --- | --- |
| Alle Tabellen | GET | `/api/1/tables` | vorhanden |
| Zeilen einer Tabelle | GET | `/api/1/tables/{tableId}/rows` (limit/offset) | vorhanden |
| Einzelne Zeile | GET | `/api/1/rows/{rowId}` | vorhanden |
| Zeile anlegen | POST | `/api/1/tables/{tableId}/rows` | vorhanden |
| Zeile aktualisieren | PUT | `/api/1/rows/{rowId}` | vorhanden |
| Zeile löschen | DELETE | `/api/1/rows/{rowId}` | vorhanden |
| Freigaben anzeigen/erstellen/ändern | GET/POST/PUT | `/api/1/tables/{tableId}/shares`, `/api/1/shares...` | vorhanden |

Hinweis: Übliche Nextcloud-URL wird aus dem Nextcloud-Basispfad und diesen App-Routen zusammengesetzt, ggf. mit `index.php` je nach Webserver-Rewrite. **Keine Endpunkte/Zugangsdaten des privaten Servers hier speichern.**

- Der Controller nimmt Spalten-IDs und gewünschte Werte entgegen. `updateRow()` bildet sie auf `rowService->updateSet(...)` ab; keine erwartete Revision/ETag-Bedingung im öffentlichen Methodenparameter oder im sichtbaren Updatepfad.
- Der `RowService::updateSet()` lädt eine Zeile, verändert gewünschte Zellwerte und ruft `row2Mapper->update()` auf. Eine atomare Delta-Berechnung mit konkurrierendem Request ist nicht Bestandteil dieses API-Pfads.
- Es gibt in Tables interne DB-Transaktionsmechanismen für einzelne Implementierungsdetails. Das **ersetzt keine transaktionale Korbiva-Geschäftsoperation über mehrere Zeilen/Tabellen**.
- Tabellen-/View-Freigaben bieten getrennte Rechte für Read/Create/Update/Delete/Manage. Geteilte Nextcloud-Ordner sind **nicht** dasselbe wie Tables-Freigaben.

## Kritische Testszenarien und Risiko

1. **Zwei gleichzeitige Mengenerhöhungen:** Handys lesen 2 L und senden 3 L bzw. 4 L; ohne atomaren Delta-Update-/Versionsschutz kann eine Änderung verloren gehen. Gewünscht: 5 L.
2. **Gleichzeitiges Anlegen desselben Produkts:** Zwei Clients könnten getrennte Zeilen erzeugen; ein eindeutig erzwungener Schlüssel + transaktionales Upsert wäre erforderlich.
3. **Mengenänderung während Abhaken:** Ein altes Abhakereignis darf nicht versehentlich eine neuere Menge als vollständig gekauft archivieren.
4. **Einkaufsabschluss:** Gekaufte Einträge übertragen, offen lassen, Verlauf sichern, aktive Einträge bereinigen – alles konsistent als *eine* Operation.
5. **Restore:** Idempotente Wiederherstellung ohne Überschreiben zwischenzeitlicher Änderungen und ohne doppelte Kaufstatistik.
6. **Timeout nach Schreibaufruf:** Wiederholung darf Mengen nicht zweimal erhöhen oder einen Kauf doppelt archivieren.

Client-seitiges „vorher noch einmal lesen“ garantiert **keine** Konfliktfreiheit, weil zwischen Lesen und Schreiben ein zweites Gerät ändern kann. Ein reiner `version`-Wert als Tabellenzelle genügt ebenfalls nicht, solange der Server die erwartete Version nicht **atomar** prüft.

## Empfohlene Architektur

```text
Galaxy S10/S25 (native Android/Kotlin/Compose)
       | HTTPS, Nextcloud Login Flow v2 / App-Passwort
       v
Nextcloud (vorhandener Server, Benutzerkonten und Berechtigungen)
       |
       +-- kleine App "korbiva" mit eigenen OCS/REST-Endpunkten
       |     - autorisieren, validieren, Konflikte prüfen
       |     - Mengen atomar ändern, idempotente Operationen
       |     - Einkaufsabschluss/Restore transaktional ausführen
       |
       +-- eigene Korbiva-Tabellen in vorhandener Nextcloud-DB
```

### Minimale API-Operationen (Design, noch nicht implementiert)

- `GET /.../state?since=...` – Änderungen oder Zustand für aktiven Client (inkl. revisionsbasiertem Diff)
- `POST /.../entries` – Artikel hinzufügen/upsert, mit `operationId`, Transaktion und Eindeutigkeitsbedingung
- `POST /.../entries/{id}/adjust-quantity` – Delta-Änderung atomar, `operationId`
- `PUT /.../entries/{id}` – absolute Bearbeitung **mit erwarteter Version**, bei Konflikt 409 oder 412
- `POST /.../entries/{id}/check` / `uncheck` – idempotenter Zustandswechsel, nur nach 2s lokalem Undo-Fenster
- `POST /.../trips/{id}/finish` – atomarer Abschluss aller bestätigten Käufe; offene Posten behalten
- `POST /.../trips/{id}/restore` – konfliktbewusst, idempotent und revisionsgesichert
- `GET /.../history`, `GET /.../catalog`, `GET /.../stores`

Diese URLs sind **konzeptionelle Routen**, keine bestehenden Nextcloud- oder Tables-Endpunkte.

### Sicherheitsregeln

- Nextcloud-Konto/gerätespezifisches Langzeit-App-Passwort via Login Flow v2.
- Server prüft Mitgliedschaft/Berechtigung in einer **konfigurierbaren** gemeinsamen Gruppe oder projektbezogenen Freigabe; **keine hardcodierten Benutzer oder Zugangsdaten**. Auch Listen- und Ereigniszugehörigkeit serverseitig erzwingen.
- Nextcloud-Datenbank abstrahiert über `OCP\IDBConnection` und Migrationen, keine separate Datenbank.
- Transaktionen, DB-Uniqueness, erwartete Revisionen, Idempotenzschlüssel, optional Sperrung auf Session-/Listenebene. DB-Treiberunterschiede (PostgreSQL/MySQL/SQLite) prüfen.
- HTTPS/TLS, Input-Validierung, sparsames Logging, Schutz gegen CSRF für browserbasierte Sessionzugriffe, keine Secrets in Git.
- Polling nur aktive Vordergrund-App; 3–5s Ausgangswert, kein Hintergrundsync.
- 2s Rückgängig-Frist bleibt rein lokal; zweites Gerät sieht erst persistierten Zustand.
- Offline v1 nur Lesemodus bei Verbindungsverlust; ausstehende, bereits gesendete Operationen sicher auflösen.

## Aufwand/Trade-offs

**Reine Tables-API**: sehr wenig Servercode, Verwaltung in Nextcloud sichtbar. Aber für Korbivas verbindliche Konsistenzregeln fehlen öffentliche atomare Business-Operationen.

**Eigene kleine Nextcloud-App**: mehr Initialcode und Wartung bei Nextcloud-Upgrades, aber für eine kompakte Liste mit zwei Geräten überschaubar. Konsistenz, Historie, Undo, Login/Berechtigungen lassen sich gezielt und testbar implementieren. Weiterhin keine externen Serverdienste. **Empfohlen.**

## Nächster Schritt

1. **Bereits entschieden:** Datenspeicherung in Nextcloud Tables behalten, keine eigene Nextcloud-App für v1.
2. Den Entwurf der [Zwei-Flag-Schreibsperre](SCHREIBSPERRE.md) mit zwei Testkonten in isolierter Nextcloud 34 testen (insbesondere Read-Frische, Kollisionen, Crash- und Timeoutfälle).
3. Datenmodell und Tables-basiertes Operationsjournal für idempotente Wiederholung sowie Wiederaufnahme von Archiv-/Restore-Vorgängen spezifizieren.
4. Automatisierte parallele Schreibtests, Auth-/Freigabetests, Archiv-/Restore-Tests.
5. Nur bei bestandenen Tests Android-Schreiblogik als zuverlässig behandeln; bei Testfehlern vor Umsetzung eine andere Tables-basierte Konfliktstrategie entwickeln.

**Einschränkung:** Keine Aussage über den tatsächlichen Installationsstatus der App Tables auf dem privaten Server; dafür ist ein Testzugang oder eine lokale Versions-/Konfigurationsprüfung erforderlich.

## Fortsetzung am 12.11.2026 – lesender API-Smoke-Test vorbereitet

**Verifiziert am öffentlichen Release-Quellcode:** Im Tag **v2.4.0** von `nextcloud/tables` wurden die tatsächlichen Routen in `appinfo/routes.php` erneut geprüft. Unter `/apps/tables/api/1` sind die Endpunkte für Tabellenliste, einzelnes Tabellenschema `/tables/{tableId}/scheme`, Spalten `/tables/{tableId}/columns`, paginierte Zeilen `/tables/{tableId}/rows` und Tabellenfreigaben `/tables/{tableId}/shares` vorgesehen. Zusätzlich existieren neuere API-v2-/OCS-Routen; v1 ist für den ersten minimalen Lesetest ausreichend. **Der tatsächlich installierte Tables-Stand ist weiterhin auf dem Nextcloud-LXC zu ermitteln.**

**Fertiggestellt:** Ein kleiner **Python-3-Testclient mit Standardbibliothek** liegt unter [`tools/nextcloud_api_check.py`](../tools/nextcloud_api_check.py); Anleitung [`API-READONLY-TEST.md`](API-READONLY-TEST.md). Der Client fragt App-Passwörter verdeckt im Terminal ab, verifiziert HTTPS, folgt keinen Redirects und sendet ausschließlich GET bzw. optional PROPFIND. Er druckt keine Tabellenzellen und enthält keine fest eingebauten Servernamen, Benutzer oder Secrets. Der Test kann nacheinander für beide Konten durchgeführt werden.

**Noch nicht durchgeführt:** Authentifizierte Requests gegen die private Nextcloud, tatsächliche Lese-/Freigaberechte für beide Konten, Speicherung/Änderung/Löschung von Testzeilen, Sperr- und Kollisionstests. Die neue Datei ist **kein Resultat eines Live-Tests**; die bisherigen Grenzen bei CAS/Transaktionen/Idempotenz bleiben bestehen.

**Wichtig zum vorhandenen `files_lock`:** Laut Nextcloud-Dokumentation unterstützt die App native WebDAV-Token-Locks und liefert über OCS-Capabilities entsprechende Merkmale. Standardmäßig können Locks **unbegrenzt** bestehen bleiben (`lock_timeout = -1`), wenn kein abweichender Wert gesetzt wurde. Für eine spätere Korbiva-Sperre sind deshalb Token-Handling, Abbruch-/Recovery-Regeln und zwei echte Nutzerkonten erforderlich. Der rein lesende Probeclient testet bewusst **keinen** LOCK/UNLOCK. Quelle: https://github.com/nextcloud/files_lock/blob/main/README.md

## Live-Status 12.11.2026 – erste nur lesende Prüfung

**Nutzerseitig ausgeführter Test am echten Nextcloud-LXC:** Im Browser wird die App **Tables 2.4.0** angezeigt. Das nur lesende Skript `tools/nextcloud_api_check.py` meldet:

| Schritt | HTTP | Ergebnis |
| --- | --- | --- |
| `GET status.php` | 200 | Nextcloud **34.0.5** bestätigt, **keine Anmeldung erforderlich** |
| `GET ocs/v2.php/cloud/capabilities?format=json` | 401 | Authentifizierung nicht erfolgreich |
| `GET apps/tables/api/1/tables` | 401 | Authentifizierung nicht erfolgreich; keine Aussage über Tabellenrechte/-inhalt möglich |

**Diagnose:** 401 an mehreren authentifizierten Endpunkten deutet zunächst auf falschen Nextcloud-Anmeldenamen / fehlerhaftes oder widerrufenes App-Passwort bzw. einen nicht bis PHP durchgereichten `Authorization: Basic`-Header hin. Eine fehlende Tables-Freigabe oder fehlende Tabelle wird daraus **nicht** abgeleitet. Nächster Test: mit Nextcloud-Kontoname (nicht Linux-Benutzer) und frisch erzeugtem gerätespezifischen App-Passwort erneut durchführen. Bei weiterem 401 Nextcloud-Log auf Hinweise zu fehlendem Authorization-Header prüfen und ggf. Reverse-Proxy-/Webserver-Konfiguration diagnostizieren. **Keine Passwörter oder vollständigen Authorization-Header im Chat/Git protokollieren.**

Der Login, Tabellenzugriff und Zwei-Konten-/Schreibsperrtest bleiben bis zu einem erfolgreichen authentifizierten GET offen. Es wurden keine Tabellen angelegt oder geändert.

## Live-Status 12.11.2026 – erfolgreicher lesender Zugriff

**Bestätigte Rückmeldung vom Nutzer nach Erstellung eines separaten App-Passworts (Nextcloud-LXC):**

| Prüfung | HTTP / Ergebnis |
| --- | --- |
| `GET /status.php` | 200, Nextcloud **34.0.5** |
| `GET /ocs/v2.php/cloud/capabilities?format=json` | 200, Tables **2.4.0**, Files-Locking Capability **1.0** |
| `GET /apps/tables/api/1/tables` | 200, **eine sichtbare Tabelle**, Table-ID **1** |
| `GET .../tables/1/scheme` | 200 |
| `GET .../tables/1/columns` | 200, **4 Spalten** |
| `GET .../tables/1/rows?limit=1&offset=0` | 200, **eine Zeile gelesen** (Inhalt nicht ausgegeben) |
| WebDAV `PROPFIND /remote.php/dav/` (Depth 0) | **207 Multi-Status** |

**Einordnung:** Die ursprünglichen 401 bei OCS und Tables sind mit dem neu erstellten App-Passwort verschwunden. Damit sind **Basic-Auth-Verarbeitung und Tables-Lesezugriff für ein Nextcloud-Konto** praktisch bestätigt. Für diesen Weg ist aktuell keine Proxy-Konfigurationsänderung erforderlich. Der genaue Tabellenname und die Feldtypen von Table-ID 1 wurden vom Prüfskript noch nicht ausgegeben. **Nicht annehmen**, dass dies bereits eine Korbiva-Tabelle ist; das vorgesehene Korbiva-Schema mit zehn Tabellen ist noch nicht auf dem Zielserver nachgewiesen. Die Existenz einer sichtbaren Tables-Tabelle ist auch kein Test für Schreibrechte oder Zugang des zweiten Kontos. `Files-Locking: 1.0` und PROPFIND 207 beweisen **nicht** gegenseitiges WebDAV-LOCK/UNLOCK oder sicheren Schutz der Tables-Änderungen. Login Flow v2 wurde ebenfalls noch nicht live durchlaufen; getestet wurde App-Passwort/Basic Auth.

**Nächste Schritte:** (1) mit zweitem Nextcloud-Testkonto denselben nur lesenden Check ausführen und vergleichen, ob Table-ID 1 sichtbar ist, falls sie bewusst geteilt wurde; (2) mit dem Besitzerkonto optional `--table-id 1 --shares` testen, wobei 403 bei der Freigaben-API allein nicht als fehlendes Leserecht gilt; (3) vor Korbiva-Setup getrennt die richtige gemeinsam freigegebene Dateninstanz und ihre Spalten zuordnen; (4) WebDAV-Lock und Tables-Schreibzugriffe ausschließlich mit ausdrücklich vereinbarten isolierten Testdaten untersuchen. Keine produktiven Daten geändert.

## Live-Status 12.11.2026 – zweites Konto erfolgreich getestet

**Zweiter identisch ausgeführter, nur lesender Test (Nextcloud-Testkonto „Test-User“):**

| Prüfschritt | Ergebnis |
| --- | --- |
| Nextcloud `status.php` | HTTP 200, Nextcloud **34.0.5** |
| OCS Capabilities | HTTP 200, Tables **2.4.0**, Files-Locking **1.0** |
| Tables v1: Tabellenliste | HTTP 200, **eine sichtbare Tabelle mit ID 2** |
| Tabellen-ID 2: Schema, 4 Spalten, 1 Zeile | jeweils HTTP 200 |
| WebDAV PROPFIND Depth 0 | HTTP 207 |

**Kontenvergleich:** Das zuvor geprüfte erste Nextcloud-Konto sah **Tabelle-ID 1** mit 4 Spalten und einer gelesenen Zeile; das zweite Konto sieht ausschließlich **Tabelle-ID 2** mit 4 Spalten und einer gelesenen Zeile. Daher ist **noch keine gemeinsam sichtbare Tabelle nachgewiesen**: Die ID ist serverweit für unterschiedliche Tabellen verschieden. Es kann sich um zwei benutzereigene, nicht geteilte Tabellen handeln. Der zugrundeliegende fachliche Tabelleninhalt wurde aus Datenschutzgründen nicht ausgegeben; keinesfalls von ähnlicher Spaltenzahl auf gemeinsamen Datenbestand schließen.

**Bewertung:** API-Authentifizierung, die Tabellenlese-API und WebDAV sind nun **für beide Konten** praktisch bestätigt. Das ist **kein** Test für gemeinsam freigegebene Tables-Daten, Create/Update/Delete-Berechtigungen, WebDAV-LOCK/UNLOCK oder erfolgreiche Korbiva-Schemaerkennung. Der offizielle Android-Login-Flow-v2 wurde weiterhin nicht live getestet – das Prüfskript nutzt manuell erzeugte App-Passwörter.

**Empfohlener nächster isolierter Test:** Eine **dedizierte, ungefährliche Testtabelle** durch ein Konto anlegen (erst nach bewusster Freigabe) und in Nextcloud Tables direkt mit dem zweiten Benutzer teilen, zunächst nur Leserecht. Das zweite Konto soll dann beim erneuten Skriptlauf **dieselbe neue Tabellen-ID** sehen; die vorhandenen Tabellen 1 und 2 bleiben unberührt. Optional den Test mit `--table-id <gemeinsame-id> --shares` auf dem Besitzerkonto prüfen. **Erst danach** in derselben isolierten Testumgebung Schreibrechte/Sperrkoordination untersuchen.

## Live-Status 12.11.2026 – gemeinsam freigegebene Tabelle sichtbar

**Nutzerseitiger neuer, nur lesender Test nach Anlage einer separaten gemeinsamen Testtabelle in Nextcloud Tables:**

| Account | GET Tabellenliste (HTTP 200) | Tabellen |
| --- | --- | --- |
| Thomas | 2 sichtbare Tabellen | IDs **1, 3** |
| Test-User | 2 sichtbare Tabellen | IDs **2, 3** |

Beide Konten haben Nextcloud **34.0.5**, Tables **2.4.0** und Files-Locking Capability **1.0** gemeldet. OCS-Capabilities und Tables-Tabellenliste antworteten jeweils HTTP 200; bei beiden funktionierte WebDAV-PROPFIND am Server (207). **Gemeinsame Tabelle mit ID 3 wurde damit unter beiden Konten nachgewiesen** – erstmals dieselbe Tabellen-ID in der API-Liste. Die vorherigen benutzereigenen Tabellen ID 1 und ID 2 bleiben getrennt.

**Wichtige Einschränkung:** Das Skript wählte ohne `--table-id` die jeweils erste sichtbare Tabelle und prüfte daher bisher nur Tabelle 1 (Thomas) bzw. 2 (Test-User) auf Schema/Spalten/Zeilen. Die konkrete Tabelle **3 wurde zwar aufgelistet, aber ihre Schema-/Zeilenleserechte wurden noch nicht separat geprüft**. Auch Rechte zum Anlegen, Bearbeiten und Löschen wurden nicht getestet. Bisher wurde **kein** Tabellen-Schreibvorgang und **kein** WebDAV-LOCK/UNLOCK durchgeführt. Diese Testtabelle ist nicht das fertige Korbiva-Schema (zehn geplante Tabellen).

**Nächster sicherer Prüfaufruf mit beiden Konten:** `python3 nextcloud_api_check.py --table-id 3`. Für das besitzende Konto zusätzlich optional `--shares`; ein 403 beim Freigaben-Endpoint kann am getrennten Manage-Recht liegen. Danach erst gesonderte, autorisierte Schreib-/Sperrtests mit Testdaten planen. Die Tabellen-ID 3 ist eine **lokale Test-ID**, keine in Kotlin fest einzutragende Konstante.


## Live-Status 12.11.2026 – gemeinsame Tabelle 3 direkt geprüft

**Rückmeldung des Nutzers aus dem nur lesenden Prüfskript:** Beide Konten haben die zuvor geteilte **Testtabelle ID 3 direkt** mit `--table-id 3` erfolgreich abgefragt (Nextcloud 34.0.5, Tables 2.4.0).

| Konkreter GET | Thomas | Test-User |
| --- | --- | --- |
| Sichtbare Tabellen | 1, 3 | 2, 3 |
| Tabellenschema für ID 3 | HTTP 200 | HTTP 200 |
| Spalten für ID 3 | HTTP 200, **0 Spalten** | HTTP 200, **0 Spalten** |
| Zeilen für ID 3 | HTTP 200, **0 Zeilen** | HTTP 200, **0 Zeilen** |
| Freigaben von ID 3 (`--shares`) | HTTP 200, **1 Freigabe** | nicht geprüft |

**Fazit:** Der **gemeinsame Tabellen-Lesezugriff** ist für beide Konten praktisch bestätigt, und das Besitzerkonto kann die eine Freigabe über die API lesen. Die neue Tabelle ist derzeit vollständig **leer und spaltenlos**, deshalb können fachliche Feldzuordnung, Zellwerte und Schreibrechte daraus noch nicht geprüft werden. Der Test führte keine POST-/PUT-/DELETE-Anfragen und keine WebDAV-LOCK-/UNLOCK-Anfragen aus. `Files-Locking: 1.0` zeigt die Capability, aber nicht, dass der korrekte Schreibschutz in Korbiva funktioniert.

**Nächster isolierter Test:** Auf der ausdrücklich als Test angelegten Tabelle 3 einen unkritischen technischen Textspaltennamen (beispielsweise `probe_value`, **nur in Tabelle 3**) einrichten; dann gezielt mit beiden Konten die Create/Update/Delete-Rechte anhand **eigens erstellter und wieder entfernbarer Testzeilen** prüfen. Vor tatsächlichen Schreibaufrufen den Testumfang ausdrücklich bestätigen. **Vorrangig für die Mehrbenutzer-Sicherheit** danach die alternative WebDAV-LOCK/UNLOCK-Koordination mit einer eigens geteilten Testdatei bei beiden Konten untersuchen. Vor einem solchen Nachweis keine produktiven Korbiva-Schreibfunktionen freigeben.

**Keine produktiven Einkaufsdaten verändert.**


## 12.11.2026 – isolierter Schreibtest für Tabelle 3 freigegeben

Der Nutzer hat ausdrücklich bestätigt, dass die **leere gemeinsame Testtabelle ID 3** für gezielte Schreibtests verwendet werden darf. Das ist keine Freigabe für produktive Tabellen 1/2 oder andere Nextcloud-Daten.

Ein separates Testwerkzeug wurde auf dem GitHub-Branch `test/nextcloud-tables3-crud` in [Pull Request #2](https://github.com/Bhomas86/Korbiva/pull/2) vorbereitet; vollständige Anleitung [`docs/TABLES-CRUD-TEST.md`](https://github.com/Bhomas86/Korbiva/blob/test/nextcloud-tables3-crud/docs/TABLES-CRUD-TEST.md). Es arbeitet **ausschließlich auf Tabelle 3**, setzt eine vorangehende Leereprüfung und explizite lokale Bestätigung voraus, legt optional eine harmlose Text-Testspalte an und prüft Create/Read/Update/Delete mit zwei unterschiedlich angemeldeten Nextcloud-Konten in beiden Richtungen. Neue Testzeilen werden per UUID-Marker kenntlich gemacht und nach Kontrolle wieder entfernt. Die Testspalte bleibt für weitere Prüfungen bestehen.

**Noch kein Live-Schreibtest erfolgt:** Die Skriptentwicklung und die simulierten Unit-Tests sind von einer echten Ausführung gegen Nextcloud zu unterscheiden. Der zugehörige GitHub-Actions-Testlauf mit Python 3.12 war erfolgreich: [Workflow](https://github.com/Bhomas86/Korbiva/actions/runs/43291813946). Als nächste Handlung kann das Skript nach lokaler Nutzerbestätigung auf dem Nextcloud-LXC ausgeführt werden. Ein 403 vom Test-User bedeutet eventuell nur fehlende Create/Update/Delete-Rechte in der Tables-Freigabe. Die beiden großen nächsten Technikrisiken (konkurrierende Änderungen, WebDAV-LOCK und Journaling) bleiben **ungelöst**.

## 12.11.2026 – gemeinsamer CRUD-Livetest erfolgreich

**Nutzerseitig real durchgeführter, ausdrücklich autorisierter Test ausschließlich auf gemeinsamer Nextcloud-Tabelle ID 3:** Das Skript `tools/nextcloud_crud_test.py --execute` wurde mit den zwei getrennten Nextcloud-Konten Thomas und Test-User ausgeführt. Nach Bestätigung mit `JA` meldete es:

| Prüfschritt | Resultat |
| --- | --- |
| Beide Konten sehen Tabelle 3 | OK |
| Tabelle 3 vor dem Test ohne Zeilen | OK |
| Bereits vorhandene Testspalte erkannt | OK |
| Thomas legt eigene Testzeile **ID 17** an | OK |
| Beide Konten lesen Zeile 17 | OK |
| Test-User ändert Zeile 17; Thomas bestätigt neuen Wert | OK |
| Test-User löscht Zeile 17 | OK |
| Test-User legt neue Testzeile **ID 18** an | OK |
| Beide Konten lesen Zeile 18 | OK |
| Thomas ändert Zeile 18; Test-User bestätigt neuen Wert | OK |
| Thomas löscht Zeile 18 | OK |
| Test-Endergebnis | **Alle Tests erfolgreich** |

**Einordnung:** Nachweis von **sequenziellem** Erstellen, Lesen, Ändern und Löschen durch beide Benutzer an derselben geteilten Tables-Tabelle. Die eigens für Testzwecke erstellten Zeilen 17 und 18 sind laut erfolgreicher Skriptprüfung gelöscht; die einzelne harmlose Testspalte bleibt bestehen. Tabellen 1 und 2 wurden nicht verändert. Keine realen Zugangsdaten wurden veröffentlicht.

**Nicht getestet:** gleichzeitige konkurrierende Änderungen, atomare Versionskontrolle/CAS, mehrstufige Journaling-Recovery, tatsächliche WebDAV-LOCK/UNLOCK-Unterstützung und Wirksamkeit einer WebDAV-Dateisperre für Tables-Operationen. Die WebDAV-Sperre schützt **nicht von selbst** Schreibzugriffe auf Tables; nur ein von beiden Clients konsequent befolgtes und nachweislich exklusives Koordinationsprotokoll könnte diese serialisieren. Vor produktiven Korbiva-Schreibfunktionen müssen genau diese Punkte weiter abgesichert werden.

Nächste isolierte Prüfung: WebDAV-Sperrverhalten auf **einer eigens angelegten, für beide Benutzer zugänglichen Testdatei**; Ergebnis entscheidet, ob ein gemeinsamer Lock-Prozess zuverlässig aufgebaut werden kann. Eine erfolgreiche einzelne Datei-LOCK-Anfrage reicht als Nachweis der Exklusivität nicht aus.


## 12.11.2026 – WebDAV-LOCK-Livetest mit zwei Konten erfolgreich

**Live-Test beim Nutzer gegen seine Nextcloud 34.0.5 nach Freigabe einer separat angelegten Testdatei:** Skript `tools/nextcloud_webdav_lock_test.py --execute` aus [Draft PR #3](https://github.com/Bhomas86/Korbiva/pull/3). Die beiden Accounts sahen dieselbe Datei `korbiva-lock-probe.txt` mit Nextcloud-`fileid` **1060270**, verifiziert durch `PROPFIND` und den eindeutigen Testinhalt. Die App-Passwörter und Lock-Tokens wurden nicht ausgegeben.

| Aktion | Thomas als Halter, Test-User als Gegenkonto | Test-User als Halter, Thomas als Gegenkonto |
| --- | --- | --- |
| Untersperrtes PUT vor dem Test | beide Konten HTTP **204** | beide Konten HTTP **204** |
| Exklusiver nativer WebDAV-`LOCK` | HTTP **200**, Token ermittelt | HTTP **200**, Token ermittelt |
| Konkurrierender `LOCK` des Gegenkontos | HTTP **423 Locked** | HTTP **423 Locked** |
| `PUT` des Gegenkontos ohne Token während Sperre | HTTP **423 Locked** | HTTP **423 Locked** |
| `UNLOCK` durch Sperrinhaber mit Token | HTTP **204** | HTTP **204** |
| Skript-Gesamtauswertung | **Erfolgreich** | **Erfolgreich** |

**Präzise Aussage:** Für zwei getrennte Accounts und eine eindeutig identifizierte geteilte Nextcloud-Datei ist **die kurzfristige Exklusivität nativer, tokenbasierter WebDAV-Sperren** und die bestätigte Freigabe in beiden Richtungen nachgewiesen. Da beide Accounts vorher mit `PUT` schreiben durften, ist der HTTP-423-Nachweis nicht mit einem einfachen fehlenden Bearbeitungsrecht zu verwechseln.

**Nicht nachgewiesen:** längerfristige Sperrdauer, Timeouts, LOCK-Refresh, Verbindungsausfall, Prozessabsturz, echte simultane Erwerbsversuche, Netzpartition, Recovery/Idempotenz, Multi-Table-Transaktionen und Journaling. **Ein WebDAV-LOCK schützt Tables-v1-Zeilen nicht serverseitig.** Die Android-Clients müssen ausnahmslos freiwillig **vor jedem Schreibvorgang** die gleiche gemeinsame Dateisperre erwerben und vor Ablauf erneuern; andernfalls sind konkurrierende Tables-Änderungen weiterhin möglich. Erforderlich ist eine robuste Fail-Closed-Strategie bei unbestätigtem Eigentum/Refresh und eine Wiederaufnahme über Operations-/Journal-Einträge.

**Nächste Empfehlung:** Zuerst Ablauf/Refresh/Crash-Recovery mit derselben isolierten Testdatei prüfen und danach die minimale Korbiva-Schreibtransaktion inkl. gemeinsamer Dateisperre, Versionsvergleich und idempotentem Journal an Tabelle 3 testen. Die Tabellen 1 und 2 wurden nicht verändert.


## 12.11.2026 – erweiterte Resilienzsuite vorbereitet (noch kein Live-Test)

Auf Branch `test/nextcloud-resilience-suite` ([Draft PR #4](https://github.com/Bhomas86/Korbiva/pull/4), gestapelt auf PR #3) ist nun `tools/nextcloud_resilience_test.py` vorbereitet. Es verwendet ausschließlich **Tabelle 3** (die bereits angelegte einzelne Test-Textspalte und eine vor dem Test leere Tabelle) sowie die bereits geprüfte geteilte WebDAV-Testdatei (Datei-ID 1060270). Gesonderte lokale Bestätigung erforderlich; standardmäßig nur lesende Vorprüfung.

Testbereiche: (1) echte parallele LOCK-Anfragen mit 12 Wiederholungen, (2) tokenbasierter WebDAV-Refresh, (3) serverseitiger Ablauf nur bei nachweisbar endlicher Sperre innerhalb des maximalen Testfensters (sonst **SKIP**), (4) simuliertes Aufgeben ohne UNLOCK, (5) kontrolliertes Beenden eines echten **lokalen Test-Clientprozesses** mit Token-Aufbewahrung in der Testaufsicht und anschließender Freigabe, (6) einzeiliges Testjournal INTENT/DONE mit Abbruchinjektion und idempotenter Wiederaufnahme (3 Fälle), (7) gleichzeitige identische logische Tabellenoperation mit beschränktem Retry nach 423, keine Dublette. Keine Änderung anderer Tabellen/Dateien.

**Die echten Ergebnisse liegen noch NICHT vor.** GitHub Actions hat **16 Offline-Tests** bestanden: [Workflow-Run](https://github.com/Bhomas86/Korbiva/actions/runs/43307737989). Eine erfolgreiche Skriptausführung beweist noch nicht Multi-Table-Transaktionsatomarität, verteilte Netzwerkpartition/Serverausfall oder die spätere Android-Recovery; diese Grenzen bleiben explizit bestehen. Ausführliche Anleitung in [`docs/RESILIENZTEST.md`](https://github.com/Bhomas86/Korbiva/blob/test/nextcloud-resilience-suite/docs/RESILIENZTEST.md).


## 12.11.2026 – Resilienzsuite unter parallelem LOCK mit UNLOCK-Fehler gestoppt

**Nutzerseitiger Live-Test:** Der aktualisierte Lesevorlauf von `tools/nextcloud_resilience_test.py` war zunächst erfolgreich: **dieselbe WebDAV-Testdatei fileid 1060270** in beiden Konten, **Tabelle 3 leer**, vorhandene Testspalte **ID 9**. `--execute` wurde mit `JA` bestätigt, stoppte jedoch schon in **Phase 1 „Paralleler exklusiver Sperrerwerb: 12 Runden“** mit:

```
ABBRUCH / SICHERHEITSSTOPP: Sperre nicht sicher bereinigt: UNLOCK fehlgeschlagen
```

**Wichtig:** Das alte Skript gab weder die Runde noch die HTTP-Codes der beiden konkurrierenden LOCK-Anfragen und des betroffenen UNLOCK aus. Deshalb lässt sich **nicht** entscheiden, ob ein echter Exclusivity Race (zwei erfolgreiche Locks), ein Problem mit Sperrtoken/Shared-URL, ein transienter Fehler oder ein alter anderer Lock vorlag. **Die Journal- und Tables-Schreibtests wurden in diesem Lauf nicht begonnen; keine Testzeilen geändert.** Ein möglicherweise verbliebener WebDAV-Dateilock auf der einzigen Testdatei ist bis zur sicheren Diagnose offen.

**Sicherheitsvorgehen:** Keinen erneuten `--execute`-Versuch, keine pauschale Sperrenbereinigung und keine Deaktivierung des Files-Lockings. Auf dem Branch `test/nextcloud-resilience-suite` wurde `--lock-diagnostics` ergänzt, damit beide Konten den aktuellen Sperrtyp, Besitzerrolle, Editor und Timeout **ausschließlich per PROPFIND** lesen können, ohne Lock-Token und Benutzerkennungen auszugeben. Außerdem meldet `lock_race` nun Runden- und HTTP-Status, falls nach behobener Sperrsituation eine erneute, bewusst freigegebene Live-Prüfung gewünscht ist. Jede UNLOCK-Antwort wird nach einer künftigen Probe zusätzlich gegen den tatsächlichen Lock-Status geprüft.

**Befundstatus:** WebDAV-Exklusivität **sequenziell** positiv (früherer Test); Exklusivität bei **gleichzeitigem** Erwerb und robuste Sperrenfreigabe derzeit **nicht bestätigt / problematisch**.


## 12.11.2026 – Parallel-Lock-Fehler nachgewiesen (2× HTTP 200)

**Live-Befund gegen das tatsächliche Nextcloud-System** auf derselben WebDAV-Testdatei `korbiva-lock-probe.txt`, ID **1060270**:

```
Parallele exklusive LOCKs, Runde 1
Thomas: LOCK HTTP 200, Token vorhanden
Test-User: LOCK HTTP 200, Token vorhanden
Thomas: UNLOCK HTTP 500
Test-User: UNLOCK HTTP 204
Nachher: Datei gesperrt, Typ=2, Besitzer=Thomas, Timeout=120 s
```

**Exklusivität bei gleichzeitiger Ausführung ist damit widerlegt.** Der frühere sequentielle positive Test kann **nicht** als Sicherheitsnachweis für Korbivas Mehrbenutzermutationen verwendet werden. Die Testsuite stoppte vor irgendeinem Tables-Schreibtest; Tabelle 3 blieb unverändert. Keine Datenverluste festgestellt; eine temporär aktive Sperre auf der getrennten Testdatei war nach dem Abbruch sichtbar.

**Plausible Quellcodeursache in `nextcloud/files_lock`:** `LockService::lock` liest erst Sperrstatus und legt danach ohne ersichtliche atomare Exklusivgarantie einen Eintrag an; die ursprüngliche Migration macht `file_id` nur zum **nicht-eindeutigen** Index (unique nur für Token); `LocksRequest::getFromFileId` gibt bei Duplikaten einen der Lockdatensätze zurück. Das passt zu 2× HTTP 200 und UNLOCK 500, ist aber **nicht durch eine Datenbankinspektion oder einen Versionsvergleich der installierten files_lock-App abschließend bewiesen**.

**Ab sofort:** `--execute` im Branch `test/nextcloud-resilience-suite` ist **vor jeder Anmeldung/Schreibhandlung explizit deaktiviert**; nur `--lock-diagnostics` bleibt verfügbar. Erst den eventuellen alten Lock der **einen** Testdatei sicher klären (`occ files:lock 1060270 --status` auf Nextcloud), dann eine nachweislich atomare Alternative untersuchen. Weder globales Unlock noch Datenbankänderungen ohne isolierte Prüfung. Referenz [Draft PR #4](https://github.com/Bhomas86/Korbiva/pull/4).
