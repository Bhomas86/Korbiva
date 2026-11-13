# Korbiva Sync-API-v1 – Übergabe aus dem parallelen Worker-/Nextcloud-Strang

**Stand: 13.11.2026, nach dem systemd-Staging-Test (lokale Zeit CET).**  
**Für Codex (Android) und die Weiterentwicklung von PR #7.**

> Dies sind vom Nutzer auf seinem eigenen Nextcloud-LXC durchgeführte **Live-Integrationstests**; die Resultate stehen bislang weder als reproduzierbarer Live-Test in GitHub Actions noch in `main`. Der aktuelle Code in PR #7 ist weiterhin **Draft/Staging**, nicht produktiv freigegeben. Der normative Clientvertrag bleibt [`docs/SYNC-API-V1.md` auf `main`](https://github.com/Bhomas86/Korbiva/blob/main/docs/SYNC-API-V1.md).

## A. Architektur und verifizierter Testaufbau

- **Kein zusätzlicher HTTP-API-Server und keine Nextcloud-Tables-API.** Android lädt bestätigte JSON-Snapshots/Receipts per Nextcloud-WebDAV in die lokale Room-Datenbank und sendet unveränderliche JSON-Operationen in die eigene Inbox; allein der Linux-Worker schreibt in die serverlokale SQLite-DB und publiziert `state/current.json` sowie Receipts.
- Isolierter Nextcloud-**Gruppenordner `Korbiva-Sync-Test`**, Groupfolders-ID **3**, erweiterte Berechtigungen aktiviert. Die Gruppe heißt **`Korbvia`** (genau diese Schreibweise); allein **Thomas** verwaltet die erweiterten ACLs. Der alte persönliche Ordner `Korbiva-Worker-Test` bleibt unangetastet und ist **nicht** mehr das aktive Worker-Ziel.
- Nextcloud-Konten: **Thomas** (Gerät A), **Test-User** (Gerät B), **korbiva-worker** (serverseitiger Worker).
- Testgeräte:
  - A: `aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa`; letzter bestätigter Sequenzstand **2**.
  - B: `bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb`; letzter bestätigter Sequenzstand **3**.
- DAV-Pfad für den jeweiligen Account: `/remote.php/dav/files/<username>/Korbiva-Sync-Test/`, mit `inbox/<device-id>/`, `state/current.json`, `receipts/<device-id>/`. **Keine Hostnamen oder Passwörter hardcoden.**
- Thomas ist bewusst ein **vertrauenswürdiger Nextcloud-Administrator** und hat auf sämtliche Unterordner Leserecht (Nextcloud erzwingt dies für den ACL-Verwalter); das ist nicht mit der normalen Geräte-Isolation zu verwechseln.

## B. ACLs: Ergebnisse auf dem realen Nextcloud-System

Die effektiven Rechte wurden mit `occ groupfolders:permissions 3 --user ... <path> --test` geprüft:

- Thomas – eigene Inbox A: `+read, -write, +create, -delete, -share`.
- Test-User – eigene Inbox B: `+read, -write, +create, -delete, -share`.
- Test-User – fremde Inbox A: `-read, -write, -create, -delete, -share`.
- Test-User – `state/`: `+read, -write, -create, -delete, -share`.
- Test-User – eigene Receipts B: `+read, -write, -create, -delete, -share`.
- Worker – beide Inboxes: `+read, -write, -create, +delete, -share`.
- Worker – beide Receipts-Ordner: `+read, -write, +create, -delete, -share`.
- Worker – `state/`: `+read, +write, +create, -delete, -share`.

Echte HTTP-WebDAV-Tests als `Test-User` mit App-Passwort bestätigten:
- PUT nach `state/`: **403**.
- PUT nach fremder Inbox A: **404** (bei gleichzeitigem ACL-Nachweis `-read/-create`).
- PUT neuer Datei in eigene Inbox B (`If-None-Match: *`): **201**.
- PUT über bestehende eigene Datei: **403**.
- DELETE der eigenen Inbox-Datei: **403**.
- DELETE derselben Datei mit `korbiva-worker`: **204**.

