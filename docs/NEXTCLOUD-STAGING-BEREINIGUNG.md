# Korbiva – Bereinigungsanleitung für Nextcloud-/Worker-Staging

**Status: verpflichtende Checkliste vor Abschluss von PR #7 und vor Produktionsumstellung.**  
**Noch keine Bereinigung ausgeführt.** Dieses Dokument ist eine Anleitung; es löscht weder Nextcloud-Dateien noch lokale Daten.

## Grundregel

**Testdaten erst entfernen, wenn sämtliche dafür vorgesehenen Prüfungen abgeschlossen, die Ergebnisse dokumentiert und ein benötigter Datenstand außerhalb der Testumgebung gesichert sind.** Insbesondere darf eine laufende `systemd`-Instanz nicht ihren `state/current.json`, ihre Receipts oder ihre SQLite-Datenbank verlieren.

PR-Merge, Beenden des Staging-Betriebs und Löschen von Testdaten sind **drei getrennte Entscheidungen**. Die dokumentierte Bereinigungsprüfung gehört zum PR-Abschluss; der irreversible Löschvorgang selbst erfolgt **erst nach einer separaten Freigabe des Nutzers und nach einer gegebenenfalls nötigen Migration**. Ein Merge führt niemals automatisches Löschen aus.

Die Bereinigung ist auf **nachweislich für Korbiva angelegte Testressourcen** begrenzt. Keine Nextcloud-Benutzerdaten, produktiven Einkaufslisten, Familienbilder, andere Gruppenordner, fremden Freigaben, Backups oder Logs pauschal löschen.

## 1. Inventarliste der bekannten Testressourcen

| Ressource | Zweck und aktueller Status | Aufräumregel |
| --- | --- | --- |
| Nextcloud-Gruppenordner **`Korbiva-Sync-Test`**, bei Einrichtung **Groupfolders-ID 3** | Aktive Staging-Synchronisation. Darunter `inbox/<device>/`, `state/current.json` und `receipts/<device>/`. Zwei Testgeräte; letzter bestätigter Stand aus Live-Tests **Version 6**. | **Aufbewahren, solange Tests/Worker/Android-E2E ihn verwenden.** Erst nach Stop und dokumentierter Ausmusterung den kompletten Gruppenordner gezielt entfernen. **ID 3 vor Löschung erneut gegen Namen prüfen**, da IDs nicht blind aus historischen Screenshots übernommen werden dürfen. |
| Persönlicher Nextcloud-Ordner **`Korbiva-Worker-Test`** unter dem Konto Thomas | Vorherige isolierte Testfreigabe (nicht aktuelles Mount-Ziel); Unterordner `inbox`, `state`, `receipts`. | Kann nach Prüfung, dass keine Konfiguration oder ein Test mehr darauf zeigt, **selektiv** gelöscht werden. Auch dessen Freigaben an `korbiva-worker` und `Test-User` entfernen. |
| Eventuelle ältere **`Korbiva-Pilot`**-/Testordner | Frühere Pilotläufe, **nicht** Teil des aktuellen Tests. | **Nicht automatisch löschen.** Nur löschen, falls Eigentümer, Inhalt und fehlende Verwendung separat bestätigt sind. |
| `inbox/<device>/` | Noch nicht verarbeitete Operationen können hier liegen. | **Nie während des Betriebs bereinigen** oder aus einem vollen Testordner Dateien selektiv entfernen: unbestätigte Operationen dürfen nicht verlorengehen. |
| `state/current.json` | Bestätigter gemeinsamer Zustand der Testumgebung. | **Nicht einzeln löschen**, solange eine SQLite-DB/Clients dieses Test-Mount verwenden. |
| `receipts/<device>/` | Verarbeitungsbestätigungen, Retry-/ACK-Schutz und mögliche E2E-Testbelege. | **Nicht vor Abschluss der Replay-/E2E-Tests löschen.** Danach gemeinsam mit der ausgemusterten Testumgebung entfernen. |
| ACL-Testdatei `_korbiva_acl_test.txt` im B-Inbox-Pfad | Wurde beim WebDAV-Test mit Worker-HTTP **204** entfernt. | Bei der Inventur prüfen; falls wider Erwarten vorhanden, nur nach Bestätigung, dass sie keinen offenen Test betrifft, entfernen. |
| Nextcloud-Identitäten **`Test-User`**, **`korbiva-worker`**, Gruppe **`Korbvia`** | Test-User, Servicekonto und ACL-Gruppe. | **Nicht automatisch löschen.** Nach Ausmusterung Zugriffe/App-Passwörter widerrufen; Benutzer/Gruppe nur löschen, wenn kein anderer Dienst sie nutzt. |
| Linux-Staging `/opt/korbiva/`, `/etc/korbiva/`, `/var/lib/korbiva/`; systemd-Units `korbiva-worker{,-once,-check}.service` | Python-Worker, Secrets, aktuelle SQLite, lokale Sicherungen, Wiederherstellungstests. | Nur nach gesonderter Entscheidung zur Ablösung des lokalen Stagings entfernen. **Nicht beim bloßen PR-Merge löschen**; siehe Abschnitt 5. |

