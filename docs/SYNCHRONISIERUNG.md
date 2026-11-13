# Korbiva – Synchronisierung und Fehlerverhalten
Stand: 13.11.2026. **Fachliche Entscheidungen** unverändert; technische Transport-/Sperrarchitektur aktualisiert auf [SYNC-API-V1.md](SYNC-API-V1.md).

> **Codex:** Der in früheren Dokumenten erwähnte direkte Nextcloud-Tables-Zugriff und die Zwei-Flag-Schreibsperre sind abgelöst. Maßgeblicher technischer Vertrag: `docs/SYNC-API-V1.md`. Android sendet **unveränderliche JSON-Aufträge** über WebDAV, ein **einziger SQLite-Worker** committet sie und publiziert Snapshot plus Receipt. Erst die Receipt-/Snapshot-Prüfung bestätigt eine Mutation.

## Beschlossene Grundregeln
- **Die serverlokale SQLite-Datenbank ist die maßgebliche fachliche Datenquelle**. Android erhält den vom Worker publizierten bestätigten JSON-Datenstand über Nextcloud WebDAV; Nextcloud-Dateien sind Transport/Cache und nicht die Datenbank.
- Nur die **geöffnete, aktiv verwendete App** synchronisiert. Ist sie geschlossen, erfolgt **keine Synchronisierung** und kein Hintergrund-Polling. Beim erneuten Öffnen/Zurückkehren werden Daten neu geladen.
- Bei aktiver App und bestehender Verbindung werden neue Serveränderungen zunächst **alle 3–5 Sekunden** abgefragt; eine von Nextcloud empfohlene, geeignetere Methode (z. B. effizienter Änderungsabgleich) darf nach Prüfung bevorzugt werden. Nicht zwangsläufig die komplette Liste jedes Mal übertragen.
- Eigene abgeschlossene Änderungen (Artikel hinzufügen, Mengenänderung, Verschieben usw.) **sofort nach lokalem Outbox-Commit** als unveränderlichen Einzelauftrag per Nextcloud-WebDAV hochladen; HTTP 201 heißt nur *übertragen*. Erst nach Receipt `applied` **und** verifiziertem ausreichend neuem Snapshot als *gespeichert* anzeigen.
- **Abhaken** ist die Sonderregel: 2 Sekunden lokale Rückgängig-Frist. In dieser Zeit nur auf dem auslösenden Handy anzeigen. Erst danach senden und nach bestätigter Speicherung auf dem anderen Gerät sichtbar. Beim Abbrechen innerhalb der Frist **kein Serverereignis**.
- Gewohnheitssortierung wird während eines Einkaufs **nicht laufend neu berechnet**.

## Parallelität: beabsichtigtes Verhalten
| Gleichzeitig auftretender Fall | Fachliche Regel |
| --- | --- |
| Beide Nutzer fügen denselben Artikel mit kompatibler Menge in dieselbe Liste ein | Serverseitig **atomar addieren**; einen aktiven Posten erhalten und beide Änderungen zählen. |
| Beide erhöhen vorhandene Menge (z. B. +1 und +2) | Beide Delta-Operationen berücksichtigen, keine verlorene Erhöhung. |
| Beide setzen denselben Mengenwert absolut | Versionskonflikt erkennen und eine klare Entscheidung anbieten; **kein stilles Last-Write-Wins**. |
| Einer ändert Menge, anderer hakt ab | Zustand/version prüfen; keine Mengenänderung verlieren und keine ungewollte Vollerledigung. |
| Beide haken denselben Posten ab | Kein doppelter Kauf/Archivposten. |
| Einer löscht, anderer bearbeitet | Konflikt anzeigen statt still überschreiben. |
| Ein Einkauf wird abgeschlossen, während jemand die Liste bearbeitet | Atomarer Abschluss mit Konfliktprüfung; kein verlorener Posten und kein doppeltes Archiv. |
| Identische Artikel in allgemeiner und geschäftsspezifischer Liste | Nicht ungefragt verschmelzen: vorher vereinbarte kurze Zusammenlegefrage beibehalten. |