## C. Live-Worker-Tests – protokollierte Resultate

1. **Offline-Tests:** 75 Worker-Unittests auf dem Nextcloud-LXC erfolgreich; auch CI-Nachweise in PR #7. `python3 -m worker.service ... check` meldete mit dem Gruppenordner zunächst `devices: 2, snapshot: 'fehlt (Teststart)'`.
2. **Erster echter Auftrag:** `once` → `state_version=1, applied=1, cleaned=1, snapshot_published=True`. Anschließend `check` → `snapshot: 'vorhanden'`.
3. **Zwei verschiedene Accounts, beide Aufträge vor einem Worker-Zyklus hochgeladen:** `once` → `state_version=3, applied=2, cleaned=2, rejected=0, gaps=0`. **Das ist kein Beweis für zeitgleich gestartete HTTP-PUTs**, sondern für die korrekte gemeinsame Verarbeitung zweier ausstehender Geräte-Operationen.
4. **Idempotenter Replay:** Exakt dieselben Bytes eines bereits übernommenen A-Auftrags erneut hochgeladen → `state_version=3, applied=0, duplicate=1, cleaned=1, snapshot_published=False`.
5. **Simulierter Abbruch nach SQLite-COMMIT vor Cloud-Publikation:** Nach dem isolierten COMMIT/Abbruch-Szenario führte der normale Wiederanlauf zu `state_version=4, applied=0, duplicate=1, cleaned=1, snapshot_published=True, gaps=0`. Das beweist das gewünschte Recovery für **diesen gezielt simulierten Commit-Grenzfall**, nicht sämtliche realen Prozess-/Netzwerkabbrüche.
6. **Expliziter Datenabgleich nach Recovery:** Ausgabe `SQLite und Nextcloud: IDENTISCH`, `state_version=4`, **4 Einträge**, `processed_sequences={A:2,B:2}`.
7. **Migration in separates systemd-Dienstkonto:** Sicherung der version-4-DB via SQLite-Backup-API, Übernahme nach `/var/lib/korbiva/sync-v1-group-test.sqlite3`; Besitzer `korbiva`, privater Modus, `PRAGMA quick_check=ok`.
8. **systemd read-only Check:** `korbiva-worker-check.service` → `devices=2, snapshot='vorhanden'`, sauberer Exit.
9. **systemd once im Leerlauf:** `korbiva-worker-once.service` → `state_version=4, applied=0, cleaned=0, snapshot_published=False`.
10. **systemd once mit neuem B-Auftrag, Sequenz 3:** → `state_version=5, applied=1, cleaned=1, rejected=0, duplicate=0, gaps=0, snapshot_published=True`.
11. **Langlauf-Dienst:** `korbiva-worker.service` wurde manuell mit Modus `run` gestartet; `systemctl status` meldete am 13.11.2026 um **23:02 CET** `active (running)`, rund **12,3 MB RAM**, **disabled** (kein Autostart nach Boot).
12. **Echte automatische Verarbeitung im Dauerbetrieb:** Als `Test-User` wurde Auftrag B, Sequenz **4**, per WebDAV mit **HTTP 201** hochgeladen. **Ohne manuellen `once`-Aufruf** meldete `journalctl -u korbiva-worker.service` am 13.11.2026 um **23:06:44 CET**: `KORBIVA version=6 neu=1 abgelehnt=0 wiederholt=0 Lücken=0 bereinigt=1`. Anschließend `systemctl is-active korbiva-worker.service` → **`active`**.

**Letzter explizit bestätigter Worker-Stand:** `state_version=6`, A-Sequenz 2, B-Sequenz 4, laut erfolgreichen `run`-Journalmeldungen; **der vollständige SQLite↔Cloud-Vergleich wurde nach Version 6 noch nicht erneut ausgeführt**.

