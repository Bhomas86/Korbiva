# Korbiva

**Korbiva** ist eine geplante native Android-Einkaufslisten-App mit gemeinsam genutzten Daten auf einer selbst gehosteten Nextcloud.

> **Projektstand (13. November 2026): Android-Implementierung freigegeben, neue Sync-Architektur entschieden.** Es gibt noch keine fertiggestellte Android-App. Ein isolierter Live-Pilot mit zwei Konten, Nextcloud WebDAV und lokalem SQLite-Single-Writer war erfolgreich; das vollständige v1-Sync-Protokoll und der Dauerbetrieb sind noch zu implementieren.

## Konzept
- Zwei oder mehr Benutzer mit eigenen Nextcloud-Konten, ohne eingebettete Zugangsdaten oder feste Serveradresse.
- Eine allgemeine Liste und zusätzliche geschäftsspezifische Listen. Beim Einkaufen werden beide zu einer Ansicht vereint.
- Schnellerfassung mit separater optionaler Menge, artikelspezifischen Einheiten, Autovervollständigung und fehlertoleranter Suche.
- Sechs dynamisch nachfüllbare Artikelvorschläge in kompaktem, komplett ausblendbarem Block; Ranking nach Häufigkeit, Geschäft, Saison und erlernter Eingabereihenfolge, **ohne Kategorien**.
- Einkaufsmodus: allgemeine und geschäftsspezifische Posten desselben Artikels **als eine sichtbare Zeile mit addierbarer Gesamtmenge**, interne Herkunft getrennt; per Tap komplett abhaken, zwei Sekunden Rückgängig vor Synchronisierung, kompakter Einkaufswagen, alphabetische oder gelernte geschäftsbezogene Reihenfolge.
- **Gemeinsamer Einkauf:** beide Benutzer können dieselbe Einkaufssitzung gleichzeitig bearbeiten; oben erscheinen Kürzel der aktuell anwesenden Nutzer, einer kann den Einkauf für beide abschließen.
- Einkauf pro Geschäft abschließen, Historie/Archiv und sichere Wiederherstellung.
- Offline-Bearbeitung kann später ergänzt werden.

## Freigegebenes Startseiten-Design

![Korbiva-Startseite (freigegebene visuelle Referenz)](docs/ui-references/korbiva-startseite-freigegeben.jpg)

Die [Bildreferenz und verbindlichen Umsetzungshinweise](docs/ui-references/README.md) sind für Codex maßgeblich. Sie ergänzen die detaillierte [UI-Spezifikation](docs/UI-KONZEPT.md); Beispielzahlen und Namen im Mockup sind keine fest codierten App-Daten.

## Bedienbare UI-Referenzen für Codex

Die [sieben verlinkten HTML-Vorschauseiten](docs/ui-references/demo/README.md) zeigen die bisher vereinbarten Oberflächen in einer rein lokalen Browser-Demo: [Startseite](docs/ui-references/demo/index.html), [Vorbereiten](docs/ui-references/demo/vorbereiten.html), [Einkaufen / Wagen / Abschluss](docs/ui-references/demo/einkaufen.html), [Verlauf](docs/ui-references/demo/verlauf.html), [Einkaufsdetails](docs/ui-references/demo/einkaufsdetails.html), [Einstellungen](docs/ui-references/demo/einstellungen.html) und [Anmeldung](docs/ui-references/demo/anmelden.html).

**Hinweis:** Der ursprüngliche ausführbare Chat-Vorschaucode ist nicht wiederbeschafft; das HTML wurde anhand unserer bestätigten Vorgaben rekonstruiert. Die [originale Startseiten-Grafik](docs/ui-references/korbiva-startseite-freigegeben.jpg) bleibt die verbindliche visuelle Referenz. Keine echte Nextcloud-Anbindung in der HTML-Demo.

## Projektdokumentation
1. [Vereinbarte Anforderungen](docs/ANFORDERUNGEN.md)
2. [Benutzerabläufe und Sonderfälle](docs/ABLAEUFE.md)
3. [Architekturvorschlag und technische Prüfaufträge](docs/ARCHITEKTUR.md)
   - [Fachliches Datenmodell (historischer Tables-Entwurf)](docs/DATENMODELL.md)
   - [Zusammengefasste Artikel im Einkaufsmodus](docs/ZUSAMMENGEFASSTE-ARTIKEL.md)
   - [Gemeinsame Einkaufssitzungen und Nutzerkürzel](docs/GEMEINSAME-EINKAEUFE.md)
   - [Android-Oberflächenkonzept (Entwurf)](docs/UI-KONZEPT.md)
   - [Prüfbericht zur Nextcloud-Tables-API](docs/API-PRUEFUNG.md)
   - [Historischer Entwurf: Zwei-Flag-Schreibsperre (abgelöst)](docs/SCHREIBSPERRE.md)
4. [Synchronisierung und Fehlerverhalten](docs/SYNCHRONISIERUNG.md)
5. [Anmeldung, Langzeit-App-Token und Zugriffsrechte](docs/AUTHENTIFIZIERUNG.md)
6. [Arbeitsanweisungen für Codex](AGENTS.md)

## Technische Richtung (verbindlich ab 13.11.2026)

**Android (Kotlin/Jetpack Compose + Room) ↔ Nextcloud Files/WebDAV ↔ ein zentraler SQLite-Single-Writer.** Jedes Gerät erstellt separate, unveränderliche JSON-Änderungsaufträge. Nur der Worker schreibt in eine lokale SQLite-Datenbank **außerhalb** des Nextcloud-Dateiordners und veröffentlicht bestätigte Snapshots und Receipts. Dadurch ist keine konkurrierende Schreibsperre zwischen Android-Geräten erforderlich.

- **[Sync-API v1 – für Codex verbindlich](docs/SYNC-API-V1.md)**: Protokoll, Pfade, Nachrichten, Pending/Receipt, Konflikte und Android-Aufgaben.
- **[Worker-Dienstkonzept](docs/WORKER-SERVICE-KONZEPT.md)**: SQLite-Transaktionen, systemd-Betrieb, Secret-Speicherung, Berechtigungen, Backup und Tests.
- **[Live-Pilot und Code (Draft PR #5)](https://github.com/Bhomas86/Korbiva/pull/5)**: Zwei Accounts, parallele PUTs, Replay und Crash-Simulation erfolgreich. **Das Pilot-JSON ist nicht das API-v1-Produktformat.**
- Frühere Entwürfe zu **Nextcloud Tables, WebDAV LOCK und Zwei-Flag-Sperren sind historisch**; keine neue App-Funktion gegen diese APIs implementieren.

## Nächster Schritt

**Codex beginnt mit der Android-App** nach `AGENTS.md`: Login Flow v2, Room-Cache und persistente Outbox, abstrahiertes `SyncTransport` mit Fake/Fixtures, dann das freigegebene UI. Der Worker wird parallel in einem getrennten PR auf die API v1 erweitert. Keine Produktivinstallation oder Umschaltung der realen Daten ohne explizite Freigabe.

## Lizenz
Noch nicht festgelegt.
