# AP15 – Dienstinstallation, Updates und Wartung

Stand20.11.2026 im gemeinsamen PR35. Native Ordner-/Geräte-ACL-Prüfungen,
Dienstreparatur, erster Zyklus, beide Autostart-Einstellungen, regulärer Neustart,
Absturz-Wiederanlauf und reguläres Update sind auf dem isolierten Testserver bestätigt.
[Detailnachweise und offene Tests](AP15-ARBEITSSTAND.md). Keine Freigabe zur Bereinigung.

## Voraussetzungen und Aufgabentrennung

Ziel ist derselbe Linux-Server wie Nextcloud, Python ab3.11, systemd ab247,
PHP-CLI und sudo mit lokalem Zugriff auf www-data. Die native Integration ist
auf die Versionspaare Nextcloud 34.0.5 mit Team Folders 22.0.6 und Nextcloud
35.0.3 mit Team Folders 23.0.2 begrenzt. Nach dem Wechsel das vorhandene
Ordnerjournal und die Geräte-ACLs im Gegentest prüfen. Die HTTPS-Adresse muss eine
reine Nextcloud-Basisadresse ohne Unterpfad sein. Worker-Benutzername und
Ordnername folgen aktuell den DAV-Pfadgrenzen:1–64 ASCII-Buchstaben, Ziffern,
Punkt, Unterstrich oder Bindestrich; keine Leerzeichen oder Punktsegmente.

Die administrative Geräteverwaltung läuft lokal als root und ruft den
Nextcloud-Adapter als www-data auf. Der eigentliche SQLite-/DAV-Worker läuft
als Linux-Systemkonto korbiva-ap15 ohne Administratorrechte. Beide erhalten
das Nextcloud-Worker-App-Passwort als systemd LoadCredential. Kein öffentlicher
Workerport, kein Administratorpasswort in der App, keine zusätzliche Nextcloud-App.
Gruppenmitgliedschaft ist die Nutzerfreigabe; die gemeinsame Ordnerzuweisung und
Geräte-ACL-Einrichtung erfolgen automatisch. [Anmeldevertrag](AP15-AUTOMATISCHE-ANMELDUNG.md).

## Installation

Werkzeug: `python3 -m tools.ap15_deploy install`. Es fragt HTTPS-Adresse,
Nextcloud-Gruppe, Worker-Benutzername, Administrator-Benutzername, gemeinsamen
Ordner und verdeckt das Worker-App-Passwort ab. Server/Versionen, bestehende
aktive Konten, Administratorrolle und tatsächliche Worker-Anmeldung werden geprüft.
Vor schreibender Einrichtung erscheint eine Zusammenfassung mit ausdrücklichem ja.
Das bereits separat nutzbare `tools.ap15_setup --preview` bleibt rein lesend.

Der Installer nimmt zusätzlich `--source <Git-Checkout>`, eine vollständige
geprüfte `--revision <40-stellige Commit-ID>` und optional `--journal-directory`
für ein passendes früheres Ordnerjournal entgegen. Er verwendet ausschließlich
Git-Archivbytes dieses Commits, keine uncommitteten Dateien oder Zugangsdaten.
Dateien und Dienstvorlagen werden außerhalb des Benutzer-Homes root-eigen
installiert. Python-Syntax und Release-Datenvertrag werden vor Aktivierung geprüft.

Das vorhandene AP15-Ordnerjournal lässt sich für den bereits angelegten Testordner
übernehmen; dabei müssen Konten, Gruppe und Ziel exakt übereinstimmen. Fremde
Ordner werden nicht adoptiert. Ein bestehender veröffentlichter Datenbestand oder
eine schon vorhandene lokale Datenbank ohne passenden Installationsstand führt
zum Abbruch: keine leere Datenbank über einen Altbestand veröffentlichen.
Die finale saubere Neuinstallation ist erst nach Test und geplanter Bereinigung
vorgesehen; eine beliebige Altdatenmigration ist kein stiller Installationsschritt.

