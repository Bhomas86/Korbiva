# Korbiva – Synchronisierung und Fehlerverhalten
Stand: 11.11.2026. **Fachliche Entscheidungen**; API-Umsetzbarkeit und konkrete Intervalle sind vor Implementierung zu validieren.

## Beschlossene Grundregeln
- **Nextcloud ist die maßgebliche Datenquelle** für beide Android-Nutzer.
- Nur die **geöffnete, aktiv verwendete App** synchronisiert. Ist sie geschlossen, erfolgt **keine Synchronisierung** und kein Hintergrund-Polling. Beim erneuten Öffnen/Zurückkehren werden Daten neu geladen.
- Bei aktiver App und bestehender Verbindung werden neue Serveränderungen zunächst **alle 3–5 Sekunden** abgefragt; eine von Nextcloud empfohlene, geeignetere Methode (z. B. effizienter Änderungsabgleich) darf nach Prüfung bevorzugt werden. Nicht zwangsläufig die komplette Liste jedes Mal übertragen.
- Eigene abgeschlossene Änderungen (Artikel hinzufügen, Mengenänderung, Verschieben usw.) **sofort** an Nextcloud senden; bestätigte Serverzustände übernehmen.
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
- Wenn eine bereits gesendete Mutation wegen Timeout einen unklaren Ausgang hat, darf ein Wiederholungsversuch **nicht doppelt addieren oder archivieren**. Operation-ID/Idempotenz und serverseitige Statusabfrage vor erneuter Ausführung vorsehen. Ausstehende/unklare Vorgänge verständlich melden.

## Netzwerk- und Energieeffizienz
- Polling nur während aktivem Vordergrundbetrieb; bei geschlossener oder pausierter App stoppen.
- Verbindungen abbrechen/pausieren, wenn die App nicht aktiv ist; beim Rückkehren frisch abgleichen.
- Wenn bereits ein Abruf läuft, **nicht** zusätzliche parallele Polling-Anfragen starten.
- Bei Fehlern den Wiederholungsabstand begrenzt vergrößern (Backoff) und Benutzer über Ausfall informieren.
- 3–5 Sekunden sind ein **Ausgangswert**; API-Spezifikation, Serverlast und Testmessungen können eine Anpassung nötig machen.

## Technische Nachweispflichten vor v1
- **Produktentscheidung:** Nextcloud Tables verwenden, kein eigenes Backend. Für alle Schreibvorgänge den Entwurf der [kooperativen Zwei-Flag-Schreibsperre](SCHREIBSPERRE.md) validieren. Insbesondere Aktualität der Reads, Kollisionsbehandlung, Stale Flags und fehlertolerantes Operationsjournal testen; kein serverseitiger Transaktionsschutz durch die beiden Felder.
- Wenn das Zwei-Flag-Protokoll die Testfälle nicht zuverlässig erfüllt, innerhalb der Tables-Architektur eine robustere, nachweisbare Lösung prüfen, bevor Produktivbetrieb erfolgt.
- Echte Zwei-Geräte-Tests für Doppelklick, Konflikt, Netzunterbruch nach Absenden, Wiederholung derselben Operation und aufeinanderfolgende Archiv-Restores.
- Zugangsdaten und API-Tokens nicht in Logs ausgeben. Serverseitige Rechte prüfen.

## Noch offen
- Authentifizierung und Rechte fachlich in [AUTHENTIFIZIERUNG.md](AUTHENTIFIZIERUNG.md) entschieden; technische Prüfung auf Nextcloud-/API-Fehlermeldungen und sichere Cache-Bereinigung bleibt erforderlich.
- Genaue sichtbare Fehler- und Wiederholungsaktionen für unklare, bereits abgesendete Mutationen.
- Ob die konkrete Nextcloud-API Push/Change-Token-Mechanismen bietet; tatsächlich optimale Polling-Frequenz.
