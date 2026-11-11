# Codex-Arbeitsanweisungen für Korbiva

## Projektphase
Dieses Repository ist zunächst ein **Anforderungs- und Planungsprojekt**. Nicht ungefragt einen Android-Scaffold oder Servercode generieren. Zuerst die Entscheidungen in `docs/ANFORDERUNGEN.md`, die Abläufe in `docs/ABLAEUFE.md`, die Architekturhinweise in `docs/ARCHITEKTUR.md`, die Synchronisierungsregeln in `docs/SYNCHRONISIERUNG.md` und das Anmeldekonzept in `docs/AUTHENTIFIZIERUNG.md` lesen.

## Ziel
Native Android-Einkaufsapp mit gemeinsam genutzter Nextcloud-Datenhaltung für zwei Nutzer, später erweiterbar. Benutzerdefinierte Nextcloud-Adresse und eigener Nextcloud-Login; keine voreingestellten privaten Daten. Weder Zugangsdaten noch Serveradressen aus einem echten Haushalt in Quelltext, Build-Konfiguration, CI oder Tests ablegen.

## Arbeitsregeln
- Deutschsprachige Fachbezeichnungen und Berichte. Präzise zwischen **beschlossen**, **technischem Vorschlag** und **offen** unterscheiden.
- Funktionalität vor UI-Design. Einfachheit und Schnellerfassung vor Featurefülle.
- Keine Artikelkategorien oder Filialverwaltung hinzufügen.
- Keine stillschweigenden Datenzusammenführungen über Listen hinweg.
- Die bisherige Nextcloud-Tables-API-Analyse ist in `docs/API-PRUEFUNG.md` dokumentiert: einfache CRUD-Operationen funktionieren, aber für atomare Mengenerhöhung, Versionsschutz, Idempotenz und Archiv-Transaktionen bietet die öffentliche API keine hinreichenden Garantien. Technische Empfehlung: kleines eigenes Nextcloud-App-Backend in vorhandener Nextcloud-DB. Vor Umsetzung Fachentscheidung bestätigen und Versions-/Integrationstests durchführen.
- Sicherheit: Login Flow v2, Autorisierung pro API-Aufruf, TLS, Input-Validierung, geschützte Token, idempotente Mutationen, Konfliktprüfung, Testfälle für zwei gleichzeitig aktive Geräte.
- Keine Produktionsserver-/Nextcloud-Aktionen ohne explizite Zustimmung.
- Änderungen zunächst über prüfbare Pull Requests mit Tests und knapper Zusammenfassung vornehmen.