| Pfad | Inhalt / Schutz |
| --- | --- |
| /opt/korbiva-ap15/releases/<Commit-ID>/ | Unveränderlicher root-eigener Code,0755/0644 |
| /opt/korbiva-ap15/current | Atomar gewechselter Verweis auf den installierten Code |
| /etc/korbiva-ap15/worker.toml | root:Dienstgruppe0640; Ziel, lokale DB,1s Pause |
| /etc/korbiva-ap15/nextcloud-password | root0600; Dienstzugriff ausschließlich LoadCredential |
| /etc/korbiva-ap15/install.json | root0600; Release, Pfade, Einrichtungsphase |
| /var/lib/korbiva-ap15/ | privater Workerbestand0700; SQLite, Wartungsstatus, begrenzte Fehlerhistorie |
| /var/lib/korbiva-ap15-admin/provision/ | root0700; gebundene Ordner-/Gerätejournale0600 |
| /var/lib/korbiva-ap15-registry/devices.json | root:Dienstgruppe0640; geprüfte Zuordnung und Aktualität |

Dienstnamen: **korbiva-ap15-enrollment.service** und
**korbiva-ap15-worker.service**. Sie kollidieren absichtlich nicht mit älteren
Testdiensten. Autostart wird eingerichtet; Fehler führen zu einem Neustart nach
zehn Sekunden. Nach fünf schnellen Fehlstarts in fünf Minuten greift systemds
Startbegrenzung; Ursache beheben und mit resume beziehungsweise reset-failed
fortsetzen. SQLite-Writerlock bleibt zusätzlich bestehen.

Erst wenn die Geräteverwaltung eine Registry geschrieben hat, wird der Worker
angefordert. Erfolg meldet das Skript erst nach beiden aktiven Diensten und einem
neuen vollständigen Workerzyklus der erwarteten Version. Abbruch nach dem
Vorbereitungsmanifest kann mit `resume` und derselben Revision fortgesetzt werden;
vorherige Ordner-Teilschritte verwenden dasselbe private Journal. Kein Löschen von
Testbeständen, keine automatische Umstellung alter Dienste.

## Reparatur einer vorbereiteten Installation

Für einen Abbruch vor der ersten erfolgreichen Dienstaktivierung gibt es
`python3 -m tools.ap15_deploy repair --source <Checkout> --revision <Commit-ID>`
mit sudo. Es übernimmt korrigierten Code in dieselbe vorbereitete Installation.
Ordner, Konten, Datenpfade und Credentials müssen unverändert bleiben; die alten
Dienstdateien müssen exakt zur gespeicherten Vorlage passen. Eine aktive Installation
verwendet stattdessen update. Ein privates Reparaturjournal ermöglicht Fortsetzung
mit derselben Zielrevision nach erneutem Abbruch, auch bei bereits teilweise
gewechselten Dienstdateien. Die Datenbank wird weder initial zurückgesetzt noch kopiert.

**Nachtest20.11.2026:** Im ersten realen Dienststart blockiert Nextclouds
Konfigurations-Schreibbarkeitsprüfung die Abschottung ProtectSystem=strict.
Nextcloud beendet dabei CLI mit Text und Rückgabecode0; der Adapter sah deshalb
invalid-native-response. Der Betreiber hat die Ursache durch getrennte Host- und
Dienst-Lesetests bestätigt. Korrektur: nur der jeweilige www-data-PHP-Prozess erhält
eine private temporäre Konfigurationsansicht über NEXTCLOUD_CONFIG_DIR. Diese
inkludiert originale config.php und natürlich sortierte Zusatzkonfigurationen an
ihren tatsächlichen Orten, mit config_is_read_only=true nur in dieser Prozesssicht.
Die Ansicht enthält Dateipfade und das Flag, keine kopierten Kennwort-/Konfigurationswerte.
Verzeichnis0700, Datei0400; Aufräumen bei Prozessende. Globale Nextcloud-Konfiguration,
ProtectSystem und die bestehenden Versions-/Konto-/ACL-Prüfungen bleiben erhalten;
Nextclouds eigene Upgrade-Sperre wird nicht abgeschaltet.

