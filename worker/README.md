# Korbiva – Sync-API-v1-Worker: Kernlogik (Entwicklungszweig)

**Nicht installieren. Kein Dauerbetrieb. Kein Zugriff auf Nextcloud.** Dieser Entwicklungszweig legt die atomare, lokale SQLite-Schicht für den zukünftigen Worker an. Die fachliche Schnittstelle ist [SYNC-API-V1](../docs/SYNC-API-V1.md); die Betriebsarchitektur ist im [Worker-Konzept](../docs/WORKER-SERVICE-KONZEPT.md) dokumentiert.

## Bereits implementiert (nur lokal, keine Netzwerkaufrufe)

- \`engine.sqlite_db(path)\` erstellt ausschließlich eine explizit als Korbiva-Worker-v1 markierte lokale SQLite-Datei; bereits vorhandene fremde SQLite-Dateien werden nicht übernommen.
- \`engine.process(db, raw, device, seq, op_id)\` validiert JSON-v1-Anträge. Bei \`BEGIN IMMEDIATE\` wird pro Device streng nach Sequenz verarbeitet und pro Mutation **fachliches Ergebnis plus Receipt im selben SQLite-Commit** gespeichert.
- Bei wiederholter **identischer** Operation gibt es dasselbe gespeicherte Receipt zurück (\`DUPLICATE\`), ohne erneute fachliche Wirkung. Geänderte Daten mit gleicher Operation-ID/Sequenz führen zum Sicherheitsabbruch.
- Grundoperationen: \`entry.add\` (kompatible Mengen derselben Liste seriell addieren), \`entry.quantity.adjust\` (exakte Decimal-Arithmetik), \`entry.quantity.set\` (mit \`expected_revision\`), \`entry.remove\` (Tombstone mit Revision).
- Zwei ähnliche Posten aus **verschiedenen Quelllisten** werden nicht still zusammengeführt. Stale absolute Änderungen erhalten ein **\`rejected\`-Receipt** mit \`VERSION_CONFLICT\` und blockieren die Device-Queue nicht.
- \`state(db)\` erzeugt ein fachlich begrenztes, serverbestätigtes Projektionsobjekt mit \`state_version\` und \`processed_sequences\`. \`generated_at\` muss die spätere Publikationsschicht hinzufügen.
- Für noch nicht implementierte Operationen (\`trip.finish\`, Group-Check, Archiv, Restore, Präsenz) wird ausdrücklich \`rejected / UNSUPPORTED_OPERATION\` zurückgegeben, statt Erfolg vorzutäuschen.

## Ausführung der lokalen Tests

\`\`\`bash
python3 -m unittest discover -s worker/tests -p 'test_engine.py' -v
\`\`\`

Diese Tests benötigen nur Python 3.12 und die Standardbibliothek. Sie sind vollständig offline und erzeugen nur kurzlebige Dateien in einem temporären Testverzeichnis.

## Noch erforderlich, bevor daraus ein dauerhaft laufender Worker wird

- Nextcloud-WebDAV-Transport aus dem erfolgreichen [Pilot PR #5](https://github.com/Bhomas86/Korbiva/pull/5) sorgfältig auf das **neue v1-Format** übertragen. Der Pilot verwendet noch \`device=a|b\` und ein anderes Payload-Schema; **keine direkte unkontrollierte Übernahme**.
- Trennung von Geräten/Identitäten: Ein Endgerät darf nur seine eigene Inbox schreiben und nicht die Snapshot-/Receipt-Dateien ändern. Shared-Pilot-Ordner genügt nicht.
- Receipts und Snapshots byteidentisch veröffentlichen und GET/ETag-basiert verifizieren, erst danach Inbox-Dateien kontrolliert entfernen; Ausfall-/Retry-Fälle testen.
- Fehlerfälle und Validierungsfehler auf definierten Quarantäne-/Receipt-Pfad verarbeiten (nicht interpretierbare Dateinamen dürfen nicht blind gelöscht werden).
- Endgültiges Fach-SQLite-Schema mit Produktnamen, Einheiten, Trip- und Kauflogik sowie Historie/Migrationspfad; die hier enthaltene Tabelle \`entries\` ist **nur ein frühes Kernmodell**.
- Worker-Loop mit begrenztem Polling, Backoff, nur einem Writer pro Host, geschützten systemd-Credentials, robustem Service-Stop, SQLite-Backup und Restore. Keine Produktionseinstellungen ändern ohne gesonderte Freigabe.
- Integrationstests mit zwei **wirklich** getrennten Nextcloud-Konten, Langzeitbetrieb und tatsächlichem Prozesskill.

## Für Codex (Android)

Dieses Worker-PR blockiert die App **nicht**. Für Kotlin/Compose/Room ist ausschließlich der **verbindliche Vertrag** [SYNC-API-V1](../docs/SYNC-API-V1.md) auf \`main\` maßgeblich. Die App entwickelt zunächst FakeSyncTransport/JSON-Fixtures; sie darf nicht aus der Existenz der Python-\`process\`-Funktion auf einen bereits verfügbaren WebDAV-Service schließen.
