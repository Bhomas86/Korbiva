
## Sicherheitsstopp vom 12. November 2026: WebDAV-LOCK nicht exklusiv

**Nutzerseitig reproduziert, kritischer Befund (Datei-ID 1060270):**

```text
LOCK Thomas: HTTP 200, Token ja
LOCK Test-User: HTTP 200, Token ja
UNLOCK Thomas: HTTP 500
UNLOCK Test-User: HTTP 204
PROPFIND: Sperre=ja, Typ=2, Besitzer=Thomas, Timeout=120 Sek.
```

Das belegt eindeutig, dass **zwei parallele exklusive LOCK-Anforderungen gleichzeitig Erfolg melden konnten**. Ein Einzeltest hatte dagegen korrekt 200/423/204 ergeben. Nextcloud Tables 3 war vor dem Test leer, Phase 1 brach vor den Tabellen-Schreibphasen ab.

**Der native WebDAV-Lock ist für Korbivas Cross-Account-Mutex damit aktuell nicht geeignet.** Die Testsuite sperrt `--execute` deshalb ab sofort schon **vor** dem Einlesen der Zugangsdaten; `--lock-diagnostics` ist weiterhin verfügbar.

**Quellcode-Hinweis auf mögliche Race-Ursache:** `nextcloud/files_lock` prüft im `LockService::lock()` zuerst `getLockFromFileId()` und legt bei Nichtvorhandensein dann einen Datensatz an. In der ursprünglichen Datenbankmigration ist `file_id` über `addIndex` und **nicht** über `addUniqueIndex` abgesichert (lediglich `token` ist eindeutig). Zwei zeitgleiche Anfragen können möglicherweise beide den Nichtvorhandensein-Pfad nehmen und je einen Datensatz anlegen. `LocksRequest::getFromFileId()` liest anschließend nur einen der passenden Datensätze. Dieser Quellcodepfad ist eine **plausible Erklärung**, aber die exakte installierte `files_lock`-Version und die Datenbankeinträge auf dem Nutzer-Server müssen vor einer endgültigen Ursachenfeststellung geprüft werden. Keine manuellen SQL-Änderungen, Indexänderungen oder pauschalen Unlocks durchführen.

**Sicheres Vorgehen:** Erst `python3 tools/nextcloud_resilience_test.py --lock-diagnostics` ausführen. Falls noch gesperrt, gezielt `occ files:lock 1060270 --status` auf dem echten Nextcloud-Server prüfen. Danach ggf. nach Rücksprache **ausschließlich diese Testdatei** entsperren; keine globale Datei- oder Tabellen-Sperrbereinigung.

Offen: geeignete **serverseitig atomare** Exklusivität für zwei Android-Clients; mögliche Kandidaten erst nach konkretem Nachweis prüfen (beispielsweise eindeutiger datenbankseitiger Schlüssel, atomare `If-None-Match: *`-Dateierstellung, ein kleiner atomarer Koordinationsdienst). Keine dieser Alternativen ist auf diesem System bislang nachgewiesen.

Quellcode:
- https://github.com/nextcloud/files_lock/blob/main/lib/Service/LockService.php#L138-L168
- https://github.com/nextcloud/files_lock/blob/main/lib/Db/LocksRequest.php#L41-L61
- https://github.com/nextcloud/files_lock/blob/main/lib/Db/LocksRequest.php#L100-L108
- https://github.com/nextcloud/files_lock/blob/main/lib/Migration/Version0001Date20191105000001.php#L79-L81


# Korbiva – umfassender Resilienztest (Nextcloud 34 / Tables 2.4.0)

**Status: Werkzeug implementiert und durch Offline-Mocktests geprüft. Es wurde NICHT auf dem Nextcloud-Server des Nutzers ausgeführt.**

**Vorprüfung am 12.11.2026:** Der Nutzer erhielt `Testdatei schon gesperrt – erst klären`, bevor irgendwelche Testschritte ausgeführt wurden. Das neue Skript meldet bei einem solchen Abbruch nun mit **nur lesendem PROPFIND** für beide Accounts: `nc:lock`, `nc:lock-owner-type` (0 Benutzersperre / 1 App-/Editor-Sperre / 2 tokenbasierte Sperre), ob der gemeldete Besitzer das angemeldete Konto ist, mögliche Editor-App-ID und Timeout (0 = unbefristet). Es werden **weder Nutzer-IDs noch Sperrtokens** ausgegeben. Ohne geklärte Sperre niemals einen Schreibtest erneut starten oder Lockdatenbanken pauschal bereinigen.

