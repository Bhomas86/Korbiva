# AP12 – vorbereitete Beta 0.2.1-beta.3 / Code 1003

Paketprüfung erfolgreich: 106 Android-Tests einschließlich 23 Room- und sechs Compose-Gestentests, Lint und Review-APK ([Lauf](https://github.com/Bhomas86/Korbiva/actions/runs/43890856437)). PR #21 sammelt die Folgebefunde des S10-Tests und diese Android-Korrekturen. Die dauerhaft signierte Beta 2 bleibt die veröffentlichte Version; Beta 3 ist noch nicht veröffentlicht oder auf dem Handy geprüft.

## Transport

Neue unveränderliche Aufträge werden direkt mit create-only PUT gesendet. Die lokale Outbox hält schon vor dem Request den Zustand `uploading` dauerhaft fest. Der vorhandene DAV-Adapter akzeptiert eine existierende Datei nur nach Bytevergleich; IDs, Sequenzen und Revisionsbedingungen bleiben bei jeder Wiederholung erhalten.

Höchstens vier Anfragen laufen gleichzeitig. Während ein Uploadfenster läuft, neu reservierte Eingaben können noch demselben Durchlauf beitreten; insgesamt höchstens 20 Aufträge. Neue Uploads haben Vorrang vor erneuten Abfragen bereits übertragener Aufträge. Receipts werden ebenfalls begrenzt parallel gelesen, lokal aber nur als lückenloses Präfix mit ausreichendem Snapshot/ACK abgeschlossen. Der bereits frisch gelesene Snapshot wird wiederverwendet.

Die acht Uploads im künstlichen Transporttest benötigen zwei Anfragefenster. Dies ist kein Nachweis für eine bestimmte Gesamtdauer oder Zahl echter Workerzyklen: tatsächliche HTTP-Laufzeiten und serverseitige Verarbeitung/Veröffentlichung bleiben im S10-Nachtest zu messen. Der vorhandene Worker verarbeitet vertauscht eingetroffene Dateien weiterhin strikt in Sequenz und wartet bei einer Lücke.

## Entfernte Zeilen

Nach der Undo-Frist blendet die dauerhaft gespeicherte lokale Entfernen-Vormerkung die Planungszeile aus. Der gemeinsame bestätigte Snapshot wird erst mit dem Serverergebnis fortgeschrieben. Die lokale Vormerkung übersteht erneutes Öffnen und wird auch ohne Netz geladen. Eine Ablehnung macht die noch vorhandene bestätigte Zeile wieder sichtbar und bleibt als Konflikt erhalten. Bei zurückgenommener eigener Hinzufügung bleiben fremde Restmengen eines zusammengelegten Postens sichtbar.

Keine neue Room-Schemaversion und keine Änderung des gebundenen Workers nötig. Synchronisiert wird weiterhin bei aktiver App.

## Nachtest auf dem S10

Nach erfolgreicher Paketprüfung und Freigabe des gemergten Standes permanent mit demselben Schlüssel und Code 1003 bauen. Über die vorhandene App installieren, ohne Deinstallation. Workerterminal weiter offen lassen.

1. Acht Positionen rasch eingeben. Dauer bis erster und letzter fachlicher Bestätigung sowie tatsächliche Workergruppengrößen erfassen.
2. Zeile wischen, rechtzeitig Rückgängig: Zeile bleibt und es entsteht kein Entfernen-Auftrag.
3. Undo-Frist ablaufen lassen: Zeile wird lokal ausgeblendet, auch solange der Auftrag unbestätigt bleibt. Erneutes Öffnen prüfen und anschließend Bestätigung abwarten.
4. Gezielte Ablehnung und zurückgenommene eigene Hinzufügung getrennt prüfen: bestätigte Zeile beziehungsweise fremde Restmenge wieder sichtbar, kein stiller Datenverlust.

S25 und vollständige AP12-Abnahme bleiben offen. [Sitzungsprotokoll](../test-results/ap12-device-session-2026-11-16.json), [Prüfprotokoll](../test-results/ap12-beta3-local-2026-11-16.json).
