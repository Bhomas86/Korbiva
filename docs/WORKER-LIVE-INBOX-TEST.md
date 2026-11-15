# Zwei Konten: echte Inbox, Ablehnung und Replay

Dieser Test ist auch Bestandteil des [Gesamttestpakets](tests/TESTPLAN.md): `python3 tools/nextcloud_test_suite.py --phase available` führt erst die Offline-Prüfungen und anschließend diesen Test mit derselben gespeicherten Laufdatei aus.

Nächster AP-11-Umgebungstest, **GPT-6.1 Sol · hoch**, vom Nutzer am 14.11.2026 angefordert. Verwendet den bereits laufenden Legacy-Testworker und die vorhandenen zwei Geräte-Inboxes. Kein Kandidaten-Deployment und kein zweiter Worker.

## Umfang

Zwei gültige v1-Aufträge werden aus zwei Threads mit gemeinsamer Startbarriere als die beiden Nutzer in deren eigene Inboxes hochgeladen. `PUT` ausschließlich mit `If-None-Match: *`. Beide referenzieren zufällig erzeugte, zuvor als nicht vorhanden geprüfte Eintrags-IDs. Die Fachoperation ist eine Mengenänderung; sie muss für beide mit `rejected / ENTITY_NOT_FOUND` quittiert werden. Bestehende Einkaufsdaten und `state_version` müssen unverändert bleiben.

Der laufende Worker soll dabei **zwei dauerhafte Journal-/Receipt-Einträge** anlegen und die verarbeiteten Geräte-Sequenzen jeweils um eins erhöhen. Das ist der beabsichtigte Schreibumfang dieses Tests. Nach bestätigtem Ergebnis und entfernter Inbox-Datei lädt das Programm dieselben Bytes erneut hoch: unveränderte Receipts, ACKs, Fachversion und Cloud-Projektion für beide Konten. Nur der bereits laufende Worker entfernt die verarbeiteten Uploads nach seinem bestehenden Protokoll; das Testprogramm führt kein DELETE aus.

Der Standardlauf verwendet wie die App ausschließlich Nextcloud. Er öffnet die Dienst-SQLite nicht und kann deren Journalzahl daher nicht direkt nachweisen: `journal_verified=false`, `journal_operations_added=null`, `sqlite_cloud_identical_for_both_accounts=null`, `live_database_open_mode=not_opened`. Ein erfolgreicher Cloud-Test ist kein zusätzlicher SQLite-/Journalnachweis.

Dieser Test belegt bei Erfolg den Transport-/Ablehnungs-/Replay-Pfad. Er belegt noch keine angewandte Fachänderung, Namenskonflikte, neue Katalog-/Trip-Operationen, Android-Synchronisierung oder vollständige ACL-Isolation. Die gemessenen Request-Intervalle zeigen, ob sich die beiden HTTP-Aufrufe im Client zeitlich überschnitten haben; eine Startbarriere allein ist dafür kein Beleg.

## Ausführen

Während des Tests und bei dessen Wiederaufnahme keine anderen Skripte oder Clients mit den beiden dokumentierten Testgeräte-IDs verwenden. Der laufende Testworker bleibt aktiv. Beide eigenen App-Passwörter werden nur auf dem LXC unsichtbar abgefragt; keine Passwörter an den Chat senden. Kein Dienstkonto-Passwort erforderlich.

