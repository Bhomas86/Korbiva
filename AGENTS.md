# Codex-Arbeitsanweisungen für Korbiva

## Projektphase
Dieses Repository ist zunächst ein **Anforderungs- und Planungsprojekt**. Nicht ungefragt einen Android-Scaffold oder Servercode generieren. Zuerst die Entscheidungen in `docs/ANFORDERUNGEN.md`, die Abläufe in `docs/ABLAEUFE.md`, die Architekturhinweise in `docs/ARCHITEKTUR.md`, die Synchronisierungsregeln in `docs/SYNCHRONISIERUNG.md` und das Anmeldekonzept in `docs/AUTHENTIFIZIERUNG.md` lesen.

## Ziel
Native Android-Einkaufsapp mit gemeinsam genutzter Nextcloud-Datenhaltung für zwei Nutzer, später erweiterbar. Benutzerdefinierte Nextcloud-Adresse und eigener Nextcloud-Login; keine voreingestellten privaten Daten. Weder Zugangsdaten noch Serveradressen aus einem echten Haushalt in Quelltext, Build-Konfiguration, CI oder Tests ablegen.

## Arbeitsregeln
- Deutschsprachige Fachbezeichnungen und Berichte. Präzise zwischen **beschlossen**, **technischem Vorschlag** und **offen** unterscheiden.
- Das erste UI-Konzept für Android ist in `docs/UI-KONZEPT.md` dokumentiert; **die Listenübersicht ist als Startbildschirm entschieden**, Navigation und visuelle Gestaltung sind noch Vorschläge.
- UX-Feedback: **separater Einkaufswagen pro Geschäftszeile bleibt** und öffnet den Einkaufsmodus, der Zeilenhauptbereich öffnet die Vorbereitung. Oberfläche **farbiger, lebendiger** gestalten (freundliche grün/mint- und warme Akzentfarben als unverbindliche Stilrichtung), ohne die kompakte Funktionalität zu opfern; Details in `docs/UI-KONZEPT.md`. Schnell erfassbare Planung, einhändiger Einkaufsmodus, Anwesenheitskürzel und Gruppen-Haken müssen dem dokumentierten Verhalten entsprechen.
- Funktionalität vor UI-Design. Einfachheit und Schnellerfassung vor Featurefülle.
- Gemeinsame Einkaufs-Sessions, Präsenz/Initialen, Heartbeat nur im Vordergrund und gemeinsamer Abschluss sind in `docs/GEMEINSAME-EINKAEUFE.md` definiert. Bei geschlossener App niemals weiter synchronisieren; Presence ist keine Sperre und darf keine Kaufentscheidungen steuern.
- Der fachliche Tabellenentwurf liegt in `docs/DATENMODELL.md`; **festgelegt** ist die visuelle Aggregation identischer Artikel aus Allgemein + Geschäft bei separaten Quellposten. Vor Umsetzung der Einkaufsansicht `docs/ZUSAMMENGEFASSTE-ARTIKEL.md` lesen (Mengen, Einheiten, Gruppen-Undo, Teilkauf, Archiv/Herkunft). **Noch keine Tabellen oder Zugänge automatisch anlegen.** Offene Schemaentscheidungen als solche behandeln. Keine selbst entwickelte Datenbank oder Nextcloud-Server-App einführen.
- Keine Artikelkategorien oder Filialverwaltung hinzufügen.
- Keine stillschweigenden Datenzusammenführungen über Listen hinweg.
- **Verbindliche Produktentscheidung:** Nextcloud Tables bleibt die Datenhaltung, **kein eigenes Nextcloud-Backend** vorsehen. Der Nutzer schlägt einen kooperativen Zwei-Flag-Schreibschutz in einer Steuerungszeile vor; vollständiger Entwurf und Grenzen in `docs/SCHREIBSPERRE.md`. Vor Codierung aktuelle/linear konsistente GETs, das sequentielle PUT/GET-Protokoll, Kollisionen, hängende Flags und Journaling für mehrstufige Operationen in isolierter Umgebung prüfen. Nicht behaupten, dass dieser Schutz serverseitige Transaktionen ersetzt. Der frühere API-Prüfbericht `docs/API-PRUEFUNG.md` dokumentiert die Grenzen der öffentlichen Tables-API, ist keine abweichende aktuelle Architekturvorgabe.
- Sicherheit: Login Flow v2, Autorisierung pro API-Aufruf, TLS, Input-Validierung, geschützte Token, idempotente Mutationen, Konfliktprüfung, Testfälle für zwei gleichzeitig aktive Geräte.
- Keine Produktionsserver-/Nextcloud-Aktionen ohne explizite Zustimmung.
- Änderungen zunächst über prüfbare Pull Requests mit Tests und knapper Zusammenfassung vornehmen.

- **Optionale Geschäftslogos:** Website einmalig auf Favicon prüfen, geeignetes Icon nach sicherer Verarbeitung per Nextcloud Files/WebDAV im gemeinsamen Ordner persistieren; in Nextcloud Tables nur Datei-Referenz/Version, auf neuen Handys automatisch nachladen und lokal cachen. Kein permanenter Fremdwebsite-Abruf. Fallback bleibt das pastellfarbene Geschäftskürzel. Keine Änderung an eingefrorenen UI-Bereichen. Siehe `docs/UI-KONZEPT.md` und `docs/DATENMODELL.md`.
- **Visuelles Review 12.11.2026:** Für die Korbiva-Startseite sind Kopfteil, Karte „Aktueller Einkauf“, mintfarbene Karte „Allgemein“ und Fußzeile/Bottom Navigation aus dem gezeigten farbigen Mockup **eingefroren**; nicht ungefragt umgestalten. Ausschließlich „Deine Geschäfte“ soll wieder **weiche Pastellfarben** erhalten (Kürzel links, diskrete farbige Einkaufswagen-Aktion rechts, große lesbare Vektor-Icons statt Emojis). Siehe `docs/UI-KONZEPT.md`.

- **UI-Review Vorbereitung (12.11.2026):** Vorbereitungsbildschirm grundsätzlich akzeptiert. **Einkaufswagen-Icon überall in identischer Form wie auf der akzeptierten Startseite** verwenden; farbiger Button-Hintergrund bleibt. Später bei vorhandenem Geschäftslogo **in der grünen Vorbereitungskopfzeile das Logo statt des Geschäftstexts** anzeigen, mit Textfallback und zugänglicher Beschriftung. Unterer Button heißt weiterhin `Bei [Geschäft] einkaufen`. Details in `docs/UI-KONZEPT.md`.
