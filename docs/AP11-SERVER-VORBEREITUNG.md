# AP-11: vorhandenen Fachtest-Bestand für das Update vorbereiten

Stand 15.11.2026. Dieses Paket führt **keine Installation, Umschaltung, Nextcloud-Schreibaktion oder Gerätefreigabe** durch. Es bereitet den nächsten kontrollierten Schritt vor, prüft den lokalen Ausgangsstand und erprobt die neue Worker-Fassung ausschließlich auf einer neuen Kopie.

## Tatsächlich bestätigter Ausgangsstand

Der Betreiber hat einen laufenden Prozess bestätigt: `korbiva-worker.service`, Benutzer `korbiva`, Arbeitsverzeichnis `/opt/korbiva`, Start `python3 -m worker.service --config /etc/korbiva/worker-run.toml --enable-writes run`. Dessen DB ist `/var/lib/korbiva/sync-v1-group-test.sqlite3`.

Das bestehende Fachtest-Labor benutzt dagegen `~/.local/state/korbiva/model-lab/worker.sqlite3` und einen **anderen** Nextcloud-Zielordner. Für dieses Labor war in der übermittelten Prozessliste kein Worker sichtbar. Die Existenz zweier Konfigurationen bedeutet nicht, dass zwei Worker laufen. Ein Neustart des unveränderten systemd-Dienstes würde weiterhin den alten Dienstbestand bedienen, nicht automatisch den Fachtest-Bestand.

Der Git-Hauptordner ist `~/Korbiva-Git`. Die bisherige Fachtest-Arbeitskopie ist `~/Korbiva-worker-preview`, bestätigter Commit `875e244059346bb142f38814adfef5a3afee76f5`. Deren Arbeitsstand wird nicht verändert. Das Passwort liegt unter `/etc/korbiva/nextcloud-app-password`; die Pfadermittlung über den vorhandenen Credential-Helfer war erfolgreich. Passwortinhalt weder anzeigen noch kopieren. Die lokale Vorprüfung und Sicherung (`inspect`/`prepare`) benötigen keinen Nextcloud-Zugang. Nur der gesonderte lesende `cloud-check` unten nutzt das vorhandene Credential im Speicher.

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

## 3. Bestehenden Cloud-Stand lesend abgleichen

Nach erfolgreicher Sicherung kann der bestehende Bestand gezielt abgeglichen werden:

```bash
python3 tools/ap11_lab_prepare.py cloud-check --use-sudo
```

Dieser Modus liest das bereits vom Dienst verwendete Credential über den vorhandenen Helfer ausschließlich in den Prozessspeicher. Es wird nicht angezeigt, kopiert oder in eine Konfiguration geschrieben. Falls sudo fragt, ist das lokale **Linux-Administratorpasswort** gemeint. Python selbst bleibt unprivilegiert. Es werden ausschließlich OCS-/Snapshot-GET und PROPFIND ausgeführt, kein PUT, MKCOL, DELETE oder Dienststart.

Der Modus hält dieselben vorhandenen Labor-/Writer-/Clientsperren, prüft die tatsächliche Worker-OCS-UID gegen die ursprüngliche Betreiberbindung, die exakt bekannten Geräteordner sowie den vollständigen Snapshot inklusive Dataset, Version, Fachdaten und ACKs gegen die lokale DB (nur der volatile Veröffentlichungszeitpunkt wird ausgenommen). Eine gleiche Versionsnummer allein genügt nicht. Vorhandene Inbox-Dateien führen zum Stopp; sie werden weder verworfen noch erneut gesendet. Die Cloud-Prüfung ist eine Momentaufnahme, keine dauerhafte Schreibfreigabe und keine Prüfung der neuen Handy-ACLs.

Soll: `passed=true`, `action="cloud-check"`, `cloud_snapshot_matches=true`, `worker_identity_matches=true`, `cloud_inbox_operations=0`, `cloud_read_only=true`, `cloud_writes=0`, weiterhin `app_write_ready=false`. Eine exakte Zahl der lesenden HTTP-Anfragen wird nicht behauptet (`cloud_requests=null`), da der vorhandene Transport Wiederholungen ausführen darf. Nur die begrenzte JSON-Ausgabe zurückmelden. `inspect` und `prepare` bleiben credential- und netzwerkfrei. Nach einem reinen Werkzeugupdate muss eine bereits erfolgreich erstellte Sicherung nicht überschrieben oder neu erzeugt werden.

