# AP15 – Übernahme der Ordner- und Rechteinrichtung aus AP13

Stand 18.11.2026. Auf ausdrücklichen Nutzerauftrag direkt bei AP15 vorgemerkt. Dies dokumentiert die während des AP13-Servertests ausgeführten Schritte und Anforderungen an das spätere Installationsskript; noch keine implementierte automatische Provisionierung.

## Beobachteter Ablauf und Ergebnis

Die Angaben stammen aus den vom Betreiber zurückgemeldeten Serverausgaben:
- Alter Dienst und S10-Worker verwendeten unterschiedliche SQLite-Datenbanken. Eine zusätzliche WebDAV-Prüfung ergab unterschiedliche tatsächliche Root-Datei-IDs. Unterschiedliche Mountnamen allein hätten diese Trennung nicht bewiesen.
- Der Worker konnte den Fachtest-Stammordner lesen, hatte dort aber weder Schreib-, Erstell-, Lösch- noch Teilrechte. WebDAV-MKCOL für catalog scheiterte mit HTTP403. Auch ein vorheriges PROPFIND404 bewies nicht, dass der Ordner physisch fehlte.
- Die administrative native Prüfung bestätigte anschließend, dass catalog und archive tatsächlich nicht existierten.
- Die Ordner wurden gezielt über die lokale Nextcloud-Verwaltung als www-data angelegt. Dabei wurde der bereits vorhandene, auf den verifizierten Teamordner beschränkte Verwaltungsadapter verwendet. Keine direkten mkdir/chmod/chown-Eingriffe in Nextclouds Datenverzeichnis.
- catalog wurde angelegt und seine ACL gespeichert. Die unmittelbar danach im gleichen PHP-Prozess ausgeführte Rechteprüfung meldete trotzdem worker-permissions-not-confirmed. Der Vorgang brach ab; archive war noch nicht angelegt. Frische occ-Prozesse bestätigten danach bereits die korrekten catalog-Rechte. Ein gecachter Prüfstand ist eine plausible Erklärung, die genaue interne Ursache wurde nicht separat bewiesen.
- Die Wiederaufnahme ergänzte ausschließlich archive. Dessen Worker-ACL wurde über den offiziellen occ-Befehl gesetzt. Danach wurden beide Ordner und der Stammordner in frischen Prozessen erneut geprüft.

## Bestätigte Zielrechte

| Bereich | Worker | Bereits berechtigte App-/Lesekonten |
| --- | --- | --- |
| Stammordner | Nur Lesen | Nur Lesen im geprüften Bestand |
| catalog | Lesen, Schreiben, Erstellen; kein Löschen/Teilen | Nur Lesen |
| archive | Lesen, Schreiben, Erstellen; kein Löschen/Teilen | Nur Lesen |
| Vorhandene state-/inbox-/receipts-Struktur | Bestehende Regeln erhalten | Bestehende Regeln erhalten |

Native Nachprüfung bestätigte die obigen Rechte für den Worker und drei vorhandene Lesekonten. Masken: Worker7 = read1 + write2 + create4; Leser1 = nur read. Daraus keinen zusätzlichen tatsächlichen Handy-GET-Nachweis ableiten. Die Anzahl drei ist eine Beobachtung dieses Testbestands und darf im Installationsskript nicht fest codiert werden.

Der laufende Worker ist nicht selbst der Rechteverwalter: Die Einrichtung verwendete lokal autorisierte Verwaltungsrechte über sudo/www-data; der Worker verarbeitet danach Dateien mit seinem eigenen beschränkten Nextcloud-Konto über WebDAV.

## Wiederverwendbare technische Bausteine

- tools/nextcloud_single_device.php: korbivaNative, verifizierter Teamordner, Mountabgleich und native APIs für Existenz, Verzeichnistyp, Ordneranlage, Scanner sowie ACL-Zugriff.
- tools/nextcloud_single_device_core.php und tools/ap12_single_device_provision.py: bestehende Prüf-/Verwaltungsbausteine. Das unveränderte AP12-Provisionierungsprogramm richtet Geräte-Inbox/Receipts ein und ist **kein fertiger catalog/archive-Installer**. Im AP13-Test wurde sein Adapter über eine auf genau diese Ordner begrenzte Ersatzaktion verwendet; das nicht ungeprüft als allgemeines Installationsprogramm übernehmen.
- Der vorhandene Adapter ist ausdrücklich auf Groupfolders22.0.6 abgestimmt; er verwendet den bekannten Nextcloud-CLI-Bootstrap. Andere Versionen/Installationspfade benötigen einen geprüften Kompatibilitätsweg statt das Versions-Gate zu entfernen.
- tools/model_lab_service_credential.py: vorhandenes Dienst-Credential im Speicher wiederverwenden, ohne Passwortausgabe oder Kopie. Für einen neuen Server bleibt die verdeckte Erfassung und geschützte Speicherung ein eigener AP15-Schritt.
- tools/nextcloud_t09.py: parse_permissions wertet die effektive occ-Ausgabe aus.

Geprüfte CLI-Syntax; Variablen stehen hier ausschließlich für zuvor verifizierte Zuordnungen:

```bash
sudo -u www-data /usr/bin/php /var/www/nextcloud/occ groupfolders:permissions "$folder_id" --user "$worker_uid" archive -- +read +write +create -delete -share

sudo -u www-data /usr/bin/php /var/www/nextcloud/occ groupfolders:permissions "$folder_id" --user "$worker_uid" archive --test
```