**Die zwei Geräte-IDs** für die kontrollierte Inventur sind `aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa` und `bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb`. Es dürfen keine Geräteordner außerhalb dieses bekannten Testaufbaus ohne gesonderte Prüfung entfernt werden.

## 2. Vor der Bereinigung: Bestand aufnehmen (nur lesend)

Auf dem Nextcloud-LXC:

```bash
# Laufenden Dienst, Bootstatus und mögliche weitere Worker prüfen:
sudo systemctl is-active korbiva-worker.service
sudo systemctl is-enabled korbiva-worker.service
ps -eo pid,user,args | grep '[p]ython3 -m worker.service' || true

# Aktuelle Mount-/DB-Zuordnungen anzeigen (keine Secrets ausgeben):
sudo grep -H -E '^(mount|database|allow_writes)\s*=' /etc/korbiva/worker*.toml

# Aktuelle Nextcloud-Gruppenordner erneut identifizieren:
sudo -u www-data php /var/www/nextcloud/occ groupfolders:list
```

Falls der Nextcloud-Installationspfad abweicht, den tatsächlich installierten `occ`-Pfad verwenden. Im Nextcloud-Webinterface zusätzlich nachsehen, welche **Korbiva-Testordner** und **Freigaben** wirklich existieren. Vor dem Entfernen die aktuelle Dateiliste im betreffenden Testordner prüfen. **Diese Inventur ist kein Löschbefehl.**

Anschließend festhalten:
- Sind alle benötigten Tests bestanden und in GitHub dokumentiert?
- Ist Codex' Android-/E2E-Test noch auf `Korbiva-Sync-Test` angewiesen?
- Wird der Zustand noch aus der **aktiven** SQLite-DB `/var/lib/korbiva/sync-v1-group-test.sqlite3` benötigt?
- Ist ein konsistentes, nachweislich lesbares Backup **außerhalb des LXC** vorhanden, sofern der Zustand erhalten werden soll? Die lokale Datei `/var/lib/korbiva/backups/sync-v1-v6.sqlite3` ist nur ein lokales Testbackup.
- Liegt eine ausdrückliche Freigabe vor, **welche exakt bezeichneten Ordner/Benutzer/Dateien** entfernt werden dürfen?

## 3. Sicher aus dem Staging aussteigen

**Nur nach Abschluss der Tests und vor dem Löschen des aktiven Gruppenordners**:

```bash
sudo systemctl stop korbiva-worker.service
sudo systemctl disable korbiva-worker.service
sudo systemctl is-active korbiva-worker.service
sudo systemctl is-enabled korbiva-worker.service
ps -eo pid,user,args | grep '[p]ython3 -m worker.service' || true
```

Erwartet: `inactive` und `disabled`; kein aktiver Korbiva-`run`-/`once`-Prozess. Wenn andere Prozesse auftauchen, **nicht löschen**, sondern zuerst deren Konfiguration/Mount und Datenbank klären. Die beiden `oneshot`-Units nicht während des Aufräumens starten.