Grundlage sind die gebundenen öffentlichen NC34.0.5-Implementierungen
[checkConfig](https://github.com/nextcloud/server/blob/v34.0.5/lib/base.php) und
[Config::readData](https://github.com/nextcloud/server/blob/v34.0.5/lib/private/Config.php).
Root-Verwaltungsaufrufe wechseln mit runuser auf www-data, damit sudo nicht mehr
bei jedem Poll den gesamten PHP-Quelltext ins Dienstjournal schreibt. Ohne root
bleibt sudo als Bedienpfad erhalten. Fehler werden weiterhin ohne rohe Ausgabe
protokolliert, jetzt mit begrenztem Prüfcode und Datum.
Die Korrektur ist lokal geprüft und durch erfolgreiche reale Reparatur mit neuem
vollständigem Workerzyklus bestätigt. Weitere reale Neustart-/Update-Nachweise und
offene App-Fälle stehen im Arbeitsstand.

## Kontrolliertes Update

`python3 -m tools.ap15_deploy update --source <Checkout> --revision <Commit-ID>`
läuft ebenfalls mit sudo und zeigt alte/neue Version vor der Bestätigung.
Keine automatische Aktualisierung im Hintergrund, kein unkontrolliertes git pull
im laufenden Dienst. Ein veränderter bestehender Dienst wird nicht überschrieben.

Das Skript prüft denselben Speicher-/Wire-Vertrag, bereitet den Release vor,
schreibt ein geschütztes Updatejournal und stoppt nur die beiden AP15-Dienste.
Dann werden Dienstcode und Verweis gewechselt, Dienste neu gestartet und ein
neuer Zyklus bestätigt. Erst danach wird die neue Revision als aktiv gespeichert.
SQLite, Zugangsdaten, Konfiguration, Registrierungsjournal und Historie bleiben
erhalten. Es werden weder DB-Dateien kopiert noch ältere Daten zurückgespielt.

Bei Fehler wird der vorherige kompatible Code wieder gestartet und dessen
Bereitschaft geprüft. Bei Stromausfall bleibt das Updatejournal erhalten; resume
klärt den Wechsel durch Wiederaufnahme des vorherigen Codes. Schlägt auch diese
Prüfung fehl, bleibt das Journal für die Fehlersuche erhalten. Ein geänderter
Datenvertrag benötigt eine eigene Migration und erlaubt keinen blinden Coderollback.
Keine eigenen periodischen Sicherungen: vereinbartes wöchentliches LXC-Backup
bleibt Betreiberaufgabe. Neue Androidversionen werden weiter als signierte APK installiert.

## Wartung

Jeder Fehler des überwachten Workers wird mit UTC-Datum, Version, Fehlerklasse
und bereinigter Dateiname/Zeile im privaten Status festgehalten. Die letzte
Fehlermeldung überlebt Neustart und erfolgreiche Zyklen. Zusätzlich wird eine
begrenzte private JSONL-Fehlerhistorie mit einer vorherigen Loggeneration aufbewahrt
(je ungefähr256KiB); journald enthält ergänzende Dienstmeldungen samt Zeitstempel.
Keine Passwörter, URLs, rohen Antworten oder fachlichen Nutzdaten in diesen Logs.

Alle berechtigten App-Nutzer können im Profil unter **Wartung → Workerstatus
abrufen** den lesenden `state/maintenance.json`-Status laden. Ein heartbeat wird
höchstens einmal pro Minute veröffentlicht; Ende/Fehler werden zusätzlich versucht.
Fällt Nextcloud aus, bleibt der lokale Status erhalten. Sichtbar sind letzte Meldung,
letzter vollständiger Durchlauf, Worker-/Datenversion und verständlich zugeordneter
letzter Fehler mit Datum. Mehr als zwei Minuten alte Meldungen werden als veraltet
gekennzeichnet. Eine erfolgreiche HTTP-Abfrage allein behauptet keinen lebenden
Worker; Wartungsstatus erteilt niemals fachliche Schreibfreigabe.

### Verhalten bei einem Nextcloud-Update

Vorübergehende WebDAV-Ausfälle beim Start und fehlende oder abgelaufene
Gerätefreigaben lassen den verwalteten Worker im selben Prozess warten. Die
Wartezeit steigt von fünf auf höchstens 60 Sekunden. Nach einem erfolgreichen
Zyklus gilt wieder die normale Zykluspause. Ungültige Geräteregistry,
Identitätskonflikte und dauerhafte DAV-Fehler behandeln die Dienste weiterhin als
Fehler. Bei einem neuen Prüfgrund stehen Zeitpunkt und Fehlerklasse im Journal.
Bei geändertem Nextcloud- oder Team-Folders-Stand gelten die
Kompatibilitätsprüfungen der nativen Verwaltung. Mit `occ status` zuerst
Wartungsmodus und `needsDbUpgrade` prüfen. Bei einer tatsächlich neu installierten
Version die native Ordner- und Geräteprüfung für dieses Versionspaar vor einer
Anpassung der Freigabe bestätigen.

Im Normalbetrieb bleibt die Worker-Zykluspause bei einer Sekunde. Eingänge und
aktive Freigaben werden weiterhin pro Zyklus geprüft. Zusätzliche DAV-Prüfungen
der Geräteordner erfolgen beim Start, bei neu aktiven Geräten und danach einmal
pro Minute. Die SQLite-Projektion wird bei unveränderten Daten wiederverwendet.
Der lokale Wartungsstatus wird ab dem ersten erfolgreichen Zyklus etwa einmal
pro Minute gespeichert, zusätzlich bei Fehlern und beim Beenden. Die
Geräteanmeldung prüft Gruppenmitgliedschaft und Privatheit der Anfragen weiterhin
alle fünf Sekunden. Für bereits bestätigte Anfragen wiederholt sie aufwendige
ACL-Prüfung, Statusschreiben und Snapshotabruf höchstens einmal pro Minute.
Entzug und Wiederaufnahme werden bei der nächsten erfolgreichen Prüfung
verarbeitet. Bei Fehlern wartet die Geräteanmeldung bis zu 60 Sekunden zwischen
den Versuchen.

Für den Lastvergleich bei geöffneten bzw. geschlossenen Apps jeweils
`systemctl show korbiva-ap15-worker.service korbiva-ap15-enrollment.service -p Id -p CPUUsageNSec -p ActiveEnterTimestamp -p NRestarts`
zweimal im Abstand von 60 Sekunden ausführen. Die Differenz von `CPUUsageNSec`
zeigt die verbrauchte CPU-Zeit im Messfenster, sofern die Dienste darin nicht neu
gestartet wurden. Die durch WebDAV ausgelöste Arbeit des Nextcloud-Webdienstes
separat messen.

## Vorbereitetes Testpaket, noch nicht als bestanden ausgeben

1. Isolierte vollständige Installation und Wiederaufnahme; keine Änderung am alten Dienst.
2. Neue Geräteanmeldung mit vier tatsächlichen Statusschritten; App-Neustart während Anmeldung.
3. Zweites Konto/eigener Eingang, fehlender Fremdzugriff; Gruppenentzug ohne Historienverlust.
4. Dienst-/Serverneustart, absichtlicher begrenzter Workerfehler, Datum/Grund und Wartungsabruf.
5. Kontrolliertes Update einschließlich Fehlerpfad; Daten und unklare Aufträge bleiben erhalten.
6. Beta13-Gerätenachtest: Offline-Logo, Apfel/Äpfel/Aepfel sowie schnelle geordnete Einkaufsfolge.

Danach erst AP15-Abnahme, konkrete GitHub-/Server-Bestandsliste, besprochene
Bereinigung und finale Neuinstallation. Einheiten-Bestandsproblem bleibt ausdrücklich
zurückgestellt; einzelne Vorschläge per Wischgeste bleiben eine separate spätere Idee.
