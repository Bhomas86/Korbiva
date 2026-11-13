# Korbiva – Sync-API-v1-Worker: Kernlogik (Entwicklungszweig)

**Nicht installieren. Kein Dauerbetrieb. Kein Zugriff auf Nextcloud.** Dieser Entwicklungszweig legt die atomare, lokale SQLite-Schicht für den zukünftigen Worker an. Die fachliche Schnittstelle ist [SYNC-API-V1](../docs/SYNC-API-V1.md); die Betriebsarchitektur ist im [Worker-Konzept](../docs/WORKER-SERVICE-KONZEPT.md) dokumentiert.

## Bereits implementiert (nur lokal, keine Netzwerkaufrufe)

- `engine.sqlite_db(path)` erstellt ausschließlich eine explizit als Korbiva-Worker-v1 markierte lokale SQLite-Datei; bereits vorhandene fremde SQLite-Dateien werden nicht übernommen.
- `engine.process(db, raw, device, seq, op_id)` validiert JSON-v1-Anträge. Bei `BEGIN IMMEDIATE` wird pro Device streng nach Sequenz verarbeitet und pro Mutation **fachliches Ergebnis plus Receipt im selben SQLite-Commit** gespeichert.
- Bei wiederholter **identischer** Operation gibt es dasselbe gespeicherte Receipt zurück (`DUPLICATE`), ohne erneute fachliche Wirkung. Geänderte Daten mit gleicher Operation-ID/Sequenz führen zum Sicherheitsabbruch.
- Grundoperationen: `entry.add` (kompatible Mengen derselben Liste seriell addieren), `entry.quantity.adjust` (exakte Decimal-Arithmetik), `entry.quantity.set` (mit `expected_revision`), `entry.remove` (Tombstone mit Revision).
- Zwei ähnliche Posten aus **verschiedenen Quelllisten** werden nicht still zusammengeführt. Stale absolute Änderungen erhalten ein **`rejected`-Receipt** mit `VERSION_CONFLICT` und blockieren die Device-Queue nicht.
- `state(db)` erzeugt ein fachlich begrenztes, serverbestätigtes Projektionsobjekt mit `state_version` und `processed_sequences`. `generated_at` muss die spätere Publikationsschicht hinzufügen.
- Für noch nicht implementierte Operationen (`trip.finish`, Group-Check, Archiv, Restore, Präsenz) wird ausdrücklich `rejected / UNSUPPORTED_OPERATION` zurückgegeben, statt Erfolg vorzutäuschen.

## Ausführung der lokalen Tests

```bash
python3 -m unittest discover -s worker/tests -p 'test_engine.py' -v
```

Diese Tests benötigen nur Python 3.12 und die Standardbibliothek. Sie sind vollständig offline und erzeugen nur kurzlebige Dateien in einem temporären Testverzeichnis.

## Staging-Dauerbetrieb mit systemd (13.11.2026)

Der Branch enthält jetzt [worker/service.py](service.py) als **eigenständigen Service-Einstiegspunkt** für drei Modi: `check` (rein lesend), `once` (genau eine Verarbeitung) und `run` (dauerhafte, durch SIGTERM beendbare Polling-Schleife). Das läuft im lokalen Linux-LXC mit Python 3.11+ und SQLite; keine Netzwerk-Ports werden geöffnet.

**Sicherheit:** Das Programm startet nicht automatisch, installiert keine Unit, legt keine Nextcloud-Ordner an und erlaubt Schreiben **ausschließlich in einem ausdrücklich als Test/Pilot benannten DAV-Mount**. Für Schreibzugriffe sind `safety.test_only=true`, `safety.allow_writes=true` **und** die zusätzliche Startoption `--enable-writes` nötig. Ein zweiter Worker wird über eine exklusive lokale `fcntl.flock`-Prozesssperre blockiert. Credentials stammen aus systemd `LoadCredential` oder einer privaten Datei (Mode 0600).

Der Worker liest den bestätigten Snapshot und schreibt bei Leerlauf **keinen** unveränderten Snapshot erneut. Bereits publizierte identische Receipts werden lediglich gelesen, nicht erneut hochgeladen. Damit vermeiden wir unnötige Nextcloud-Dateiversionen und erlauben Wiederaufnahme nach unterbrochener WebDAV-Kommunikation.

**Vorlagen und vollständige Sicherheitsanleitung:** [deploy/systemd/README.md](../deploy/systemd/README.md), [worker.toml.example](../deploy/systemd/worker.toml.example) und [korbiva-worker.service.example](../deploy/systemd/korbiva-worker.service.example). Der Dienst darf **noch nicht produktiv** eingesetzt werden, solange Geräteschreibrechte, Tests mit zwei Nextcloud-Konten und vollständige Fachoperationen fehlen.

## Implementiert: WebDAV-Austausch und Transaktionskoordination (13.11.2026)

Zusätzlich zum SQLite-Kern enthält dieser PR jetzt **zwei nicht produktiv installierte Bausteine**:

- [processor.py](processor.py): Liest eine begrenzte Menge v1-Requests aus den gerätespezifischen Eingängen, verarbeitet sie in pro Gerät streng fortlaufender Reihenfolge und publiziert **erst** den bestätigten JSON-Snapshot, **danach** jedes zur Operation gehörende finale Receipt. Nur wenn beide Artefakte erfolgreich veröffentlicht und gelesen/verifiziert wurden, darf der Auftrag entfernt werden.
- [webdav.py](webdav.py): Nextcloud-DAV-Transport für vorab provisionierte Verzeichnisse `inbox/<device_id>`, `state/`, `receipts/<device_id>`. Erlaubt nur HTTPS-Basisadressen, erlaubt keine HTTP-Redirects, begrenzt XML/JSON und Auftraggrößen, kontrolliert XML-/Pfadstruktur, überprüft PUT-Publikationen mit einem identischen GET und löscht nur nach nochmaligem Bytevergleich sowie starkem ETag mittels bedingtem `If-Match`.

**Crash-/Replay-Semantik:** Eine Unterbrechung nach SQLite-COMMIT, aber vor Snapshot/Receipt/DELETE, behält den Request im WebDAV-Ordner. Der nächste Worker-Durchlauf erkennt ihn anhand des persistierten Journals und veröffentlicht dasselbe Receipt ohne zweite Buchung. Ein nicht erfolgreich gelöschter Request wird ebenfalls gefahrlos erneut gelesen. Geräte-Sequenzlücken blockieren nur die jeweilige Geräte-Queue.

**Besonderheit bei abgelehnten Operationen:** `rejected` wird dauerhaft quittiert, ohne `state_version` für eine nicht angewandte Fachmutation zu erhöhen. Die `processed_sequences` können aber steigen. Beim Wiederanlauf akzeptiert der Worker deshalb bei **gleicher** globaler Version nur einen älteren Cloud-ACK, wenn die gesamte fachliche Projektion identisch ist und **kein** Cloud-ACK größer als der lokale Stand ist. Ein höherer Cloud-Stand oder abweichende fachliche Daten führen zum Sicherheitsabbruch.

**48 Offline-Tests grün**, darunter WebDAV-Pfad-/XML-/ETag-Prüfungen, mehrere Geräte, simulierte Verbindungsabbrüche an allen Publikationsgrenzen und echte SQLite-Reopen-Szenarien:
https://github.com/Bhomas86/Korbiva/actions/runs/43407793407

```bash
python3 -m unittest discover -s worker/tests -p 'test_*.py' -v
```

**Noch NICHT:** lauffähiger Dienst, Login/Secret-Verwaltung, Live-WebDAV-Integration, neue Android-Sync-Implementierung oder Freigabenachweis. Es werden **keine Verzeichnisse automatisch erstellt**. Beide `processor.run_once(db, transport)` und `webdav.NextcloudDav` sind Python-Bibliotheksbausteine, **kein eigenständiges, freigegebenes Startkommando**. Sie dürfen nicht als fertiger Produktivserver oder lokale Testinstallation auf dem Nextcloud-LXC betrachtet werden.

## Noch erforderlich, bevor daraus ein dauerhaft laufender Worker wird

- **Live-Integration** von `processor.py` und `webdav.py` mit dem Worker-v1-Format und gesondert provisionierten Testverzeichnissen. Der alte [Pilot PR #5](https://github.com/Bhomas86/Korbiva/pull/5) verwendet `device=a|b` und andere Payloadfelder; **nicht** unverändert wiederverwenden.
- Trennung von Geräten/Identitäten: Ein Endgerät darf nur seine eigene Inbox schreiben und nicht die Snapshot-/Receipt-Dateien ändern. Shared-Pilot-Ordner genügt nicht.
- Bereits implementierte Receipt-/Snapshot-GET-Prüfung und bedingte Inbox-Bereinigung **auf der tatsächlichen Nextcloud mit zwei Konten** verifizieren; Crash-/Retry-Tests auch durch echten Prozesskill durchführen.
- Fehlerfälle und Validierungsfehler auf definierten Quarantäne-/Receipt-Pfad verarbeiten (nicht interpretierbare Dateinamen dürfen nicht blind gelöscht werden).
- Endgültiges Fach-SQLite-Schema mit Produktnamen, Einheiten, Trip- und Kauflogik sowie Historie/Migrationspfad; die hier enthaltene Tabelle `entries` ist **nur ein frühes Kernmodell**.
- Worker-Loop, Prozesssperre, temporärer WebDAV-Backoff, systemd-Credentials und Signal-Stopp sind nun als **Staging-Code** vorhanden. Für Produktion fehlen überprüfte Unit-Installation, Rechteisolation, Backups/Restore, echte Server-Neustarts und Fachoperationen.
- Integrationstests mit zwei **wirklich** getrennten Nextcloud-Konten, Langzeitbetrieb und tatsächlichem Prozesskill.

## Für Codex (Android)

Dieses Worker-PR blockiert die App **nicht**. Für Kotlin/Compose/Room ist ausschließlich der **verbindliche Vertrag** [SYNC-API-V1](../docs/SYNC-API-V1.md) auf `main` maßgeblich. Die App entwickelt zunächst FakeSyncTransport/JSON-Fixtures; sie darf nicht aus der Existenz der Python-`process`-Funktion auf einen bereits verfügbaren WebDAV-Service schließen.
