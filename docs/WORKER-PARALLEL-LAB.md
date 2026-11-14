# T-08: parallele Fachänderungen im bestehenden Labor

**AP-11 · GPT-6.1 Sol · hoch (`high`), vom Nutzer bestätigt. Parallel-Livetest am 14.11.2026 bestanden:** [Nutzerbericht](test-results/parallel-lab-passed-2026-11-14.json), alle sieben Phasen/14 logischen Aufträge, ursprüngliche überlappende Uploadintervalle in jedem Paar, exakte Menge 5 und zweiter Posten 1, drei erwartete Revisionskonflikte, beide Kontoakteure, erhaltenes Archiv und bytegleiche Receipts beim Replay. Nach zwischenzeitlichem Timeout mit derselben Planung erfolgreich fortgesetzt. Scope cloud-only, direkter Journalvergleich ungeprüft, `app_write_ready=false` bleibt korrekt.

Zusammen mit dem [28-Schritt-Livetest](test-results/model-lab-passed-2026-11-14.json) ist der geplante Python-Fach-/Parallelteil von T-08 bestanden. Den erfolgreichen Lauf nicht routinemäßig wiederholen; die folgenden Befehle dokumentieren die Ausführung. Nächster offener Prüfschritt ist T-09: vollständige effektive Rechteprüfung. UI-Konfliktentscheidung, zusätzliche Trip-Nebenläufigkeit, Betrieb und Android bleiben separat offen. Labor-DB/Plan/IDs/Clientdateien/Receipts als Nachweis erhalten, alter Legacy-Dienst unverändert.

[77 betroffene lokale Prüfungen bestanden](test-results/parallel-lab-offline-2026-11-14.json), davon 17 neue Paralleltests: beide Gewinnerreihenfolgen, exakte Summen/Archiv/Actor-Nachweise, Teilupload, verlorene Antwort vor/nach Replay, unveränderte Wiederaufnahmebytes, fremde Änderungen, falsche Receipts, fehlender Überlappungsnachweis, private große Laufdatei und Client-Prozesssperre.

## Ausführen

Den bereits laufenden **Laborworker in Terminal 1 weiterlaufen lassen**, keinen zweiten starten. Dieses Update ergänzt einen separaten Client und Tests/Dokumentation; die sieben im bestehenden Labor gepinnten Worker-/Labor-/Szenariendateien und die bisherige Clientbibliothek bleiben bytegleich. Deshalb ist für genau dieses Update kein Worker-Neustart erforderlich.

