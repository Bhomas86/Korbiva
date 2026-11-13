# Korbiva – Pilot: Zwei Android-Clients via WebDAV, ein zentraler SQLite-Writer

**Stand: reiner Prototyp, keine neue Produktarchitektur beschlossen.** Es gibt noch keine Android-App, keinen dauerhaft eingerichteten Dienst und keine geprüften Live-Ergebnisse auf der privaten Nextcloud. Das Python-Skript simuliert zwei Geräte mit zwei getrennten Nextcloud-Konten und dient als Nachweis der geplanten Architektur.

## Architektur

\`\`\`text
  Konto A / Android SQLite        Konto B / Android SQLite
       |  PUT neu (If-None-Match: *)    | PUT neu (If-None-Match: *)
       v                               v
  Nextcloud Files / Korbiva-Pilot/inbox/a und /inbox/b
                   |
             WebDAV nur lesend
                   |
          ein Python-Single-Writer
           lokal auf Nextcloud-LXC
                   |
      ~/Korbiva-PilotData/pilot.sqlite3  (NICHT Nextcloud Files)
                   |
          state/current.json via WebDAV PUT + GET read-back
                   |
            beide Clients lesen
\`\`\`

**Wichtig:** Eine einzelne, zwischen Geräten synchronisierte SQLite-Datei wird *nicht* verwendet. Nur ein zentraler Dienst besitzt und schreibt die SQLite-Datei; Android und andere Nutzer sehen ausschließlich die bestätigten JSON-Snapshots.

## Einrichtung in Nextcloud

Über die Nextcloud-Dateien-Oberfläche im **obersten Dateien-Ordner von Thomas** einen neuen, ausschließlich für Tests gedachten Ordner **\`Korbiva-Pilot\`** erstellen, dort die Unterordner:

\`\`\`text
Korbiva-Pilot/
  inbox/
    a/                 (zunächst leer)
    b/                 (zunächst leer)
  state/               (zunächst leer)
\`\`\`

**Den gesamten Ordner \`Korbiva-Pilot\` an das bestehende Konto Test-User mit Bearbeitungsrechten freigeben**; der Empfänger soll die Freigabe bei Bedarf im obersten Dateien-Ordner akzeptieren. Nicht die ursprüngliche Testdatei \`korbiva-lock-probe.txt\` oder irgendeine produktive Einkaufsdatei wiederverwenden. Die Ordner sollen bei beiden Konten gleich heißen und in der jeweiligen Wurzel liegen.

Es dürfen zunächst **keine Dateien** in \`inbox/a\`, \`inbox/b\` oder \`state\` liegen. Auf dem LXC werden Python 3.11+ und die Repo-Datei \`tools/nextcloud_api_check.py\` benötigt (stdlib-only).

Der Worker nutzt für Nextcloud WebDAV das Besitzerkonto (Thomas); das zweite Konto simuliert die zweite Android-App. Es gibt keine direkte Datenbankverbindung über das Netz und keine Hintergrundinstallation.

## Installation im Nextcloud-LXC (bestehendes Repo bleibt auf seinem Branch)

\`\`\`bash
cd ~/Korbiva-Git
git fetch origin test/single-writer-webdav-pilot
git show FETCH_HEAD:tools/korbiva_sync_pilot.py > tools/korbiva_sync_pilot.py
python3 -m py_compile tools/korbiva_sync_pilot.py
\`\`\`

Keine Zugangsdaten in Befehlszeilen oder in GitHub-Dateien angeben. Beide Nextcloud-App-Passwörter werden durch \`getpass\` verdeckt abgefragt.

### Phase 1: Nur lesende Vorprüfung

\`\`\`bash
python3 tools/korbiva_sync_pilot.py check --url https://DEINE-NEXTCLOUD
\`\`\`

Die Vorprüfung fragt beide Nextcloud-Konten ab, überprüft per \`PROPFIND\`, dass alle benötigten Ordner existieren und die beiden Nutzer jeweils **dieselben Nextcloud-Datei-IDs** sehen. Anschließend liest sie nur die Anzahl vorhandener Auftragsdateien. **Kein POST, PUT, DELETE, MKCOL, LOCK, UNLOCK oder Tabellenzugriff.**

### Phase 2: Einmaliger, schreibender Pilotversuch

Nur wenn Phase 1 ohne Fehler endet und die drei Unterordner leer sind:

\`\`\`bash
python3 tools/korbiva_sync_pilot.py demo --url https://DEINE-NEXTCLOUD
\`\`\`

Erst nach der zusätzlichen Eingabe **\`JA\`** geschehen diese Änderungen ausschließlich im eigens angelegten Pilotordner bzw. in der lokalen Pilotdatenbank:

1. Beide Accounts laden **zeitgleich** eine eigene neue, eindeutig benannte JSON-Datei per WebDAV mit \`If-None-Match: *\` hoch; es wird nur **201 Created** als Beleg für eine tatsächliche Neuerstellung akzeptiert.
2. Der Worker liest beide neuen Aufträge und schreibt zwei neue Artikel (**Pilot-Milch**, **Pilot-Brot**) in einer lokalen SQLite-Datenbank. Jede Operation ist anhand von Gerätekennung **a/b**, monotoner Sequenznummer und UUID eindeutig; die SQLite-Transaktion verwendet \`BEGIN IMMEDIATE\`.
3. Es wird ein **kontrollierter Abbruch nach dem SQLite-COMMIT, vor dem JSON-Snapshot** simuliert; die Inbox-Dateien bleiben erhalten.
4. Der Worker wird erneut gestartet: beide Aufträge werden als **bereits verarbeitet** erkannt; \`state/current.json\` wird veröffentlicht und per GET bytegenau zurückgelesen.
5. Erst nach bestätigtem Snapshot werden die unverändert gebliebenen Auftragsdateien per \`DELETE\` mit \`If-Match\` (ETag) gelöscht. Falls ETag/DELETE fehlen oder fehlschlagen, **keine ungesicherte Bereinigung** – diese Dateien bleiben liegen; der Test darf als nicht vollständig gelten.
6. Beide Konten lesen denselben veröffentlichten Snapshot mit zwei Artikeln, \`version=2\`, \`ack.a=1\` und \`ack.b=1\`.
7. Dieselbe Aktion von Gerät A (gleiche UUID/Sequenz/Payload) wird ein zweites Mal hochgeladen. Der Worker erkennt sie aus dem persistenten SQLite-Journal, schreibt **keine Dublette**, bestätigt denselben Stand und räumt die Testdatei erneut gezielt auf.

Die über Nextcloud veröffentlichte Datei ist der **bestätigte Zustand**, nicht die eigentliche Datenbank. Die SQLite-Datei liegt bewusst **außerhalb** von Nextcloud im Heimatverzeichnis des LXC-Benutzers:

\`\`\`text
~/Korbiva-PilotData/pilot.sqlite3
\`\`\`

Ein Worker verarbeitet **nur einen** definierten Nextcloud-Pilotordner. Der Prozess verwendet eine lokale \`flock\`-Sperre, damit nicht zwei Worker desselben Hosts versehentlich dieselbe SQLite-Datei gleichzeitig publizieren. Für die produktive Lösung ist **genau ein Server-Worker auf einem Host** vorgesehen.

## Falls der Test abbricht

**Nicht die gesamte Nextcloud-Inbox oder die SQLite-Datenbank löschen.** Jeder Auftrag besitzt eine eindeutige Gerätekennung, Sequenznummer und UUID. Wenn nach einem bestätigten Upload der Prozess abbricht, kann der Worker den identischen Auftrag anhand des persistenten SQLite-Journals wiedererkennen. Eine bewusst freigegebene Wiederaufnahme im selben isolierten Pilotordner:

\`\`\`bash
python3 tools/korbiva_sync_pilot.py once --url https://DEINE-NEXTCLOUD
\`\`\`

Das Kommando verlangt erneut eine lokale Bestätigung **\`JA\`** und liest, verarbeitet, veröffentlicht und bereinigt nur bestätigte Pilot-Aufträge. Es darf **niemals** mit einer leeren lokalen DB eine neuere in Nextcloud bereits bestätigte Version ersetzen: Die implementierte Versionsprüfung stoppt dann.

Bei unerwartetem HTTP-Status, widersprüchlichen Payloads, geänderter Auftragsdatei, kaputtem Snapshot oder veralteter DB erfolgt ein Sicherheitsabbruch. Im Konfliktfall die spezifischen Dateien und IDs untersuchen, nichts pauschal überschreiben.

## Datenwachstum

Die **Inbox** enthält im Normalbetrieb nur noch nicht bestätigte Aufträge. Nach Veröffentlichung und bestätigter Bereinigung wird sie wieder leer. Jedes neue Ereignis führt jedoch zu einem Journal-Datensatz in der zentralen SQLite-Datenbank (Gerät, fortlaufende Sequenz, UUID, Hash, globale Version). Der Server muss diese Metadaten zur dauerhaften Dublettenvermeidung behalten oder später nach einem überprüften Retentionsprotokoll komprimieren.

Der bestätigte Snapshot enthält **keine Liste aller früheren Auftrags-UUIDs**, sondern nur die zwei kompakten bestätigten Gerätestände \`ack.a\` und \`ack.b\` sowie die aktuellen Artikel. Damit wächst die JSON-Datei mit den **aktiven Fachdatensätzen**, nicht unmittelbar mit jedem einzelnen vergangenen Upload. Später brauchen wir Regeln für Einkaufshistorie, Archiv, Snapshots und Backups.

Zu beachten: Nextcloud hat eigene Dateiversionierung und einen Papierkorb; regelmäßig angelegte/gelöschte Auftragsdateien können deshalb trotz leerer Inbox Speicher belegen. Für den späteren Betrieb brauchen wir entsprechende Retentionsregeln, ohne Nextcloud-weite Sicherheitsfunktionen pauschal auszuschalten.

## Sicherheitsgrenzen dieses Piloten

- Der Server verarbeitet nur **\`add\`**-Operationen und erzeugt zwei Probeartikel. **Kein** vollständiges Fachmodell der Einkaufs-App, keine Kategorien, kein Einkaufsabschluss, keine Android-App.
- Der geteilte Ordner hat für Test-User Schreibrechte. Der Pilot vertraut beiden Konten und prüft nicht kryptografisch, welches Konto eine Datei im Unterordner \`a\` oder \`b\` abgelegt hat. Für produktiven Betrieb sollten Inbox-Schreibrechte getrennt und der Snapshot nur serverseitig schreibbar sein.
- Ein SQLite-Journal verhindert die doppelte Übernahme eines identischen Geräteauftrags. Es löst noch keine beliebigen Konflikte bei gleichzeitigem Bearbeiten *desselben* Artikels – dafür werden fachliche Revisions-/Merging-Regeln nötig.
- Der simulierte Abbruch ist **kein echter Serverneustart**. Er prüft das Protokoll der Wiederaufnahme.
- Der Snapshot ist bei WebDAV nur eine Datei. Eine fehlgeschlagene Netzwerkantwort wird durch erneutes GET überprüft; für einen produktiven Client müssen zusätzlich lokale Offline-Warteschlange, eindeutige Reihenfolge, ACK-Verarbeitung und Retry umgesetzt werden.
- **Keine** Tests/Schreibzugriffe auf Nextcloud Tables, auf die bisherige Testdatei (fileid 1060270), Nextclouds Datenbank, andere Serverdienste oder reale Einkaufslisten.
- **Noch kein** systemd-Service oder Docker-Container. Ein Dienst wird erst eingerichtet, nachdem die beiden Live-Tests auf Nextcloud erfolgreich waren.
- Serverdaten/Passwörter gehören nicht in Git, Logdateien oder Screenshots.

## Offline-Prüfung / CI

\`\`\`bash
python3 -m unittest discover -s tools/tests -p 'test_korbiva_sync_pilot.py' -v
\`\`\`

Der CI-Workflow testet Pfadgrenzen, JSON-Schema, Sequenzlücken, konkurrierende Geräteoperationen, SQLite-Idempotenz, Abbruch nach Commit, Snapshot-Publikationsfehler, Fehler beim Löschen, ETag-Prüfungen und die Verhinderung von Überschreibungen bei veralteten SQLite-Daten – ohne reale Nextcloud-Zugriffe.

## Nächste Schritte nach Live-Pilot

Wenn beide Konten die exakt gleichen zwei Artikel sehen und die Inbox wieder leer ist:
1. Einen dauerhaft laufenden Single-Writer-Dienst als systemd-Service/Docker auf dem bestehenden LXC/Proxmox-Host bereitstellen, mit Credentials in geschütztem Dateispeicher und TLS.
2. Das komprimierte Ereignisprotokoll auf alle vereinbarten Einkaufsszenarien erweitern.
3. Eine native Android-Outbox mit geordneten Sequenznummern, lokalem SQLite und Nextcloud Login Flow v2 anbinden.
4. Gleichzeitige Änderungen an *demselben* Artikel, Ausfälle, Neustarts und Archiv-/Restore-Prozesse unabhängig testen.

**Bis dahin: Prototyp, nicht für produktive Einkaufslisten verwenden.**


## Live-Ergebnis: Zwei-Konten-Demo am 13.11.2026

**Vom Nutzer auf der eigenen Nextcloud ausgeführt – alle für diese Demo vorgesehenen Schritte erfolgreich.** Die gemeinsamen Pilotordner wurden von beiden Konten mit identischer Datei-ID gesehen; vor Beginn waren Inbox und Pilot-DB leer.

| Prüfschritt | Gemeldetes Live-Ergebnis |
|---|---|
| Zwei parallele Uploads aus Konto A und B | **PASS**, beide WebDAV-`PUT`-Neuerstellungen HTTP **201** |
| SQLite verarbeitet neu eingereichte Änderungen | **2 neu**, **0 bekannt**, **0 Lücken** |
| Kontrollierter Fehler nach SQLite-COMMIT, vor Veröffentlichung | **OK**, ausgelöst |
| Nächster Worker-Durchlauf | **0 neu**, **2 bekannt**, **0 Lücken** |
| Snapshot-Veröffentlichung | **Version 2**, **211 Byte**; durch GET verifiziert |
| Auftragsbereinigung | **2** bestätigte Dateien bereinigt |
| Beide Nextcloud-Konten lesen denselben Snapshot | **PASS**, die zwei Probeartikel enthalten |
| Derselbe Auftrag von Gerät A nochmals eingereicht | **0 neu**, **1 bekannt**, **0 Lücken** |
| Wiederholte Snapshot-Veröffentlichung und Bereinigung | **Version 2**, **211 Byte**, **1** Datei bereinigt |
| Endprüfung: Keine doppelte Übernahme | **PASS** |
| Lokale SQLite-Datei außerhalb Nextcloud Files | `~/Korbiva-PilotData/pilot.sqlite3` |

**Interpretation:** Die grundlegende Mehrbenutzer-Pipeline „zwei getrennte JSON-Aufträge → ein SQLite-Writer → bestätigter gemeinsamer JSON-Zustand“ ist auf der konkreten Nextcloud im kontrollierten Versuch erfolgreich. Die Live-Prüfung ist stärker als die Offline-Unit-Tests, beweist aber **noch nicht** produktive Ausfallsicherheit oder vollständige Android-Synchronisierung. Der Fehler wurde *im selben Python-Prozess simuliert*, nicht durch echtes Beenden oder Crash des Servers. Der Server schreibt ausschließlich in die Pilot-DB und den vorher ausdrücklich angelegten Pilotordner; die früheren Nextcloud-Tables-Daten werden nicht verändert.

**Vor Produktivsetzung weiterhin offen:**
- echter Prozessneustart, Netzwerkverlust vor/nach PUT und unklare Serverantworten;
- dauerhafter Single-Writer-Prozess (systemd), Secret-Speicherung und Monitoring;
- Operationen `update`, `check`, `undo`, `delete`, Einkaufsabschluss, Historie/Restore, Konflikte bei demselben Artikel;
- robuste gerätespezifische Queue/Sequenzen und Berechtigungstrennung (nur eigener Inbox-Schreibzugriff, Snapshot lesend);
- Backups der SQLite-Datei inkl. WAL, Wiederherstellung, Journal-Retention, Nextcloud-Dateiversionen und Papierkorb-Wachstum.

**Entscheidungsstatus:** Erfolgreicher Architektur-Pilot. Die bisher in `AGENTS.md` und `README.md` festgelegte Tables-Zielarchitektur wurde **noch nicht** überschrieben: Diese Umstellung auf einen eigenen kleinen Worker muss erst ausdrücklich als neue Projektentscheidung bestätigt werden.

