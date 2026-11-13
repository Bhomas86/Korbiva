# Korbiva – Architektur (gültig ab 13.11.2026)

**Technische Entscheidung:** Ein zentraler Single-Writer verarbeitet Nextcloud-WebDAV-Aufträge in einer **lokalen SQLite-Datenbank auf dem Server**. Android (Kotlin/Jetpack Compose) nutzt Nextcloud **Files/WebDAV** als Austauschkanal, nicht Nextcloud Tables als Datenbank-API. Die bisherige Tables-Zwei-Flag-Sperre und native WebDAV-LOCKs sind **abgelöst**.

**Verbindliche Primärquellen für Codex:**
1. [SYNC-API-V1.md](SYNC-API-V1.md) – verbindlicher, versionierter Vertrag zwischen App und Worker.
2. [WORKER-SERVICE-KONZEPT.md](WORKER-SERVICE-KONZEPT.md) – Dienst, Berechtigungen, SQLite-Transaktionen, Backup und Betrieb.
3. [SYNCHRONISIERUNG.md](SYNCHRONISIERUNG.md) – festgelegtes App-Verhalten und Konflikterwartungen.
4. [AUTHENTIFIZIERUNG.md](AUTHENTIFIZIERUNG.md) – Nextcloud Login Flow v2, Token-Lebenszyklus.
5. [ANFORDERUNGEN.md](ANFORDERUNGEN.md), [ABLAEUFE.md](ABLAEUFE.md), [UI-KONZEPT.md](UI-KONZEPT.md), [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md) – unveränderte Fach- und UI-Entscheidungen.

## Systemübersicht

