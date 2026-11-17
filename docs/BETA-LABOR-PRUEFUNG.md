# Gebündelte lesende Laborprüfung

Auftrag 17.11.2026: Rechte, Veröffentlichung und HTTP-423-Sperren gemeinsam untersuchen. Nutzer meldet Beta8 auf Android12, Laborbereitstellung erfolgreich und wiederholte Messabbrüche. Vorgelegte Zugriffszähler: 16 Inbox-Dateien angelegt, 16 Receipts veröffentlicht, 16 Eingänge bereinigt; zweimal GET-Receipt und einmal GET-Snapshot mit 423. Keine eindeutige Zuordnung einzelner App-Fehler zu diesen Anfragen oder Nachweis ihrer Sperrdauer. SMTP 535 beim POST ist separat und kein DAV-Status.

## Ausführung

`tools/beta_speed_audit.py --use-sudo` liest den vorhandenen privaten Laborplan, verwendet das bestehende Worker-Credential im Speicher und erzeugt genau einen bereinigten JSON-Bericht auf stdout. Kein Passwort/Token eingeben oder senden. Kein `--enable-writes`, keine neue APK nötig. Der ursprüngliche S10-Prüfer für Gruppenordner ist für dieses separate persönliche Labor **nicht** geeignet.

Eine zusätzliche Arbeitskopie in einem weiteren Terminal verhindert Änderungen am Checkout des laufenden Laborworkers. Nach Bereitstellung des Prüfbranches einmalig:

```bash
cd ~/Korbiva-s10-setup &&
git fetch origin feature/beta-lab-audit &&
git worktree add --detach ../Korbiva-labor-audit FETCH_HEAD &&
cd ../Korbiva-labor-audit &&
sudo -v &&
python3 tools/beta_speed_audit.py --use-sudo
```

Bei bereits vorhandener Prüf-Arbeitskopie nicht nochmals `worktree add` ausführen. Deren Stand zunächst zuordnen. Für Wiederholungen desselben Prüfcodes genügt `cd ~/Korbiva-labor-audit && sudo -v && python3 tools/beta_speed_audit.py --use-sudo`.

Standardplan: `~/.local/state/korbiva/beta-speed-lab`; abweichend `--directory PFAD`. Nicht die gesamte Prüfung als root starten: die private Planbindung erwartet den bisherigen Betreiberbenutzer. `--use-sudo` hebt ausschließlich die nativen Metadaten-/Cache- und begrenzten Protokolllesezugriffe an. Bestehenden Worker weder zusätzlich starten noch zurücksetzen. Während des Audits keine neuen Messläufe starten; ein bereits laufender Worker darf offene Aufträge verarbeiten.

## Ein Bericht, getrennte Nachweisarten

| Prüfung | Was der Code tatsächlich kontrolliert |
| --- | --- |
| Laborbindung | Privater vorhandener Plan, ursprüngliche Quellenbindung, separate vorhandene Datenbank, Quick-Check, Sequenzkontinuität, Marker/Manifest/Dataset und zwei Gerätebesitzer. Fremder Cloud-Marker beendet weitere Traversierung. |
| Native Freigaberechte | Als administrativer Nextcloud-Prozess: genau eine persönliche Freigabe mit 15, exakter Empfängermount; acht Verzeichnisse in Eigentümer- und Empfängersicht mit identischen Datei-IDs, korrektem Eigentümer und vorgesehenen Rechten ohne Weiterfreigabe. Zusätzlich Snapshot, Manifest, Besitzmarker und vorhandene Steuer-/Ergebnisdateien. |
| Worker-DAV | Acht Verzeichnisse mit PROPFIND Depth0, State und letzte drei Journal-Receipts pro Gerät mit GET. Recht auf Schreiben wird dabei nicht durch Schreibversuche getestet. |
| Konsistenz | Ein SQLite-Lesesnapshot per `mode=ro`, `query_only` und Transaktion; zweiter Vergleich erkennt zwischenzeitliche Workerfortschritte. Abweichender Cloud-Stand bei laufender Publikation ist zunächst uneindeutig. Ein tatsächlich abweichendes veröffentlichtes Receipt zur unveränderlichen Journalzeile ist ein Fehler. |
| Steuerung/Prozess | Vorhandene Steuerdatei auf Schema/Labor prüfen; Ergebnisdatei darf vor abgeschlossener Messung fehlen oder zu einem älteren Lauf gehören. Prozesszählung für denselben Betreiber und dieselbe Laborkonfiguration; Prozessanwesenheit allein beweist keine Bereitschaft. |
| Sperren | Native Konfiguration von Filelocking und Redis-Locking, tatsächlicher Backendtyp und lesender Cache-GET; begrenzte GET-/PROPFIND-Versuche bei 423 protokollieren HTTP-Code und Dauer. Höchstens drei Versuche, Wartezeiten 0,5/1 s, keine Wiederholung von 403. Zusätzlich maximal acht aktuelle Apache-/Nginx-Logs zu je 4 MiB auf exakt diesen Laborpfad auswerten. Keine Ausgabe ursprünglicher Logzeilen, URLs, IPs, Konten oder Payloads. |

`tools/beta_speed_audit_native.php` wird wie der bewährte NC34-Prüfer mit geprüftem `occ`-Entry-Point über `php -r` gestartet; keine Leserechte für das private Betreiber-Home an www-data erteilen. Das native Dateisystem darf intern Metadaten-/Mountcaches aktualisieren. Es werden keine Dateien/Freigaben/ACLs geändert; keine SQL-Fachdatenbank wird mit der mutierenden Worker-Verbindungsfunktion geöffnet. Der Cache-Check verwendet GET, kein SET/DEL/Lock.

