# Korbiva: vorbereitetes Gesamttestpaket

Stand 14.11.2026, API-A–D und AP-10–14. **Zugelassenes Denkmodell: GPT-6.1 Sol · hoch (`high`)**, in dieser Sitzung bestätigt. Alle 43 Prüffälle sind in [catalog.json](catalog.json) mit Reihenfolge, Voraussetzungen, Schritten, Soll-Ergebnis und benötigtem Nachweis hinterlegt. Enthalten sind sämtliche 26 verbindlichen V1-Abnahmefälle. Vorbereitung bedeutet nicht bestanden; die Aufgabenpakete bleiben bis zu ihren echten Nachweisen offen.

**Aktuellster echter Nachweis:** [Parallel-Livetest bestanden](../test-results/parallel-lab-passed-2026-11-14.json), vom Nutzer am 14.11.2026 ausgeführt, Code `c3b90b2`. Sieben Phasen/14 logische Aufträge, ursprüngliche PUT-Intervalle jedes Paars überlappend, exakt 5 und zweiter Posten 1, drei Revisionskonflikte, Kontoakteure/Archiv/Replay geprüft. Zusammen mit dem [bestandenen 28-Schritt-Labor](../test-results/model-lab-passed-2026-11-14.json) sind T-07 und der Python-Fach-/Parallelteil von T-08 nachgewiesen. UI-Konfliktentscheidung sowie T-09–14/Android bleiben separat offen. Scope cloud-only, Journal nicht direkt geprüft, App-Schreiben weiterhin gesperrt. Erfolgreiche Läufe nicht routinemäßig wiederholen oder neu planen.