## Keine Verbindung – v1: Variante A (beschlossen)
- Zuletzt **erfolgreich geladene** Einkaufsliste darf weiterhin sichtbar sein, deutlich als möglicherweise veraltet gekennzeichnet.
- Solange Nextcloud nicht erreichbar ist, **keine neuen Änderungen** annehmen oder fälschlich als gespeichert ausgeben; Eingabe- und Bearbeitungsaktionen temporär sperren.
- Bei zurückkehrender Verbindung aktuelle Serverversion laden, anschließend normale Bearbeitung wieder erlauben.
- **Keine vollwertige Offline-Schreibwarteschlange** in v1; Offline-Bearbeitung ist ein möglicher späterer Ausbau.
- Wenn eine bereits **online** gesendete Mutation wegen Timeout einen unklaren Ausgang hat, hält Android exakt denselben Auftrag in einer **lokalen, persistenten Outbox**. Bei der nächsten **aktiven** App-Sitzung erst Receipt/Datei/Serverversion prüfen und ggf. mit identischer device-/operation-ID und Bytes erneut übertragen. Niemals doppelt addieren oder archivieren, nie bei App geschlossen im Hintergrund nachsenden. Unklare, noch nicht bestätigte Vorgänge als `pending` sichtbar lassen.

## Netzwerk- und Energieeffizienz
- Polling nur während aktivem Vordergrundbetrieb; bei geschlossener oder pausierter App stoppen.
- Verbindungen abbrechen/pausieren, wenn die App nicht aktiv ist; beim Rückkehren frisch abgleichen.
- Wenn bereits ein Abruf läuft, **nicht** zusätzliche parallele Polling-Anfragen starten.
- Bei Fehlern den Wiederholungsabstand begrenzt vergrößern (Backoff) und Benutzer über Ausfall informieren.
- 3–5 Sekunden sind ein **Ausgangswert**; API-Spezifikation, Serverlast und Testmessungen können eine Anpassung nötig machen.

## Technische Nachweispflichten vor v1

- **Neue Produktentscheidung:** [Versionierte Sync-API](SYNC-API-V1.md) mit WebDAV-Dateiaufträgen, serverlokalem SQLite-Single-Writer, verifiziertem Snapshot und Einzeloperation-Receipt. **Kein direkter Nextcloud-Tables-Client, kein WebDAV-LOCK, keine Zwei-Flag-Sperre.** Fachlich bleiben die oben festgelegten Konfliktfälle verbindlich.
- Der Live-Pilot beweist zwei unterschiedliche parallele PUT-Neuerstellungen, SQLite-Commit, simulierte Unterbrechung, idempotenten Replay und gemeinsamen Snapshot. Er beweist **noch nicht** den fertigen v1-Worker, die vollständigen Benutzerfälle, getrennte Uploadberechtigungen oder tatsächliche Android-Synchronisierung.
- UI muss \`pending_upload\`, \`uploaded_unconfirmed\`, \`confirmed\`, \`rejected/conflict\`, \`offline_readonly\` unterscheiden. Beim Abhaken ist die 2-Sekunden-Frist davor nur lokal und wird bei Undo ohne HTTP-Request verworfen.
- Echte Zwei-Geräte-Tests für Doppelklick, Mengen-Deltas, absolute Revision-Konflikte, gleiche Artikel in verschiedenen Quelllisten, Netzwerkunterbruch nach Absenden, Wiederholung derselben Operation und wiederholte Archiv-Restores.
- Worker und App müssen identische JSON-Protokollversionen verstehen; serverseitige Identität und Rechte pro Upload prüfen. Testdateien/Dateiversionen/Papierkorb begrenzt bereinigen, Backup/Wiederherstellung gesondert testen.
- Zugangsdaten und API-Tokens niemals in Logs, CI, APK oder Git ausgeben.

## Noch offen

- Endgültiges serverseitiges Fachschema, Statuscodes und implementierte Operationstypen gemäß [SYNC-API-V1.md](SYNC-API-V1.md).
- Rechteisolation pro Gerät (Inboxes) und Worker-Only-Schreibzugriff auf Snapshot/Receipts mit Nextcloud-Freigaben.
- Tatsächliche Polling-Frequenz vs. Serverlast; 3–5 Sekunden während aktiver App nur Ausgangswert, HTTP-ETag/304 bevorzugen.
- Restore- und Konflikt-UX bei abgelehnten/unklaren, bereits abgesendeten Mutationen; alle Korbiva-Funktionen müssen dieselbe SQLite-Fachsemantik teilen.
- Worker-Dauerbetrieb, Backups, Snapshot- und Receipt-Retention und sichere Migrationen.

**Historische Quellen:** [SCHREIBSPERRE.md](SCHREIBSPERRE.md) und [API-PRUEFUNG.md](API-PRUEFUNG.md) erklären, weshalb das frühere Tables-Sperrkonzept verworfen wurde; sie geben keinen aktuellen Implementierungsauftrag.
