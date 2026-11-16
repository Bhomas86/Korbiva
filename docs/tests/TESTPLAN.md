> **Aktualisierung 16.11.2026:** AP11/PR #18 und AP12/PR #19 sind gemergt. Wischgesten und Lernranking sind implementiert, die Paketprüfungen erfolgreich. Schlüssel/Sicherung/Secret-Übertragung sind vom Betreiber bestätigt. Permanenter Release 0.2.1-beta.1 ist erfolgreich signiert/geprüft/veröffentlicht. Offen bleiben echte Geräte-/Rechte-/Updateabnahme und Betriebsnachweise. [Aktueller Status](../PROJEKTSTATUS.md) hat Vorrang vor den historischen Planungs-/Integrationsständen unten.

> **Aktuell 16.11.2026:** AP11-Schreibintegration ist gemergt; die folgenden früheren Blockaden sind historisch. Aktueller AP12-Stand und offene echte Nachweise: [AP12-Abnahme](../AP12-ABNAHME.md).

# Korbiva: vorbereitetes Gesamttestpaket

Stand 14.11.2026, API-A–D und AP-10–14. **Zugelassenes Denkmodell: GPT-6.1 Sol · hoch (`high`)**, in dieser Sitzung bestätigt. Alle 43 Prüffälle sind in [catalog.json](catalog.json) mit Reihenfolge, Voraussetzungen, Schritten, Soll-Ergebnis und benötigtem Nachweis hinterlegt. Enthalten sind sämtliche 26 verbindlichen V1-Abnahmefälle. Vorbereitung bedeutet nicht bestanden; die Aufgabenpakete bleiben bis zu ihren echten Nachweisen offen.

**Aktuellster echter Nachweis:** [T-09 vollständig bestanden](../test-results/t09-complete-passed-2026-11-14.json), Nutzerbericht 14.11.2026, Original `ee06cca`/Wiederaufnahme `875e244`: sichtbare Rechte, drei effektive Denials, 55 logische HTTP-Prüfungen plus vier getrennte 404-Zusatzproben. 412 nicht als Denial gezählt; Fachstand/ACKs/echte Receipts erhalten, Inboxes leer. Drei neue Nachweisdateien bleiben in State/Receipts. Zusammen mit den bestandenen Fach-/Paralleltests sind T-07 und der Python-Teil von T-08 sowie T-09 nachgewiesen. Native Android-Schreibintegration, weitere Betriebs-/Recoveryfälle und direkter Journalvergleich bleiben separat offen.

**Nächster offener Test:** T-10 (Netz-/HTTP-Ausfälle und Wiederaufnahme). Die vollständige persistente native App-Schreibsitzung ist laut Katalog Voraussetzung und noch nicht integriert; zuerst den offenen AP-11-Repository-/Outbox-/UI-/Presence-Pfad vervollständigen. T-11–14 behalten ihre eigenen Betriebsfreigaben/Voraussetzungen. Erfolgreiche T-09-/Fach-/Paralleltests nicht routinemäßig wiederholen; der eigene Laborworker darf nach dem T-09-Erfolg wieder gestartet werden.


**Historischer T-09-Teilnachweis:** [Leseaudit](../test-results/acl-audit-passed-2026-11-14.json) war vor dem Volltest bereits bestanden; die damals noch offenen effektiven Rechte und HTTP-Negativproben sind im oben verlinkten Vollbericht jetzt erledigt. Der ursprüngliche Lesebericht behält unverändert seinen damaligen Scope und t09_complete=false.

**T-09-Ablauf und Nachweise:** [Volltest](../WORKER-T09-COMPLETE.md) und [412-Zusatzproben](../WORKER-T09-412-RESUME.md) dokumentieren den bestandenen Lauf. Ursprüngliche DB/IDs/Clientdateien bleiben erhalten; zwei neue Inbox-Proben wurden gezielt entfernt, drei State-/Receipt-Nachweisdateien bleiben. Keine neue Planung, pauschale Bereinigung oder Wiederholung erforderlich.

Lokaler Nachweis dieses Pakets: [164 Prüfungen bestanden](../test-results/test-suite-offline-2026-11-14.json), keine Fehler oder übersprungenen Fälle, keine Live-Aufrufe. Auch im getrennten Download-Worktree geprüft; keine neuen Android-/Nextcloud-Nachweise daraus ableiten.

Nach Ergänzung der Cloud-Fehlerbehandlung und des Modell-Labors: [aktueller Paketstand 186 Offline-Prüfungen bestanden](../test-results/model-lab-offline-2026-11-14.json). Historische Ergebnisse behalten ihren jeweiligen Code-/Prüfumfang; der neue lokale Erfolg ist kein ausgeführter Labor-Livetest.

## Nächstes App-Update

Der [nummerierte Umsetzungs- und Aufwandsplan](../AP11-NAECHSTES-UPDATE.md) ergänzt die gemeldeten UX-Punkte, dauerhafte Signierung/Updates und die einmalige Geräteübergabe. Das ist Planung für AP-11/AP-12, kein neuer bestandener Test. Offene Entscheidungen werden vor der abhängigen Implementierung einzeln geklärt. Historische Live-Nachweise und der Testkatalog bleiben erhalten.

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
| 5 | T-08–10, T-13 | [28 sequenzielle Fachprüfschritte bestanden](../test-results/model-lab-passed-2026-11-14.json), weitere Rechte-/Protokoll-/HTTP-Ausfälle nach Betriebsanleitung | Python-Fach-/Parallelteil T-08 und T-09 bestanden; T-10 benötigt native Schreibintegration, weitere Prüfungen separat offen |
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
