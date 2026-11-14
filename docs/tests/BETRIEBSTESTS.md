# Isolierte Live- und Betriebstests

Vorbereitete Prüfschritte T-07–14, **GPT-6.1 Sol · hoch**. Kein Test hier ist durch das Anlegen dieses Dokuments ausgeführt. Aktueller Legacy-Testbestand: v6-Lesevergleich und Kandidatenkopie bestanden; sechs Produktreferenzen/eine Einheitenreferenz unaufgelöst. Der neue Fachkern läuft dort noch nicht. Alte Texte über Draft PR #7 sind historisch; PR #7 wurde gemergt, verbleibende Arbeit liegt bei Codex.

**Echter Folgestand 14.11.2026:** [Separates Modell-1-Labor vollständig durchlaufen](../test-results/model-lab-passed-2026-11-14.json), 28 Schritte bestanden. T-07 und sequenzieller Fachteil von T-08 nachgewiesen; Legacy-Bestand unverändert. Nächster offener Teil ist echte Parallelität in T-08. Der Bericht ersetzt weder vollständige ACL-Abnahme noch Journal-/Betriebs-/Android-Prüfungen. Bestehenden Laborstand als Nachweis erhalten, keine Neueinrichtung aus den folgenden historischen Schritten ableiten.

**Aktueller Abschluss T-08:** [Parallel-Livetest ebenfalls bestanden](../test-results/parallel-lab-passed-2026-11-14.json): sieben tatsächlich überlappende ursprüngliche Uploadpaare, 14 Aufträge, Mengensumme 5, zweiter Posten 1, drei Konflikte, Kontoakteure/Archiv/Replay erfolgreich. Damit ist der oben noch offene Python-Parallelteil erledigt. Nächster offener Test T-09; UI-Entscheidung und weitere Trip-/Betriebs-/Android-Prüfungen bleiben separat, Journal direkt ungeprüft. Erfolgreiche Fach-/Paralleltests nicht ohne Anlass wiederholen.

## T-07: eindeutige Testinstanz und Fachbestand

Konkretes ausführbares Paket liegt jetzt vor: [Laborprogramm und Einrichtungsfolge](../WORKER-MODEL-LAB.md). `prepare` erzeugt einen privaten Plan für einen neuen Unterordner des bestehenden Test-Mounts, neue Geräte und eine eigene DB. `check` arbeitet lesend; `worker --enable-writes` startet ausschließlich den geplanten neuen Vordergrundworker. Die unten beschriebenen Betreiber-/ACL-Voraussetzungen bleiben bestehen.

Vor der realen Bereitstellung diese Zuordnung **privat außerhalb Git** ausfüllen und vom Betreiber bestätigen: unbenutzter separater Nextcloud-Test-Mount, neue lokale SQLite-Datei außerhalb Nextcloud Files, Kandidaten-Commit, genau ein Prozess, eigene zwei Geräte-UUIDs und deren nach OCS bestätigte Nutzer-UIDs, Inbox-/Receipt-Pfade, zuständiger Operator und Rückkehrplan. Keine der beiden bisherigen A/B-Geräte-IDs als zweite konkurrierende App-Installation wiederverwenden. Der bestehende Legacy-Worker und seine SQLite/Mount-Zuordnung bleiben erhalten.

1. Leere neue Testverzeichnisse mit erforderlichen ACLs provisionieren; keinerlei private Daten hinein kopieren. Den bestehenden Gruppenordner nicht als Ziel einer frischen unabhängigen DB verwenden.
2. Kandidatencode in eigener Installation, neue Testkonfiguration und eigener Prozess; kein produktiver Diensttausch und kein Boot-Autostart. Betriebsfreigabe bezieht sich auf genau diese Zuordnung. Ohne sie ist dieser Fall `blocked`.
3. Vor dem ersten Schreiben Ordner, beide Nutzer, Geräte-/UID-Zuordnung und Ein-Writer-Zuordnung nachweisen. Worker-Secret ausschließlich als vorhandene geschützte Datei/Credential.
4. Über v1-Aufträge die Einheit Liter (`l`, compatibility volume, Faktor 1), Testprodukt Milch und mindestens fünf Testgeschäfte mit frischen UUIDs anlegen. Keine Legacy-ID mit erfundenem Namen füllen. `catalog.activate` mit der aktuell bestätigten Fachversion senden.
5. Applied-Receipts und nichtleeren Modell-1-Snapshot mit identischer beständiger Dataset-ID für beide Konten prüfen. Produkt-/Einheiten-/Geschäftsreferenzen vollständig, keine unbekannte Lernabdeckung als vollständig markieren.

