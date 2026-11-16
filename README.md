# Korbiva

**Korbiva** ist eine native Android-Einkaufslisten-App in Entwicklung mit gemeinsam genutzten Daten auf einer selbst gehosteten Nextcloud.

> **Aktuell 16.11.2026:** AP11 und AP12-Basis sind in main integriert. Dauerhaft signierte [Beta 0.2.1-beta.5](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.5) ist geprüft und veröffentlicht; S10-Zugriff, Artikelerhalt, Hell/Dunkel und normales Update sind bestätigt. Einkaufsstart und lokales Zwei-Sekunden-Undo sind inzwischen bestätigt, der Kauf nach Fristablauf hängt erneut; die aktuelle Prozessausgabe enthält keinen S10-Worker. Die auf Nutzerauftrag vor jeder weiteren APK durchgeführte [interne Gesamtprüfung des Einkaufsablaufs](docs/tests/AP12-EINKAUF-GESAMTPRUEFUNG.md) in [PR #25](https://github.com/Bhomas86/Korbiva/pull/25) ist mit 179 Android-Tests und Lint erfolgreich, einschließlich Abschluss/Restore und Ausfällen. Beta 6/1006 ist nur vorbereitet, keine neue APK. Vollständige Geräteabnahme bleibt offen; S25 ist zurückgestellt. [Verbindlicher Projektstatus](docs/PROJEKTSTATUS.md), [AP12-Abnahme](docs/AP12-ABNAHME.md).

> **AP10 abgeschlossen:** Die getrennte lesende Verbindungsvorschau wurde als [t15-beta-5](https://github.com/Bhomas86/Korbiva/releases/tag/t15-beta-5) veröffentlicht; T15 A–H sind auf beiden Handys bestätigt. Dieser historische Nachweis ersetzt keine Schreib-/Recovery-Abnahme der neuen App. [Abschluss und Grenzen](docs/ABSCHLUSS-AP10.md).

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
7. [AP-10-Abschluss und Übergabe an AP-11](docs/ABSCHLUSS-AP10.md)
8. [Dauerhafte App-Updates und Übergang aus der Test-App](docs/APP-UPDATES.md)
9. [Nächstes Update: nummerierter Aufwand, Modell und offene Fragen](docs/AP11-NAECHSTES-UPDATE.md)

## Technische Richtung (verbindlich ab 13.11.2026)

**Android (Kotlin/Jetpack Compose + Room) ↔ Nextcloud Files/WebDAV ↔ ein zentraler SQLite-Single-Writer.** Jedes Gerät erstellt separate, unveränderliche JSON-Änderungsaufträge. Nur der Worker schreibt in eine lokale SQLite-Datenbank **außerhalb** des Nextcloud-Dateiordners und veröffentlicht bestätigte Snapshots und Receipts. Dadurch ist keine konkurrierende Schreibsperre zwischen Android-Geräten erforderlich.

- **[Sync-API v1 – für Codex verbindlich](docs/SYNC-API-V1.md)**: Protokoll, Pfade, Nachrichten, Pending/Receipt, Konflikte und Android-Aufgaben.
- **[Worker-Dienstkonzept](docs/WORKER-SERVICE-KONZEPT.md)**: SQLite-Transaktionen, systemd-Betrieb, Secret-Speicherung, Berechtigungen, Backup und Tests.
- **[Historischer Live-Pilot und Code (geschlossener PR #5)](https://github.com/Bhomas86/Korbiva/pull/5)**: Zwei Accounts, parallele PUTs, Replay und Crash-Simulation erfolgreich. **Das Pilot-JSON ist nicht das API-v1-Produktformat.**
- Frühere Entwürfe zu **Nextcloud Tables, WebDAV LOCK und Zwei-Flag-Sperren sind historisch**; keine neue App-Funktion gegen diese APIs implementieren.

## Nächster Schritt

**Dauerhaft signierte Beta prüfen und AP12 auf beiden Handys abnehmen.** Den manuellen Releaseworkflow auf main nutzen, APK-Signatur/Version/Quellcommit prüfen und anschließend die [sechs Geräteblöcke A–F](docs/AP12-GERAETEDURCHLAUF.md) durchführen. Für die permanente App neue Gerätebindungen im bestehenden Bestand kontrolliert einrichten; ungeklärte alte Outbox vorher klären. Betriebs-/Produktivfreigaben bleiben separat. Details: [Projektstatus](docs/PROJEKTSTATUS.md).

## Lizenz
Noch nicht festgelegt.

Aktuelles S10-Korrekturpaket für den gezielten Nachtest: [AP12 Beta 5](docs/releases/AP12-BETA5.md), [Projektstatus](docs/PROJEKTSTATUS.md). Bestehende Betreiberergebnisse bleiben erhalten; neue Geräteergebnisse werden gesondert erfasst.