In Terminal 2 im bestehenden Testcheckout laden:

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_parallel_lab.py test
```

Python bleibt unprivilegiert. Nur die beiden App-Passwörter von A/B werden verdeckt abgefragt; das Dienstpasswort wird hier nicht benötigt. Keine erneute Einrichtung, `prepare`, Codebindung, Migration oder Rollenprüfung. Derselbe Laborplan, Dataset und dieselben beiden Geräte werden weiterverwendet; kein weiterer Client darf ihre Sequenzen gleichzeitig nutzen. Das Programm hält dafür die bisherige Client-Sperre zusätzlich zu seiner eigenen Sperre.

Falls kein Laborworker mehr läuft, den bisherigen Startbefehl in Terminal 1 verwenden und laufen lassen:

```bash
python3 tools/model_lab_service_credential.py worker --enable-writes --use-sudo
```

Keine erneute Version 0 erwarten. Ein `BlockingIOError` bedeutet, dass bereits ein Halter existiert; dann keinen Doppelworker starten und keine Sperrdatei löschen.

## Sieben Phasen mit je zwei Aufträgen

| Phase | Gleichzeitig gesendete Aufträge | Erwartung |
| --- | --- | --- |
| units | A/B erstellen je eine neue kompatible Testeinheit | Beide angewandt |
| products | A/B erstellen je ein neues Testprodukt mit der bisherigen Liter-Einheit | Beide angewandt |
| entries | A legt 2 l für Produkt A an, B legt 1 l für Produkt B an | Zwei getrennte Allgemein-Posten |
| deltas | A erhöht denselben 2-l-Posten um 1 l, B um 2 l | Exakt 5 l, der zweite Posten bleibt 1 l |
| product_names | Zwei verschiedene Namen für Produkt A mit derselben Ausgangsrevision | Genau einer gewinnt; der andere VERSION_CONFLICT |
| store_names | Zwei verschiedene Namen für das bisher unbenutzte fünfte Testgeschäft mit derselben Revision | Genau einer gewinnt; der andere VERSION_CONFLICT |
| product_units | Zwei unterschiedliche neue Standardeinheiten für Produkt A mit derselben Revision | Genau einer gewinnt; bestehende 5 l bleiben in der ursprünglichen Einheit |

Der Gewinner ist absichtlich nicht vorgegeben. Es gibt keinen automatischen neuen Entwurf mit frischer Revision. Die UI-Entscheidung des unterlegenen Nutzers bleibt späterer Android-Nachweis. Bestehende Trips/Kaufpositionen und deren Mengen, Einheiten und Herkunft müssen exakt erhalten bleiben. Das fünfte Geschäft hat im ursprünglichen Test keine Archivkäufe.

Insgesamt **14 neue logische Aufträge: 11 applied, drei erwartete VERSION_CONFLICT**, jeweils plus bytegleichem Replay aller 14. Erwarteter Fachversionszuwachs 11; der direkte Journalzuwachs wird im Cloudtest nicht gemessen. Reihenfolge innerhalb jedes Paars ist beliebig, innerhalb eines Geräts wird kein Sequenzschritt übersprungen.

Eine Barriere startet beide PUTs eines Paars; zusätzlich müssen die gemessenen Request-Intervalle der **ursprünglichen** beiden erfolgreichen Neuanlagen überlappen. Barriere oder zwei Threads allein gelten nicht als Parallelitätsnachweis. Worker-COMMITs bleiben durch den Single Writer seriell. Beide Kontoakteure, Receipts, ACKs, identische Snapshots, genaue Fachfolgen und leere Inboxes werden geprüft. Replay muss identische Receipts und einen unveränderten Fachsnapshot ergeben. Nur GET/PROPFIND und create-only PUT in die eigenen geplanten Inboxes; kein DELETE/LOCK/UNLOCK, keine Rechte-/Dienständerung.

## Wiederaufnahme und Diagnose

Private Wiederaufnahme: `~/.local/state/korbiva/model-lab/parallel/run.json`, Verzeichnis 0700/Datei 0600. Sie bindet Clientcode, Laborcode, Dataset, Konto-UIDs und den erfolgreich gespeicherten Ausgangsstand. Vor jedem PUT werden beide IDs/Sequenzen/Bytes und ursprüngliche Revisionen dauerhaft gespeichert. Ein unabhängiger Sollprüfer akzeptiert bei Wiederaufnahme ausschließlich passende Teilstände genau dieses Paars, in beliebiger Commitreihenfolge. Fremde Änderungen/Inbox-Dateien oder abweichende Bytes sperren den Lauf. Keine Guards neu aus einem späteren Snapshot ableiten.

Nach Netzfehler/Abbruch denselben Testbefehl wiederholen; kein neues Verzeichnis und keine neuen IDs erzeugen. `app_write_ready=false` bleibt korrekt. Fehlt durch einen Abbruch der ursprüngliche Zeitnachweis, können die Fachfolgen trotzdem sicher beendet werden; `passed=false`/`initial_upload_overlap_verified=false` bleiben dann ehrlich erhalten. Spätere überlappende Replays ersetzen keinen fehlenden ursprünglichen Parallelitätsnachweis. Bei vollständig bestandenem Lauf erzeugt ein erneuter Aufruf keine Uploads.

Reine Lesediagnose bei Problemen:

```bash
python3 tools/nextcloud_parallel_lab.py diagnose
```

Sie meldet aktuelle Phase, bestätigte Phasenzahl, Snapshotversionen und Vorhandensein/Bytegleichheit der offenen Dateien. Kein Upload, keine Änderung der Laufdatei, keine Geheimnisse oder Serverinhalte im Bericht. Keine Ausführung während eines noch laufenden Testclients; beide werden gegeneinander gesperrt.

Die alte `client/run.json` bleibt unverändert als Nachweis des 28-Schritt-Tests erhalten. Weil der nächste Test den Laborbestand gezielt weiterentwickelt, würde ein erneuter Aufruf des **alten** `nextcloud_model_lab.py test` danach korrekt den veränderten Endstand ablehnen. Das ist keine Entwertung des historischen Erfolgs. Künftig den neuen Test/Diagnosebefehl verwenden. DB, Receipts und beide Nachweise nicht löschen.

Der neue Bericht bleibt cloud-only mit `journal_verified=false`; kein neuer SQLite-/Journal-, Presence-, Android- oder Produktivnachweis. Keine Actions, Bereinigung, Deployment oder Autostart aus diesem Test ableiten.
