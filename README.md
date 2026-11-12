# Korbiva

**Korbiva** ist eine geplante native Android-Einkaufslisten-App mit gemeinsam genutzten Daten auf einer selbst gehosteten Nextcloud.

> **Projektstand (12. November 2026): Konzeption plus vorbereitete Nextcloud-API-Anbindung.** Es gibt noch keine fertiggestellte oder getestete Android-App. Im Ordner `api-client/` entsteht ein eigenständiges, zunächst nur lesendes Kotlin-Modul. Ein Live-Test an der privaten Nextcloud und die Mehrbenutzer-Schreibkoordination stehen aus. Die früher diskutierte Nextcloud-Demo ist **nicht** die Codebasis dieses Projekts.

## Konzept
- Zwei oder mehr Benutzer mit eigenen Nextcloud-Konten, ohne eingebettete Zugangsdaten oder feste Serveradresse.
- Eine allgemeine Liste und zusätzliche geschäftsspezifische Listen. Beim Einkaufen werden beide zu einer Ansicht vereint.
- Schnellerfassung mit separater optionaler Menge, artikelspezifischen Einheiten, Autovervollständigung und fehlertoleranter Suche.
- Sechs dynamisch nachfüllbare Artikelvorschläge in kompaktem, komplett ausblendbarem Block; Ranking nach Häufigkeit, Geschäft, Saison und erlernter Eingabereihenfolge, **ohne Kategorien**.
- Einkaufsmodus: allgemeine und geschäftsspezifische Posten desselben Artikels **als eine sichtbare Zeile mit addierbarer Gesamtmenge**, interne Herkunft getrennt; per Tap komplett abhaken, zwei Sekunden Rückgängig vor Synchronisierung, kompakter Einkaufswagen, alphabetische oder gelernte geschäftsbezogene Reihenfolge.
- **Gemeinsamer Einkauf:** beide Benutzer können dieselbe Einkaufssitzung gleichzeitig bearbeiten; oben erscheinen Kürzel der aktuell anwesenden Nutzer, einer kann den Einkauf für beide abschließen.
- Einkauf pro Geschäft abschließen, Historie/Archiv und sichere Wiederherstellung.
- Offline-Bearbeitung kann später ergänzt werden.

## Projektdokumentation
1. [Vereinbarte Anforderungen](docs/ANFORDERUNGEN.md)
2. [Benutzerabläufe und Sonderfälle](docs/ABLAEUFE.md)
3. [Architekturvorschlag und technische Prüfaufträge](docs/ARCHITEKTUR.md)
   - [Datenmodell für Nextcloud Tables (Entwurf)](docs/DATENMODELL.md)
   - [Zusammengefasste Artikel im Einkaufsmodus](docs/ZUSAMMENGEFASSTE-ARTIKEL.md)
   - [Gemeinsame Einkaufssitzungen und Nutzerkürzel](docs/GEMEINSAME-EINKAEUFE.md)
   - [Android-Oberflächenkonzept (Entwurf)](docs/UI-KONZEPT.md)
   - [Prüfbericht zur Nextcloud-Tables-API](docs/API-PRUEFUNG.md)
   - [Vorbereitete Kotlin-API-Anbindung](docs/API-ANBINDUNG.md)
   - [Tables-Spaltenzuordnung: Schema v1 und IDs](docs/TABLES-SPALTENMAPPING.md)
   - [Anleitung: nur lesender Live-API-Test](docs/API-READONLY-TEST.md)
   - [Entwurf: Schreibsperre über zwei Nextcloud-Tables-Felder](docs/SCHREIBSPERRE.md)
4. [Synchronisierung und Fehlerverhalten](docs/SYNCHRONISIERUNG.md)
5. [Anmeldung, Langzeit-App-Token und Zugriffsrechte](docs/AUTHENTIFIZIERUNG.md)
6. [Arbeitsanweisungen für Codex](AGENTS.md)

## Technische Richtung (noch zu validieren)
Android: Kotlin/Jetpack Compose. **Entschieden: Nextcloud Tables bleibt die Datenspeicherung; kein eigenes Nextcloud-Backend für v1.** Eine zentrale Steuerungszeile mit je einem Schreibflag pro Benutzer soll konkurrierende App-Schreibzugriffe koordinieren. Dieses kooperative Sperrprotokoll und die Wiederherstellung bei Fehlern sind noch zu validieren; insbesondere ist ein mehrstufiger Einkaufsabschluss dadurch nicht automatisch atomar. [Spezifikation](docs/SCHREIBSPERRE.md).

## Nächster Schritt
Die wesentlichen UI-Ansichten sind abgestimmt. Das eigenständige Kotlin-API-Modul wurde in GitHub Actions mit **Java 17/Gradle 8.10.2** kompiliert; **18 isolierte Unit-Tests bestanden**. Als nächstes bei Gelegenheit die bereits vorbereiteten **nur lesenden** API-Live-Tests für beide Nextcloud-Konten durchführen. Danach isolierte Schreibkoordinations-/WebDAV-Tests und sichere Mutationen mit Journal, erst anschließend die Android-App an echte Tabellen anbinden. Keine Produktivinstallation ohne ausdrückliche Freigabe.

## Lizenz
Noch nicht festgelegt.
