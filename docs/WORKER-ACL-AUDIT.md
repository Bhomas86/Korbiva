# T-09: effektive Rechte zuerst lesend prüfen

**AP-11 · GPT-6.1 Sol · hoch (`high`), weiterhin vom Nutzer bestätigt. Lesender Live-Audit am 14.11.2026 bestanden:** [vollständiger Nutzerbericht](test-results/acl-audit-passed-2026-11-14.json), Code `b2b6867`. Drei Konten/33 Ressourcenansichten, alle sichtbaren Rechte passend nach Betreiberkorrektur der noch von der Einrichtung vorhandenen Anlagerechte. Parentcontainer nur lesbar, eigene A-/B-Geräte-Inboxes Read/Create. Bestand und Clientdateien unverändert. Erfolgreichen Leseaudit nicht routinemäßig wiederholen; die folgenden Befehle dokumentieren die Ausführung.

**T-09 inzwischen vollständig bestanden:** Der [separate Vollbericht](test-results/t09-complete-passed-2026-11-14.json) ergänzt die damals fehlenden effektiven Operator-ACL-Nachweise und HTTP-Schreibproben. Der hier dokumentierte ursprüngliche Lesebericht bleibt unverändert auf seinen Scope begrenzt und meldet weiterhin t09_complete=false; der neue Vollbericht meldet t09_complete=true. Native App-Schreibintegration und direkter Journalnachweis bleiben offen. Keine weitere allgemeine Rechtekorrektur aus den historischen Fehlversuchen ableiten.

**Vollständiger Folgetest inzwischen bestanden:** [WORKER-T09-COMPLETE](WORKER-T09-COMPLETE.md), `python3 tools/nextcloud_t09.py --use-sudo --operator-sudo`. Er ergänzt genau diese offenen Punkte mit drei lesenden occ-Prüfungen und 55 HTTP-Schritten. Dafür nur den eigenen Laborworker pausieren, bestehende Nachweise/DB/IDs erhalten. Erfolgreicher Vollbericht ist oben verlinkt.

[60 betroffene lokale Tests bestanden](test-results/acl-audit-offline-2026-11-14.json), davon 14 neue ACL-Tests: Rechtezuordnung, fehlende/mehrdeutige Properties, falscher Pfad/Dateityp, Entity-XML, unerlaubte Rechte, Mountroot-Sonderfall, Identität/Endstand, gleichzeitige Worker-/Client-Sperren und Secret-Redaktion. Kein echter Nextcloud-Nachweis daraus ableiten.

## Jetzt ausführen

