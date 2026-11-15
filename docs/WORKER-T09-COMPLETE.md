# T-09 vollständig ausführen: effektive ACLs und HTTP-Negativproben

**T-09 im isolierten Labor am 14.11.2026 vollständig bestanden:** [Vollständiger Nutzerbericht](test-results/t09-complete-passed-2026-11-14.json), Originalcode `ee06cca`, Wiederaufnahme `875e244`. Sichtbare Rechte, drei effektive Denials für verborgene Ressourcen, 55 logische HTTP-Prüfungen sowie vier getrennte beobachtete 404-Zusatzproben erfolgreich. 412 wurde nicht als Denial gewertet. Daten/ACKs/echte Receipts/Originalbedingungen unverändert; zwei neue Inbox-Dateien vom Worker-Konto gelöscht, Inboxes leer. Drei neue State-/Receipt-Nachweisdateien bleiben bestehen. `safe_to_restart_lab_worker=true`: Der bisherige eigene Laborworker darf jetzt wieder starten. Den erfolgreichen Test nicht routinemäßig wiederholen.

Der [erste 412-Abbruch](test-results/t09-receipt-a-412-2026-11-14.json) und die [separaten Zusatzproben](WORKER-T09-412-RESUME.md) sind Teil der dokumentierten Durchführung. Die nachfolgenden Pause-/Ausführungsanweisungen beschreiben diesen historischen Ablauf; sie sind kein Auftrag, den jetzt bestandenen Lauf neu zu beginnen. Direkter Journalvergleich und native Android-Schreibfreigabe bleiben separat offen.

**AP-11 · GPT-6.1 Sol · hoch (`high`), Nutzer bestätigt.** Der Nutzer hat ausdrücklich die vollständige Bearbeitung der noch offenen T-09-Punkte angefordert. Bekannter Betreiberzugang: `/var/www/nextcloud/occ` als `www-data` auf demselben LXC. Der [lesende Live-Audit](test-results/acl-audit-passed-2026-11-14.json) sowie die Fach-/Paralleltests sind bestanden. Dieses Programm und die getrennte Wiederaufnahme haben die fehlenden Nachweise erbracht; der Vollbericht ist oben verlinkt.

[80 betroffene lokale Prüfungen bestanden](test-results/t09-complete-offline-2026-11-14.json), davon 20 neue Volltestfälle: feste reine occ-Aufrufe, wirksame Denials statt 404-Annahmen, 55 HTTP-Schritte/bedingte Requests, verlorene positive/negative Antworten, unveränderte Wiederaufnahme, unerwartet erlaubte Updates/Deletes/Creates, ETag-Schutz, alte Receipts/ACKs, Prozesssperren und redigierte Fehler. Diese synthetischen Erfolge sind noch kein echter T-09-Abschluss.

## Konkreter Umfang

