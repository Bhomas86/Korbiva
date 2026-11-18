# Korbiva

**Korbiva** ist eine native Android-Einkaufslisten-App in Entwicklung mit gemeinsam genutzten Daten auf einer selbst gehosteten Nextcloud.

> **AP13:** Getrennte aktuelle Daten, Katalog und Monatsarchive sowie geordnete Stapelverarbeitung sind in [PR #31](https://github.com/Bhomas86/Korbiva/pull/31) implementiert und automatisch geprüft (237 Android-, 152 Worker- und 333 Werkzeugtests mit acht optionalen Auslassungen). [Umstellung und Prüfstand](docs/AP13-UMSTELLUNG.md). Beta10/1010 ist vorbereitet; noch kein APK-Release oder neuer Serverstart.

> **Aktuell 17.11.2026: AP12 ist vom Nutzer abgenommen und abgeschlossen.** Beta9 ist durch echte Handy-Messberichte belegt; [PR #30](https://github.com/Bhomas86/Korbiva/pull/30) ist in main integriert. Der Größen-/Wiederaufnahme-Nachtest bleibt auf die nächsten Testläufe verschoben. Für künftige Workeranpassungen sind **1000 ms Zykluspause** als Standard festgelegt. Abschluss und Folgeaufgaben: [AP12-Abnahme](docs/AP12-ABNAHME.md), [verbindliche Paketübersicht](docs/PROJEKTSTATUS.md).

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
10. [Aktuelle Übersicht: abgeschlossene Pakete, offene Abnahmen und Folgearbeiten](docs/PROJEKTSTATUS.md)
11. [Vereinbarte Projektplanung AP13–AP15, einschließlich Serverinstallation und Geräteanmeldung](docs/PROJEKTPLAN.md)

## Technische Richtung (verbindlich ab 13.11.2026)

**Android (Kotlin/Jetpack Compose + Room) ↔ Nextcloud Files/WebDAV ↔ ein zentraler SQLite-Single-Writer.** Jedes Gerät erstellt separate, unveränderliche JSON-Änderungsaufträge. Nur der Worker schreibt in eine lokale SQLite-Datenbank **außerhalb** des Nextcloud-Dateiordners und veröffentlicht bestätigte Snapshots und Receipts. Dadurch ist keine konkurrierende Schreibsperre zwischen Android-Geräten erforderlich.

- **[Sync-API v1 – für Codex verbindlich](docs/SYNC-API-V1.md)**: Protokoll, Pfade, Nachrichten, Pending/Receipt, Konflikte und Android-Aufgaben.
- **[Worker-Dienstkonzept](docs/WORKER-SERVICE-KONZEPT.md)**: SQLite-Transaktionen, systemd-Betrieb, Secret-Speicherung, Berechtigungen, Backup und Tests.
- **[Historischer Live-Pilot und Code (geschlossener PR #5)](https://github.com/Bhomas86/Korbiva/pull/5)**: Zwei Accounts, parallele PUTs, Replay und Crash-Simulation erfolgreich. **Das Pilot-JSON ist nicht das API-v1-Produktformat.**
- Frühere Entwürfe zu **Nextcloud Tables, WebDAV LOCK und Zwei-Flag-Sperren sind historisch**; keine neue App-Funktion gegen diese APIs implementieren.

## Nächster Schritt

Die [Folgeplanung AP13–AP15](docs/PROJEKTPLAN.md) ist vom Nutzer bestätigt: Datenaufteilung/Synchronisierung, Bedienung/Komfort und Betrieb/Freigabe. AP15 umfasst auch ein vorgesehenes Worker-Installationsskript für einen neuen Server und einmalige Ordner-/Rechteeinrichtung bei Anmeldung neuer Geräte. Die Details hierzu werden erst in AP15 geklärt; die Umsetzung hat noch nicht begonnen. AP12 bleibt abgeschlossen.

**Nächstes Umsetzungspaket ist AP13.** Zunächst Daten-/Synchronisierungsvertrag und Abnahme für die vereinbarte Aufteilung konkretisieren; AP14 und AP15 folgen gemäß [Projektplan](docs/PROJEKTPLAN.md). Der aus AP12 verschobene Größen-/Wiederaufnahme-Nachtest wird bei den nächsten betroffenen Testläufen nachgeholt. Bestehende Nachweise bleiben erhalten; S25 bleibt zurückgestellt. Details: [Projektstatus](docs/PROJEKTSTATUS.md).

## Lizenz
Noch nicht festgelegt.

Aktuelles Paket: [Beta-Tempomesslabor](docs/BETA-TEMPO-LABOR.md), bisheriger Zeitformat-Fix [Beta 7](docs/releases/AP12-BETA7.md), [Projektstatus](docs/PROJEKTSTATUS.md). Bestehende Betreiberergebnisse bleiben erhalten; neue Geräteergebnisse werden gesondert erfasst.

Lesende gebündelte Diagnose des separaten Beta-Labors: [Prüfcode und Ausführung](docs/BETA-LABOR-PRUEFUNG.md). Trennt native Rechte, Workerzugriff und noch offenen Handy-Nachweis.

Historischer Beta9-Paketnachweis: [Dateisperren und auswertbare Labormessung](docs/releases/AP12-BETA9.md). Neuere Betreiberergebnisse und Folgeaufgaben stehen vorrangig im [Projektstatus](docs/PROJEKTSTATUS.md).