## D. Aktuelle Staging-Betriebsstruktur (auf dem Nextcloud-LXC, nicht im Repo)

- Python-Code: `/opt/korbiva/worker/` (root-owned, nicht beschreibbar durch `korbiva`).
- Linux-Dienstbenutzer: `korbiva` (kein interaktiver Login).
- **Aktive** SQLite: `/var/lib/korbiva/sync-v1-group-test.sqlite3`.
- Groupfolder-Konfiguration: `/etc/korbiva/worker-run.toml`; `test_only=true`, `allow_writes=true`, `poll_seconds=5`; Start erfordert zusätzlich `--enable-writes`.
- Staging-`systemd`-Dienste: `korbiva-worker-check.service`, `korbiva-worker-once.service`, `korbiva-worker.service` (`run`, Start manuell).
- Worker-Credentials: root-private Datei außerhalb des Git-Repos, via `systemd LoadCredential=nextcloud-password:...`; **kein App-Passwort, kein Token und kein eigener Nextcloud-Host im Repo**.
- Ursprüngliche manuelle Testkopie unter `~/Korbiva-Worker-Test` besitzt eine **separate SQLite-DB auf älterer Version 4**. Diese Kopie **nicht wieder schreibend auf denselben Groupfolder starten**: ein Single-Writer darf nicht durch zwei unabhängig fortschreibende SQLite-Datenbanken ersetzt werden. Die lokale systemd-DB ist seit Version 5 maßgeblich.
- Die `fcntl`-Sperre verhindert konkurrierende Prozesse **nur auf derselben SQLite-DB**; sie verhindert **nicht** zwei Worker mit verschiedenen DB-Dateien auf denselben WebDAV-Mount.
- Nicht `systemctl enable` ausführen und keinen produktiven Sync-Dienst behaupten.

## E. Bedeutung für Codex / noch offen

**Codex kann unabhängig die Android-Anmeldung und den WebDAV-/Room-Sync-Transport auf `main` entwickeln**, unter dem verbindlichen `docs/SYNC-API-V1.md`-Vertrag. Die Worker-Live-Tests sind kein Hinweis, dass bereits ein fertiger Produktivserver oder die komplette Einkaufsdomäne verfügbar ist. Die Backend-Implementierung bleibt in **Draft PR #7 / Branch `feature/sync-v1-worker-core`**; Änderungen an Worker-Code/Vertrag bitte abstimmen, statt stillschweigend zu divergieren.

Abgeschlossen im parallelen Chat: kontrolliertes Stoppen und erneutes Starten des systemd-Dienstes (anschließend `is-active` = `active`) sowie ein **isolierter SQLite-Backup-/Restore-Test mit Version 6**. Ein gesonderter Nachweis für automatischen LXC-Bootstart wurde absichtlich nicht durchgeführt. Noch durch Codex zu erledigen: vollständiger Prozesskill im Laufpfad, weitere Netzwerk-/HTTP-Ausfälle, echte zeitgleiche PUTs, automatisierte Sicherung/Restore auf getrenntem Speicher, Log-/Retention-/Monitoring-Verhalten sowie End-to-End-Sync gegen die Android-App. Das frühe SQLite-Fachmodell unterstützt bislang nur `entry.add`, `entry.quantity.adjust`, `entry.quantity.set`, `entry.remove`; Produkt-/Geschäftsstammdaten, Einkaufsmodus, `trip.*`, Historie und Restore müssen noch implementiert werden. **PR #7 bleibt Draft, kein Merge/Produktionsbetrieb.**

**Für Codex' aktuelle Rückfrage:** *Ja, es gibt neuere Ergebnisse aus dem parallelen Strang, die nicht in main/PR-Quellcode enthalten waren. Sie sind in dieser Übergabedatei auf PR #7 dokumentiert; der relevante Branch ist `feature/sync-v1-worker-core`.*


## F. Vereinbarte Aufgabenverteilung ab 13.11.2026

