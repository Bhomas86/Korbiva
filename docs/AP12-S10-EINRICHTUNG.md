# AP12 – S10 zunächst einzeln ergänzen

Nutzerauftrag: vorerst nur das S10 einrichten; S25 zurückstellen. Keine vorhandene Gerätebindung ersetzen. Die veröffentlichten permanenten APKs verwenden eine neue eigene Installationsidentität.

## Bestätigte Ausgangslage (Betreiberberichte 16.11.2026)

- S10: Beta 0.2.1-beta.1, Kontoansicht, bestätigter Snapshot Version 47, neue Gerätekennung noch nicht freigeschaltet.
- Ein laufender Worker bedient die getrennte Dienstkonfiguration: DB-Version 6, zwei konfigurierte Geräte, kein aktives Fachmodell. Diesen alten Dienst nicht umstellen oder neu starten.
- Die separate Fachtest-DB unter `~/.local/state/korbiva/model-lab/worker.sqlite3` hat Version 47 und vier Gerätebindungen; Dataset stimmt mit dem S10-Screenshot überein. Dieser Abgleich ist eine Betreiber-Rückmeldung, kein neuer Live-Cloud-Nachweis.
- Alte Apps laut Betreiber ohne aktive/ungeklärte Änderungen. Server-Inboxes und aktuelle ACLs dennoch separat prüfen; aus dieser Rückmeldung keine unabhängigen Protokollnachweise ableiten.

## 1. Lokale Sicherung und Einzelgeräte-Probe

Neuen Paket-Worktree aus `docs/ap12-release-status` verwenden; alte Worktrees und private Labor-/Handypläne behalten. Kein Reset, kein Überschreiben existierender Zielordner. Im gleichen Linux-Benutzerkonto wie die bestehenden Laborartefakte:

```bash
python3 tools/ap12_single_device.py --expected-version 47 --expected-owners 4 \
  --output "$HOME/.local/state/korbiva/ap12-s10-preparation-01"
```

Die beiden lokalen Abfragen benötigen die bestätigte OCS-UID und neue Gerätekennung aus der permanenten S10-App, keine Passwörter. Private IDs nicht in Git/Fixtures übernehmen. Keine feste Serveradresse oder echte Konto-ID im Helfer.

Der Helfer nimmt bestehende zusätzliche Owner aus der aktuellen DB auf, prüft unveränderte historische Bindungen und lehnt bekannte Geräte-IDs, neue unbekannte Konten, geänderte Version/Ownerzahl, offene gespeicherte Clientaufträge und belegte Labor-/Writer-Locks ab. Kein Entfernen von Locks oder Zurücksetzen der alten Codebindung.

Es entsteht ein neuer privater Ordner mit konsistentem `backup.sqlite3`, `rehearsal.sqlite3`, ursprünglicher Laborkonfiguration, einem gebundenen `preparation.json` und zuletzt `READY.json`. Die ursprüngliche DB wird ausschließlich lesend geöffnet. Dataset, alle bisherigen vier Owner, Sequenzen, vollständiges Journal und Einkaufsdaten bleiben erhalten. Nur die Kopie erhält zusätzlich eine Ownerbindung sowie gegebenenfalls die prospektive AP12-Lernhistoriengrenze. Erwartete Probeversion bei unverändertem Ausgangsstand: 48.

`worker.toml` ist ein **schreibgesperrter Entwurf** für genau die explizit angegebene neue Inbox. Er entfernt keine historischen Owner aus der DB. Diese neue Vorbereitung ist kein AP11-Zweihandyplan und darf nicht an dessen bisherigen Aktivierungshelfer übergeben werden. Unvollständige Sicherungsordner ohne READY gelten nicht als erfolgreich; nicht überschreiben.

Soll: `passed=true`, `existing_device_bindings=4`, `proposed_new_devices=1`, `backup_verified=true`, `rehearsal_passed=true`, `cloud_requests=0`, `deployment_performed=false`, `app_write_ready=false`.

## 2. Cloud-Abgleich nur lesend

Die lokale Vorbereitung wurde vom Betreiber erfolgreich gemeldet: Version 47, vier alte Owner, Probeversion 48, Sicherung verifiziert. [Betreiberbericht](test-results/ap12-s10-local-preparation-2026-11-16.json). Die Sicherung nicht erneut erzeugen oder überschreiben.

Paket-Worktree auf den aktuellen Paketbranch fortschreiben (ohne Reset), danach im gleichen Linux-Konto:

```bash
sudo -v
python3 tools/ap12_single_device_cloud.py --use-sudo
```

`sudo -v` bestätigt das lokale Linux-Administratorpasswort. Der Helfer übernimmt den bereits vorhandenen Dienstzugang ausschließlich in den Prozessspeicher, zeigt/kopiert keine Passwortwerte und verwendet nur GET/PROPFIND. Der alte Dienst wird nicht verändert. Original-DB und Sicherung bleiben unverändert; lediglich ein privater, an den Plan gebundener Ergebnisbericht wird unter `cloud-check/run.json` gespeichert.

Vor Credentialzugriff prüft der Helfer Plan-/Code-/Backupbindung, unveränderte Original-DB einschließlich aller vier Owner und Journal sowie freie Labor-/Writer-/Clientsperren. Cloud-Snapshot muss vollständig zur ursprünglichen DB passen, nicht nur in Dataset/Versionsnummer. Sichtbare Inbox-Geräte dürfen nur bereits bekannte oder das explizit neue S10 sein; alle sichtbaren Inboxes müssen leer sein. Snapshot und Geräteverzeichnis werden am Ende erneut verglichen.

