# Korbiva

**Korbiva** ist eine geplante native Android-Einkaufslisten-App mit gemeinsam genutzten Daten auf einer selbst gehosteten Nextcloud.

> **Projektstand (11. November 2026): Funktionsplanung.** Es gibt noch keine fertiggestellte oder getestete Android-App. Die früher diskutierte Nextcloud-Demo ist **nicht** die Codebasis dieses neuen Projekts.

## Konzept
- Zwei oder mehr Benutzer mit eigenen Nextcloud-Konten, ohne eingebettete Zugangsdaten oder feste Serveradresse.
- Eine allgemeine Liste und zusätzliche geschäftsspezifische Listen. Beim Einkaufen werden beide zu einer Ansicht vereint.
- Schnellerfassung mit separater optionaler Menge, artikelspezifischen Einheiten, Autovervollständigung und fehlertoleranter Suche.
- Sechs dynamisch nachfüllbare Artikelvorschläge in kompaktem, komplett ausblendbarem Block; Ranking nach Häufigkeit, Geschäft, Saison und erlernter Eingabereihenfolge, **ohne Kategorien**.
- Einkaufsmodus: Artikel per Tap abhaken, zwei Sekunden Rückgängig vor Synchronisierung, kompakter Einkaufswagen, alphabetische oder gelernte geschäftsbezogene Reihenfolge.
- Einkauf pro Geschäft abschließen, Historie/Archiv und sichere Wiederherstellung.
- Offline-Bearbeitung kann später ergänzt werden.

## Projektdokumentation
1. [Vereinbarte Anforderungen](docs/ANFORDERUNGEN.md)
2. [Benutzerabläufe und Sonderfälle](docs/ABLAEUFE.md)
3. [Architekturvorschlag und technische Prüfaufträge](docs/ARCHITEKTUR.md)
   - [Prüfbericht zur Nextcloud-Tables-API](docs/API-PRUEFUNG.md)
4. [Synchronisierung und Fehlerverhalten](docs/SYNCHRONISIERUNG.md)
5. [Anmeldung, Langzeit-App-Token und Zugriffsrechte](docs/AUTHENTIFIZIERUNG.md)
6. [Arbeitsanweisungen für Codex](AGENTS.md)

## Technische Richtung (noch zu validieren)
Android: Kotlin/Jetpack Compose. Server: Nextcloud mit Nutzer-Login (Login Flow v2), Tabellen/REST-API. Nextcloud Tables ist ein erster Kandidat; ob seine API für atomare, konfliktfreie Mehrbenutzeränderungen und Archivierung genügt, **muss** vor der Implementierung geprüft werden. Bei Bedarf wäre ein kleines eigenes Nextcloud-Backend eine Alternative.

## Nächster Schritt
Synchronisierung, Mehrbenutzerkonflikte und Fehlerfälle konkret festlegen. Danach UI-Konzeption und technische Implementierung. Keine Produktivinstallation ohne ausdrückliche Freigabe.

## Lizenz
Noch nicht festgelegt.