Bei Typ **1** die Datei in Nextcloud Text/Office auf allen Geräten schließen und den Status erneut prüfen. Bei Typ **0** kann eine manuelle Benutzersperre vorliegen. Typ **2** ist ein nativer WebDAV-Tokenlock und kann nach verlorenem Token bestehen bleiben. Für den unveränderten Testdatei-ID-Wert **1060270** kann ein Nextcloud-Administrator auf der passenden Nextcloud-Installation mit `occ files:lock 1060270 --status` gezielt den Status prüfen. Eine ggf. notwendige **gezielte** Freigabe der einzigen Testdatei ist erst nach Prüfung des Sperrbesitzers/der Editor-App sinnvoll; niemals ganze Tabellen oder generelle Nextcloud-Locking-Daten löschen. Dokumentation: https://github.com/nextcloud/files_lock#readme.

Die bisherigen Live-Tests haben für Thomas und Test-User bestätigt:
- Gemeinsame Tabelle **ID 3** ist für beide Konten les- und schreibbar; CRUD funktionierte in beide Richtungen.
- Gemeinsame WebDAV-Testdatei **fileid 1060270**, Dateiname **korbiva-lock-probe.txt**.
- In beiden Richtungen: WebDAV LOCK **200**, konkurrierender LOCK/PUT **423**, UNLOCK **204**.

Diese Testsuite untersucht die offenen Risiken mit begrenztem Schreibzugriff. **Keine produktiven Tabellen (1, 2 oder später produktive Korbiva-Tabellen) und keine fremden Dateien werden verwendet.**

## Voraussetzung