`passed=true` bedeutet nur den erfolgreichen lesenden Abgleich. `new_inbox_visible` und `new_receipts_visible` können false sein: HTTP 404 ist beim Workerzugang nicht sichtbar oder nicht vorhanden, kein unabhängiger ACL-Nachweis. `verified_groupfolder_id` stammt aus verifizierten DAV-Metadaten, nicht aus einer geratenen Ordnernummer. `phone_acl_verified=false`, `deployment_performed=false`, `app_write_ready=false` bleiben bestehen. Keine MKCOL-/PUT-/DELETE-/ACL- oder Startaktion in diesem Helfer.

## Bestätigter Cloud-Bericht

Betreiber bestätigt den [erfolgreichen Cloud-Abgleich](test-results/ap12-s10-cloud-check-2026-11-16.json): Version 47, vollständiger Snapshot stimmt mit DB überein, zwei sichtbare bekannte Inboxes mit null Aufträgen. Fachtest-Gruppenordner-ID 4 ist über DAV verifiziert. Neue S10-Inbox und Receipts sind für den Worker nicht sichtbar; das ist noch kein unabhängiger Existenz-/ACL-Nachweis. Keine Cloud-Schreibaktion oder Aktivierung erfolgt.

Vor dem gezielten Provisionieren die installierte Groupfolders-Version ermitteln. Die öffentliche Upstream-API ist kein Nachweis für die tatsächlich installierte Fassung. Ordner über die passende Nextcloud-/Groupfolders-Schnittstelle anlegen, keine direkten Dateisystem-/SQL-Manipulationen und keine vorübergehende Freigabe der übergeordneten Inbox-/Receipt-Container.

## Danach abhängig von der installierten Schnittstelle

- Vollständigen bestehenden Cloud-Snapshot mit derselben DB vergleichen und sichtbare Inboxes auf ungeklärte Aufträge prüfen.
- Genau die neue S10-Inbox und den zugehörigen Receipt-Ordner im bestehenden Fachtest-Mount provisionieren; effektive Rechte einschließlich anderer bestehender Konten und Worker prüfen.
- Einen an Sicherung, Code, Dataset, UID und Gerätekonfiguration gebundenen Aktivierungs-/Wiederanlaufplan prüfen. Vorhandene vier Owner/ACKs/Journal erhalten, nur neue S10-Inbox aktiv bedienen. Keine Prüfungskopie starten.
- Erst danach den Fachtest-Worker ausdrücklich aktivieren; alten getrennten Dienst und S25 unverändert lassen. Echte negative HTTP- und Geräteschreibtests bleiben separat offen.

Dieser Abschnitt ist ein stufenweiser Ablauf. Lokale Vorbereitung ist kein Cloud-Abgleich, kein ACL-Nachweis und keine ausgeführte Aktivierung. Folgeschritte erst nach dem tatsächlichen Vorbereitungsbericht konkret ausführen.

## Lokale Werkzeugprüfung

Sieben neue Fälle: fortgeschrittener Vier-Owner-Bestand mit echter SQLite-Sicherung und additiver Probe; Erhalt aller Fachdaten/ACKs/Journalzeilen; ungenutzte Geräteidentität/bekanntes Konto; geänderter Ausgangsstand/Dataset; belegte Writer-Sperre; offener Clientauftrag/historische Umbindung; unvollständige Sicherung/Überschreibschutz und getrennte Dienst-DB. Aufruf:

```bash
python3 -m unittest discover -s tools/tests -p 'test_ap12_single_device.py' -v
```

Keine echten Konten, privaten Hosts oder echten Gerätekennungen in Tests. Keine neuen vollständigen Actions für Zwischenstände.

Der Cloud-Helfer ist zusätzlich mit neun Fällen geprüft: passende/abweichende Snapshots, sichtbare/fehlende neue Ordner, offene alte Aufträge, unbekannte Ordner, geänderte Original-DB vor Credentialzugriff, geänderte Sicherung/Konfiguration, während der Prüfung geänderter Snapshot sowie 403 und inkonsistente/gefälschte Ordnerantworten. Zusammen 16 lokale Fälle für beide Einzelgerätehelfer. Diese Tests verwenden ausschließlich künstliches DAV, keine echten Cloud-Nachweise.

## 3. Genau zwei S10-Ordner mit nativer Groupfolders-Schnittstelle