**Nutzer + paralleler Worker-Chat – manuelle Abschlussprüfungen bestanden (13.11.2026, ca. 23:26 CET):**
1. Der systemd-`run`-Dienst wurde kontrolliert **gestoppt und wieder gestartet**; `sudo systemctl is-active korbiva-worker.service` lieferte **`active`**. Der Boot-Autostart war beim vorherigen Status **`disabled`** und wurde im Test nicht aktiviert. Ein neuer `systemctl is-enabled`-Nachweis wurde nicht mitgeliefert; keine automatische Bootfreigabe behaupten.
2. SQLite-Sicherung mittels `sqlite3.Connection.backup()` erstellt, anschließend in **separater Restore-Datei** wiederhergestellt. Testausgabe: `Backup und Restore: ERFOLGREICH`, `Zustandsversion: 6`, `Eintraege: 6`, `Journaloperationen: 6`. **`PRAGMA integrity_check=ok`**, identische Fachprojektion von Original/Restore und identische Operationsjournal-Zeilen erfolgreich per Assertions verifiziert. Die aktive Original-DB wurde weder gelöscht noch überschrieben.
3. Lokale Test-Dateien: `/var/lib/korbiva/backups/sync-v1-v6.sqlite3` und `/var/lib/korbiva/restore-test/restored-v6.sqlite3`. **Beide liegen im selben LXC**; kein externer Katastrophen-Backupnachweis, keine produktive Restore-Migration.

**Ab dann vollständig Codex (kein weiterer manueller Ausbau im Worker-Chat geplant):**
1. **Backend-Fachmodell in Draft PR #7:** Produktnamen/Produkte, Einheiten, Geschäfte, allgemeine und geschäftsspezifische Listen, sichere Listenverschiebungen, Konfliktbehandlung und Migrationen. UUIDs allein reichen für die Android-Oberfläche nicht.
2. **Einkaufs-Workflow:** `trip.start`, `trip.check_group`, `trip.undo_group`, `trip.finish`, `trip.restore`, kompakter Einkaufswagen, Historie/Archiv/Restore. Bei semantischen Änderungen die API-v1-Dokumentation/Fixtures mit Android konsistent halten. Clientseitiger 2-Sekunden-Undo/Outbox-Delay bleibt Bestandteil des Android-Konzepts.
3. **Android-Implementierung auf `main`:** Nextcloud Login Flow v2, WebDAV-Transport, Room-bestätigter Snapshot, unveränderliche Outbox pro Gerät, Receipts, ETag/HTTP-Retry, Sequenzen, Konflikt-/Offline-Status, Benutzeroberfläche. Kein direkter SQLite-Zugriff und keine zusätzliche API.
4. **Ausfall-/Betriebssicherheit:** weitere Live- und automatisierte Tests (wirklich parallele Uploads, SIGKILL des vollständigen `run`-Workers an den Publikationsgrenzen, HTTP 401/403/429/5xx, Quarantäne, Backups/Restore-Prozedur, ACL-/Credentials-Review, Retention, ressourcenschonendes Monitoring und Logs), später kontrollierte Migration vom Staging. **GitHub Actions sparsam nutzen**, insbesondere nicht bei jeder kleinen Zwischenänderung.
5. **End-to-End-Prüfung mit zwei echten Android-Geräten** und erst danach Vorschlag für produktive Freigabe/Merge. Kein `systemctl enable` oder Produktionsbetrieb ohne gesonderte Freigabe des Nutzers.

**Koordination:** Normativer Sync-Vertrag bleibt `docs/SYNC-API-V1.md` auf `main`. Alle serverseitigen Änderungen zunächst im existierenden Draft PR #7 zusammenführen bzw. darauf aufbauen, nicht unkoordiniert eine zweite inkompatible Worker-Implementierung starten. Die lokale Staging-Synchronisation ist ein Integrationsnachweis, keine Produktivabnahme.