### Abweichende Geräteordner

Bei `cloud-device-folders-changed` zeigt der aktualisierte Helfer `expected_device_count`, `visible_device_count`, `missing_expected_devices` und `additional_device_directories`. Die letzten beiden Felder enthalten ausschließlich validierte Geräte-UUIDs, keine privaten DAV-Pfade oder Dateiinhalte. Diese UUIDs dürfen mit den neuen Handykennungen verglichen werden. Eine zusätzliche sichtbare Inbox ist keine Betreiberbindung oder geprüfte Freischaltung. Eine fehlende erwartete Inbox kann auch durch geänderte Sichtbarkeit entstehen. Keine unbekannten Ordner löschen, alte Kennungen ersetzen oder Freigabelisten automatisch aus dem Verzeichnislisting übernehmen. Der Befund bleibt `passed=false` und `app_write_ready=false`, bis die Abweichung ausdrücklich geklärt ist; Snapshot-/Inbox-Prüfung wurde bei diesem Fehler noch nicht ausgeführt.

## 4. Neue Handys ausdrücklich planen, alte Gerätehistorie behalten

Der Betreiber hat inzwischen bestätigt, dass nur leere alte Geräteordner entfernt wurden. Die lesende Diagnose zeigt zwei neue Inbox-UUIDs; diese stimmen mit den von den beiden AP-11-Handys gemeldeten Kennungen überein. Die alten Labor-IDs bleiben als historische Identitäten in der Datenbank und im unveränderten Laborplan erhalten. Sie müssen nicht als aktive Inbox-Geräte in die neue Konfiguration übernommen werden.

Für genau zwei ausdrücklich zugeordnete neue Handykennungen gibt es den getrennten Modus `plan-phones`. Die folgenden Platzhalter müssen durch die im App-Profil angezeigten OCS-Konto-UIDs und Gerätekennungen ersetzt werden; niemals ein Passwort in `--phone` einsetzen:

```bash
python3 tools/ap11_lab_prepare.py plan-phones --use-sudo --backup-dir "$HOME/.local/state/korbiva/ap11-phone-plan-01" --phone 'KONTO_A=GERAET_A' --phone 'KONTO_B=GERAET_B'
```

Dieser Modus akzeptiert **nur die explizit angegebenen neuen IDs**, keine automatische Registrierung aus einem Verzeichnislisting und keine Wiederverwendung alter Geräte-/Sequenzidentitäten. Er prüft die exakte Übereinstimmung der sichtbaren Inbox-Geräte, die Erreichbarkeit beider Inbox-/Receipt-Paare mit dem Worker-Konto, den unveränderten vollständigen Cloud-Snapshot und leere neue Inboxes. Danach erstellt er einen neuen privaten Sicherungs-/Planungsordner außerhalb des alten Labors. Die bereits geprüfte erste Sicherung wird nicht überschrieben.

Die Updateprobe fügt nur auf der zweiten DB-Kopie die vorgeschlagenen Handyzuordnungen hinzu; die ursprünglichen DB-Owner, Geräte-ACKs, Operationsjournal und Fachdaten bleiben dort erhalten. Die Original-DB und alte Laborbindung werden weiterhin nicht verändert. Der private Entwurf `worker.toml` wurde mit dem wirklichen Worker-Konfigurationsparser geprüft: gleicher Labor-Mount, gleiche Original-DB, nur die zwei neuen aktiven Inbox-Geräte und **`allow_writes=false`**. Zusätzliche alte Owner bleiben bei einer späteren bestätigten Übernahme in der DB; neue Telefone beginnen mit ihren eigenen bisher unbenutzten IDs.

Soll-Ausgabe: `passed=true`, `action="plan-phones"`, `proposed_phones=2`, `cloud_snapshot_matches=true`, `backup_verified=true`, `rehearsal_passed=true`, weiterhin `phone_acl_verified=false`, `deployment_performed=false`, `app_write_ready=false`. Die vorgeschlagenen UID-/Gerätepaare werden nur privat im Plan gespeichert, nicht im normalen JSON-Bericht ausgegeben. Die Sichtbarkeit mit dem Worker-Konto beweist **noch nicht** die effektiven Rechte der Handy-Konten. Deren ACL-Prüfung und die Freigabe für einen konkret geprüften Start folgen separat. Keinen Entwurf von Hand auf `allow_writes=true` umstellen und keine der DB-Kopien als neuen unabhängigen Writer einsetzen.