**Nächster offener Test:** T-09, effektive Konto-/Geräterechte nach [BETRIEBSTESTS](BETRIEBSTESTS.md#t-09-identität-und-rechte). Bereits lesend bestätigte Struktur und Betreiber-ACL-Review nicht mit vollständig bestandenen Schreib-/Änderungs-/Löschsperren gleichsetzen. Vorhandenen Laborbestand/Nachweise erhalten; keine State-/Receipt-Überschreibprobe oder ungeplante Dateien in der laufenden Queue.


**Aktueller T-09-Teilnachweis:** [Leseaudit auf dem LXC bestanden](../test-results/acl-audit-passed-2026-11-14.json), 14.11.2026, Code `b2b6867`. Alle sichtbaren Rechte nach Betreiberkorrektur passend, beide eigenen Geräte-Inboxes Read/Create; drei verborgene B-Ressourcen und HTTP-Negativproben weiter offen. Erfolgreichen Leseaudit nicht ohne Anlass wiederholen; vollständigen T-09-Fall nicht als erledigt markieren.

**T-09 vollständig ausführbar vorbereitet:** [Folgetest](../WORKER-T09-COMPLETE.md), `nextcloud_t09.py --use-sudo --operator-sudo`: Standard-occ `/var/www/nextcloud/occ` und `www-data` vom Nutzer bestätigt, Groupfolder-ID aus dem verifizierten Mount lesen, drei effektive Denials serverseitig prüfen, 55 HTTP-Schritte nur an neuen reservierten Dateien. Eigener Laborworker muss pausieren; ursprüngliche DB/IDs/Clientdateien bleiben erhalten. Drei neue unveränderliche Nachweisdateien bleiben in State/Receipts, zwei eigene Inbox-Proben werden vom Worker-Konto gezielt entfernt. Echte Ausführung weiterhin ausstehend.

Lokaler Nachweis dieses Pakets: [164 Prüfungen bestanden](../test-results/test-suite-offline-2026-11-14.json), keine Fehler oder übersprungenen Fälle, keine Live-Aufrufe. Auch im getrennten Download-Worktree geprüft; keine neuen Android-/Nextcloud-Nachweise daraus ableiten.

Nach Ergänzung der Cloud-Fehlerbehandlung und des Modell-Labors: [aktueller Paketstand 186 Offline-Prüfungen bestanden](../test-results/model-lab-offline-2026-11-14.json). Historische Ergebnisse behalten ihren jeweiligen Code-/Prüfumfang; der neue lokale Erfolg ist kein ausgeführter Labor-Livetest.

## Einmal laden

Im bereits angelegten Testworktree, ohne dessen lokale Änderungen zu überschreiben:

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_test_suite.py --list
```

Python 3.11+ ohne Zusatzpakete und ohne `sudo`. Dieser Diagnosebranch enthält den Worker-/Python-Teststand und die vollständigen Prüfanleitungen, **keinen neu installierten Worker und keine fertige App-Schreibversion**. Android-Befehle gehören in den später geprüften vollständigen App-Checkout. Kein Actions-Lauf wird durch diese Befehle gestartet.

## Jetzt ausführbar

Alle derzeit automatisierbaren Prüfungen auf dem LXC zusammen:

```bash
python3 tools/nextcloud_test_suite.py --phase available
```

Zuerst isolierte Offline-Prüfungen, danach ausschließlich bei Erfolg der bereits vorbereitete echte [Inbox-/Receipt-/Replay-Test](../WORKER-LIVE-INBOX-TEST.md). Zwei App-Passwörter werden nur vor Ort verdeckt abgefragt. Der laufende Testworker bleibt unverändert. Die Live-Phase erzeugt zwei **abgelehnte** Journal-/Receipt-Einträge und erhöht beide Geräte-ACKs um eins; Einkaufsdaten und Fachversion müssen unverändert bleiben. Kein zweiter Writer, kein Deployment, keine ACL-Änderung oder Client-DELETE.

Die Offline-Prüfungen umfassen Fachregeln, Parser, HTTP/ETag, Versions-/ACK-Konflikte, Gerätesperren, Migration, Recovery und vier tatsächliche SIGKILL-Kindprozesse auf temporären Testdateien. Zusätzlich vorbereitet: 1000 exakte Deltas über zwei SQLite-Verbindungen mit jeweils bytegleichem Replay sowie WAL-Backup/Restore inklusive Schutz gegen Zurückschreiben eines älteren Standes. Das ist kein Live-Netz-, Stromausfall- oder Handy-Nachweis.

Nach Diagnose des geschützten Dienstverzeichnisses ist die Live-Phase standardmäßig **cloud-only**, ohne Zugriff auf die aktive SQLite. Beide Snapshots/Receipts/ACKs und unveränderte Fachdaten werden über Nextcloud geprüft. Direkter Journal-/SQLite-Vergleich bleibt ungeprüft; optional `--verify-local-db` nur bei bereits vorhandenem Leserecht. Keine Rechteänderung nötig.

Einzeln ausführbar:

```bash
python3 tools/nextcloud_test_suite.py --phase offline
python3 tools/nextcloud_test_suite.py --phase current
```

`current` verwendet **dieselbe** private Laufdatei wie `nextcloud_worker_inbox_probe.py`. Bei Abbruch denselben Befehl mit gleichem `--run-dir` wiederholen; keine neue Laufdatei/IDs erzeugen und ungeklärte Dateien nicht löschen. Abgeschlossene Läufe erzeugen keine neuen Uploads. Vorhandene Ergebnisse aus Readiness und Kopientest werden aufbewahrt und nicht ohne Anlass erneut ausgeführt. Ausgabe als JSON hier zurückmelden.

Für eine neue private Ergebnisdatei optional `--report-file /freier/pfad/ergebnis.json`; vorhandene Dateien werden nie überschrieben. Keine Secrets oder reale Hosts als Argumente in Befehlsverläufen hinterlegen. `--config`, Konto-Logins und private Passwortdateien entsprechen dem Inbox-Einzelprogramm. Keine Testgeräte-IDs gleichzeitig in weiteren Clients verwenden.

## Geplante Reihenfolge aller weiteren Prüfungen

| Reihenfolge | Fälle | Vorbereitung und Ausführung | Voraussetzung / heutige Grenze |
| --- | --- | --- | --- |
| 1 | T-01–03 | Offline-Suite; Last, Replay, echter Prozessabbruch, WAL-Backup/Restore | Jetzt ausführbar; nur temporäre Testressourcen |
| 2 | T-04–05 | Readiness und Kandidaten-Kopientest | Nutzerberichte vom 14.11.2026 bereits erfolgreich; keine routinemäßige Wiederholung |
| 3 | T-06 | `--phase current` | [Echter Cloud-Nachweis bestanden](../test-results/worker-live-inbox-replay-2026-11-14.json), inklusive zeitlich überlappender Uploads und bytegleichem Replay; kein zusätzlicher SQLite-/Journalnachweis |
| 4 | T-07 | [Isoliertes Labor eingerichtet, Modell 1 für beide Konten bestätigt](../test-results/model-lab-passed-2026-11-14.json) | Bestanden; bestehende DB/Plan/IDs erhalten, keine erneute Einrichtung |
| 5 | T-08–10, T-13 | [28 sequenzielle Fachprüfschritte bestanden](../test-results/model-lab-passed-2026-11-14.json), weitere Rechte-/Protokoll-/HTTP-Ausfälle nach Betriebsanleitung | Python-Fach-/Parallelteil T-08 bestanden; als Nächstes T-09, weitere Prüfungen/native Wiederaufnahme separat offen |
| 6 | T-11–12, T-14 | Echte Dienstabbrüche, externer Restore, Live-Last und Betriebsmessung | Ausschließlich disponierbare Testinstanz und bestätigtes Wartungs-/Lastfenster |
| 7 | T-15 | Echte Browseranmeldung/Lesen auf beiden Handys | Installierbare verbundene APK; nichtleere Fachansicht erst mit Modell 1 |
| 8 | V1-01–26, T-16 | [Android-Abnahme](ANDROID-ABNAHME.md), inklusive Presence/Lernen und Outbox-Recovery | Lokale UI kann vorab geprüft werden; echter Schreibnachweis wartet auf Repository-/UI-/Presence-Anbindung |
| 9 | T-17 | Bedienbarkeit, Sicherheit, Folge-APK/Signatur | Ausgewählte Testgeräte und installierbare Folgeversion |

Die weiteren Phasen lassen sich ohne Seiteneffekte anzeigen. T-07 und die sequenziellen Fach-/Konflikt-/Einkaufsschritte aus T-08 besitzen jetzt zusätzlich das [ausführbare Laborprogramm](../WORKER-MODEL-LAB.md). Einrichtung der Nextcloud-Unterordner und effektive ACL-Prüfung bleiben Betreiberaktionen; weitere Betriebs-/Handyfälle sind manuelle Testfälle:

```bash
python3 tools/nextcloud_test_suite.py --phase isolated-live
python3 tools/nextcloud_test_suite.py --phase android
python3 tools/nextcloud_test_suite.py --phase operations
python3 tools/nextcloud_test_suite.py --phase release
```

Diese Befehle geben nur Schritte/Voraussetzungen aus, starten keine Installation, keinen Dienstabbruch und keine Geräteaktion. Fehlende Presence, vollständige Lernabdeckung und native Schreibanbindung sind Implementierungsaufgaben; Testvorbereitung hebt diese Grenzen nicht auf. Neue Gruppenordner, Benutzer, Freigaben, Produktionsbetrieb, Autostart oder Bereinigung werden aus diesem Testplan nicht automatisch angelegt.

## Gemeinsames Ergebnisprotokoll

Für die spätere gesamte Abnahme eine neue Datei erstellen:

```bash
python3 tools/nextcloud_test_suite.py --make-report ~/korbiva-abnahme.json
```

Jeder Fall beginnt mit `not_run`. Nach der jeweiligen tatsächlichen Prüfung `passed`, `failed` oder `blocked` eintragen. Für passed/failed sind Datum, geprüfter Commit/APK-Stand, anonymisierter Nachweis und beobachtetes Ergebnis Pflicht; blocked braucht einen Grund. In `device_android` für Handytests das konkrete Gerät/Android eintragen. Alte Nutzerberichte dürfen mit ihrem tatsächlichen Datum/Stand referenziert werden; kein Übertragen eines lokalen Erfolgs auf eine Live-Prüfung.

```bash
python3 tools/nextcloud_test_suite.py --validate-report ~/korbiva-abnahme.json
```

Die Validierung prüft Vollständigkeit der Angaben, **nicht** die Wahrheit eingetragener Ergebnisse. Auch bei formal vollständigem Bericht wird keine Schreib-/Produktivfreigabe automatisch erteilt. Originalberichte erhalten, Secrets/URLs/UIDs/Artikelinhalte nicht in das weitergegebene Ergebnisprotokoll übernehmen. Wiederholungen nur bei betroffenen Änderungen, Fehlern oder tatsächlichem neuem Prüfstand.
