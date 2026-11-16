# Isolierter Modell-1-Test auf dem LXC

**Weiterer Abschluss:** Auch der anschließende [Parallel-Livetest](test-results/parallel-lab-passed-2026-11-14.json) ist bestanden, sieben Phasen/14 Aufträge mit ursprünglicher HTTP-Überlappung, Menge 5, drei Konflikten und geprüftem Replay. Python-Fach-/Parallelteil von T-08 erledigt; nächster offener Test T-09 (effektive Rechte). Die folgenden früheren Hinweise auf einen noch ausstehenden Parallelbericht sind historisch. Bestehende Nachweise und Laborbestand erhalten, keine erfolgreiche Fachfolge wiederholen.

**AP-11, GPT-6.1 Sol · hoch; Live-Fachfolge am 14.11.2026 bestanden.** [Tatsächlicher Nutzerbericht](test-results/model-lab-passed-2026-11-14.json): alle 28 Schritte, Modell 1, beide Kontoakteure, Revisionskonflikte, gemeinsame Sitzung, Herkunft bei Teilkauf/Undo, Restore mit erhaltenem Wagen, erneuter Abschluss desselben Trips, erhaltene Archivmengen bei Umbenennung sowie angewandter/abgelehnter Replay erfolgreich. Prüfung cloud-only; das Journal wurde nicht direkt verglichen. Die zwei Konten führten die Fachoperationen gezielt nacheinander aus; echte gleichzeitige Fachmutationen und Android-E2E bleiben gesonderte Nachweise. `app_write_ready=false` bleibt korrekt, AP-11 insgesamt offen.

Der erfolgreiche Lauf muss nicht wiederholt werden. Bestehenden Plan, Datenbank und Clientdatei erhalten, keine neue Planung oder Codebindung erzeugen. Die folgenden Einrichtungs- und Fehlerabschnitte dokumentieren den Ablauf; für das bestehende abgeschlossene Labor weder `prepare` noch `use-top-level` oder den Rollencheck erneut ausführen. Der nächste offene Live-Prüfschritt ist der parallele Teil von T-08 aus [BETRIEBSTESTS](tests/BETRIEBSTESTS.md); dieser benötigt eigene dauerhaft gespeicherte Aufträge und einen dokumentierten Ausgangsstand. Alte Dienst-/Produktivdaten bleiben unberührt.

Abschließende Paketprüfung im getrennten Download-Worktree: [186 Offline-Prüfungen bestanden](test-results/model-lab-offline-2026-11-14.json), keine Fehler oder übersprungenen Fälle, keine Live-Aufrufe.

