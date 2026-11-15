# AP-11: vorhandenen Fachtest-Bestand für das Update vorbereiten

Stand 15.11.2026. Dieses Paket führt **keine Installation, Umschaltung, Nextcloud-Aktion oder Gerätefreigabe** durch. Es bereitet den nächsten kontrollierten Schritt vor, prüft den lokalen Ausgangsstand und erprobt die neue Worker-Fassung ausschließlich auf einer neuen Kopie.

## Tatsächlich bestätigter Ausgangsstand

Der Betreiber hat einen laufenden Prozess bestätigt: `korbiva-worker.service`, Benutzer `korbiva`, Arbeitsverzeichnis `/opt/korbiva`, Start `python3 -m worker.service --config /etc/korbiva/worker-run.toml --enable-writes run`. Dessen DB ist `/var/lib/korbiva/sync-v1-group-test.sqlite3`.

Das bestehende Fachtest-Labor benutzt dagegen `~/.local/state/korbiva/model-lab/worker.sqlite3` und einen **anderen** Nextcloud-Zielordner. Für dieses Labor war in der übermittelten Prozessliste kein Worker sichtbar. Die Existenz zweier Konfigurationen bedeutet nicht, dass zwei Worker laufen. Ein Neustart des unveränderten systemd-Dienstes würde weiterhin den alten Dienstbestand bedienen, nicht automatisch den Fachtest-Bestand.

Der Git-Hauptordner ist `~/Korbiva-Git`. Die bisherige Fachtest-Arbeitskopie ist `~/Korbiva-worker-preview`, bestätigter Commit `875e244059346bb142f38814adfef5a3afee76f5`. Deren Arbeitsstand wird nicht verändert. Das Passwort liegt unter `/etc/korbiva/nextcloud-app-password`; die Pfadermittlung über den vorhandenen Credential-Helfer war erfolgreich. Passwortinhalt weder anzeigen noch kopieren. Die Vorbereitung benötigt überhaupt keinen Nextcloud-Zugang.

## Paket getrennt laden

Im gleichen Linux-Konto wie bisher ausführen. Alle vier Zeilen als vollständigen Block kopieren:

```bash
cd ~/Korbiva-Git
git fetch origin ops/ap11-lab-update
git worktree add --detach ../Korbiva-ap11-update FETCH_HEAD
cd ~/Korbiva-ap11-update
```

Existiert der neue Zielordner bereits oder meldet Git lokale Änderungen: anhalten und Meldung auswerten, kein Reset und kein erzwungenes Überschreiben. Dieser zusätzliche Worktree enthält die neue Worker-Fassung plus Vorbereitung; der alte Labor-Worktree bleibt unverändert zum Nachvollziehen des bisherigen Tests.

## 1. Lokale Vorprüfung

```bash
python3 tools/ap11_lab_prepare.py inspect
```

Der Aufruf prüft vorhandene private Labor-/Clientdateien, ursprüngliche Codebindung, eindeutigen Dataset-Marker, SQLite-Integrität und Schema, alte Geräte-/Nutzerbindungen, Datenbank-/Mounttrennung zum Dienst und die vorhandenen Prozesssperren. Ungeklärte bekannte Client-Aufträge blockieren die Vorbereitung. Es werden keine neuen DBs/Laborpläne angelegt, keine SQL-Mutationen oder Migrationen auf der Originaldatenbank ausgeführt, keine Credentials gelesen und keine Cloud-Anfragen gestellt. SQLite kann beim lesenden Öffnen einer WAL-Datenbank Verwaltungsdateien verwenden; das ist kein fachlicher Daten-Commit.

Die erlaubte historische Codebindung wurde aus den sieben tatsächlich gebundenen Dateien von Commit `875e244` und dem bisherigen Fachstand `5ec6e0b` berechnet; beide haben denselben Fingerprint. Eine andere Codebindung wird abgewiesen, nicht ersetzt. Die bisherige `run.json` bleibt unverändert. Bestehende Sperrdateien werden nicht gelöscht; belegte oder fehlende Sperren führen zum Abbruch.

Soll: `passed=true`, `service_and_lab_separate=true`, `database_integrity="ok"`, `dataset_matches=true`, `cloud_requests=0`, `app_write_ready=false`. Version und Operationszahl stammen erst aus diesem tatsächlichen Serverlauf; keine erwartete Version erzwingen. Nur diese begrenzte JSON-Ausgabe zurückmelden. Ganze Konfigurationen oder private `run.json` nicht veröffentlichen.

## 2. Lokale Sicherung und Updateprobe

Nach erfolgreicher Vorprüfung, während für den Fachtest weiterhin kein Worker/Client läuft:

```bash
python3 tools/ap11_lab_prepare.py prepare --backup-dir "$HOME/.local/state/korbiva/ap11-preparation-01"
```