\`\`\`text
Android A                        Android B
Kotlin / Jetpack Compose         Kotlin / Jetpack Compose
Room Cache + Outbox              Room Cache + Outbox
  │ Login Flow v2, WebDAV          │ Login Flow v2, WebDAV
  └──────────────┬─────────────────┘
                 │
      Nextcloud-Dateifreigaben / Sync-v1
      inbox/<deviceid>  (unveränderliche Requests)
      state/current.json (bestätigter gemeinsamer Zustand)
      receipts/<deviceid> (Ergebnis je Operation)
                 │
         ein zentraler Worker
         (Python, geplantes systemd)
                 │
         lokale SQLite-Datenbank
         nur Server, nur Writer
\`\`\`

**Live-Basis:** Im [Pilot-PR #5](https://github.com/Bhomas86/Korbiva/pull/5) wurden auf der privaten Nextcloud gleichzeitige *verschiedene* Datei-Neuerstellungen aus beiden Konten, ein SQLite-COMMIT, ein kontrollierter Abbruch vor Publikation, idempotenter Replay und ein identischer 211-Byte-Snapshot erfolgreich getestet. **Noch kein fertiger Dauerbetrieb oder Produkt-v1-Protokoll.**

## Datenhaltung und Konsistenz

- Die serverlokale SQLite-DB ist die einzige maßgebliche fachliche Datenquelle; Nextcloud transportiert Schreibaufträge und publiziert nur vom Worker erzeugte bestätigte Snapshots.
- Nur der Worker ändert SQLite; SQLite-Transaktionen kapseln fachlich zusammengehörige Operationen, z. B. Gruppen-Abhaken, Abschluss, Archiv und Restore.
- Jede eingehende Mutation hat unveränderliche \`operation_id\`, \`device_id\`, pro Gerät aufsteigende Sequenznummer und Payload-Hash. SQLite-Journal führt Mutationen und Endergebnisse atomar; identischer Replay erzeugt **keine Dublette**, geänderter Replay ist ein Konflikt.
- \`PUT\`/HTTP 201 bestätigt nur den Upload, nicht den fachlichen Schreibvorgang. Das Android-Gerät wartet auf das passende **Receipt** und einen ausreichend aktuellen **Snapshot**.
- Ein serverseitiger \`state_version\` und fachliche Objekt-\`revision\` unterscheiden transportierte, angewandte, abgelehnte und konkurrierende Änderungen. Delta-Mengen seriell anwenden; absolute Werte mit \`expected_revision\` prüfen. Kein stilles „last-write-wins“.
- Für ein Gerät sind Reihenfolge und begrenzte Wiederholungen erforderlich; die andere Device-Queue darf bei einer einzelnen Sequenzlücke weiter verarbeitet werden.
- Hintergrundloses Android-Verhalten bleibt **beschlossen**: App aktiv = Sync (ca. 3–5s Startwert), App im Hintergrund/geschlossen = kein Sync/Heartbeat. Offline v1 ist zuletzt bestätigte Ansicht **schreibgeschützt**, nur bereits online eingereichte unbestätigte Operationen werden bei App-Resume mit identischer ID wiederhergestellt.

## Fachliche Entitäten – nicht an Tables gekoppelt

Das historische [DATENMODELL.md](DATENMODELL.md) beschreibt die Fachobjekte, **aber seine Tables-Tabellen, Row-IDs und Verwaltungs-API gelten nicht mehr als Speicherschema**. Der neue SQLite-Entwurf wird an den Fachregeln ausgerichtet:

- **Geschäftskette** (keine Filialverwaltung), **Produktstamm**, Synonyme, **Einheiten** und Produkt-Einheiten-Zuordnung.
- **Einkaufsposten** mit \`product_id\`, \`list_scope=general|store\`, optional \`store_id\`, Menge/Einheit, Status, Revision und Tombstone. Allgemein und Laden bleiben **separate Quellposten**.
- **Einkaufssitzung** (\`trip_uuid\`), **gekaufte Quellposten und Archiv-Snapshot**, **Ereignisse** zur Lernstatistik, **Präsenz** (nur Vordergrund), **Operationsjournal** und **Geräte-Sequenzstände**.
- Die Android-Einkaufsansicht aggregiert identische Produkte aus Allgemein + Geschäft in **eine sichtbare Zeile**; in der DB wird diese Herkunft nicht versehentlich zusammengeführt. Gruppen-Abhaken ist eine atomare fachliche Operation. Die Herkunft erscheint nur bei expliziten Details.
- **Einkauf wiederherstellen** reaktiviert dieselbe \`trip_uuid\`; bereits gekaufte Artikel bleiben abgehakt im gemeinsamen Einkaufswagen; offene Posten bleiben offen. Lern-/Kaufstatistik zählt ausschließlich den aktuell finalen Abschluss.
- Intelligente Vorschläge bleiben lokal deterministisch berechnet, aus serverbestätigten Historien/Metadaten; keine Kategorien. Sortierung wird beim Beginn einer Einkaufssitzung eingefroren, nicht dynamisch umgeordnet.

## Android – jetzt von Codex umsetzen

**Empfohlene Modulgrenzen:**
- UI (Jetpack Compose) ↔ ViewModel ↔ Use Cases ↔ Repository.
- Room für lokale **bestätigte** Snapshot-Projektion, Einstellungen, persistierte Outbox und Syncstatus.
- \`SyncTransport\` abstrahiert \`getSnapshot(ifNoneMatch)\`, \`submitImmutableOperation\`, \`getReceipt\`, \`inspectUpload\`; initial \`FakeSyncTransport\` für UI-Tests, später \`NextcloudDavTransport\`.
- \`SyncEngine\` verwaltet one-at-a-time Sync je Identität, Versionsprüfung, Backoff, Crash-/Retry-Zustand, 2s lokale Undo-Frist, sichtbare Pending-/Conflict-Zustände. **Nicht direkt Tables-GET/PUT aus den ViewModels**.
- Login Flow v2 nutzt nutzerdefinierte HTTPS-Adresse und gerätespezifisches Nextcloud-App-Passwort, Keystore-basierte Speicherung, sichere Abmeldung. Kein hart kodierter Server, Account oder Token; keine produktiven Secrets in Tests/Git.
- Die App startet mit dem vereinbarten UI-Konzept: Startliste, geschäftsspezifische Wagen-Aktion, kompakte Vorschläge, zusammengeführte Einkaufszeilen, eingeklappter Wagen, Abschluss-/Restore-Dialog, Historie und Einstellungen.

**Codex-Arbeitsfolge:** Erst Interfaces + JSON-Fixtures + Room + FakeSyncTransport + Unit-Tests; danach UI und Backend-Integration in eigener PR. Fehlende Worker-Funktionen nicht vortäuschen; bis zu deren Implementierung Fake-/Unsupported-Zustand klar kennzeichnen.

## Worker – parallel, nicht als Android-Abhängigkeit

- Ein dauerhaft laufender Python-Dienst (systemd bevorzugt), kein zusätzlicher öffentlich erreichbarer Dienstport.
- SQLite-WAL auf lokalem Dateisystem, ein Host/Writer, \`BEGIN IMMEDIATE\`, eindeutige Operations-/Geräte-Sequenzen und fachliche Revisionen; neu zu implementierende Receipt-/Snapshot-Logik gemäß [SYNC-API-V1.md](SYNC-API-V1.md).
- Separate Berechtigungen pro Nextcloud-Inbox und Nur-Lesezugriff der mobilen Clients auf bestätigte \`state\`-/\`receipts\`-Artefakte. Ein breit beschreibbarer Pilotordner ist keine sichere Autorisierungsarchitektur.
- DB-Backups mit SQLite-Backup-API inklusive Wiederherstellungsprüfung, Secrets nicht im Sourcecode, Prozess-Monitoring, Backoff und ETag-geprüfte Bereinigung.
- Stufenweises Entwickeln anhand des bestätigten Piloten, noch **kein Produktiv-Deploy**.

## Historische Technik (nicht mehr implementieren)

- [SCHREIBSPERRE.md](SCHREIBSPERRE.md): frühere **Zwei-Flag-Sperre** in Nextcloud Tables – verworfen.
- [API-PRUEFUNG.md](API-PRUEFUNG.md): historische CRUD-/WebDAV-Tests – insbesondere zweimal HTTP 200 bei exakt gleichzeitigem exklusivem LOCK und nachfolgendem UNLOCK HTTP 500. Konsequenz: **keine** globale Client-WebDAV-Sperre im neuen Design.
- [DATENMODELL.md](DATENMODELL.md): weiter gültig als Fachmodell, **nicht** als Tabellen-API- oder Datenbank-Migrationsplan.

Änderungen an der Schnittstelle müssen API-versioniert und beidseitig (Codex-App/Worker) getestet werden. Neue Hintergrunddienste, Serverordner, Rechteänderungen oder Datentransfers auf produktive Daten erfordern separate Freigabe.