Den im vorherigen Schritt angelegten Worktree aktualisieren (kein erneutes Anlegen nötig):

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_worker_inbox_probe.py
```

Falls Git wegen lokaler Änderungen anhält, diese bewahren und den Hinweis zurückmelden; kein erzwungener Checkout. Python ohne `sudo` ausführen.

Standardkonfiguration `/etc/korbiva/worker-run.toml`; abweichend `--config /vollstaendiger/pfad.toml`. Erforderlich sind `test_only=true`, `allow_writes=true`, ein ausdrücklich als Test bezeichneter Mount und exakt die beiden dokumentierten Geräte-IDs. Eine optionale vertrauenswürdige Geräte-/UID-Zuordnung muss mit OCS übereinstimmen. Konto-Logins können per `--user-a` und `--user-b` angepasst werden, die Geräte-Zuordnung bleibt A/B. Vorhandene private Passwortdateien sind alternativ per `--password-file-a`/`--password-file-b` möglich.

Optional kann ein bereits zum Lesen der Dienst-SQLite berechtigter Betreiber `--verify-local-db` ergänzen. Nur dann wird die aktive SQLite zusätzlich read-only mit Journalvergleich geprüft. Das ist keine Voraussetzung für den normalen Nextcloud-Test; keine Dateirechte dafür ändern. Eine bereits mit lokalem Journalbaseline angelegte Laufdatei kann mit denselben Aufträgen über Nextcloud fortgesetzt werden. Für einen ursprünglich reinen Cloud-Lauf ist eine nachträgliche Behauptung des damaligen Journalbaseline nicht zulässig.

Das Programm führt keine Migration, keinen Dienststart/-neustart, kein `systemctl enable`, keine MKCOL-, ACL-, Bestands- oder Secret-Änderung aus und verwendet keine ältere DB-Kopie als Writer. Die vorhandenen sechs Produktreferenzen/eine Einheitenreferenz bleiben unverändert unaufgelöst.

## Diagnose bei Zugriffsfehlern

Der erste Nutzerlauf der Gesamtsuite hat alle 164 Offline-Prüfungen bestanden, die Live-Phase aber nur mit `PermissionError` beendet ([Originalbericht](test-results/test-suite-lxc-2026-11-14-initial.json)). Der damalige Bericht nennt keine Fehlerstelle und belegt deshalb weder einen fehlgeschlagenen Nextcloud-Login noch den genauen betroffenen Dateizugriff. Auch ob vor diesem Fehler bereits Uploads erfolgt sind, lässt sich daraus nicht ableiten.

Der Folgebericht hat den Fehler konkret lokalisiert: `sqlite.read_snapshot`, EACCES 13, Datenbank-Elternverzeichnis 0700 gehört nicht dem ausführenden Nutzer und ist für ihn nicht betretbar ([Bericht](test-results/test-suite-lxc-2026-11-14-database-permission.json)). Der Aufruf hat keinen Upload versucht; keine Laufdatei vorhanden. Diese geschützte Dienstablage bleibt unverändert. Der Test hatte unnötigerweise lokalen Datenbankzugriff vorausgesetzt; der normale Ablauf ist jetzt auf den App-Zugriffsweg über Nextcloud umgestellt.

Eine vorhandene Laufdatei wird vor Passwortabfragen geprüft; die lokale SQLite nur bei ausdrücklichem `--verify-local-db`. `failed_stage` unterscheidet Laufdatei, OCS-Anmeldung A/B und DAV-Zugriffe sowie den optionalen SQLite-Schritt. `errno` und `filesystem` zeigen nur Rechte-Metadaten und Ressourcenrollen, keine privaten Pfade, Konten, Inhalte oder Secrets. `upload_attempted_this_invocation` beschreibt ausschließlich den neuen Aufruf, nicht frühere Versuche.

Nach Aktualisierung nur die Live-Phase wiederaufnehmen; die bereits erfolgreichen Offline-Tests müssen dafür nicht erneut laufen:

```bash
python3 tools/nextcloud_test_suite.py --phase current
```

Bei fehlenden Dateirechten weder pauschal `sudo`/`chmod`/`chown` verwenden noch auf ein neues Laufverzeichnis ausweichen. Zuerst den konkreten Schritt auswerten; vorhandene Worker-/Secret-/Laufdatei-Rechte bleiben erhalten. Der Fehlerbericht enthält die nötige Eingrenzung ohne einen Passworttransfer.

## Abbruch und Wiederaufnahme

**Bei Fehler oder Verbindungsabbruch denselben Befehl erneut ausführen.** Vor dem ersten PUT werden Operations-IDs, Sequenzen und exakte Aufträge unter `~/.local/state/korbiva/live-inbox-probe/run.json` privat und mit fsync gespeichert. Eine lokale Dateisperre verhindert zwei parallele Läufe dieses Programms. Keine Secrets oder Serveradressen im Laufprotokoll; es enthält Bindungshashes, Aufträge und die zwei Test-Receipts.

Laufverzeichnis **nicht löschen oder wechseln**, solange das Ergebnis unklar ist; keine neuen IDs/Sequenzen manuell erzeugen. Auch bei verlorener Antwort nach dem Commit werden dieselben Bytes verwendet. Bei gleicher ID aber anderem Inbox-Inhalt wird gestoppt. Ein vollständig abgeschlossener Lauf wird beim erneuten Aufruf nach lesender Konsistenzprüfung als bereits bestanden gemeldet, ohne neue Uploads.

Standardmäßig wird je Phase bis zu 90 Sekunden auf die Bestätigungen gewartet (`--timeout` 5–300). Fehlerausgabe enthält nur einen festen Fehlercode bzw. Exception-Typ. Exitcode 0: geprüfter Ablehnungs-/Replay-Pfad erfolgreich. Exitcode 2: nicht bestätigt; gleiche Laufdatei aufbewahren und den JSON-Bericht zurückmelden. Es wird nichts automatisch repariert. `app_write_ready=false` bleibt bewusst bestehen.

## Ergebnis

**Am 14.11.2026 vom Nutzer auf dem LXC bestanden:** [Originalbericht](test-results/worker-live-inbox-replay-2026-11-14.json). Beide initialen Uploads und beide Replays mit jeweils zwei neu erstellten Dateien und überlappenden HTTP-Request-Intervallen. Zwei verschiedene bestätigte UIDs, beide erwarteten Ablehnungen mit ENTITY_NOT_FOUND, bytegleiche Receipts, Inboxes leer. Cloud-Fachdaten/Version 6 unverändert, beide Snapshots identisch. Scope ausschließlich cloud-only; keine direkte Journalzahl oder neue SQLite-/Cloud-Gleichheit nachgewiesen. Den erfolgreichen Lauf nicht ohne Anlass wiederholen oder dafür ein neues Laufverzeichnis anlegen. Keine Dienstaktion oder Änderung von Zugriffsrechten durch das Prüfprogramm.

Die JSON-Ausgabe hier zurückmelden. Erwartet im Standardlauf: `verification_scope=cloud-only`, zwei verschiedene UIDs, zwei abgelehnte Receipts mit `ENTITY_NOT_FOUND`, unveränderte Cloud-Fachdaten/Version, bytegleiche Receipts beim Replay, leere Inboxes und identische Snapshots für beide Konten. Journalzahl und SQLite-/Cloud-Vergleich bleiben ohne Zusatzprüfung ausdrücklich ungeprüft. `initial_uploads` und `replay_uploads` berichten die tatsächlichen Upload-Ergebnisse und zeitliche Überschneidung. Nach einer Wiederaufnahme kann der Client mehr als zwei tatsächliche Requests je Phase gesendet haben; IDs und Bytes bleiben dabei identisch.

Lokale Tests des Programms ersetzen diesen Live-Bericht nicht. Die Test-Journalzeilen und Receipts werden aufbewahrt; keine automatische Nachbereinigung.