Den finalen Stand der SQLite-Datenbank mit dem veröffentlichten Snapshot vergleichen und den Nachweis/ggf. benötigtes Backup dokumentieren. **Niemals einen alten SQLite-Backupstand über einen neueren Cloud-Snapshot zurückspielen.** Insbesondere die bekannten Kopien aus dem manuellen Worktree (früher Version 4) nicht erneut als Writer betreiben.

## 4. Nextcloud-Testdateien und Testordner bereinigen

### 4.1 Veralteten persönlichen Testordner entfernen (nach Nutzungskontrolle)

1. Als Eigentümer Thomas in **Nextcloud → Dateien** den persönlichen Ordner `Korbiva-Worker-Test` öffnen.
2. Inhalt und Freigaben prüfen: gehört alles ausschließlich zum Worker-Test? Benötigt kein anderer Test den Ordner? Wird er in keiner Worker-Konfiguration mehr als `mount` geführt?
3. Freigaben an Testbenutzer aufheben und **nur diesen konkret identifizierten Testordner** in den Papierkorb verschieben.
4. Kontrollieren, dass die regulären Nextcloud-Dateien anderer Projekte unverändert bleiben.

### 4.2 Aktiven Gruppenordner entfernen (nur nach vollständiger Außerbetriebnahme)

1. Sicherstellen, dass der Staging-Worker **gestoppt**, keine Clients/Tests mehr angeschlossen und benötigte Daten gesichert sind.
2. In **Nextcloud → Verwaltungseinstellungen → Gruppenordner/Team-Ordner** nach **`Korbiva-Sync-Test`** suchen und **Namen, tatsächliche Gruppenordner-ID und Freigaben** mit der Inventur vergleichen (historische ID war 3).
3. Die gruppenordnerseitige **Löschen-Funktion** gezielt **nur für diesen Gruppenordner** verwenden; ggf. Sicherheitsbestätigung prüfen. Dies entfernt die gesamte Teststruktur mit `inbox`, `state`, `receipts` und ihren ACLs. **Nicht** `occ groupfolders:delete` mit ungeprüfter/historischer ID oder serverseitige rohe Dateisystem-Löschbefehle einsetzen.
4. Prüfen, ob der Gruppenordner aus der Gruppenordner-Verwaltung und aus den Dateiansichten der beteiligten Konten verschwunden ist. Keine andere Groupfolder-ID anfassen.

**Keine separate Bereinigung von `current.json`/Receipts innerhalb eines noch aktiven Gruppenordners.** Sind nur offensichtliche ältere Testdateien überflüssig, erst den Gesamtzustand bewerten: andernfalls unbestätigte Sequenzen, Replay-Tests oder ACLs gefährden.

### 4.3 Versionen, Papierkorb, geteilte Ressourcen und Konten

- Nextcloud-Papierkorb und Dateiversionen können gelöschte Tests noch vorhalten. Nur **zuordenbare Korbiva-Testobjekte** endgültig entfernen, falls erforderlich; **keine globale Papierkorb-/Versionen-Löschung** aller Nutzer ausführen.
- Nach Ende der Tests das App-Passwort des Kontos `korbiva-worker` und ggf. ausschließlich für diese Tests erzeugte Tokens widerrufen; keine Secrets in Logs/GitHub kopieren.
- Die Gruppe `Korbvia` sowie die Konten `Test-User` und `korbiva-worker` **nur nach Abhängigkeitsprüfung** löschen oder deaktivieren. Nicht versehentlich gemeinsame Konten anderer Anwendungen entfernen.
- Bei alten Pilot-Ordnern gilt ebenso: zuerst Eigentümer/Nutzung/Sicherung prüfen, dann einzeln über das Nextcloud-Dateiinterface entfernen.

## 5. Lokale Testreste auf dem LXC (gesonderte Freigabe, nicht automatisch)

Erst wenn der Staging-Dienst endgültig abgelöst wurde und für keine weiteren Tests mehr benötigt wird, alle **konkret identifizierten** Ressourcen inventarisieren:

- `/opt/korbiva/worker/` – installierte Worker-Codekopie.
- `/etc/korbiva/worker.toml`, `worker-once.toml`, `worker-run.toml`, `nextcloud-app-password` – Konfiguration und Credentials.
- `/var/lib/korbiva/sync-v1-group-test.sqlite3`, eventuelle `-wal`/`-shm`, `*.worker-lock`; `backups/` und `restore-test/` – Datenbanken, Backups und Testartefakte.
- `/etc/systemd/system/korbiva-worker.service`, `korbiva-worker-check.service`, `korbiva-worker-once.service` – systemd-Units.
- `~/Korbiva-Worker-Test` – separater Git-Worktree; über `git worktree list` prüfen und nur über Git korrekt entfernen, **nicht** das Hauptrepository oder Codex' Branch löschen.
- `~/.config/korbiva/`, `~/.local/share/korbiva/`, `/tmp/korbiva-*.json`, `/tmp/korbiva-*.filename` – lokale Testkonfigurationen und temporäre Fixtures.

Nicht pauschal `rm -rf /var/lib/korbiva` oder ein allgemeines `find ... -delete` ausführen. Insbesondere **aktive Datenbanken/Backups/Secrets und das Git-Worktree nie blind löschen**. Erst nach Bestandskontrolle, gültigem Migrations- oder Entsorgungsentscheid und separater Benutzerfreigabe gezielte, einzeln nachvollziehbare Löschbefehle ausführen. Hinterher Units mit `systemctl daemon-reload` neu einlesen und verwaiste App-Passwörter widerrufen. Der Linux-Systemnutzer `korbiva` darf nur entfernt werden, wenn wirklich keine Dienste/Daten mehr auf ihn verweisen.

## 6. Abnahme-Checkliste und PR-Merge-Gate

- [ ] Alle für die Implementierung und Android-E2E nötigen Staging-Prüfungen abgeschlossen; Testnachweise aus GitHub weiterhin lesbar.
- [ ] Erfasst, welche Testdateien/Ordner **aufbewahrt**, **archiviert** oder **gelöscht** werden sollen; keine echten Nutzdaten betroffen.
- [ ] Kontrollierter Stopp/Umstieg des Testworkers dokumentiert; keine zwei Writer auf demselben WebDAV-Mount.
- [ ] Benötigter SQLite-Stand und ggf. Cloud-Snapshot gesichert und Wiederherstellbarkeit geprüft; keine alte DB auf neuen Snapshot losgelassen.
- [ ] Nextcloud-Gruppenordner und alte persönliche Testordner je nach abgeschlossenem Nutzungszweck gezielt bereinigt **oder mit begründeter Restlaufzeit eingeplant**; keine automatischen Massenlöschungen.
- [ ] Freigaben/ACLs und für Tests angelegte Tokens kontrolliert und nicht mehr benötigte widerrufen.
- [ ] Gegebenenfalls lokale Testreste und temporäre Dateien zur separaten Bereinigung freigegeben; Produktionsressourcen erhalten.
- [ ] Codex und Nutzer haben das Bereinigungsprotokoll und den geplanten Zeitpunkt bestätigt.
- [ ] **Nutzer hat dem Merge von PR #7 ausdrücklich zugestimmt**; PR bis dahin Draft.

**Codex-Verantwortung:** Dieses Runbook vor PR-Abnahme mit dem tatsächlichen Test- und Produktionsaufbau abgleichen, die Inventurliste aktualisieren und den Nutzer durch die konkrete Bereinigung führen. Keine Eigenmächtigkeit beim Löschen fremder Nextcloud-Daten, keine automatische Bereinigung durch GitHub Actions oder Merge-Hooks. Die Bereinigung kann nach dem Merge stattfinden, wenn sie wegen laufender E2E-Tests oder Migration noch nicht sicher möglich ist; dann muss die Restaufgabe mit einem klaren Zeitpunkt und Verantwortlichen dokumentiert sein.