Erwartung: ausschließlich die neue Testinstanz verändert sich. Nach ersten Fachmutationen kein Code-Downgrade auf Legacy. Soll ein bestehender Bestand später übernommen werden, braucht das einen eigenen exakten Katalog-/Sicherungs-/Migrationsplan.

## T-08: positive Mutation, Delta und Revisionskonflikt

**Ausführbarer Parallelteil:** [Anleitung](../WORKER-PARALLEL-LAB.md), `python3 tools/nextcloud_parallel_lab.py test`. Er setzt den bestandenen 28-Schritt-Test voraus und verwendet eine eigene dauerhafte Wiederaufnahme im selben Labor. Erfolgsbedingung sind tatsächlich überlappende ursprüngliche Uploadintervalle für sieben Paare; Gewinner bei Revisionen nicht vorgeben. Der Client führt keine neue Änderung mit automatisch erneuerter Revision aus. Die bewusste Konfliktentscheidung in der App bleibt separater UI-Fall.

Die [28 Laborprüfschritte](../WORKER-MODEL-LAB.md) automatisieren die positive Fachfolge, Namenskonflikte mit festgehaltener Revision, gemeinsame Sitzung, Teilkäufe, Undo, Abschluss und Restore für zwei Konten. Fachmutationen erfolgen darin gezielt nacheinander; die echte Parallelprüfung der folgenden Schritte ist damit noch nicht erledigt. Kein Android-Schreibnachweis aus dem Python-Client ableiten.

1. Beide Konten legen jeweils einen eigenen künstlichen Posten an. IDs/Sequenzen/Payloads vor Upload dauerhaft speichern; HTTP 201 allein noch nicht als Anwendung werten. Erst Applied-Receipt und ausreichend neuer Snapshot bestätigen den Auftrag.
2. Ein bezifferter gemeinsamer Posten hat 2 l. A sendet Delta +1 l, B +2 l mit unterschiedlichen Operations-IDs. Beide dürfen einmal angewandt werden; danach exakt 5 l. Bytegleiche Wiederholung jedes Auftrags ändert weder Menge noch Journalzahl.
3. Beide öffnen denselben Artikel in Revision r. A benennt ihn um, B sendet anderen Namen mit r. A wird angewandt, B bekommt VERSION_CONFLICT. Entwurf von B bleibt erhalten; neue Änderung erst nach ausdrücklicher Wahl. Für Geschäftsnamen und Produkteinheiten wiederholen.
4. Gleichzeitig Start derselben Kette: eine gemeinsame Sitzung. Kaufgruppen, Teilmengen, gemeinsamer Abschluss und Restore nach den V1-Fällen ausführen. Bei fremder Quell-/Tripänderung kein partieller Commit und kein stiller neuer Guard aus dem aktuellen Snapshot.

Nachweis je Auftrag: anonymisiertes Label, lokale unveränderliche Zuordnung, Receiptstatus/-version, Vorher-/Nachher-Version, fachliches Soll. Keine echten ID-/Host-/Artikelinhalte veröffentlichen.

## T-09: Identität und Rechte

**Vollständig bestanden am 14.11.2026:** [Nutzerbericht](../test-results/t09-complete-passed-2026-11-14.json), Original `ee06cca`/Wiederaufnahme `875e244`. Alle sichtbaren Rechte, drei effektive Denials, 55 logische HTTP-Prüfungen und vier getrennte beobachtete 404-Zusatzproben erfolgreich; ursprüngliche 412 nicht gewertet. Fachstand/ACKs/echte Receipts erhalten, Inboxes leer, drei neue Nachweisdateien bleiben. Eigener Laborworker darf wieder starten. Die folgenden offenen Vorbereitungs-/Teilstandsangaben sind historisch; T-09 nicht routinemäßig wiederholen. Kein direkter Journal-/Android-/Produktivnachweis.

**Vollständiger ausführbarer Ablauf auf Nutzerauftrag:** [T-09 komplett](../WORKER-T09-COMPLETE.md), `python3 tools/nextcloud_t09.py --use-sudo --operator-sudo`. Vorher ausschließlich eigenen Labor-Vordergrundworker pausieren. Drei reine occ-ACL-Tests für verborgene Ressourcen und 55 HTTP-Proben an frischen reservierten eigenen/fremd getesteten Inbox-Dateien sowie neuen State-/Receipt-Nachweisdateien. Dies konkretisiert die folgenden manuellen Regeln: bestehende Protokolldateien bleiben unberührt, fremde Denials werden erst nach ihrem effektiven ACL-Nachweis an kontrollierten neuen Dateien getestet. Unerwartete Freigaben stoppen ohne Reparatur; drei neu erstellte State-/Receipt-Prüfdateien bleiben erhalten. Keine pauschalen ACL-Änderungen, kein alter Dienststopp. Echter Vollbericht noch offen.