## 1. Plan erzeugen: lokal, ohne Cloud-Schreiben

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_model_lab.py prepare
```

Das Programm liest nur die bereits zugängliche Konfiguration `/etc/korbiva/worker-run.toml`, übernimmt daraus Serverbasis/Dienstlogin und erzeugt eine **private neue Testplanung** unter `~/.local/state/korbiva/model-lab/run.json` (Ordner 0700, Datei 0600). Es übernimmt kein Dienstpasswort und greift nicht auf die geschützte alte SQLite zu. Beim Vorbereiten wird noch keine neue Datenbank angelegt.

Der neue Mount ist ein Unterordner **außerhalb der bisherigen Inbox**: unter dem bisherigen Test-Syncordner ein frischer Ordner `Fachtest-<zufällige Kennung>`. Die genaue Kennung und neue Rollen-Geräte-IDs stehen in der JSON-Ausgabe. Jeder neue Plan hat eine eigene Namespace-ID; bestehende Planung wird beim Wiederholen wiederverwendet. Der alte Worker sieht unter seiner eigenen `inbox/` unverändert nur seine bisherigen Geräte.

### Bereits angelegter Fachtestordner auf oberster Ebene

Für das konkrete Nutzerlabor ist inzwischen [bestätigt](test-results/model-lab-location-2026-11-14.md), dass `Fachtest-e808fb4f6553` **neben** `Korbiva-Sync-Test` liegt. Der erste Plan erwartete ihn darunter; dadurch war die abgefragte Root-URL falsch. Der vorhandene Ordner wird weiterverwendet. Nach Laden der aktuellen Version einmalig nur den lokalen Plan auf diese tatsächliche Lage umstellen:

```bash
python3 tools/nextcloud_model_lab.py use-top-level
```

Soll-Ausgabe: `passed=true`, `layout=top-level`, `nextcloud_relative_mount=Fachtest-e808fb4f6553`, `devices_preserved=true`, `cloud_requests=0`. Es werden keine Nextcloud-Dateien angelegt/verschoben und keine IDs neu erzeugt. Die bekannte ursprüngliche Codebindung wird ausschließlich für diese kontrollierte Vorstart-Migration akzeptiert; unveränderter Worker-/Szenarienkern wird zusätzlich geprüft. Unbekannte Codebindungen oder bereits verifizierte/gestartete Labore, vorhandene DB/WAL/Lock oder eine persistierte Client-Outbox sperren die Umstellung. Keine Code-Hashwerte oder Pfade manuell in der privaten Datei ersetzen.

Danach denselben lesenden Rollen-/Ordnercheck wie unten ausführen, gegebenenfalls mit dem Credential-Helfer. Die Geräte-Unterordner und ACL-Regeln bleiben dieselben. `show`/`prepare` zeigen jetzt zusätzlich den **exakten relativen Mount** und die Lage an; für dieses bestehende Labor wird kein neuer Plan benötigt. Allgemeine neue Planungen bleiben standardmäßig verschachtelt; die konkrete Lage muss immer dem angezeigten relativen Mount entsprechen.

**Auf dem Nutzer-LXC inzwischen bestanden:** [lokale Top-Level-Umstellung](test-results/model-lab-layout-2026-11-14.json) und [lesender Rollen-/Ordnercheck](test-results/model-lab-check-2026-11-14.json). Drei unterschiedliche UIDs/exakte Geräteordner bestätigt, ACL-Review durch Betreiber. Diese erfolgreichen Schritte nicht erneut ohne Anlass ausführen. Jetzt mit Schritt 4 und 5 fortfahren; der Rollencheck allein belegt noch keine angewandten Fachmutationen oder volle Schreibisolation.

Die Ausgabe enthält weder Serveradresse noch OCS-UIDs/Passwörter. Nur diese Ausgabe zurückmelden; die private vollständige Planungsdatei mit lokaler Konfiguration nicht in Git oder Chat kopieren. Abweichende alte Konfiguration per `--source-config /bekannter/pfad.toml`, abweichender privater Laborordner per `--lab /privater/neuer/ordner`; denselben Laborordner bei allen Schritten weiterverwenden. Keine neuen Labore erzeugen, solange ein Schreibauftrag ungeklärt ist.

## 2. Genau diesen neuen Unterordner einrichten

Der Nutzer/ACL-Verwalter legt in Nextcloud **ausschließlich den vom Programm benannten neuen Fachtest-Unterordner** mit diesen leeren Unterordnern an. `A` und `B` durch die neuen IDs aus `device_roles` ersetzen; nicht die bisherigen `aaaa...`-/`bbbb...`-Geräteordner verwenden:

```text
Fachtest-<Kennung>/
  inbox/
    <neues Gerät A>/
    <neues Gerät B>/
  state/
  receipts/
    <neues Gerät A>/
    <neues Gerät B>/