## 5. Wirksame Rechte der geplanten Handys lesend prüfen

Nach erfolgreichem `plan-phones` und ohne den Entwurf oder die Originaldatenbank zu ändern:

```bash
sudo -v
python3 tools/ap11_phone_acl.py --use-sudo
```

`sudo -v` bestätigt lokal das Linux-Administratorpasswort für die anschließend nichtinteraktiven Prüfaufrufe. Es wird kein neues Nextcloud-App-Passwort benötigt. Der Helfer nutzt den vorhandenen privaten Handyplan, prüft dessen Herkunft, die unveränderte Original-DB, dieselben Writer-/Clientsperren, einen identischen Cloud-Snapshot und leere neue Inboxes. Die Groupfolder-ID wird über verifizierte DAV-Metadaten des bestehenden Labor-Mounts ermittelt, nicht aus einer geratenen Nummer oder einer allgemeinen Ordnerliste.

Danach erfolgen genau 27 **lesende** Aufrufe `sudo -n -u www-data -- /usr/bin/php /var/www/nextcloud/occ groupfolders:permissions ... --user ... --test`: neun Ziele für drei Konten. Geprüft werden Root, Inbox-/Receipt-Container, State-Ordner/Snapshot und beide neuen Inbox-/Receipt-Paare. Kein setzender ACL-Befehl, kein PUT/DELETE/MKCOL und kein Workerstart. Die festen Pfade und der Benutzer `www-data` entsprechen der bereits geprüften LXC-Betriebsumgebung; bei Abweichung nicht eigenmächtig andere privilegierte Befehle ausprobieren.

Rolle A ist derselbe vertrauenswürdige ACL-Verwalter wie im ursprünglichen Laborplan (auf diesem Betreiber-LXC Thomas), Rolle B das zweite neue Handykonto (Bejaz), Rolle worker das über OCS bestätigte Dienstkonto. Die bestehende ausschließlich lesende Fremdsicht-Ausnahme des ACL-Verwalters bleibt erhalten; fremdes Schreiben, Löschen und Weiterteilen wird nicht dadurch erlaubt. Bei verborgenen Ressourcen entscheidet die effektive serverseitige ACL-Prüfung, nicht ein HTTP 404.

Die Terminalausgabe enthält Prüfanzahlen und nur bei Abweichungen Zielrollen sowie effektive/erwartete Rechte, keine Zugangsdaten, privaten Serverpfade oder Konto-UIDs. Der vollständige Bericht mit allen 27 Einzelprüfungen bleibt privat auf dem Server. Ein privater, an den Handyplan gebundener Ergebnisbericht wird unter `acl-check/run.json` im Handyplan-Verzeichnis gespeichert. Fehlerhafte Rechte werden nur gemeldet, nicht automatisch geändert. Bei erfolgreicher Prüfung: `passed=true`, `phone_acl_verified=true`, weiterhin `deployment_performed=false` und `app_write_ready=false`. Die geprüfte Aussage ist **wirksame serverseitige ACL-Metadaten**; echte negative HTTP-Schreibproben und Geräteabnahme sind damit noch nicht durchgeführt. Die ursprünglichen historischen T09-Ergebnisse gelten nicht automatisch für neue Geräte/Konten.

Sechs zusätzliche automatisierte Fälle prüfen die vollständige reine Lesematrix, unerlaubtes fremdes Erstellen, fehlende Administratorleserechte, geänderte DB/Konfiguration, einen während der Prüfung geänderten Cloud-Snapshot und den privaten Ergebnisnachweis. Erst nach dem tatsächlichen Bericht wird der konkrete neue Worker-Start vorbereitet.

## 6. Konkrete Aktivierung erst nach Freigabe

Der Betreiber hat inzwischen auch den wirksamen Rechtecheck erfolgreich zurückgemeldet: 27 von 27 Ziele, keine Abweichungen. Das ist eine Metadatenprüfung, keine vollständige negative HTTP-Schreib-/Geräteabnahme. Die vorbereitete Aktivierung ist ein neuer Vordergrundprozess für den bestehenden Laborbestand, keine Umkonfiguration des getrennten laufenden systemd-Dienstes.