**Echter Teilnachweis vom 14.11.2026:** [Lesender Audit bestanden](../test-results/acl-audit-passed-2026-11-14.json), alle sichtbaren Rechte passend, drei Konten, Bestand/Laufdateien unverändert. Historische Anlagerechte der Parentcontainer und fehlendes Create in A-Geräte-Inbox wurden vom Betreiber korrigiert und im Folgebericht bestätigt. Keine weitere pauschale Korrektur oder Wiederholung nötig. T-09 insgesamt bleibt wegen drei verborgenen B-Ressourcen und fehlenden HTTP-Negativproben offen.

**Erster ausführbarer Teil:** [Rein lesender DAV-Rechteaudit](../WORKER-ACL-AUDIT.md), `python3 tools/nextcloud_acl_audit.py --use-sudo`. Bestehendes Dienst-Credential im Speicher wiederverwenden, A/B verdeckt, alle drei OCS-Rollen und den gespeicherten Parallel-Endstand prüfen. Der Laborworker kann weiterlaufen. Verborgene Ressourcen und nicht angebotene DAV-Properties nicht als verifizierte Negativrechte werten; dieser Teil setzt `t09_complete=false` und führt keine HTTP-Schreibprobe aus.

Diese effektive Matrix auf der **neuen Testinstanz** über die Nextcloud-Administration/ACL-Testfunktion kontrollieren, nicht aus Gruppenzugehörigkeit ableiten:

| Rolle | Eigene Inbox | Fremde Inbox | State | Eigene Receipts |
| --- | --- | --- | --- | --- |
| Normaler Nutzer | read/create, kein write/delete/share | kein read/create/write/delete/share | read, kein write/create/delete/share | read, kein write/create/delete/share |
| Worker | beide read/delete, kein write/create/share | beide wie eigene | read/write/create, kein delete/share | read/create, kein write/delete/share |
| ACL-Verwalter A | tatsächliche Admin-Ausnahme dokumentieren | breiteres Leserecht ist bewusst möglich | keine normalen Client-Schreibrechte voraussetzen | tatsächliche Rechte dokumentieren |

Bei A/Thomas darf ein administratives Leserecht nicht fälschlich als normale Geräte-Isolation bestanden gewertet werden. Geräte-/UID-Zuordnung muss betreibergebunden sein; frei mitgesendeter Actor ist kein Identitätsbeweis.

Echte HTTP-Anlage/Änderungs-/Löschtests nur mit einer frischen disponierbaren Datei in der **eigenen isolierten Test-Inbox**, niemals über existierende Mutationen oder `state/current.json`/Receipts. Eine solche Datei muss vorab mit dem Testworker koordiniert sein; ein unbekannter Dateiname kann den fail-closed Worker anhalten. Denial in fremden Inboxes vorrangig über effektive ACL-Auswertung belegen. Unerwartet erlaubte Rechte sind ein Abnahmefehler; keine automatisierte Lösch-/Reparaturprobe anschließen.

## T-10: Fehler und Wiederaufnahme

Nur Testclient/Testadapter unterbrechen, keine globale Firewall oder Produktiv-Nextcloud ändern:

| Eingriff | Erwartete Beobachtung nach Resume |
| --- | --- |
| Offline vor Upload | Neue Bedienaktion gesperrt; kein unbekannter Auftrag erzeugt |
| PUT verarbeitet, Antwort verloren | Unklarer Auftrag persistent; identische ID/Seq/Bytes, 412/GET/Receipt-Abgleich; einmalige Anwendung |
| Receipt 404 oder noch alter Snapshot | Pending; kein Erfolg allein aus HTTP 201/ACK/Receipt |
| 401 | Eigene Anmeldesitzung/Fachansicht entzogen; unbekannte Outbox bleibt erhalten |
| 403 | Sichtbarer Rechtefehler, eigener Cache entzogen; keine fremden/Serverdaten gelöscht |
| 429/5xx/Netzfehler | Begrenzter Backoff, Wiederaufnahme nur im Vordergrund |
| 412 und anderer Dateiinhalt | Konflikt/Sicherheitsstopp; niemals überschreiben oder neue ID als Ersatz |
| Kleinerer Snapshot/ACK oder andere Daten bei gleicher Version | Bestätigten Stand bewahren und Integration blockieren |