```

Alle drei Nextcloud-Identitäten müssen denselben neuen relativen Mount erreichen. Erweiterte ACLs gezielt innerhalb dieses neuen Unterordners setzen; die bisherigen produktiven/Legacy-Testrechte unverändert lassen. Root-/Zwischenordner brauchen die zum Erreichen der freigegebenen Unterordner notwendigen Leserechte. Keine globale Änderung an der bestehenden Freigabegruppe:

| Ziel | Eigenes Konto | Anderes normales Konto | Dienstkonto |
| --- | --- | --- | --- |
| `inbox/<A>` | A: read/create, kein write/delete/share | B: kein Zugriff | read/delete, kein write/create/share |
| `inbox/<B>` | B: read/create, kein write/delete/share | A: kein Zugriff, soweit nicht ACL-Admin-Ausnahme | read/delete, kein write/create/share |
| `state` | A/B read, kein write/create/delete/share | wie links | read/write/create, kein delete/share |
| `receipts/<A>` | A read, kein write/create/delete/share | B kein Zugriff | read/create, kein write/delete/share |
| `receipts/<B>` | B read, kein write/create/delete/share | A nur bei dokumentierter Admin-Ausnahme | read/create, kein write/delete/share |

A/Thomas ist laut bisherigem Aufbau ACL-Verwalter; Nextcloud kann dafür breitere Leserechte erzwingen. Diese bekannte Ausnahme ausdrücklich dokumentieren, keine symmetrische normale Kontenisolation behaupten. Effektive Rechte in der Nextcloud-ACL-Prüfung kontrollieren, insbesondere geerbte Rechte. Nicht durch PUT über `current.json`, fremde Inbox oder echte Receipts probieren. `check` unten bestätigt Ordner/Identitäten lesend; `--acl-checked` ist die **bewusste Betreiberbestätigung**, dass diese effektiven Rechte zuvor geprüft wurden, kein automatischer Vollnachweis.

## 3. Identitäten und Struktur lesend prüfen

Erst nach Einrichtung/ACL-Prüfung:

```bash
python3 tools/nextcloud_model_lab.py check --acl-checked
```

App-Passwörter für A, B und das **Nextcloud-Dienstkonto** werden auf dem LXC verdeckt abgefragt, nicht gespeichert. Keine Kennwörter im Chat senden. Optional vorhandene private Dateien über `--password-file-a`, `--password-file-b`, `--worker-password-file` nutzen, sofern der ausführende Nutzer sie bereits lesen darf. Keine bestehenden Secret-Dateien zugänglich machen oder deren Rechte lockern.

Das Programm erwartet drei verschiedene OCS-UIDs, exakt die beiden neu geplanten Geräte, erreichbare State-/Receipt-Ordner und einen noch leeren neuen Bestand ohne `current.json`, alte Receipts oder DB. Die Betreiberzuordnung Gerät→OCS-UID wird im privaten Plan gespeichert und bei Wiederaufnahme geprüft. Nur diese neue Labor-Konfiguration erhält `allow_writes=true`; `/etc/korbiva/worker-run.toml` wird nicht verändert. Bei Fehler JSON mit Fehlercode/Prüfschritt zurückmelden, keine Verzeichnisse/DBs automatisch bereinigen.

### Dienstpasswort vergessen: vorhandenes Credential wiederverwenden

Der bestehende Dienst lädt sein App-Passwort laut Staging-Übergabe über `LoadCredential=nextcloud-password:...`. Der Zusatzaufruf ermittelt **nur diese Credential-Quelle genau des Dienstes `korbiva-worker.service`** über die strukturierte systemd-D-Bus-Eigenschaft und verwendet das Passwort im Speicher. Passwort wird weder angezeigt noch in eine neue Datei kopiert. Der ursprüngliche Dienst und die Rechte seiner Secret-Datei bleiben unverändert:

```bash
python3 tools/model_lab_service_credential.py check --acl-checked --use-sudo
```

Python läuft als normaler Nutzer. Nur falls er die geschützte Credential-Datei nicht lesen darf, erlaubt `--use-sudo` genau den einzelnen Lesezugriff mit `sudo /usr/bin/cat`; dessen Ausgabe wird vom Programm im Speicher abgefangen und erscheint nicht im Terminal. Bei einer sudo-Abfrage ist das **Linux-Administratorpasswort** gemeint, nicht ein Nextcloud-App-Passwort. Ohne Administratorberechtigung kann der Helfer die Dateirechte nicht umgehen. Ist die Datei bereits privat lesbar, erfolgt kein sudo-Aufruf; ohne `--use-sudo` wird ein nötiger privilegierter Zugriff mit festem Fehlercode abgelehnt.

Die App-Passwörter von A und B werden weiterhin auf dem LXC verdeckt abgefragt. Kein Passwort und keine vollständige private Planungsdatei an den Chat senden. Der Helfer unterstützt die dokumentierte unverschlüsselte LoadCredential-Quelldatei; fehlende/mehrdeutige oder nicht unterstützte Quellen werden abgewiesen. Es gibt keinen Dienstneustart, keine Passwortrotation, keinen chmod/chown und keine Installation.

Der [erste Nutzerlauf](test-results/model-lab-credential-discovery-failure-2026-11-14.json) scheiterte bei der Quellenerkennung. Der alte Helfer hatte fälschlich eine einfache Textliste von `systemctl show` erwartet. systemd beschreibt `LoadCredential` als strukturierten D-Bus-Typ `a(ss)` ([Definition](https://github.com/systemd/systemd/blob/v257/src/core/dbus-execute.c)); die allgemeine Textausgabe kann diesen Wert nicht darstellen ([Textformatierung](https://github.com/systemd/systemd/blob/v257/src/shared/bus-print-properties.c)). Der korrigierte Helfer verwendet `busctl --system --json=short get-property`, validiert exakt die Typkennung und ID-/Pfad-Paare und unterscheidet fehlende ID, mehrere Treffer und falsches Metadatenformat. Die Erkennung erfolgt vor den Passwortabfragen von A/B. Private Pfade werden dabei nicht ausgegeben.

Optional nur die neue Quellenerkennung prüfen, ohne irgendein Passwort zu lesen, abzufragen oder sudo zu verwenden:

```bash
python3 tools/model_lab_service_credential.py diagnose
```

Dieser Aufruf ist kein bestandener Login-/ACL-Test. Anschließend kann der obige normale `check`-Aufruf direkt verwendet werden; `diagnose` ist keine zusätzliche Pflichtprüfung. Die Parserkorrektur verändert keinen im Laborplan gepinnten Fachcode und benötigt keinen neuen Plan.

Der nächste [Nutzerbericht](test-results/model-lab-worker-inbox-failure-2026-11-14.json) erreicht `worker.list_devices` und scheitert dort mit SyncError. Die vorgelagerten OCS-Anmeldungen haben damit funktioniert; der aktuelle Fehler betrifft die DAV-Auflistung der Labor-Inbox. Der Bericht allein unterscheidet noch nicht fehlende Ordner, effektive Rechte oder ungültige Verzeichnisantworten. Genau dies ohne A/B-Passwortabfragen untersuchen:

```bash
python3 tools/model_lab_service_credential.py dav-diagnose --use-sudo
```

Der Helfer meldet HTTP-Status und Strukturprüfung für Laborroot, Inbox, State, Receipts und die beiden Geräte-Unterordner. Die Inbox-Liste nennt ausschließlich Anzahlen sowie Sichtbarkeit A/B, keine zurückgegebenen Namen/Pfade/Inhalte. Es werden nur OCS-GET und PROPFIND ausgeführt, keine Rechte gesetzt, keine Dateien erstellt/gelöscht und kein Laborplan verändert. 403 bedeutet fehlenden DAV-Zugriff; 404 kann sowohl fehlenden Pfad als auch verborgenen Zugriff bedeuten. Bei 207 mit Strukturfehler die tatsächlichen Ordnernamen/Dateitypen lokal gegen den bestehenden Plan vergleichen; nichts automatisch bereinigen. JSON-Ausgabe zur Auswertung zurückmelden.

Auf ausdrücklichen Wunsch des Betreibers kann der tatsächliche lokale Passwort-Dateipfad ohne Lesen des Inhalts angezeigt werden:

```bash
python3 tools/model_lab_service_credential.py credential-path
```

Nur dieser ausdrücklich gewählte Modus zeigt den privaten Quellpfad; Diagnose-/Prüfberichte bleiben ohne Pfade/Passwortwerte. Das Passwort bei gewünschter eigener Aufbewahrung lokal in einem Passwortmanager speichern und nicht in die weitergegebenen Berichte oder Git übernehmen.

Für den neuen Laborworker später denselben Helfer nutzen:

```bash
python3 tools/model_lab_service_credential.py worker --enable-writes --use-sudo
```

Der normale Clienttest in Terminal 2 braucht kein Dienstpasswort. Der vorhandene Laborplan samt Namespace, Geräte-IDs und Fachcode-Hash bleibt beim Hinzufügen dieses getrennten Helfers unverändert; `prepare` nicht erneut mit einem neuen Laborpfad ausführen.

## 4. Eigenen Laborworker im Vordergrund starten

In Terminal 1, gleiches Arbeitsverzeichnis:

```bash
python3 tools/nextcloud_model_lab.py worker --enable-writes
```

Dieser **ausdrücklich gestartete Testprozess** erzeugt seine eigene DB `~/.local/state/korbiva/model-lab/worker.sqlite3` und schreibt nur in den neu geplanten Fachtest-Mount. Er verwendet den bestehenden Worker-Kern, dessen DB-Prozesssperre und denselben v1-Vertrag. Kein zweiter Writer auf dem alten Mount, kein Zugriff auf dessen DB, kein systemd-Neustart/-Autostart, kein Deployment nach `/opt/korbiva`. Python ohne `sudo`. Dienst-App-Passwort erneut lokal verdeckt eingeben; kein Linux-Dienstkonto-Wechsel erforderlich.

Erst wenn der Worker den initialen leeren Snapshot Version 0 publiziert hat, mit Terminal 2 fortfahren. Mit Strg+C diesen eigenen Vordergrundprozess geordnet anhalten. Ein registriertes Labor mit später fehlender DB wird **nicht automatisch neu angelegt**; eine fremde schon vorhandene DB wird nicht übernommen. Persistierte Dataset-ID und Geräte-/UID-Bindung müssen erhalten bleiben. Der Worker hält die Labor-Manifestsperre; der Client liest dessen atomar gespeicherten Plan und besitzt eine getrennte eigene Auftrags-Sperre.

## 5. Die 28 Fachprüfschritte ausführen

In Terminal 2:

```bash
cd ~/Korbiva-worker-preview
python3 tools/nextcloud_model_lab.py test
```

Beide Nutzer-App-Passwörter lokal verdeckt eingeben. Der Client öffnet **keine** SQLite und sendet ausschließlich create-only v1-Aufträge an seine jeweilige neue Inbox. Pro Schritt: ursprüngliche Operation/Revisionen, ID, Sequenz und Bytes privat persistieren; Applied-/Rejected-Receipt prüfen, identische Snapshots beider Konten sowie das unabhängige fachliche Soll bestätigen. HTTP 201 allein reicht nicht.

Die Folge prüft:

1. Liter, Produkt und fünf Geschäfte anlegen; vollständiges Modell explizit aktivieren.
2. Allgemein 2 l und Geschäft 1 l erfassen; durch A +1 l und B +2 l exakt Allgemein 5 l/Geschäft 1 l erreichen.
3. Produkt/Geschäft umbenennen und jeweils eine zweite Änderung mit der **ursprünglichen** Revision ablehnen.
4. Start beider Nutzer führt zu einer gemeinsamen Sitzung; keine zweite Trip-ID.
5. Je 1 l aus Allgemein/Geschäft teilweise kaufen; offene Allgemeinmenge 4 l.
6. Gemeinsam abschließen; zweiter Abschluss mit den ursprünglichen Guards wird abgelehnt. Den ersten erfolgreichen Abschluss bytegleich wiederholen.
7. Dieselbe Sitzung wiederherstellen, Wagen bleibt gefüllt. Allgemeinanteil zurückgeben (Allgemein 5 l), dann den verbleibenden Geschäftsanteil per Gruppen-Undo zurückgeben (Geschäft 1 l).
8. Gesamte Gruppe erneut kaufen und dieselbe Sitzung abschließen: ein Trip, erster Abschlussordinal 1, wirksame Abschlussrevision 2.
9. Produkt/Geschäft nach Archivierung erneut umbenennen: historische Kaufmengen, Einheiten und Herkunft unverändert.

Ein veralteter Produktauftrag wird ebenfalls bytegleich wiederholt. Insgesamt 28 neue logische Aufträge: 25 angewandt, drei erwartete Versionskonflikte; dazu zwei Replays. Die genaue Server-Journalzahl ist lokal synthetisch geprüft, im echten Clientbericht aber ausdrücklich **nicht direkt gemessen**. Persönliche Lernabdeckung bleibt unbekannt/unvollständig. Keine echte serverseitige Presence, Android-Schreibfreigabe oder zeitgleich konkurrierende Fachmutationen aus diesem Test ableiten.

## Abbruch und Abschluss

**Aktueller Abschluss:** [Alle 28 Schritte auf dem LXC bestanden](test-results/model-lab-passed-2026-11-14.json). Die folgenden Fehlerdiagnosen sind historisch. Nächster ausführbarer Test ist das [Parallellabor](WORKER-PARALLEL-LAB.md); keine Wiederholung oder Neueinrichtung dieses abgeschlossenen Laufs.

**Erster echter Lauf teilweise ausgeführt:** [Nutzerlogs](test-results/model-lab-first-run-2026-11-14.md) zeigen Version 0 sowie zwei angewandte Aufträge bis Version 2, dann Clientfehler `read-not-confirmed`; der Worker wurde geordnet mit Strg+C beendet. Die gesamte Fachfolge ist noch nicht bestanden. Konto, Ressourcenrolle und HTTP-Status werden in der aktualisierten Clientbibliothek bei fehlgeschlagenem GET genannt; diese reine Diagnoseänderung lässt die gepinnten Worker-/Szenarien-/Labordateien und vorhandene Aufträge unverändert.

Zum Eingrenzen **vor einem weiteren Schreibversuch** den gespeicherten offenen Auftrag und beide Konten nur lesen:

```bash
python3 tools/model_lab_service_credential.py client-diagnose
```

Das fragt A/B lokal verdeckt ab, benötigt **kein** Dienstpasswort/sudo und keinen laufenden Worker. Es prüft die Snapshots, eigenen Inbox-/Receipt-Ordner sowie Receipt und Inbox-Datei des bereits gespeicherten offenen Auftrags ausschließlich als dessen Eigentümer. Ausgabe: bestätigte Schrittzahl, festes Schrittlabel, HTTP-Status, Snapshotversionen und Identitäts-/Bytegleichheit als Boolesche Werte. Keine Serverinhalte, UUIDs, Kontonamen oder privaten Pfade im Bericht, kein Upload/DELETE und keine Änderung der Client-Laufdatei. HTTP 404 für noch nicht vorhandenes Receipt/entfernte Inbox-Datei ist ein erlaubter Lesezustand, kein fachlicher Erfolg. Ein bestandener Diagnosebericht ist kein bestandener Gesamttest.

**Aktuelle Nutzerdiagnose bestanden:** [Alle acht Lesezugriffe erfolgreich](test-results/model-lab-client-access-2026-11-14.json), beide Snapshots Version 2, Produkt-Receipt vorhanden/passend, dessen Inbox-Datei entfernt. Lokal ein bestätigter Schritt und `product` noch pending; Clientdatei unverändert. Damit ist aktuell kein blockierter Lesezugriff sichtbar. Die Ursache des früheren read-not-confirmed bleibt unbekannt; keine dauerhafte Rechte-/Netzwerkheilung aus einem einzelnen erfolgreichen Abruf ableiten. Das normale `test` wertet das vorhandene Receipt gegen vollständiges Soll aus und setzt die Folge mit denselben IDs/Sequenzen fort.

**Folgebericht eingegrenzt:** [HTTP 423 beim Inbox-GET von A](test-results/model-lab-inbox-locked-2026-11-14.json). Das bedeutet WebDAV Locked; die genaue serverseitige Ursache ist damit nicht belegt. Ein konkurrierender Zugriff während Worker-Bereinigung ist ein möglicher Fall und lokal als Regression geprüft. Der Client behandelt diesen gesperrten **Lesezugriff** nun begrenzt wiederholbar: höchstens sechs identische GETs mit Wartezeiten 0,25/0,5/1/2/4 Sekunden dazwischen. 200 liefert weiterhin die unveränderten Bytes, 404 bleibt der gültige Zustand einer entfernten Inbox-Datei. Bleibt 423 bestehen, stoppt der Client mit Konto/Ressource/HTTP-Code und erhält den Auftrag für Resume.

Diese Behandlung verändert weder die gepinnten Fachdateien noch IDs, Sequenzen, Payloads oder ursprüngliche Revisionen. Sie wiederholt keinen PUT/DELETE, sendet kein UNLOCK und ändert keine serverseitigen Locks/ACLs. 401/403 werden weiterhin sofort als eigener Fehler gemeldet. Nach einem Clientfehler Laborworker in Terminal 1 geordnet anhalten, dann aktualisieren; die bisherige DB/Clientdatei beibehalten. Anschließend denselben Worker und denselben Test in zwei Terminals wieder aufnehmen. Keine erneute Planung oder Code-Rebind nötig.

Bei Netzfehler/Abbruch denselben `test`-Befehl erneut verwenden. Keine neue Planung, kein anderer Laborpfad und kein Zurücksetzen von IDs/Sequenzen. Die ursprünglichen Guards eines unklaren Vorgangs werden aus dem gespeicherten Vorherzustand rekonstruiert und geprüft; sie werden nicht durch einen neueren Remote-Stand ersetzt. Auch ein verlorenes Antwortpaket nach finalem Commit erzeugt keinen neuen logischen Abschluss. Die private Auftragsdatei liegt unter `model-lab/client/run.json`.

Bei Wiederaufnahme muss der eigene Vordergrundworker während des Clienttests laufen. Dieselbe DB wird fortgesetzt; Version 0 ist dabei nicht erneut zu erwarten, ein unveränderter Leerlauf kann ohne neue Protokollzeile bleiben. Nach der aktuellen Lesediagnose und Klärung eines tatsächlichen Zugriffsfehlers Worker in Terminal 1 starten und denselben Test in Terminal 2 fortsetzen. Zwischen Worker und Client keinen Codewechsel durchführen; die hier ergänzten Diagnosefunktionen ändern keine Codehash-pflichtige Fachdatei.

Erfolgreiches erneutes Aufrufen bestätigt den gespeicherten Endzustand ohne neue Uploads. Eine fremde Änderung des Laborbestands führt zum Stopp. Cloud-Testdaten/Receipts/Journal und lokale Labor-DB bleiben als Nachweis erhalten; keine automatische Bereinigung. Neuer Kandidatencode nach einer zwischenzeitlichen Änderung erfordert einen gezielten Planabgleich; ein Code-Hashwechsel wird gesperrt, nicht durch eine neue Planung übergangen.

Die abschließende JSON-Ausgabe zurückmelden. `app_write_ready=false` ist weiterhin korrekt: dieser Python-Fachtest ersetzt nicht die vollständige native Repository-/Outbox-/Presence-Anbindung und Zweigeräteabnahme. Vor Produktionsbetrieb/Autostart/Bereinigung gelten weiterhin die getrennten Entscheidungen aus dem Projektplan.