Der neue Zielordner muss frei sein und außerhalb des Labors, des Paket-Git-Verzeichnisses und bekannter Sync-Pfade liegen. Bereits vorhandene Sicherungen werden niemals überschrieben. Fehlschläge bleiben als unvollständiges Paket ohne `READY.json` liegen; vor einem erneuten Versuch einen anderen freien Zielnamen verwenden und die Ursache klären.

Das private Verzeichnis (0700, Dateien 0600) enthält:

- `backup.sqlite3`: konsistente Sicherung über SQLite Backup API einschließlich committed WAL-Inhalten, mit Dataset, ACKs, Journalzahl und vollständigen Tabellenhashes gegen die Quelle geprüft.
- `run.json`, vorhandene `client/run.json` und `acl-live/run.json` sowie `service-config.toml`: private Sicherung der hier relevanten Ausgangskonfigurationen. Die Servicekonfiguration ist keine Passwortdatei; die Credential-Quelle wird nicht gelesen.
- `rehearsal.sqlite3`: zweite Kopie, auf der der neue Worker initialisiert und die bisherigen Betreiberbindungen als Android-Capability publiziert werden. Geprüft werden unveränderte Dataset-ID, Geräte-ACKs, Journal und Fachdaten. Nur der Capability-Marker und die dafür nötige globale Version dürfen sich ändern.
- `candidate-config.json`: Referenz mit denselben Pfaden/Geräten und **`allow_writes=false`**. Keine startfertige Dienstkonfiguration und keine Änderung der alten Laborbindung.
- `preparation.json`: private Herkunfts-/Hashbindung und Prüfergebnisse.
- `READY.json`: wird erst nach erfolgreicher Sicherung, Kopierprüfung und Updateprobe zuletzt geschrieben und dauerhaft gespeichert. Bedeutet **lokale Vorbereitung bestanden**, nicht Cloud- oder Betriebsfreigabe.

Die Sicherung liegt zunächst auf demselben Server. Sie ersetzt keine zusätzliche Sicherung außerhalb des LXC. Für die Probe werden Platz für mindestens zwei Datenbankkopien und Konfigurationsdateien benötigt. Die DB-Kopien liegen nie im Nextcloud-Dateibaum. Sie dürfen nicht als zweite unabhängige Writer auf den bestehenden Mount gestartet werden.

## Danach noch gezielt vorzubereiten/freizugeben

1. Cloud-Snapshot und lokale Labor-DB auf identisches Dataset und bestätigten Stand abgleichen; die lokale Vorbereitung beweist keine leere Cloud-Inbox oder vollständige Publikation.
2. AP-11-App installieren/anmelden, **eigene neue Gerätekennung aus ihrem Profil** und jeweils verifizierte OCS-UID bestimmen. Alte Testgeräte/ACKs behalten; keine ID von A/B im Handy nachbauen. Die neue App installiert separat zur abgenommenen T15-Beta.
3. Genau diese zusätzlichen Inbox-/Receipt-Pfade provisionieren, effektive Rechte pro Konto prüfen und die Betreiberzuordnung ausdrücklich ergänzen. Alte Geräte-ACKs/Receipts/Journal nicht zurücksetzen. Derzeit sind im Paket keine neuen Telefonzuordnungen enthalten.
4. Die neue Laufkonfiguration gegen Originalbestand und geprüfte Sicherung binden; erst nach gesondert bestätigtem Start den Laborbestand mit der neuen Worker-Fassung bedienen. Falls später ein Dienstwechsel gewünscht wird: Konfiguration, Linux-Dateirechte, Stop/Start und Rückweg separat prüfen. `/etc/korbiva/worker-run.toml` und der laufende Dienst bleiben durch diese Vorbereitung unverändert.
5. Nach dem ersten neuen Commit auf dem bestehenden Bestand keine alte Sicherung blind zurückspielen: Cloud-Version/Receipts können bereits weiter sein. Alte Programme nicht einfach mit manipuliertem Codehash wieder auf dasselbe Labor ansetzen. Fachliche Rückkehr nur nach Abgleich aller Publikationsstände.

## Automatisierte Nachweise

`python3 -m unittest tools.tests.test_ap11_lab_prepare -v` prüft die Vorbereitung mit echten temporären SQLite-DBs, einschließlich WAL-Sicherung, belegter Writer-/Clientsperre, offener Clientoperation, falschem Dataset/Codehash, getrenntem Dienstziel, unverändertem Original, fehlender DB, geschützten Dateien und fehlendem Erfolgsmarker nach einer abgebrochenen Probe. Keine echten Konten, Server, Zugangsdaten oder Geräte in diesen Tests. Worker-/Werkzeug-CI führt diese Suite mit aus. Ein erfolgreicher Offline-Test ist kein Live-Nachweis auf dem Betreiber-LXC.