1. Sichtbare Rechte und drei OCS-Identitäten vor dem ersten Schreiben bzw. bei Wiederaufnahme prüfen. Die im gespeicherten Parallellauf bestätigte Dataset-ID, Daten und ACKs müssen unverändert sein.
2. Die **aktuelle Groupfolder-ID** aus der DAV-Eigenschaft `nc:group-folder-id` des verifizierten Labor-Mountroots lesen, `nc:acl-enabled` muss aktiv sein. Keine alte ID 3 übernehmen und keine ACLs aktivieren/ändern.
3. Genau drei serverseitige, **lesende** Aufrufe `occ groupfolders:permissions <ID> --user <B-UID> <Pfad> --test`: A-Inbox, A-Receiptordner und das bereits vorhandene letzte A-Receipt. Erwartet jeweils `-read, -write, -create, -delete, -share`. Die Property-/Befehlssemantik ist im [offiziellen Groupfolders-ACLPlugin](https://github.com/nextcloud/groupfolders/blob/master/lib/DAV/ACLPlugin.php) und [ACL-Kommando](https://github.com/nextcloud/groupfolders/blob/master/lib/Command/ACL.php) dokumentiert. Weder pauschale 404 noch Gruppennamen ersetzen diesen effektiven Nachweis.
4. 55 gezielte HTTP-Schritte mit positiven Kontrollzugriffen und neuen reservierten Dateien ausführen: eigene Inbox-Anlage/Lesen, verweigerte Inhaltsänderung/Löschung, fremde Inbox-Anlage, B-Lesesperren, Worker-Inboxrechte, State-/Receipt-Anlage- und Dateirechte. 403/404 zählen nur zusammen mit dem kontrollierten Nachweis, dass der Zielpfad bekannt und der Zustand unverändert ist. 401, 412 oder 423 gelten ausdrücklich **nicht** als Berechtigungsnachweis.
5. Beide neu angelegten Inbox-Dateien gezielt mit dem Worker-Konto löschen (positiver Delete-Nachweis), leere Inboxes und unveränderte Fachprojektion/ACKs/bestehende Receipts abschließend prüfen.

**Drei neue Nachweisdateien bleiben absichtlich erhalten:** je eine `T09-<Zufallskennung>.json` in `state/`, `receipts/<A>/` und `receipts/<B>/`. Sie enthalten ausschließlich künstliche Testmarker, keine Produkte oder Zugangsdaten. Der Worker hat dort absichtlich keine Löschrechte. Diese Dateien sind keine Fachsnapshots oder echten Operationsreceipts; App und Worker verwenden weiterhin ausschließlich ihre fest vorgegebenen Protokollpfade. Es gibt keine automatische globale Bereinigung. Eine spätere Entfernung ist eine gesonderte gezielte Betreiberaktion.

Die zwei neuen Inbox-Dateien nutzen formal gültige, auf nicht existierende Zufalls-IDs gerichtete Aufträge, werden aber bei erfolgreicher Prüfung **vor dem Worker-Neustart gelöscht und niemals verarbeitet**. Keine neue Journalsequenz oder ACK-Änderung ist beabsichtigt. Alle anderen angelegten/bei fehlenden Rechten getesteten Ziele sind neue reservierte Pfade. **Keine PUT-/DELETE-Probe auf `state/current.json`, bestehende Mutationen oder echte Receipts.** Diese bestehenden Dateien werden ausschließlich gelesen und auf Unverändertheit geprüft. Keine MKCOL-/Share-/MOVE-/ACL-Änderung.

## Ausführen

**Terminal 1:** Nur den eigenen Vordergrund-Laborworker mit **Strg+C geordnet beenden** und auf die Eingabeaufforderung warten. Der alte `korbiva-worker.service` bleibt unverändert. Der Test prüft selbst sowohl die Laborplansperre als auch die DB-Writer-Sperre, bevor er nach Credentials fragt oder schreibt. Er öffnet/migriert keine SQLite, hält lediglich deren vorhandene Writer-Lockdatei. Kein Lockfile löschen.

**Terminal 2:** Nach Laden des bereitgestellten Teststands:

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_t09.py --use-sudo --operator-sudo
```

Python läuft normal als bisheriger Nutzer. A/B-App-Passwörter werden verdeckt abgefragt. Die beiden getrennten sudo-Optionen erlauben nur:

- `--use-sudo`: den bereits bekannten einzelnen geschützten Lesezugriff auf das vorhandene Dienst-Credential, ausschließlich im Prozessspeicher;
- `--operator-sudo`: die drei festen `occ ... --test`-Lesebefehle als `www-data`, **keine** ACL-Mutation oder Installation.

Die occ-Aufrufe verwenden `sudo -n`, damit keine unsichtbare Passwortabfrage hinter abgefangenen PHP-Ausgaben wartet. Die zuvor nötige Credential-Authentifizierung hinterlässt üblicherweise bereits einen sudo-Zeitstempel. Falls `t09-operator-read-not-confirmed-check-sudo-access` erscheint, zunächst `sudo -v` lokal ausführen und **denselben** Python-Befehl wiederholen. Kein Passwort hier senden. PHP-/occ-Ausgaben werden auf feste Berechtigungskennzeichen begrenzt geprüft; private Fehlermeldungen/Pfade/UIDs/Secrets nicht in JSON weitergegeben.

**Erst nach `passed=true` und `safe_to_restart_lab_worker=true`** den bisherigen Laborworker in Terminal 1 wieder starten:

```bash
python3 tools/model_lab_service_credential.py worker --enable-writes --use-sudo
```

JSON zurückmelden. Der erfolgreiche Leseaudit und die Fach-/Paralleltests müssen nicht erneut manuell ausgeführt werden. Das Programm prüft seine nötigen Vorbedingungen selbst.

## Abbruch und Wiederaufnahme

Private Datei `~/.local/state/korbiva/model-lab/acl-live/run.json`, Verzeichnis 0700/Datei 0600. Sie bindet Labor/Dataset/Konten und Test-/Audit-/Credential-Code sowie den gespeicherten Parallel-Endstand. Vor jedem schreibenden Request stehen Ziel, ursprüngliche Bytes, ursprüngliche `If-None-Match`-/`If-Match`-Bedingung und Versuchszustand dauerhaft fest. Keine spontanen neuen IDs, Sequenzen oder ETags bei Wiederaufnahme. Bereits bestätigte Schritte werden nicht wiederholt.

Bei Netzwerkabbruch den **Laborworker weiter angehalten lassen** und denselben Python-Befehl ausführen. Eine verlorene positive Antwort darf ausschließlich anhand des reservierten, zuvor gespeicherten Zustands aufgeklärt werden. Eine verlorene Negativantwort wird mit identischer Bedingung wiederholt und braucht weiterhin einen beobachteten Denialstatus. Ursprüngliche Fach-/Parallel-Clientdateien werden nicht geändert.

Unerwartet erlaubtes Schreiben/Löschen oder fremder Dateiinhalt sperrt den Lauf dauerhaft für eine konkrete Prüfung (`t09-blocked-manual-review-required`). Keine anschließende automatische Reparatur/Löschung und keinen neuen Laufplan erzeugen. `safe_to_restart_lab_worker=false` bedeutet: Befund melden und Worker angehalten lassen. Nur neue Testdateien können von einer solchen fehlgeschlagenen Schreibprobe betroffen sein.

Bei Erfolg: vollständiger **T-09-Nachweis im isolierten Labor** einschließlich der drei effektiven ACL-Auswertungen und der reservierten HTTP-Proben. `app_write_ready=false` und `journal_verified=false` bleiben korrekt: native Android-Schreib-/Presence-Integration, weitere Betriebs-/Recoveryfälle und direkter SQLite-Journalvergleich sind andere Aufgaben. Keine Produktionsfreigabe, Actions, Dienstinstallation oder Boot-Autostart aus diesem Test ableiten.