Der Betreiber hat die installierte Version **22.0.6** bestätigt. Der Helfer verwendet genau deren [MountProvider](https://github.com/nextcloud/groupfolders/blob/v22.0.6/lib/Mount/MountProvider.php), [FolderManager](https://github.com/nextcloud/groupfolders/blob/v22.0.6/lib/Folder/FolderManager.php) und [ACL-RuleManager](https://github.com/nextcloud/groupfolders/blob/v22.0.6/lib/ACL/RuleManager.php). Der vollständige Operator-Mount entspricht der Vorgehensweise des offiziellen [ACL-Kommandos](https://github.com/nextcloud/groupfolders/blob/v22.0.6/lib/Command/ACL.php). Keine Rohdateisystem-/SQL-Manipulation, kein Öffnen von Containerrechten.

Zunächst den Paket-Worktree ohne Reset fortschreiben. Danach im gleichen Linux-Konto:

```bash
sudo -v
python3 tools/ap12_single_device_provision.py --apply --use-sudo
```

Ohne `--apply` ist der Helfer eine lesende Vorschau. Mit `--apply` erfolgen tatsächliche Änderungen ausschließlich an `inbox/<neues-S10>` und `receipts/<neues-S10>` im über DAV verifizierten Gruppenordner. Ziel-ID, Mount, UID und Gerätekennung stammen aus dem gebundenen privaten Plan; keine neuen Eingaben und keine geratenen Konto-/Serverwerte. Die native Codeübergabe erfolgt auf der Befehlszeile ohne private Daten, diese ausschließlich über stdin. Die PHP-Ausgabe enthält keine Passwortwerte. Der vorhandene Workerzugang wird lediglich für lesende OCS-/DAV-Prüfungen im Speicher wiederverwendet.

Vor dem ersten mkdir: ursprüngliche DB/Plan/Code/Sicherung prüfen, bestehende Labor-/Client-/Writer-Locks halten, vollständigen Cloud-Snapshot und leere bekannte Inboxes erneut prüfen. Native Prüfung verlangt exakt Groupfolders 22.0.6, passende Gruppenordner-ID/Mount, existierende Konten, vorhandene Elternordner und ausschließlich Lese-/keine Rechte auf Elternordnern für bekannte Beteiligte. Ein nicht durch diesen Plan als erfolgreich angelegt nachgewiesener bereits vorhandener Zielordner führt zum Abbruch. Fehlende oder unklare native Schnittstellen führen zu einem Fehlerbericht; keine automatische Ersatzmethode.

Wirkung: genau die zwei leeren neuen Geräteordner über den nativen Storage anlegen, ihre neuen Cacheeinträge gezielt scannen, auf diesen beiden Ordnern volle Vererbungsmaske setzen. Bestehende Gruppen-/Team-Zuordnungen erhalten dort explizit keine Rechte; individuelle Regeln erlauben dem S10-Konto Read/Create in seiner Inbox und Read bei Receipts, dem Worker Read/Delete in der Inbox sowie Read/Create bei Receipts. Andere historische Konten erhalten dort keine Rechte, ausgenommen die vorhandene dokumentierte reine Lesesicht des ACL-Verwalters, falls dieser vom neuen Handy-Konto verschieden ist. Keine Änderung bestehender Geräte-/State-/Containerregeln.

Die native Prüfung vergleicht vor/nach alle übrigen ACL-Regeln, übrige Inbox-/Receipt-Verzeichniseinträge und den vollständigen Snapshot. Danach prüft der Python-Helfer die effektiven Rechte zusätzlich durch getrennte lesende `occ groupfolders:permissions --test`-Aufrufe, erneut den Cloud-Bestand und beide neuen Ordner mit dem Workerzugang. Die Zahl der Prüfziele hängt von den unterschiedlichen historischen Konten ab. `phone_acl_verified=true` ist weiterhin nur ein Metadatenbeleg; echte negative HTTP-Proben sind nicht enthalten.

Die Original-SQLite bleibt lesend geöffnet. Kein Owner/ACK/Journal wird verändert, kein Worker gestartet und der getrennte Dienst nicht angefasst. Deshalb bleibt auch nach erfolgreicher Ordneranlage `app_write_ready=false`; die App bleibt bis zur expliziten Veröffentlichung ihrer Bindung lesend.

Wiederanlauf: Vor dem ersten nativen Aufruf wird `provision/run.json` dauerhaft gespeichert. Ein vollständig erfolgreiches Provisionieren wird an Code, Plan und exakte neue Datei-IDs gebunden. Eine Wiederholung prüft diese IDs, Leere und Rechte, überschreibt aber keine Regeln erneut. Bei Unterbrechung mit unklarem Ergebnis vor dem gespeicherten nativen Erfolg stoppt ein erneuter Apply-Aufruf mit `incomplete-provisioning-requires-inspection`. Dann gezielt diagnostizieren; keine Lock-/Protokolldatei löschen, keine vorhandenen Ordner übernehmen und keine automatische Bereinigung.

Lokale Prüfung dieses Standes: **27 erfolgreiche Python-Unittest-Fälle** für Vorbereitung, Cloud-Abgleich und Provisionierungssteuerung. Darin wurde der echte PHP-Kern mit **zehn Szenarien** ausgeführt; diese zehn sind Bestandteil des einen PHP-Kerntestfalls, nicht zusätzlich zur Gesamtzahl gezählt. Ein weiterer Fall prüft die Syntax des tatsächlich kombinierten nativen Adapters. PHP läuft hierfür temporär im Benutzerverzeichnis, keine Installation auf dem LXC verlangt. Native Nextcloud-/Groupfolders-Integration wird erst durch den tatsächlichen Betreiberlauf nachgewiesen; lokale Adaptertests verwenden künstliche Schnittstellen.

## Fehlgeschlagener erster nativer Lauf – nur lesend diagnostizieren

Betreiber meldet `native-native-TypeError`, `cloud_changes_possible=true`. Die ursprüngliche Provisionierungsakte bleibt unverändert; Zeitpunkt und Umfang eventueller Teiländerungen sind noch ungeklärt. Den Apply-Befehl nicht wiederholen, keine Protokoll-/Lockdateien oder Zielordner löschen. [Fehlerbericht](test-results/ap12-s10-provision-failure-2026-11-16.json).

Zusätzliche ausdrückliche Nutzervorgabe: Der ACL-Verwalter Thomas benötigt Leserechte in **allen Ordnern des Korbiva-Fachtestbestands**, einschließlich fremder Geräteordner. Bestehende eigene Erstellrechte bleiben erhalten; keine allgemeinen zusätzlichen Schreib-/Lösch-/Weiterteilrechte aus der Admin-Lesesicht ableiten.

Nach Aktualisierung des Paket-Worktrees:

```bash
sudo -v
python3 tools/ap12_single_device_diagnose.py --use-sudo
```

Der Diagnosehelfer verwendet den gespeicherten Einzelgeräteplan und die ursprüngliche Sicherung. Die vorherige fehlgeschlagene Akte bleibt unverändert, auch bei inzwischen geänderter Diagnose-Codefassung. Original-DB, Snapshot und Inboxes werden erneut lesend abgeglichen. Der native Adapter wird für diesen Aufruf ausschließlich auf einen lesenden Inspektionskörper umgeleitet; mkdir-/ACL-Callbacks werden nie aufgerufen. Er prüft Existenz, Leere und Cache-ID beider neuer Ziele, Elternrechte sowie die Admin-Lesesicht auf allen bestehenden Verzeichnissen im selben Gruppenordner. Grenzen: maximal 512 Verzeichnisse, maximal zwölf Ebenen; keine Inhalte der Einkaufsdaten in der Ausgabe.

Falls der TypeError erneut auftritt: Rückgabe von Phase, Fehlerklasse, aufgerufenen Funktionsnamen und beteiligten erwarteten/tatsächlichen Typen, soweit aus der PHP-Typmeldung sicher extrahierbar. Keine vollständige Fehlermeldung mit Pfaden/Argumenten, keine UIDs, Hosts oder Passwörter. Bereits lesbar gewordene Zielzustände werden als Teilbefund erhalten. Private fehlende Admin-Pfade bleiben ausschließlich im lokalen gebundenen Inspektionsbericht; öffentlich nur Zählwerte.

Sieben zusätzliche lokale Fälle prüfen Erhalt der ursprünglichen fehlgeschlagenen Akte, keine Änderung der Original-DB, private/öffentliche Ergebnisgrenzen, Unterbrechung vor Credentialzugriff, echte PHP-Typfehler ohne Argumentleck, die Syntax des kombinierten Adapters und eine tatsächlich ausgeführte lesende PHP-Inspektion mit bereits vorhandenem Teilordner und fehlender Admin-Lesesicht. Die eigentliche Fehlerursache wird erst aus dem tatsächlichen LXC-Diagnosebericht bestimmt; noch keine erfolgreiche Reparatur behaupten.

## Bestätigte Bootstrap-Ursache und kontrollierte Wiederaufnahme

Der [LXC-Diagnosebericht](test-results/ap12-s10-bootstrap-diagnosis-2026-11-16.json) zeigt `TypeError` bereits in `bootstrap`: `substr` → `OC::initPaths`, erwartet string, erhalten false. Nextcloud 34 verwendet [in lib/base.php](https://github.com/nextcloud/server/blob/stable34/lib/base.php) `substr(realpath($_SERVER['SCRIPT_FILENAME'] ?? ''), ...)`. Der mit `php -r` gestartete Helfer lieferte keinen verlässlich auflösbaren Dateieinstieg; insbesondere ist sein geerbtes Benutzer-Arbeitsverzeichnis für www-data nicht als Bootstrapbasis geeignet. Der Fehler trat vor den eigentlichen Ordneroperationen des Diagnoseaufrufs auf; der erste schreibend beauftragte Versuch bleibt bis zur frischen nativen Existenzprüfung konservativ als ungeklärt erhalten.

Korrektur: Vor `require_once lib/base.php` den existierenden, aufgelösten `occ`-Pfad und das zugehörige Nextcloud-Verzeichnis prüfen, `SCRIPT_FILENAME`, `SCRIPT_NAME` und `PHP_SELF` setzen und im Kindprozess in das verifizierte Nextcloud-Verzeichnis wechseln. Keine System-/Nextcloud-Datei wird verändert. Drei echte PHP-Regressionsfälle reproduzieren den fehlenden realpath/string-Vertrag, prüfen die tatsächlich verwendete Adapterpräambel vor dem Bootstrap und den Abbruch bei fehlendem occ.

Für **genau die bekannte fehlgeschlagene Fassung ad046c5** gibt es die kontrollierte Wiederaufnahme:

```bash
sudo -v
python3 tools/ap12_single_device_provision.py --resume-bootstrap --apply --use-sudo
```

Der Aufruf akzeptiert ausschließlich die an denselben privaten Plan und den überprüften alten Quellhash gebundene Akte in Phase `calling-native`. Vor jeglicher lokalen Umbindung und Cloud-Schreibaktion erfolgt mit dem korrigierten Adapter eine neue **lesende native Inspektion**: Original-DB/Sicherung/Cloud identisch, beide Ziele wirklich nicht vorhanden (privilegierte native Sicht), sichere Elternrechte und Admin-Lesesicht in allen vorhandenen Fachtest-Verzeichnissen. Bei Teilordnern, unbekannter alter Fassung, fehlender Lesesicht oder weiteren nativen Fehlern erfolgt kein neuer mkdir-/ACL-Aufruf und die alte Akte bleibt unverändert. Sichere Diagnosefelder weiterer nativer Fehler werden zurückgemeldet.

Erst nach dem Nachweis wird die vollständige alte Akte unter `previous_attempt` und der frische Befund unter `bootstrap_recovery_proof` im lokalen Provisionierungsprotokoll erhalten. Danach wird der neue `calling-native`-Stand **vor** dem ersten Ordneraufruf dauerhaft gespeichert und die oben beschriebene enge Provisionierung ausgeführt. Keine Datei wird gelöscht, keine bestehende Sicherung ersetzt und keine Geräteidentität neu vergeben. Ein weiterer unklarer Fehler derselben neuen Fassung kann nicht nochmals mit diesem Ausnahmepfad blind wiederholt werden.

Sechs zusätzliche Tests prüfen diesen Übergang: Erhalt des alten Nachweises und der DB, unbekannte Quellbindung, tatsächlich vorhandene Teilordner, fehlende Admin-Lesesicht/unsichere Elternrechte, erneute Unterbrechung und datensparsame Fehlerrückgabe. Zusammen mit den drei Bootstrapfällen und den bisherigen Tests sind **43 lokale Prüffälle erfolgreich**. Tatsächliche erfolgreiche Provisionierung auf dem LXC bleibt bis zum neuen Betreiberbericht offen; diese Korrektur allein ist keine Geräte-/ACL-/Schreibabnahme.

## 4. Nach Rechteabweichung: vorhandene Ordner unabhängig prüfen

Der Betreiber meldet nach dem Bootstrapfix `native-new-folder-effective-acl-mismatch`. Der Kontrollfluss hat damit die Anlage beider Zielordner und das Speichern ihrer Regeln erreicht, aber die anschließende native Rechteprüfung hat nicht bestätigt. Keine erneute Anlage, keine pauschale Erweiterung und kein Löschen. [Betreiberbericht](test-results/ap12-s10-native-acl-mismatch-2026-11-16.json).

[Groupfolders 22.0.6 ACLManagerFactory](https://github.com/nextcloud/groupfolders/blob/v22.0.6/lib/ACL/ACLManagerFactory.php) hält einen ACLManager samt Regelcache pro Nutzer für den gesamten Request; der Quellkommentar verweist Änderungen auf den nächsten Request. Deshalb kann ein neuer, unabhängiger Leseaufruf den Befund klären. Aus diesem möglichen Cacheeffekt wird noch kein bestandener tatsächlicher Rechtecheck abgeleitet.

Nach Aktualisierung des Worktrees:

```bash
sudo -v
python3 tools/ap12_single_device_verify.py --accept-verified --use-sudo
```

Dieser Helfer führt **keine Cloud-Schreiboperation, ACL-Änderung, Ordneranlage oder Workeraktivierung** aus. Er akzeptiert ausschließlich die an den überprüften damaligen Quellhash (a076da8) und denselben Plan gebundene unterbrochene Akte samt dem vorher dauerhaft gespeicherten Nachweis, dass die Ziele vor diesem Versuch nicht vorhanden waren. Unbekannte Quellbindungen oder fehlende Herkunft stoppen vor der Prüfung. Der ursprüngliche Vier-Owner-/47er-Bestand muss weiter exakt zur Sicherung und zum Cloud-Snapshot passen.

Es folgen zwei getrennte native Leseprozesse und dazwischen **je ein eigener occ-Prozess pro Rechteziel/Nutzer**. Beide Ordner müssen existieren, leer sein und stabile unterschiedliche Cache-IDs besitzen. Rechte des neuen Handys, des Workers und der weiteren bekannten Konten werden gegen die vollständige Sollmatrix geprüft. Thomas muss außerdem in allen bestehenden Fachtest-Ordnern lesen können. Die übrigen ACL-Regeln müssen zwischen den Leseprozessen unverändert bleiben. Worker-DAV muss beide Ordner lesen können, alle sichtbaren Inboxes müssen leer und beide vollständigen Snapshot-Abgleiche unverändert sein.

Bei jeder realen Rechteabweichung meldet der Bericht betroffene Rolle/Ziel und die tatsächlichen/erwarteten Bits. Die unterbrochene Akte bleibt unverändert. Fehlende Admin-Lesesicht, nichtleere Ordner, wechselnde Datei-IDs oder Änderungen am übrigen Bestand verhindern die Annahme. Keine automatische Rechtekorrektur und kein Aktenreset.

Nur wenn **sämtliche** Leseprüfungen bestehen und `--accept-verified` gewählt wurde, archiviert der Helfer die gesamte alte Akte lokal unter `previous_attempt`, bindet die nun unabhängig geprüften Datei-IDs/Rechte an den Plan und setzt das lokale Ergebnis auf `verified`. Das ist der Abschluss des Ordner-/Metadatenprüfschritts ohne erneute Cloud-Änderung. Es ist noch keine Betreiberbindung in der Original-DB: `app_write_ready=false`, `deployment_performed=false`, `negative_http_write_probes_performed=false` bleiben bestehen. Ohne `--accept-verified` wird ausschließlich ein privater Prüfbericht gespeichert.

Acht zusätzliche Tests prüfen erfolgreiche lokale Annahme ohne SQLite-/Cloud-Änderung, tatsächliche falsche Receipt-Rechte, fehlende Admin-Lesesicht, nichtleere/wechselnde Ziele, unbekannte Herkunft, Leseprüfung ohne Annahme, während der Prüfung wechselnde Fremdregeln und idempotente Wiederprüfung. Insgesamt **51 lokale Fälle erfolgreich**. Ein tatsächlicher erfolgreicher occ-Nachweis wird erst nach dem nächsten Betreiberbericht eingetragen.

## 5. Erfolgreiche Rechteprüfung und gezielter Fachtest-Workerstart

Der Betreiber bestätigt den [unabhängigen Rechtebericht](test-results/ap12-s10-fresh-acl-passed-2026-11-16.json): **18/18 Ziele bestanden**, beide neuen Ordner bereit, Thomas liest **alle zehn vorhandenen Ordner**, keine fehlenden Leserechte. Snapshot stimmt weiter mit der unveränderten Original-DB Version 47 überein. Der unterbrochene lokale Einrichtungsnachweis wurde unter Erhalt der alten Akte erfolgreich angenommen. Keine erneute Cloud-Schreibaktion war nötig. Echte negative HTTP-Proben bleiben offen.

Nach Aktualisierung des Paket-Worktrees ist die neue explizite Aktivierung verfügbar:

```bash
sudo -v
python3 tools/ap12_single_device_worker.py run --enable-writes --use-sudo
```

Dies ist ein **tatsächlich schreibender Vordergrundstart für den bestehenden Fachtestbestand**. Die ausdrückliche Einzelgeräte-Einrichtung bleibt der Umfang. Kein systemctl enable/restart, kein Dienstumbau und keine neue DB. Das Terminal offen lassen; zum geordneten Beenden Strg+C. Nach einem Abbruch **denselben Befehl mit demselben Plan und Quellstand** verwenden; keine neue Geräte-ID, Sicherung oder Planung erzeugen. Quellcode im gebundenen Worktree nach Aktivierung nicht nebenbei austauschen.

Eine rein lokale Vorschau bleibt möglich:

```bash
python3 tools/ap12_single_device_worker.py preview
```

Der Start akzeptiert nur den gebundenen erfolgreichen Einzelgeräte-/Datei-ID-Nachweis samt verifiziertem Prüfcode und unabhängigem Rechtebericht. Er prüft erneut die unveränderte Konfiguration des getrennten alten Diensts, ursprüngliche Laborbindung, freie Labor-/Client-/Writer-Sperren und die konsistente vorhandene SQLite. Credential wird aus der vorhandenen Quelle im Speicher verwendet. Neue Ordner-/Rechteänderungen finden bei diesem Start nicht statt.

Genau die neue S10-Inbox ist für die Verarbeitung freigegeben. Der Transport prüft weiterhin die wirkliche sichtbare Geräteliste: zusätzliche unbekannte Geräte oder Aufträge in alten sichtbaren Inboxes führen zum Sicherheitsstopp; sie werden nicht ignoriert, verarbeitet oder gelöscht. Alte leere Ordner dürfen sichtbar bleiben, ohne sie aus der Cloud zu entfernen oder als aktive Geräte in die S10-Verarbeitung aufzunehmen. Alle gerätebezogenen Lese-/Publikations-/Bereinigungsoperationen sind auf die neue UUID begrenzt.

Vor dem Start erneut vollständigen Cloud-/DB-Abgleich, wirksame Rechte in separaten occ-Prozessen, stabile Ordner-IDs und Thomas' vollständige Lesesicht prüfen. Unter der **tatsächlichen kanonischen Writer-Sperre** prüft eine eng begrenzte, anschließend zurückgesetzte SQLite-Factory-Umhüllung den Ausgangsstand nochmals, bevor die unveränderte Service-Engine Schema/Owner schreibt. Das schließt die Übergabelücke zwischen der ersten Vorprüfung und der Übernahme der Writer-Sperre, ohne bestehende Workerquellen oder alte Planhashes zu verändern.

Vor dem ersten möglichen COMMIT wird der neue Aktivierungsnachweis privat unter `activation/run.json` dauerhaft gespeichert. Die bestehende Engine fügt die eine neue S10-Bindung hinzu und veröffentlicht den Marker einschließlich AP12-Lernhistoriengrenze. **Alle vier bisherigen Owner, ursprünglichen ACKs und Journalzeilen bleiben erhalten**; neue Aufträge stammen ausschließlich vom S10. Keine Übernahme der Prüfdatenbank und kein Zurückrollen des bestätigten Bestands. Erwartet wird der Bindungs-COMMIT von Version 47 auf 48; falls zusätzlich serverseitige Presence-Leases ablaufen, kann der erste bestätigte Snapshot bereits höher liegen.

Erste erfolgreiche Veröffentlichung meldet:

```json
{"test":"ap12-single-device-worker-active","passed":true,"new_phone_binding_published":true,"preserved_original_bindings":4,"active_phone_inboxes":1}
```

Die Ausgabe enthält zusätzlich die tatsächlich bestätigte `state_version`. Danach S10-App öffnen und den neuen bestätigten Stand sowie die verschwundene Gerätefreischaltungsmeldung prüfen. Erst diese tatsächliche Rückmeldung bestätigt die Gerätebindung auf dem Handy; die sechs AP12-Blöcke sind damit noch nicht automatisch abgenommen.

Wiederanlauf prüft mindestens dieselbe Dataset-/Ownerbindung, unveränderte alte Journalzeilen und alte ACKs, monotone bestätigte Version/Sequenz und ausschließlich neue S10-Journalfortschritte. Ein COMMIT vor Snapshot/Receipt wird mit denselben IDs/Bytes aufgeklärt. Alte weiterbetriebene Handy-IDs werden nicht reaktiviert. Vorhandene neue Inbox-Aufträge/Receipts sind beim gebundenen Wiederanlauf erlaubt; beim allerersten Start müssen neue Inboxes leer sein. Idle-Polls schreiben weder unveränderte Snapshots noch unveränderte lokale Bestätigungscheckpoints erneut.

**Ab Aktivierung:** Die früheren reinen 47er-Baseline-Helfer für Vorbereitung/Cloud-/Ordnerannahme nicht erneut gegen den fortgeschrittenen Bestand starten. Für den gestarteten Bestand den neuen Worker-Preview/Wiederanlauf verwenden. Der gebundene Rückweg ist Wiederaufnahme desselben Datenbestands, kein Restore einer alten Sicherung auf eine neuere Cloud.

17 neue lokale Fälle verwenden unter anderem die tatsächliche Service-/SQLite-Engine: additive Bindung und Wiederholungsstart, Abbruch vor/ nach Bindungs-COMMIT, echter S10-Mutations-COMMIT vor Publikation mit anschließendem identischem Replay, kanonische Sperre, Änderungen in der Übergabelücke, fremde/gefüllte Alt-Inbox, Erststart mit neuem Pending, veränderte Rechte/Ordner-IDs/Dataset, Cloud vor lokaler DB, verändertes altes Journal/ACK, geänderte getrennte Dienstkonfiguration und fehlender Schreibschalter. Der reale LXC-Start ist weiterhin erst nach Betreiberlauf belegt.

## Bestätigter Workerstart – 16.11.2026

Der Betreiber meldet den [erfolgreichen Fachtest-Workerstart](test-results/ap12-s10-worker-active-2026-11-16.json): Version **48**, `new_phone_binding_published=true`, vier bisherige Bindungen erhalten, genau eine aktive Handy-Inbox. Erste Service-Zeile: `neu=0`, `abgelehnt=0`, `wiederholt=0`, `Lücken=0`, `bereinigt=0`. Dies bestätigt die Veröffentlichung der neuen S10-Bindung im vorhandenen Bestand; es ist noch kein neuer Einkaufs-Schreibtest.

Workerterminal weiter offen lassen. Auf dem S10 die permanente App öffnen und prüfen, dass Version 48 geladen wird, die Meldung zur fehlenden Gerätefreischaltung verschwindet und die Listenübersicht Schreibaktionen freigibt. Erst danach die gezielten S10-Schritte aus AP12 A/B durchführen. S25 bleibt auf Nutzerwunsch vorerst zurückgestellt. Vollständige Parallel-/Recovery-/Update- und negative HTTP-Abnahme bleiben offen.

## Bestätigter Zugriff auf dem S10 – 16.11.2026

Der Nutzer bestätigt Zugriff. Der neue Screenshot zeigt die permanente Beta 0.2.1-beta.1, bestätigten Serverstand **48** und „Listen öffnen“. Damit ist die veröffentlichte Gerätebindung auch auf dem Handy angekommen. [Sitzungsprotokoll](test-results/ap12-device-session-2026-11-16.json). Eine tatsächlich bestätigte Artikeländerung ist noch nicht gemeldet.

Als nächstes in einem vorhandenen Testgeschäft einen Testartikel hinzufügen, die Bestätigung abwarten und nach erneutem Öffnen der App auf Erhalt prüfen. Workerterminal dabei offen lassen. Die vollständigen AP12-Blöcke bleiben offen; S25 bleibt zurückgestellt.

## Artikel bleiben erhalten; zwei Gerätebefunde – 16.11.2026

Der Nutzer bestätigt den Erhalt hinzugefügter Artikel nach erneutem Öffnen der App. Fünf schnelle Eingaben sind möglich, benötigen in Beta 0.2.1-beta.1 jedoch fünf Synchronisationszyklen. Außerdem meldet er eine nach unvollständigem Wischen hängen gebliebene Kachel; der Screenshot zeigt gleichzeitig die schreibgeschützte Offlineansicht. A/B sind deshalb mit konkreten Abweichungen erfasst, nicht vollständig bestanden. [Sitzungsprotokoll](test-results/ap12-device-session-2026-11-16.json). Die Android-Korrekturen werden für Beta 0.2.1-beta.2 / Code 1002 vorbereitet. Der laufende Fachtest-Worker benötigt dafür keine Änderung.

## Permanente Beta 2 verfügbar – 16.11.2026

PR #20 ist gemergt. [Beta 0.2.1-beta.2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2) / Code 1002 ist dauerhaft signiert und veröffentlicht; [Nachweis](test-results/ap12-beta2-permanent-release-2026-11-16.json). Über die bestehende permanente S10-App installieren, ohne Deinstallation. Der laufende gebundene Worker benötigt keine Quell-/Konfigurationsänderung. Danach Anmeldung, erhaltene Artikel sowie fünf schnelle Eingaben und die abgebrochene Wischgeste prüfen. Diese Installation und der Nachtest sind noch nicht vom Nutzer bestätigt; A/B bleiben offen beziehungsweise fehlgeschlagen bis zur tatsächlichen Rückmeldung.

## Fünf unbestätigte Aufträge nach Bereitstellung von Beta 2

Der Nutzer meldet, dass keine Aufträge abgearbeitet werden; der Screenshot zeigt fünf unbestätigte Aufträge und ausstehende eigene Hinzufügungen. Eine Versionsnummer ist dort nicht sichtbar. Dies belegt noch nicht, ob Uploads fehlen, der Vordergrund-Worker gestoppt ist oder Bestätigungen nicht übernommen werden. Zunächst lesend Prozessstatus prüfen und letzte KORBIVA-Zeile beziehungsweise Fehlermeldung des Workerterminals erfassen:

```bash
pgrep -af 'ap12_single_device_worker[.]py|ap11_phone_worker[.]py|worker[.]service'
```

Der getrennte alte Dienst allein bedient den S10-Fachtest nicht. Laufende Instanz, Diagnose und gegebenenfalls gebundener Wiederanlauf verwenden denselben bestehenden Arbeitsstand und Plan. Ursache und tatsächliches Ergebnis werden im [Sitzungsprotokoll](test-results/ap12-device-session-2026-11-16.json) nachgeführt; kein bestandener Beta-2-Nachtest behauptet.

**Prozessbefund:** Betreiber meldet bei der obigen pgrep-Abfrage ausschließlich den getrennten alten `worker.service`; kein S10-Vordergrund-Worker aktiv. Deshalb ist jetzt der bereits dokumentierte gebundene Wiederanlauf im unveränderten `~/Korbiva-s10-setup` erforderlich (`sudo -v`, anschließend `python3 tools/ap12_single_device_worker.py run --enable-writes --use-sudo`). Ausgangsplan, aktive Datenbank und unveränderliche Handyaufträge bleiben erhalten. Tatsächliche Verarbeitung und der Grund des vorherigen Prozessendes sind noch nicht zurückgemeldet.

## Wiederanlauf bestätigt; weitere S10-Korrekturen für Beta 3

Betreiber meldet wieder laufende Verarbeitung bis **Version 88**: in den gezeigten 15 Zyklen 23 angewandte und bereinigte Aufträge, keine Ablehnung/Wiederholung/Lücke, Gruppengröße höchstens drei. Für ungefähr acht sehr schnelle Positionen berichtet er rund 20 Sekunden bis zur letzten, rund neun Sekunden bis zur ersten Bestätigung. Außerdem erscheint eine entfernte Zeile nach der Undo-Frist bis zur Serverbestätigung erneut. Ursache des vorherigen Prozessendes bleibt unbekannt.

Die weiteren Android-Korrekturen werden als [Beta 3](releases/AP12-BETA3.md) im bestehenden PR #21 gesammelt. Gebundener Serverplan und Workerquellen bleiben unverändert. Die genannten Zeiten sind Betreiberabschätzungen; Verbesserungen der Ende-zu-Ende-Zeit und lokalen Sichtbarkeit erst anhand eines tatsächlichen S10-Nachtests bestätigen.

## Beta 4: Update erhalten, ein Auftrag ohne aktiven S10-Worker

Betreiber bestätigt Beta-4-Update und Listenerhalt; Screenshot zeigt `0.2.1-beta.4`, bestätigten Stand 92 und einen unbestätigten Auftrag. Keine privaten Inhalte oder Kennungen übernommen. Erneute `pgrep`-Ausgabe zeigt ausschließlich den getrennten alten `worker.service`, keinen `ap12_single_device_worker.py`. Das ist der aktuelle Prozessbefund; Typ und Serverstatus des einzelnen Auftrags wurden nicht untersucht.

Den bereits autorisierten gebundenen S10-Wiederanlauf im vorhandenen Setup verwenden; keinen zweiten Writer und keinen neuen Plan erzeugen. Terminal geöffnet lassen, letzte KORBIVA-/Fehlerzeilen und Verschwinden der unbestätigten Anzeige zurückmelden. Keine App-Daten, Sequenzen, Inbox oder Receipts löschen. Grund des wiederholten Prozessendes und dauerhafter Betrieb sind dadurch nicht geklärt; kein Boot-Autostart eingerichtet.

## Fortsetzung: protokollierter Testprozess nach Gesamtprüfung

Der neueste Prozessnachweis enthält erneut keinen S10-Worker. Vor weiterer APK erfolgt die [interne Gesamtprüfung](tests/AP12-EINKAUF-GESAMTPRUEFUNG.md) in PR #25. Deren Stand ist im [Prüfbericht](test-results/ap12-shopping-flow-audit-2026-11-16.json) verbindlich; die folgenden Befehle sind eine Betreiberanleitung, kein bereits ausgeführter Servernachweis.

Nach erfolgreicher Paketprüfung die bestehende Arbeitskopie und den bestehenden Plan verwenden:

```bash
cd ~/Korbiva-s10-setup &&
git fetch origin docs/ap12-device-abnahme &&
git merge --ff-only FETCH_HEAD &&
sudo -v &&
python3 tools/ap12_worker_session.py start --enable-writes --use-sudo
```

Das Terminal bis `worker_ready: true` geöffnet lassen: Der erste neue KORBIVA-Zyklus bestätigt den erfolgreichen privilegierten Preflight. Der Helfer erhält den bestehenden Worker über einen SSH-Hangup und schreibt sein Protokoll privat nach `~/.local/state/korbiva/ap12-s10-terminal/worker.log`. Meldet er `preflight-still-running-keep-terminal-open`, das Terminal weiter offen lassen und mit `python3 tools/ap12_worker_session.py status` lesend nachprüfen, bis `running: true` und `worker_ready: true` gemeldet werden; keine zweite Instanz starten. Bei `worker-exited-see-private-log` den Fehler aus diesem lokalen Protokoll prüfen. Keine Passwörter oder Token weitergeben. Ein schon laufender Vordergrundworker wird unverändert erhalten; in diesem Fall dessen Terminal weiterhin offen lassen.

Lesender Status und gezielter Stop ausschließlich des vom Helfer verwalteten Prozesses:

```bash
python3 tools/ap12_worker_session.py status
python3 tools/ap12_worker_session.py stop
```

Kein Boot-Autostart, keine automatische Fehlerneustartschleife und keine Änderung des getrennten alten Dienstes. Eine hostseitige Beendigung sämtlicher SSH-Session-Prozesse ist nicht ausgeschlossen; tatsächlichen Fortlauf nach Abmeldung am Server prüfen. Bei erneutem Ende zunächst das erhaltene private Protokoll auswerten, nicht neue Worker/Pläne oder Geräteaufträge erzeugen. `worker_ready` ist ein Serverzyklus, noch keine bestätigte Handyabnahme.