Der vorhandene Laborworker kann in Terminal 1 weiterlaufen. In Terminal 2, nachdem der Parallelclient beendet ist:

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_acl_audit.py --use-sudo
```

Python bleibt unprivilegiert. `--use-sudo` erlaubt nur den bereits bekannten einzelnen geschützten Lesezugriff auf das vorhandene Dienst-App-Passwort durch den Credential-Helfer. Kein sudo für das Python-Programm selbst, kein Dienstneustart, keine Passwortkopie oder Ausgabe. A/B werden wie bisher verdeckt abgefragt. Keine neuen Konten, Geräte, DBs oder Planungen; kein alter Fachtest muss wiederholt werden.

Das Update ergänzt nur den neuen Leseclient, Tests und Dokumentation. Die sieben im Labor gepinnten Worker-/Labor-/Szenariendateien, der bisherige Inbox-Client und der Parallelclient bleiben bytegleich. Vorhandene Clientdateien werden unverändert gelesen und währenddessen gegen einen anderen Testclient gesperrt. Der Worker hält eine andere Sperre und darf weiterlaufen.

## Prüfumfang und Kennzeichen

Jedes der drei nach OCS bestätigten Konten liest per `PROPFIND Depth: 0` elf konkrete Ressourcen: Laborroot, Inbox-/Receipt-Container, State-Ordner und Snapshotdatei, beide Inboxordner, beide Receiptordner und die zwei bereits vorhandenen letzten Parallel-Receipts. Keine Dateinamen/Serverinhalte/Konto-UIDs/URLs/Credentials im ausgegebenen Bericht. Kein Verzeichnislisting fremder Inhalte, PUT, DELETE, LOCK/UNLOCK, ACL-Umbau, Deployment oder Bereinigung.

Vor und nach der Prüfung müssen alle drei Konten denselben gespeicherten Endsnapshot des bestandenen Parallellaufs lesen. Andere Daten, Konten oder noch offene Aufträge sperren die Prüfung. Die alten Labor- und Parallelberichte bleiben erhalten.

Die serverseitige DAV-Eigenschaft `{http://owncloud.org/ns}permissions` wird ausgewertet. **`G` steht für Lesen, `R` für Weiterteilen**, `C`/`K` für Dateien/Unterordner anlegen, `D` für Löschen, `W` für Dateiinhalt ändern und `N`/`V` für Umbenennen/Verschieben. `S`/`M` beschreiben Share/Mount, keine Schreibfreigabe. Grundlage ist der [offizielle Nextcloud-DavUtil-Quelltext, stable31](https://github.com/nextcloud/server/blob/stable31/lib/public/Files/DavUtil.php) sowie die [DAV-Property-Implementierung](https://github.com/nextcloud/server/blob/stable31/apps/dav/lib/Connector/Sabre/FilesPlugin.php). Dies ist eine Quellenreferenz für die Zuordnung, keine Behauptung der auf dem LXC installierten Nextcloud-Version.

Bei verschiebbaren Mountroots können N/V die lokale Umbenennung des Mounts beschreiben. Für den Laborroot wird daher nur Sichtbarkeit erwartet; Rechte der konkreten Kindressourcen werden separat verglichen. Ein unerwarteter weiterer Mountroot braucht Prüfung statt stiller Interpretation. Fehlende/fehlerhafte/mehrdeutige oder unbekannte Properties gelten als unbekannt bzw. Fehler, niemals als leere und damit angeblich sichere Berechtigung.

## Erwartung

| Ressource | A/B | Worker |
| --- | --- | --- |
| Inbox-/Receipt-Container | Lesen, kein Schreiben/Anlegen/Löschen/Weiterteilen | Ebenso |
| Eigene Inbox | Lesen/Anlegen, kein Ändern/Löschen/Weiterteilen | Beide Inboxes lesen/löschen, kein Ändern/Anlegen/Weiterteilen |
| Fremde Inbox | B unsichtbar; A dokumentierte zusätzliche Lesesicht, keine Schreibrechte | Wie oben |
| State-Ordner/Snapshot | Lesen, kein Ändern/Anlegen/Löschen/Weiterteilen | State lesen/ändern/anlegen, kein Löschen/Weiterteilen; Snapshot lesen/ändern |
| Eigene Receipts | Lesen, keine Änderungen/Anlage/Löschung/Weitergabe | Receiptordner lesen/anlegen, bestehende Receipts nur lesen |
| Fremde Receipts | B unsichtbar; A zusätzliche Lesesicht, keine Schreibrechte | Wie oben |

Die bekannte vertrauenswürdige ACL-Admin-Ausnahme von A erlaubt hier ausdrücklich nur zusätzliche Lesesicht. Sie darf unerwartete Schreib-/Weitergaberechte nicht verdecken. Unerwartet großzügige Rechte werden als Abweichung berichtet, nicht automatisch repariert.

## Ergebnis richtig lesen

`passed=true` bedeutet ausschließlich, dass die **sichtbaren DAV-Metadaten** zu den Erwartungen passen und erwartete Sichtbarkeitssperren beobachtet wurden. Verborgene Ressourcen mit 403/404 erhalten `effective_permissions_unknown=true`: daraus folgt **kein** Nachweis, dass dort auch Anlegen/Ändern/Löschen verboten ist. `hidden_resources_unverified` nennt die Zahl; beim bisherigen Aufbau sind drei B-Sichten auf A-Ressourcen verborgen. Die effektiven Rechte dafür müssen anschließend aus der Betreiber-/Groupfolder-ACL-Auswertung stammen.

`t09_complete=false` und `negative_http_write_probes_performed=false` bleiben bewusst immer gesetzt. Reine Metadaten sind kein tatsächlich ausgeführter negativer PUT-/DELETE-Nachweis. `permissions_matrix_complete` beschreibt nur die Abdeckung dieser Metadatenabfrage, keine vollständige Sicherheitsabnahme. `app_write_ready=false` bleibt ebenfalls korrekt.

JSON hier zurückmelden. Danach anhand der konkreten Befunde die fehlenden Operator-ACL-Auswertungen und, wo nötig, HTTP-Proben **an einer neu reservierten disponierbaren eigenen Testdatei** vorbereiten. Keine bestehende Mutation, keinen Snapshot und kein echtes Receipt überschreiben oder löschen. Keine ungültige Probe in die laufende Workerqueue legen. Rechte-/Negativprüfungen werden nicht aus den erfolgreichen Fachmutationen abgeleitet.