1. Testdatei **korbiva-lock-probe.txt** bei Thomas in Nextcloud Files. Exakter Dateiinhalt: \`KORBIVA_LOCK_PROBE_V1\`. Die Datei muss Test-User mit Bearbeitungsrechten freigegeben sein und darf während des Tests nicht in Office/Text geöffnet sein.
2. Die geteilte **Tabelle 3** hat **genau eine** Textspalte mit technischem Namen \`korbiva_probe_value\` (vom vorigen Test bereits eingerichtet) und **0 Zeilen**.
3. Für beide Konten gibt es gültige, getrennte Nextcloud-App-Passwörter.
4. Auf dem Nextcloud-LXC existiert bereits \`~/Korbiva-Git\` mit \`tools/nextcloud_api_check.py\`.

## Installation auf dem Nextcloud-LXC

Auch wenn gerade ein anderer Git-Branch ausgecheckt ist, kannst du nur die beiden benötigten Dateien abrufen, ohne Git-Zweige oder die vorhandenen Skripte zu wechseln:

\`\`\`bash
cd ~/Korbiva-Git
git fetch origin test/nextcloud-resilience-suite
git show FETCH_HEAD:tools/nextcloud_webdav_lock_test.py > tools/nextcloud_webdav_lock_test.py
git show FETCH_HEAD:tools/nextcloud_resilience_test.py > tools/nextcloud_resilience_test.py
python3 -m py_compile tools/nextcloud_resilience_test.py
\`\`\`

**Zuerst nur lesen (kein LOCK, POST, PUT oder DELETE):**

\`\`\`bash
python3 tools/nextcloud_resilience_test.py
\`\`\`

**Dann die vollständigen Tests (mit zusätzlicher lokaler Eingabe \`JA\`):**

\`\`\`bash
python3 tools/nextcloud_resilience_test.py --execute
\`\`\`

Die Skripte fragen die URL, beide Konten und deren App-Passwörter verdeckt ab. Für die Datei direkt im obersten Nextcloud-Dateiordner bei beiden Pfadfragen **nur Enter** drücken (niemals nur \`/\` eingeben). Es werden keine Passwörter oder Lock-Tokens ausgegeben. Freigaben und Dateipfade werden vor jedem Schreibteil geprüft.

## Umfang und Aussagekraft

| Testphase | Live-Prüfung | Wann PASS? | Grenze |
| --- | --- | --- | --- |
| 0. Sicherheitsprüfung | Identische WebDAV-\`oc:fileid\`, korrekter Dateiinhalt, Tabelle 3 mit exakt einer Testspalte und 0 Zeilen | Alle Bedingungen erfüllt | Bei Abweichung Sicherheitsabbruch |
| 1. Simultanes LOCK-Rennen | Beide Konten senden über zwei Threads nahezu gleichzeitig \`LOCK\`, standardmäßig **12 Runden** | Genau einer erhält 200/201 mit Token, der andere 423; alle Sperren per Token gelöst | Kein Beweis für beliebig hohe Last/Netzpartition |
| 2. Lock-Verlängerung | Bestehender Token, \`LOCK\` ohne Body und \`If: (<token>)\` | 200/204 beim Refresh, konkurrierender LOCK 423 in beiden Richtungen | Prüft nicht die Wiederholung über Tage |
| 3. Natürlicher Ablauf | Eigenständiger \`LOCK\` mit kurzem Timeout-Wunsch und Abfrage von \`nc:lock-timeout\` | Nach einer **serverseitig bestätigten kurzen endlichen** Sperrdauer kann anderes Konto neu sperren | Bei 0 (unendlich), fehlendem oder zu langem Timeout: **SKIP**, nicht PASS |
| 4. Simulierter Clientabbruch | Halter sperrt, Gegenkonto versucht ohne Unlock zu sperren, Aufräumen über gespeicherten Token | Währenddessen 423; nach kontrolliertem UNLOCK neuer LOCK möglich | Keine echte Prozessbeendigung |
| 5. Tatsächlicher lokaler Prozessabbruch | Separater lokaler Python-Kindprozess erwirbt Token-Lock und wird beendet; Aufsicht hält Token nur im RAM | Zweites Konto sieht 423 nach Prozessende; danach kann Aufsicht entsperren und zweites Konto erneut sperren | **Kein Serverabsturz.** Ohne gesicherten Token kann ein unendlicher Lock bestehen bleiben |
| 6. Tabellen-Journal & Wiederaufnahme | Korbiva-Simulation ausschließlich in Tabelle 3. Drei Szenarien: Abbruch nach INTENT; fehlende Antwort nach Daten-POST; Replay nach DONE. Konten arbeiten abwechselnd | **Genau ein** Eintrag pro logischer Operation; Journal DONE; Wiederholung erzeugt keine Dublette; Aufräumen entfernt nur eigene markierte Testzeilen | Prüft **nicht** echte Multi-Table-Atomarität oder fremde, nicht-kooperierende Clients |
| 7. Gleichzeitige identische Tabellenoperation | Beide Konten starten parallel dieselbe Vorgangs-ID, zweiter Client versucht nach HTTP 423 mit begrenzter Wartezeit erneut zu sperren | Beide erhalten DONE; nur **eine** Datenzeile und **ein** DONE-Journal; Testzeilen danach entfernt | Kein Nachweis fairer Warteschlangen, echter Netzpartition oder dynamischer Multi-Table-Rollbacks |

**Wichtig:** Das Testjournal besteht aus einer **INTENT/DONE-Zeile plus genau einer Datenzeile** in derselben Testtabelle; es beweist das Erkennungs- und Wiederholungsprinzip für genau eine Tabellenoperation, **nicht** die vollständige spätere 10-Tabellen-Transaktion der Android-App.

Die Testspalte bleibt erhalten; alle von dieser Testsuite erstellten Daten-/Journalzeilen werden nach jeder Transaktion **unter erneutem WebDAV-Lock** auf ihre individuelle Kennung geprüft und gezielt gelöscht. Bei unbekannten Zeilen oder Konflikten wird **nichts Fremdes gelöscht**.

## Warum der Ablauf-Test eventuell übersprungen wird

Die Nextcloud-App \`files_lock\` nutzt standardmäßig **kein automatisches Ablaufdatum** (\`lock_timeout = -1\`); \`nc:lock-timeout = 0\` bedeutet unendlich. Ein WebDAV-Header \`Timeout: Second-5\` garantiert **nicht**, dass der Server tatsächlich nach fünf Sekunden entsperrt. Deshalb fragt die Testsuite die **Servereigenschaft** ab.

Wenn dort \`0\` steht oder die Sperre länger als der Grenzwert läuft, meldet der Test **SKIP** und gibt den eigenen Lock mit dem Token frei. Es wird **niemals eine unbefristete Sperre absichtlich stehen gelassen**. Der Standardwert \`--expiry-max-wait 90\` kann für eine bewusst konfigurierte endliche Sperre bis zu 90 Sekunden ausreichend sein; maximale erlaubte Wartezeit 300 Sekunden.

Serverkonfiguration wird **nicht** durch das Skript geändert. Ein temporäres Verstellen von \`files_lock lock_timeout\` während anderer aktiver Nutzer ist nicht automatisch ungefährlich und sollte erst nach gesonderter Prüfung erfolgen. Wenn SKIP auftritt, ist **Crash-Recovery ohne Lock-Token noch nicht abgesichert**.

## Nachbefund: leerer `nc:lock`-Wert und isolierter LOCK-Rennen-Test

Die Live-Ausgabe vom 12.11.2026 für die gemeinsame Datei-ID **1060270** lautete für beide Konten `Sperre=; Typ=?; Besitzer=nicht ausgewiesen`. Das bedeutet bei vorhandenem, aber leerem `nc:lock`-Element **keine aktive Sperre** und war zuvor missverständlich formatiert. Die aktualisierte Diagnose schreibt stattdessen `Sperre=nein (nc:lock leer/falsch); Typ=entfällt`. Ein vollständig fehlendes `nc:lock`-Element bleibt ausdrücklich **unbekannt**.

Die vorherige vollständige Resilienzsuite wurde bereits im ersten parallelen Test mit `UNLOCK fehlgeschlagen` beendet; konkrete HTTP-Codes wurden damals nicht erfasst. **Nicht sofort wieder 12 Runden starten.** Stattdessen zuerst die nur lesende Sperrdiagnose, anschließend genau **eine** isolierte Konkurrenzrunde mit differenzierten LOCK-/UNLOCK-Statuscodes ausführen:

```bash
python3 tools/nextcloud_resilience_test.py --lock-diagnostics
python3 tools/nextcloud_resilience_test.py --execute --race-only
```

Der zweite Befehl erfordert wie bisher zusätzlich `JA`. `--race-only` durchläuft ausschließlich den **einen** parallelen LOCK-Versuch, prüft anschließend den tatsächlichen Sperrstatus und beginnt **keinen** Tabellen-Schreibtest. Wenn die Datei nach dem Lauf noch gesperrt ist oder UNLOCK nicht 200/204 zurückmeldet, nicht erneut starten; die konkreten anonymisierten HTTP-Codes und die Diagnosezeilen auswerten. Ein leerer `nc:lock`-Wert allein erklärt den ursprünglichen konkurrierenden UNLOCK-Fehler nicht.

## Sicherheitsregeln

- Ohne \`--execute\` nur lesender Vorlauf.
- Mit \`--execute\` zusätzlich lokal \`JA\`. Keine Server- oder Account-Zugangsdaten in CLI-Parametern, Shell-History oder GitHub.
- Tabellen-API-Endpunkte sind auf **Tabelle 3** plus individuelle Zeilenzugriffe beschränkt. Schreiben erfolgt ausschließlich nach **bestätigtem Lock/Token-Refresh**; Refreshfehler stoppen Änderungen (Fail-Closed).
- Kein Eingriff in Tabellen 1/2 und keine Erstellung fremder Dateien. Die separate Sperrdatei wird nicht umbenannt, gelöscht oder inhaltlich geändert.
- Wenn ein Test-Lock nicht kontrolliert freigegeben werden kann, wird die Testsuite **sofort abgebrochen**. Danach **keine erneuten Tests** starten; Sperrstatus der Testdatei kontrollieren.
- Wenn eine Tabellenoperation eine unklare Antwort liefert, kann die eigene markierte Journal-/Datenzeile im Fehlerfall übrigbleiben. Der nächste Testlauf stoppt bei nicht leerer Tabelle; in Ruhe ausschließlich den betroffenen Testeintrag prüfen. **Niemals pauschal alle Tabellenzeilen löschen.**

## Ergebnisinterpretation

- **PASS**: getestete Eigenschaft mit konkretem Live-Gegenbeispiel geprüft.
- **SKIP**: serverseitige Voraussetzungen nicht gegeben – aus fehlender Ausführung **keinen Erfolg ableiten**.
- **ABBRUCH/SICHERHEITSSTOPP**: ein Test ist fehlgeschlagen oder ein Lock/eine Zeile ließ sich nicht eindeutig bereinigen; Ursache prüfen.

Vor einem produktiven Korbiva-Release bleiben unabhängig von dieser Testsuite weitere **App-Integrations- und Negativtests** erforderlich: Multi-Table-Schreibpläne, dauerhafte Client-Persistenz des Operationsjournals, echte Netzwerkunterbrechung nach unbestätigter Serverantwort, Sperr-Refresh im Hintergrund, Wiederanlauf nach Android-Prozesskill, Fairness bei hoher Last und bewusste Fehlerbehandlung nach Lock-Verlust. Insbesondere setzt **Nextcloud Tables keine WebDAV-Sperren serverseitig durch**: alle Korbiva-Clients müssen zwingend denselben Sperrmechanismus verwenden.

## Offline-Tests / CI

Die Tests im GitHub-Branch simulieren WebDAV- und Tables-Responses ohne Zugriff auf die produktive Nextcloud:

\`\`\`bash
python3 -m unittest discover -s tools/tests -p 'test_nextcloud_resilience_test.py' -v
\`\`\`

Referenzen:
- [Nextcloud files_lock: Native Lock-Tokens, Refresh, Lock-Timeout](https://github.com/nextcloud/files_lock)
- [Korbiva WebDAV-Vorprüfung (PR #3)](https://github.com/Bhomas86/Korbiva/pull/3)
- [Korbiva Resilienzsuite (PR #4)](https://github.com/Bhomas86/Korbiva/pull/4)
