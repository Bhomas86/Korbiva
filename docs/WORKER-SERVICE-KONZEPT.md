# Korbiva – zentraler Worker: Implementierungsplan und Betrieb

**Status 13.11.2026:** Zielkonzept für den Server-Entwicklungsstrang. [Synchronisationsvertrag v1](SYNC-API-V1.md) definiert die Daten, Status und Pfade für Android. **Noch kein installierter Dauerbetrieb**. Die dokumentierte Pilot-Demo hat live funktioniert, nicht dieser neue Voll-Worker.

## 1. Aufgaben und harte Grenzen

Der Worker läuft auf dem bestehenden Nextcloud-LXC/Proxmox-System. Er greift **nur über Nextcloud WebDAV** auf die Eingangs-/Ausgangsdateien zu. Die eigentliche SQLite-Datei liegt in einem **nicht über Nextcloud Files synchronisierten** lokalen Verzeichnis. **Kein zusätzlicher öffentlich erreichbarer Serverport, keine Android-Direktverbindung zur DB, keine Nextcloud-App nötig.**

Prozessaufgaben:
1. Konfiguration ohne Klartext-Passwort in Befehlszeile laden; Nextcloud-App-Passwort aus einer \`0600\`-berechtigten Datei oder systemd Credential beziehen.
2. Alle bekannten Geräteeingänge lesen (begrenzt, Seiten-/Dateigröße prüfen), nur neue **unveränderliche** Mutationsdateien akzeptieren.
3. Für jede Geräte-Queue fortlaufende Sequenznummern beachten; unerwartete Lücken nicht überspringen.
4. Mutation validieren und in **einer** SQLite-Transaktion zusammen mit Operationsjournal und endgültigem Resultat committen.
5. Danach einen bestätigten Snapshot plus das passende Receipt über WebDAV veröffentlichen und lesend prüfen. Bei Fehler erneut versuchen, nie die SQLite-Transaktion blind wiederholen.
6. Bereits abgearbeitete Inbox-Dateien erst nach verifizierter vollständiger Publikation und inhalts-/ETag-gesicherter Identitätsprüfung löschen.
7. Erkennbaren Gesundheitsstatus ausgeben (letzter Lauf, letzter Commit, aktuelle Snapshot-Version, Queue-Länge, letzte Fehlermeldung **ohne** Secrets/Personendaten).

**Fail-closed:** Neue/unerwartete Schema-Version, nicht verifizierte Datei, zweifelhafte Berechtigung, geändertes JSON, unklare Löschantwort oder kaputte DB ⇒ nie stillschweigend überschreiben/wegwerfen.

## 2. SQLite-Schema – Vorschlag, nicht bereits implementiert

Diese Tabellen sind interne Serverdetails. Die Android-App kennt nur den JSON-Vertrag:

\`\`\`sql
-- Minimaler vertraglicher Kern; fachliche Tabellen werden separat migriert.
CREATE TABLE operations (
    operation_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    payload_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('applied','rejected')),
    error_code TEXT,
    state_version INTEGER,
    receipt_json TEXT NOT NULL,
    UNIQUE(device_id, sequence)
);
CREATE TABLE devices (
    device_id TEXT PRIMARY KEY,
    next_sequence INTEGER NOT NULL DEFAULT 1,
    last_seen_server_at TEXT
);
CREATE TABLE metadata (
    id INTEGER PRIMARY KEY CHECK(id=1),
    schema_version INTEGER NOT NULL,
    state_version INTEGER NOT NULL
);
\`\`\`

- \`BEGIN IMMEDIATE\`/sicheres Commit; \`PRAGMA foreign_keys=ON\`, \`journal_mode=WAL\` bei lokalem POSIX-Dateisystem; regelmäßig SQLite \`PRAGMA quick_check\` / Backups.
- Eindeutige fachliche IDs und Fremdschlüssel; Einträge/Mengen getrennt nach Quellliste \`general\` und \`store\`, auch wenn die Android-UI sie **visuell zusammenfasst**. Für absolute Änderungen \`revision\` je Fachobjekt.
- Mengen als normalisierte Dezimalwerte in SQLite (fest definierter Dezimalmaßstab oder kanonische Dezimalstrings; **keine** unkontrollierten Float-Summen).
- \`trip_uuid\` bleibt bei Restore unverändert; nur ein aktiver Trip je Geschäft. Kaufpositionen und Lernstatistik nur aus dem finalen, aktuellen Commit ableiten. Tombstones und revisionsbasierte Konfliktprüfung.
- SQLite-Recovery ist **nicht** identisch mit einem bloßen JSON-Export. Regelmäßige geprüfte Backup-Dateien außerhalb Nextcloud Files, inkrementelle Wiederherstellung und Neustart-Grenzen definieren. Sicherheitskopien nicht mit ungeprüftem \`cp\` während eines aktiven WAL-Writers erstellen; SQLite-Backup-API oder \`VACUUM INTO\` plus Konsistenzcheck verwenden.

## 3. systemd statt neuer VM

Empfohlen: ein eigener unprivilegierter Dienstbenutzer, getrenntes Daten-/Konfigurationsverzeichnis, ein systemd-Dienst:

\`\`\`text
ExecStart=/usr/bin/python3 -m korbiva_worker --config /etc/korbiva/worker.toml
WorkingDirectory=/opt/korbiva-worker
StateDirectory=korbiva
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/var/lib/korbiva
\`\`\`

Das ist eine **Skizze**, kein ausführbares, getestetes Unit-File: \`ExecStart\`, \`WorkingDirectory\`, \`ProtectHome\`, \`StateDirectory\`, dynamische Nutzer und die konkreten Pfade müssen vor einer Installation mit der tatsächlichen LXC-Umgebung abgeglichen werden. Nicht als Root laufen. Alle lokalen Filesystem-Rechte und Nextcloud-DAV-Berechtigungen sind zu testen.

**Betriebsschleife:** 2–5 Sekunden Polling als erster Wert, bei Netzfehlern exponentieller Backoff (z. B. bis 60 s), und kein paralleler zweiter Worker; lokale Prozess-Sperre über \`flock\` auf demselben Host. Für echtes HA/mehrere Hosts reicht \`flock\` nicht.

**Sicherheitskern:** Der Worker kann aus einer Datei im gemeinsam beschreibbaren Nextcloud-Testordner **nicht belastbar auf den Verfasser schließen**. Vor Produktionsfreigabe brauchen wir z. B. getrennte Uploadfreigaben pro Account, vom Worker verifizierte Nextcloud-Schreibidentität oder eine gleichwertige serverseitig erzwungene Authentisierung. Namen im Dateipfad/JSON allein sind keine Berechtigung. Receipts/State dürfen von Android nicht veränderbar sein.

## 4. Implementierung in Stufen

**Stufe A – Grundlage (derzeit Pilot):** Zwei Konten laden unterschiedliche Dateien parallel hoch, zentraler SQLite-Commit, simulierte Unterbrechung nach Commit, Replay, Snapshot, Aufräumen. **Live-Test bestanden.** Pilotcode auf Draft-PR #5: https://github.com/Bhomas86/Korbiva/pull/5.

**Stufe B – Worker-Dienst und v1-Protokoll (jetzt vorzubereiten):** Konfigurations- und Secret-Verwaltung; dynamische Geräte; Versionierungs-/Paketparser; Receipt-Ablage; idempotente Wiederherstellung; fester Prozess-/Poll-Lebenszyklus. **Keine Produktionsinstallation oder Übernahme von Pilot-DB per automatischer Migration.**

**Stufe C – Fachoperationen:** \`entry.add\` mit Mengen-/Listen-Deduplizierung; \`entry.quantity.adjust\` (Delta); \`entry.quantity.set\` (Revision); \`entry.remove\` (Tombstone); \`trip.check_group\`/Undo. Jede Operation mit positivem und negativem Test.

**Stufe D – Einkaufsabschluss/Restore/Präsenz:** atomare Transaktionen über Listen+Trip+Archiv, idempotente Statistikberechnung, nur ein aktiver Trip je Geschäft; Präsenz-Heartbeat nur bei offener Einkaufsansicht.

**Stufe E – Produktreife:** Stresstest mit 2 echten Android-Geräten, Docker/systemd Deployment, Migrationen, Berechtigungen, Backup+Restore, Protokoll-Upgrade, Retention, Monitoring, Zugriffsentzug und Wiederherstellung nach kompletter Server-/Datenplattenstörung.

## 5. Zusätzliche Tests, die der Pilot noch NICHT belegt

- Echte Prozessbeendigung zwischen COMMIT und Snapshot-/Receipt-PUT; Restart mit demselben Journal.
- Unterbrochene und doppelte WebDAV-Requests, 412/409, 401/403/429/5xx, ETag-Prüfung, fehlende \`DELETE\`-Bestätigung.
- Android-App muss eigenes Gerät und lokale Sequenz nach Neustart dauerhaft behalten, darf nicht zurücksetzen.
- Konkurrierende Deltas am selben Artikel, absolute Mengen-/Move-Konflikte, check/undo, Kaufabschluss und Restore.
- Reihenfolge- und Löschtests über mindestens 1000 Ereignisse, Inbox- und Receipt-Retention, leere Inbox nach Verarbeitung.
- Nur serverseitig geprüfter Benutzer darf die eigene Inbox beschreiben; Clients dürfen niemals \`state/current.json\` überschreiben.
- DB-Backup bei aktivem SQLite-WAL-Writer und Wiederherstellung mit Serverversion ≥ Cloudversion.

## 6. Koordination mit Codex

Codex darf die Android-App **sofort** gegen \`SyncTransport\` und feste JSON-Fixtures entwickeln. Jeder nicht implementierte Server-Endpunkt muss im App-Code bewusst als \`unsupported\`/Fake-Transport markiert sein – keine ungetestete serverseitige Funktion als bereits vorhanden behandeln.

Arbeiten am Worker erfolgen **in eigenem PR**, um Android-Code nicht zu blockieren oder alte Tables-Logik wieder einzuführen. Die Hauptwahrheit bleibt [SYNC-API-V1.md](SYNC-API-V1.md). Änderungen der gemeinsamen JSON-Vertragsfelder nur versioniert, mit Tests und nach Koordination beider Seiten.
