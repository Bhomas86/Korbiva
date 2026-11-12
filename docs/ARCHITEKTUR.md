# Korbiva – Architekturleitlinien und Prüfaufträge
Stand 11.11.2026. **Vorschlag, technische Machbarkeit und Nextcloud-API noch zu verifizieren.**

## Leitbild
Native Android-App (Kotlin, Jetpack Compose) ↔ HTTPS/Nextcloud-Authentifizierung ↔ Nextcloud-seitige Tabellen/API. Zwei eigenständige Nextcloud-Konten, gemeinsame Berechtigungen. Keine direkten Datenbankzugriffe vom Mobilgerät. Keine festen Nutzerdaten, Serveradresse oder Credentials in App, Testfixtures oder Repository.

## Backend-Auswahl
- **Produktentscheidung nach API-Prüfung (11.11.2026):** Nextcloud Tables bleibt die Datenspeicherung, **kein eigenes Nextcloud-Backend**. Der Nutzer schlägt eine **kooperative Zwei-Flag-Schreibsperre** in einer zentralen Steuerungszeile vor. Technischer Entwurf: [Schreibsperre](SCHREIBSPERRE.md). Keine serverseitig erzwungene Transaktion; Funktion/Kollisionen/Fehler müssen real getestet werden. Bisherige API-Befunde bleiben in [API-Prüfung](API-PRUEFUNG.md) dokumentiert.
- **Grenzen des gewählten Ansatzes:** Mehrere Tables-Schreibvorgänge sind nicht automatisch eine Transaktion. Die clientseitige Zwei-Flag-Sperre koordiniert ausschließlich kooperierende Korbiva-Apps. Für atomare Wiederholung/Abbruch beim Einkaufsabschluss ist ein Tables-basiertes Operationsjournal mit Wiederaufnahme erforderlich; Crash-/Timeoutfälle und veraltete Reads gesondert testen.
- Nicht auf gleichzeitig bearbeitete XLSX-Datei setzen; Collabora-Locks und Office-Kollaboration liefern für mobile REST-Clients keine robuste atomare Einkaufslogik.
- Berechtigungen einer **Tables-Freigabe** sind nicht gleich einer gewöhnlichen Dateiordnerfreigabe. Server prüft Rechte auf Datensatzebene, wo erforderlich.
- Keine Notwendigkeit für zusätzliche separate PostgreSQL-/MySQL-Instanz, soweit Nextcloud-Backend genügt.

## Entitäten – vorläufiges logisches Modell

Das inzwischen ausgearbeitete **fachliche Tabellenmodell** ist in [DATENMODELL.md](DATENMODELL.md) dokumentiert. Es verwendet **zehn** vorgeschlagene Tables-Tabellen einschließlich Operationsjournal und Teilnahme-/Präsenzstatus; die Steuerungszeile für zwei Flags wäre eine **optionale elfte** Tabelle. Die alternative WebDAV-Sperre wurde aktiviert vorgefunden, aber noch nicht praktisch getestet. Dieses Modell ist **noch nicht auf der Produktiv-Nextcloud angelegt** und bleibt bis zur Abstimmung offener Detailfragen ein Entwurf.
- User (Nextcloud-Identität; keine separate Passwortdatenbank)
- Store (Geschäftskette, keine Filiale)
- Product (kanonischer Name; zusätzliche optionale Synonyme/Aliase)
- Unit (normalisierter Name, ggf. Dimension/Konvertierungsfaktor)
- ProductUnit (Produkt ↔ erlaubte Einheit, Standard)
- ShoppingList (ein globaler Allgemein-Bereich + Geschäftsliste je Store)
- ShoppingEntry (Produkt-ID, Listen-ID, optionale Menge, Einheit, Status, Version, Erstellungsmetadaten)
- ShoppingTrip (konkreter Einkauf bei Store, Status, Zeitpunkte)
- PurchasedEntry (Snapshot von Product-Name, gekaufter Menge/Einheit, ursprünglicher Listenherkunft, bestätigter Abhakreihenfolge)
- EntryEvent (hinzugefügt / Mengenänderung / gekauft / Undo, Zeit, Nutzer, Listenkontext, eindeutige Operation-ID)
- SuggestionHistory / abgeleitete Statistik (Ranking für Häufigkeit, Saison, Geschäft, Benutzer, Erfassungsreihenfolge; keine Kategorien)
- Optional ParkedEntry über ShoppingEntry.status statt zusätzlicher Tabelle.