Lokale Vorschau, ohne Netzwerk oder Credentials:

```bash
python3 tools/ap11_phone_worker.py preview
```

Der Helfer prüft den privaten, an den Handyplan gebundenen Rechtebericht und die Datenbank. Es entstehen keine neue DB, Aktivierungsdatei oder Cloud-Schreibanfrage. Bei Erststart müssen Dataset, Zustand und Journal exakt zum Plan passen.

**Erst nach ausdrücklicher Freigabe der schreibenden Laboraktivierung:**

```bash
sudo -v
python3 tools/ap11_phone_worker.py run --enable-writes --use-sudo
```

Der Start nutzt das vorhandene Dienst-Credential ausschließlich im Speicher. Er hält Labor-/Client-Sperren und eine eigene Aktivierungssperre; der unveränderte Dienstcode übernimmt die kanonische DB-Writer-Sperre und die komplette Fachverarbeitung. Cloud-Dataset, Version und ACKs dürfen dem lokalen Bestand nicht voraus sein. Alle 27 effektiven Rechte werden vor dem Start erneut lesend geprüft. Der ursprüngliche Laborplan bleibt unverändert, und der neue `worker.toml`-Entwurf bleibt auf `allow_writes=false`; nur die explizit freigegebene Prozesskonfiguration wird im Speicher schreibend gestellt.

Konkrete Wirkung beim bestätigten Ausgangsstand: Die **Original-Labor-DB** erhält zusätzlich die zwei neuen Geräte-/UID-Bindungen. Alte Geräte-Owner, ACKs und das bestehende Journal mit 42 Operationen bleiben erhalten. Der Capability-Marker wird dadurch voraussichtlich einmalig von Version 36 auf 37 fortgeschrieben und der verifizierte Snapshot in denselben Fachtest-Mount publiziert. Danach verarbeitet dieser Prozess neue Aufträge der beiden neuen Handy-Inboxes, erzeugt Receipts und bereinigt verifiziert verarbeitete Inboxdateien nach dem bestehenden Worker-Vertrag. Keine neue unabhängige DB und kein Zurücksetzen der vorhandenen Daten. Worker-Snapshot-/Receipt-PUTs und gegebenenfalls Inbox-DELETEs sind tatsächliche Cloud-Schreibzugriffe; deshalb ist dieser Schritt keine bloße Vorbereitung.

Vor dem ersten DB-Commit wird der Aktivierungsnachweis privat unter `activation/run.json` gespeichert. Nach einem Abbruch wird **derselbe Run-Befehl** verwendet; keine neue Planung/Sicherung erzeugen und keinen Codehash ändern. Der Wiederanlauf prüft weiter dasselbe Dataset, unveränderte historische Journalzeilen gegen die verifizierte Sicherung, erhaltene alte Owner, monotone ACKs und Version sowie die unveränderte neue UID-Zuordnung. Nach einem Crash zwischen Bindungs-COMMIT und Snapshot publiziert er denselben Stand ohne erneuten Versionssprung. Bereits wartende neue Aufträge dürfen nur beim gebundenen Wiederanlauf verarbeitet werden; beim Erststart sind die Inboxes weiterhin leer erforderlich.

Der Vordergrundprozess muss während der Handytests weiterlaufen. Mit Strg+C geordnet beenden und auf die Eingabeaufforderung warten. Ein SSH-Abbruch kann den Prozess beenden; derselbe gebundene Wiederanlauf ist dann vorgesehen. Kein systemctl enable/restart, keine systemd-Installation und keine automatische Umschaltung. Der alte getrennte Dienst bleibt durch den Helfer unverändert. Niemals die Prüfdatenbank `rehearsal.sqlite3` starten oder eine ältere Sicherung auf einen bereits fortgeschriebenen Cloud-Stand zurückrollen.

Sieben zusätzliche Tests prüfen die lokale Vorschau, Freigabeschalter/gebundenen Rechtebericht, den tatsächlichen Dienstlauf mit derselben DB, alte Owner/Journal, idempotenten Wiederanlauf, Abbrüche vor dem Commit und nach Commit vor Publikation sowie den Stopp bei neuerem Cloud-Stand oder verändertem historischem Journal.

## Danach noch gezielt vorzubereiten/freizugeben