Ordneranlage benötigt die administrativen Nextcloud-APIs, solange das Worker-Konto am Stammordner keine Erstellrechte besitzt. Für catalog und archive gleich verfahren; keine erweiterten Stammrechte allein zum Bootstrap vergeben. Bestehende Benutzerrechte zuerst erfassen und gezielt erhalten; keine unbekannten Konten oder Gruppen pauschal freischalten.

## Anforderungen an das AP15-Installationsskript

1. **Prüfen/Planen vor Anwenden:** Ziel-Nextcloud, Teamordner-ID/Mount und vorhandene Datenbank eindeutig zuordnen. Vorhandene Dateien/Ordner/ACLs und berechtigte Konten erfassen; Vorschau und Änderungsliste ausgeben. Vorhandenen Bestand und Neuinstallation unterscheiden.
2. **Privilegien trennen:** Verwaltungszugriff nur für die einmalige Einrichtung. Worker-App-Passwort gehört nicht in die App, Kommandozeilenargumente, Git oder Logs. Der Dienst läuft anschließend ohne administrative Nextcloud-Rechte.
3. **Eng begrenzte Änderungen:** Nur die erforderlichen neuen Unterordner und dortige ACLs anlegen. Stammordner, andere ACLs, Gruppenzuordnungen und alte Dienste nicht nebenbei verändern. Vorhandene fremde Ziele nicht ungeprüft übernehmen oder überschreiben.
4. **Idempotente Wiederaufnahme:** Privates Einrichtungsjournal mit überprüfter Zielbindung, erstellten Ordner-/Cache-IDs und Fortschritt je Ordner führen. Abbruch zwischen mkdir, Cache-Scan und ACL-Schreiben berücksichtigen. Bei Wiederholung erst den Iststand lesen; fehlende Schritte ergänzen. Keine gefüllten Ordner als vermeintliches Rollback löschen und keine Geräte-/Operationssequenzen zurücksetzen.
5. **Unabhängig nachprüfen:** Verzeichnisse und veröffentlichte Dateien über WebDAV prüfen; effektive Worker-/Nutzerrechte nach ACL-Schreiben in einem neuen Nextcloud-Prozess abfragen. Nicht allein dem Ergebnis desselben Verwaltungsprozesses oder HTTP404 vertrauen. Auch unerwünschte Schreib-, Lösch- und Teilrechte prüfen. Gezielten App-Lesezugriff getrennt nachweisen.
6. **Erst dann starten:** Konsistente SQLite-Backup-API verwenden, genau einen Writer pro Datenbank gewährleisten und kompatible Apps vor Wire-v2-Veröffentlichung installieren. Standardpause eine Sekunde nach dem vollständigen Zyklus; HTTP-/Verarbeitungszeit kommt hinzu. Änderungen an bestehender Konfiguration ausdrücklich und nachvollziehbar vornehmen.
7. **Gezielte Tests:** Frische Installation, bereits korrekt eingerichteter Bestand, unbekanntes vorhandenes Ziel, fehlende Rechte, unterbrochene Anlage/ACL-Veröffentlichung, Wiederholung sowie unterstützte Nextcloud-/Groupfolders-Versionen prüfen. Keine unnötigen vollständigen Action-Läufe für Dokumentationsänderungen.

## Anschließender AP13-Teststand

Nach der Ordner-/Rechteinrichtung:
- Nur der S10-Testworker wurde beendet; der getrennte alte Dienst blieb erhalten.
- SQLite-Backup über die Backup-API und quick_check erfolgreich: Version236, 228 Journalaufträge. Keine Datenbankdatei bei aktivem WAL ungeprüft kopiert.
- Separate private v2-Konfiguration vorbereitet: drei sichtbare, bekannte Geräteordner; eine Sekunde Pause; dauerhaft allow_writes=false.
- Lesender v2-Check erfolgreich. Passwort aus vorhandenem Dienst-Credential nur im Speicher verwendet.
- Erster ausdrücklich schreibender v2-Zyklus veröffentlichte Version236 erfolgreich; applied/rejected/duplicate/gaps/cleaned jeweils0.
- Danach wurde der v2-Testworker im Vordergrund gestartet. Gemeldeter Zyklus: Version236, poll_ms1000, snapshot_published=false und alle genannten Zähler0. Dies belegt diesen erfolgreichen Lauf, keinen Autostart oder dauerhaften Betrieb.
- Die Schreibfreigabe wurde für die Testaufrufe ausschließlich im Speicher gesetzt. Für AP15 muss die endgültige Dienst-/Credential-Konfiguration ausdrücklich definiert werden; die bisherige TOML-Datei allein ist noch keine startfertige Dienstinstallation.
- App-Abruf des neuen v2-Bestands, v2-Mutationsdurchlauf, Größen-/Wiederaufnahmefall und weiterer Gerätezugriff bleiben getrennte Testpunkte. Die vorgemerkte lokale Wagenanzeige wird vor Abschluss der laufenden Tests nicht korrigiert.

Keine privaten Serveradressen, Passwörter, Benutzerkennungen, realen Teamordnernamen oder Haushaltseinträge in ein späteres Skript/Testfixture übernehmen.