## Ergebnisinterpretation und Grenzen

Jeder Block erhält `passed`, `failed`, `inconclusive` oder `not_verified`. Der Gesamtstatus ist absichtlich `partial`, solange beispielsweise die tatsächliche Handyidentität oder die App-Wiederaufnahme nicht nachgewiesen ist. Exitcode 0 bedeutet keinen endgültig fehlgeschlagenen Block; er bedeutet bei `partial` **keine vollständige Freigabe**. Exitcode 2 bedeutet Fehler. Eine fehlende Steuer-/Statistikdatei vor dem ersten abgeschlossenen Profil, fehlende Logleserechte oder ausstehende Veröffentlichung werden nicht als sicherer ACL-Fehler ausgegeben.

Native Empfängerrechte sind **kein HTTP-Test mit dem Handytoken**. Worker-DAV, gemischte Zugriffsprotokolle und native Metadaten werden getrennt ausgewiesen. Keine Anmeldung als Handybenutzer, kein Lesen/Exportieren seines App-Passworts. Beide virtuellen Installationen gehören weiterhin demselben Konto; keine Zweibenutzer-Produktionsabnahme. Die großzügige persönliche Testfreigabe mit 15 darf nicht als produktives Rollenmodell übernommen werden. Der normale Gruppenordnerbestand bleibt unberührt.

Noch offen: tatsächliche Handy-DAV-Prüfung und interne App-Fälle für kurzzeitige/dauerhafte423 bei Snapshot/Receipt, begrenzte Wartezeiten, unveränderte Operationsbytes/-IDs/Sequenzen, Prozessneustart/Abbruch und aussagekräftige HTTP-Diagnose. Dieser Auftrag erstellt den Server-Prüfcode; er ändert die Beta-App noch nicht und erklärt den gemeldeten Abbruch nicht für behoben. Die Ursache der serverseitigen Sperren wird nicht allein aus einem erfolgreichen Redis-GET abgeleitet. Sperren/Receipts/Outbox werden niemals gelöscht.

## Interne App-Charakterisierung

`SpeedLabHttpAuditTest` spielt HTTP 423 beim Snapshot und Receipt sowie 403 beim Receipt gegen den tatsächlichen SQLite-Testworker und die reguläre Android-Queue-/Transportlogik ein. Er prüft den aktuellen Beta8-Abbruch und danach die explizite Wiederaufnahme mit erhaltenen Zählern und unveränderten Nutzdaten unter demselben DAV-Pfad. Diese Charakterisierung ist kein Nachweis einer bereits korrigierten automatischen Wiederholung. Permanente Sperren, automatische Retry-Grenzen/Abbruch und echte Prozessneustarts benötigen bei der folgenden App-Korrektur zusätzliche Regressionen.

## Lokaler Nachweis

128 JVM-App-Tests, darunter drei neue Fehler-/Wiederaufnahmefälle, 126 Worker- und 306 Werkzeugtests (acht optionale Auslassungen) erfolgreich. Die 15 neuen Python-Fälle prüfen unter anderem Nichtveränderung der DB, Ablehnung fremder Endpunkte/Empfänger vor Credentialzugriff, Fremdmanifest-Stopp, parallelen Workerfortschritt, begrenzte 423-Proben, Receipt-Abweichungen und bereinigte Logausgabe. Alle 21 Dateien der bestehenden Aktivierungsbindung sind bytegleich. PHP ist lokal nicht installiert; die Syntaxprüfung ist im GitHub-Workerjob erfolgreich. Nextcloud-API-Laufzeit und echte Empfängerrechte können erst auf dem Betreiber-Server geprüft werden. Keine tatsächliche Serverausführung oder vollständige Handyabnahme aus den synthetischen Tests ableiten.

[PR #29](https://github.com/Bhomas86/Korbiva/pull/29), geprüfter Code `929aa0b`: [Androidlauf 44086556844](https://github.com/Bhomas86/Korbiva/actions/runs/44086556844) erfolgreich mit 203 Tests/Lint, tatsächlicher Java11-Regression und kompiliertem Modulausschluss. [Workerlauf 44086556655](https://github.com/Bhomas86/Korbiva/actions/runs/44086556655) mit PHP-Syntax sowie 126/306 Tests (acht optionale Auslassungen) erfolgreich; [Vertrag](https://github.com/Bhomas86/Korbiva/actions/runs/44086556684) grün. [Strukturierter Nachweis](test-results/beta-lab-audit-code-2026-11-17.json). Nach dem geprüften Code nur Nachweisdokumente ergänzt. Echte Serverausführung weiterhin offen.

## Fortsetzung: Beta9-Sperrbehandlung

Die ursprüngliche Charakterisierung von Beta8 und das Server-Prüfcodepaket bleiben durch Code929aa0b belegt. Der anschließend ausdrücklich beauftragte App-Fix und die erweiterte Auswertung werden im selben PR #29 gesammelt: [Beta9-Umfang](releases/AP12-BETA9.md). Die aktuellen App-Fälle erwarten bei kurzzeitigen423 eine automatische Wiederholung und bei dauerhaften Sperren einen begrenzten, auswertbaren Abbruch. Der Serverprüfer kann den tatsächlich installierten App-Retryzustand weiterhin nicht beobachten und behauptet deshalb unabhängig von der App-Version keinen solchen Nachweis.