Für echte Android-UI-Nachweise ist die vollständige Schreibanbindung Voraussetzung. Vorher beweisen die vorhandenen synthetischen Tests nur den lokalen Adapter-/Koordinatorpfad.

## T-11: tatsächlicher Prozessabbruch

Vier lokale SIGKILL-Grenztests existieren bereits ausführbar in der Offline-Suite. Für einen zusätzlichen echten Nextcloud-Nachweis ausschließlich den **konkret benannten isolierten Testprozess** verwenden. Vorher PID/DB/Mount und genau einen Writer bestätigen; keine `killall`-/breiten Prozessmuster einsetzen. Ohne gezielt beobachtbare Pause am jeweiligen Punkt ist der genaue Grenzfall nicht belegt.

Für jeden der Punkte vor COMMIT, nach COMMIT vor Snapshot, nach Snapshot vor Receipt und nach Receipt vor Cleanup einen frischen logisch einzelnen Testauftrag verwenden. Operator pausiert/stoppt genau diesen Prozess an dem bestätigten Punkt; danach Neustart mit derselben maßgeblichen SQLite, denselben Geräten und demselben Mount. Prüfen: Integrität, Journal/Receipt genau einmal, Cloudprojektion identisch, kein Cleanup vor bestätigter Publikation, erneuter bytegleicher Replay ohne Änderung. Zeitpunkt/Exit/Neustart und Nachweise anonymisiert dokumentieren. Der normale laufende Legacy-Dienst wird dabei nicht angefasst.

Ein Reboot/Powerloss ist ein anderer Test: nur auf eigener disponierbarer Instanz nach zusätzlicher konkreter Betreiberfreigabe. Nicht aus SIGKILL ableiten.

## T-12: Sicherung außerhalb des LXC

Mit Backup-API konsistent sichern; Zustand/Journal und SHA-256 festhalten. Auf den **vorher konkret benannten getrennten Speicher** übertragen, Hash dort prüfen, von dort in eine neue lokale Restore-Datei zurückladen. Integrität sowie exakte Projektion/Journal/Receipt-Zeilen und ACKs vergleichen. Einen neueren Cloudstand nur lesend gegen die Kopie prüfen; niemals einen älteren Restore-Writer auf den aktuellen Mount starten. Der bestehende lokale v6-Backupnachweis ist kein externer Verlustnachweis. Externe Kopien/Secrets nicht automatisch bereinigen.

## T-13: Sequenzen und kaputtes Protokoll

Auf neuer disponierbarer Testqueue A Auftrag n+2 zuerst ablegen, während B einen gültigen nächsten Auftrag erhält: A bleibt bei n, B kann bei einer reinen Sequenzlücke weiterlaufen. Dann genau den vorher dauerhaft festgelegten A-Auftrag n+1 nachliefern; anschließend beide einmal bestätigt.

Ungültiges JSON, doppelte Schlüssel, fremde Device-ID, falsches Schema/Dateiname und gleiche ID mit anderen Bytes getrennt einspielen. Erwartet ist fail-closed, keine halbe Änderung, keine stille Löschung. Der aktuelle Worker kann bei kaputtem Protokoll den gesamten Zyklus stoppen; nicht fälschlich automatische Quarantäne oder Weiterverarbeitung versprechen. Dateibereinigung erst nach Diagnose, deaktivierten Testclients und konkreter Operatorentscheidung für genau diese künstlichen Dateien. Keine defekten Dateien in den bisherigen aktiven Mount hochladen.

## T-14: Messung und Aufbewahrung

Im Leerlauf zehn Minuten protokollieren: Zyklen/GET bzw. 304, Snapshot-PUTs (Soll 0 bei unverändertem Stand), RSS/CPU und Fehler. Anschließend 1000 künstliche Mutationen in Batches von höchstens 50 je Gerät; vor nächstem Batch alle Receipts/ACKs/Cloudzustände bestätigen. Keine unbeschränkte Inbox oder Pollschleife erzeugen. Erfolg anhand exakter Endmenge/Journalzahl/Replay, Laufzeit/Last als Messwert erfassen; bisher kein erfundener Sekunden-/RAM-Sollwert.

Logs auf Credentials/Token/Authorization/privaten Host/Artikelinhalte prüfen, nur anonymisierte Befunde weitergeben. Receipts/Journal aufbewahren, Retention noch ohne Löschung testen. Betrieb/Monitoring/LXC-Bootstart sind getrennte Nachweise; kein `systemctl enable` aus einem bestandenen Test ableiten.