1. Cloud-Snapshot und lokale Labor-DB auf identisches Dataset und bestätigten Stand abgleichen; die lokale Vorbereitung beweist keine leere Cloud-Inbox oder vollständige Publikation.
2. AP-11-App installieren/anmelden, **eigene neue Gerätekennung aus ihrem Profil** und jeweils verifizierte OCS-UID bestimmen. Alte Testgeräte/ACKs behalten; keine ID von A/B im Handy nachbauen. Die neue App installiert separat zur abgenommenen T15-Beta.
3. Genau diese zusätzlichen Inbox-/Receipt-Pfade provisionieren, effektive Rechte pro Konto prüfen und die Betreiberzuordnung ausdrücklich ergänzen. Alte Geräte-ACKs/Receipts/Journal nicht zurücksetzen. Derzeit sind im Paket keine neuen Telefonzuordnungen enthalten.
4. Die neue Laufkonfiguration gegen Originalbestand und geprüfte Sicherung binden; erst nach gesondert bestätigtem Start den Laborbestand mit der neuen Worker-Fassung bedienen. Falls später ein Dienstwechsel gewünscht wird: Konfiguration, Linux-Dateirechte, Stop/Start und Rückweg separat prüfen. `/etc/korbiva/worker-run.toml` und der laufende Dienst bleiben durch diese Vorbereitung unverändert.
5. Nach dem ersten neuen Commit auf dem bestehenden Bestand keine alte Sicherung blind zurückspielen: Cloud-Version/Receipts können bereits weiter sein. Alte Programme nicht einfach mit manipuliertem Codehash wieder auf dasselbe Labor ansetzen. Fachliche Rückkehr nur nach Abgleich aller Publikationsstände.

## Automatisierte Nachweise

`python3 -m unittest tools.tests.test_ap11_lab_prepare -v` prüft die Vorbereitung mit echten temporären SQLite-DBs, einschließlich WAL-Sicherung, belegter Writer-/Clientsperre, offener Clientoperation, falschem Dataset/Codehash, getrenntem Dienstziel, unverändertem Original, fehlender DB, geschützten Dateien und fehlendem Erfolgsmarker nach einer abgebrochenen Probe. Zusätzliche Tests prüfen den identischen Cloud-Snapshot, geänderte Daten bei gleicher Version, zurückgebliebene Inbox-Dateien, falsche Worker-UID/Geräte und dass `inspect` keine Credentials ermittelt. Keine echten Konten, Server, Zugangsdaten oder Geräte in diesen Tests. Worker-/Werkzeug-CI führt diese Suite mit aus. Ein erfolgreicher Offline-Test ist kein Live-Nachweis auf dem Betreiber-LXC.

### Korrektur der Snapshot-Dateiprüfung

Der Betreiberbericht zeigte 24 von 27 passenden Zielen. Zwei echte Abweichungen: Rolle A konnte in ihrer eigenen Inbox nicht erstellen; Rolle B konnte im eigenen Receipt-Ordner löschen. Diese beiden konkreten Rechte müssen am jeweiligen neuen Geräte-Unterordner korrigiert werden, nicht auf dem ganzen Labor-Mount.

Der dritte Befund (`worker`, `snapshot`, `create=true`) war ein Fehler des neuen Prüfhelfers: `occ --test` liefert die geerbte ACL-Bitmaske unabhängig vom Dateityp. Auf der bereits vorhandenen Datei `state/current.json` ist CREATE kein Recht zum Anlegen von Kinddateien. Der Helfer prüft CREATE deshalb nur bei Ordnern, insbesondere weiterhin streng am State-Ordner; WRITE/DELETE/SHARE der Snapshot-Datei bleiben vollständig geprüft. Keine Worker-Erstellrechte am State-Ordner wegen dieses Befunds entziehen. Quellen: [ACL-Kommando](https://github.com/nextcloud/groupfolders/blob/master/lib/Command/ACL.php) ruft `getACLPermissionsForPath` auf und formatiert alle fünf Bits; [ACLManager](https://github.com/nextcloud/groupfolders/blob/master/lib/ACL/ACLManager.php) berechnet diese aus vererbten Regeln ohne Filterung nach Dateityp. Die Referenz auf den upstream-Quelltext behauptet keine bestimmte installierte Serverversion. Zwei Regressionstests sichern den geerbten Dateibefund sowie weiterhin abgewiesenes Handy-Schreiben auf dem Snapshot und Erstellen im State-Ordner.