Diese Namen sind **kein festgelegtes SQL-Schema**, sondern Grundlage für Normalisierung und Transaktionen. Artikel↔Geschäft ist durch wiederverwendbare Einkaufslisten/Einträge möglich, ohne eine unkontrollierte n:m-Autoabgleichlogik.

## Konsistenz und Nebenläufigkeit
- Konfliktvermeidung über [kooperative clientseitige Zwei-Flag-Schreibsperre](SCHREIBSPERRE.md) (Entwurf), neueste Zeile unter bestätigtem Lock lesen; kein stilles „letzter Schreibzugriff gewinnt“. Keine serverseitige Garantiezusage ohne Tests und keine sichere automatische Sperrfreigabe bei abgestürztem Client.
- Idempotenzschlüssel je Mutation; Wiederholungsversuche dürfen weder die Menge doppelt erhöhen noch doppelt archivieren.
- Zweistufiges Abhaken: lokale 2s Rückgängig-Frist, dann Mutation senden. Zweitgerät erhält nur bestätigte Serverzustände. Ausstehende Mutationen erkennbar, Fehler offen anzeigen.
- Zustandsübergänge von offen → gekauft → archiviert → wiederhergestellt nachvollziehbar; Undo/Wiederherstellung darf die Historienzählung nicht verfälschen.
- **Beschlossen:** online-first, nur bei geöffneter aktiver App synchronisieren (3–5 Sekunden Abfrage oder bessere verifizierte Nextcloud-Methode), nach dem Schließen keinerlei Hintergrundsync; Offline v1 nur zuletzt geladene Ansicht **schreibgeschützt**. Für instabile Verbindungen dennoch sichere Retry-/Fehlersemantik. Alle Fallregeln: [Synchronisierung und Fehlerbehandlung](SYNCHRONISIERUNG.md).
- Keine dynamische Umsortierung aktiver Einkaufslisten während einer Einkaufssession.

## Vorbereiteter Kotlin-API-Client (12.11.2026)

Der ausdrücklich beauftragte erste technische Implementierungsschritt liegt unter `api-client/` und ist in [API-Anbindung](API-ANBINDUNG.md) beschrieben: HTTPS-Verbindung ohne eingebettete Serverdaten, Nextcloud Login Flow v2 und nur lesende Tables-v1-Endpunkte. Keine Android-Oberfläche, keine persistente Credential-Ablage, keine CRUD-Mutationen. Erst nach isolierten Tests gegen die konkrete Installation weiterentwickeln.

## Android-Struktur – Vorschlag
- UI (Compose) / ViewModel / Domain-Logik / Repository / Nextcloud-API-Client.
- Für Login Nextcloud Login Flow v2, HTTPS und geschützte Token-Ablage (Android Keystore-basierte Lösungen). Serveradresse durch Nutzer erfassen.
- Keine sensitive Daten in Crash-/HTTP-Logs, keine geheimen Werte im Git, keine produktiven Accounts in Tests.
- Modularisierung des Rankings: zunächst deterministische lokale Regeln; Tests mit unterschiedlichen Jahreszeiten, Reihenfolgen und Geschäften.
- Automatisierte Tests für Normalisierung, Dublettenfälle, Einheiten, Undo, Teilmengen, Sortierung und konkurrierende Änderungen.
- Codex vor Implementierung zuerst API-Fähigkeiten der konkreten Nextcloud-/Tables-Version prüfen und Befunde dokumentieren. Keine Produktionsinstallation ohne explizite Freigabe.

## Abgrenzung
- v1: online-first, Android, gemeinsame Listen, Archiv, Schnellerfassung, Vorschläge, Sortierung, sicheres Mehrbenutzerverhalten.
- später: Offline-Queue, Widget, Barcode, Preise, UI-Feinschliff.
- Der Name **Korbiva** ist gewählt; eine rechtliche Markenfreigabe ist damit nicht belegt.
