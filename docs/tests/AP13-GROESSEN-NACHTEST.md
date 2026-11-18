# AP13 – realer Größen-/Wiederaufnahmenachtest

Der Betreiber hat den vorhandenen Fachtestbestand ausdrücklich für künstliche
Massendaten freigegeben und auf eine weitere Sicherung verzichtet. Kein Löschen
oder Zurücksetzen. Bisherige Gerätefälle sind laut Betreiber erfolgreich:
Listenänderungen, Einkaufen, Restore derselben Sitzung, Details nach App-Neustart,
ältere Einkäufe nach weiteren Abschlüssen, Worker-Neustart und genau einmalige
Bestätigung eines während der Worker-Pause eingestellten Auftrags nach App-Neustart.
Diese Rückmeldungen ersetzen keinen gemessenen HTTP-/Zweibenutzer-ACL-Nachweis.

Gemeldeter Ausgangsstand: Version 280, vollständiger v1-Projektionsumfang 213099
Bytes, v2-current 7146 Bytes, Katalog 3002, Novemberarchiv 209060, Index 803;
sieben Sitzungen. Messung lesend, keine Cloudschreibzugriffe.

## Werkzeug und Grenzen

`tools/ap13_size_seed.py` verwendet unveränderte `engine.process`-Fachlogik und
Journaltransaktionen unter demselben WriterLock wie der Worker. Es benötigt eine
bestehende Testkonfiguration, den ausdrücklich angegebenen erwarteten Mount und
für lokale DB-Schreibzugriffe `--enable-writes`. App und AP13-Worker vorher beenden;
den anderen, getrennten Dienst nicht verändern. Keine Nextcloud-Zugänge, keine
Cloudzugriffe und keine Änderungen an Ordnern/ACLs oder Gerätefreischaltungen.

Ein eigener synthetischer Akteur verändert keine Handysequenzen und bekommt
keine DAV-Gerätefreigabe. Eigene markierte Stammdaten und abgeschlossene Einkäufe
werden ergänzt; vorhandene offene allgemeine Posten werden nicht eingekauft.
Der Test verändert den Verlauf und die globale Reihenfolge abgeschlossener
Einkäufe; ältere Restore-Möglichkeiten können dadurch regulär entfallen.
Synthetische Historie ist kein Nachweis echter Lernqualität.

Zunächst wird die DB ausschließlich lesend in eine flüchtige RAM-Datenbank
übernommen. Dort werden die Zusatzdaten erzeugt und alle v2-Größen geprüft.
Ohne Schreibflag wird nur diese Vorschau ausgeführt. Keine Sicherungsdatei.
Mit Schreibflag folgen dieselben Fachaktionen gegen die echte lokale Test-DB;
Purchase-UUIDs/Revisionsguards werden dabei aus den echten Commit-Ergebnissen
ermittelt. Jeder Auftrag ist einzeln dauerhaft, ein Abbruch setzt nichts zurück.
Erneuter Aufruf setzt einen begonnenen synthetischen Einkauf fort und vergrößert
einen bereits fertigen Bestand nicht erneut. Maximal 600 Schleifendurchläufe.

Ziel sind mindestens 1280 KiB vollständige Projektion, mindestens vier künstliche
Abschlüsse, current höchstens 1 MiB und jede Einzelressource höchstens 4 MiB.
Alle Zeitstempel stammen aus dem unveränderten Worker; es werden keine künstlichen
Monatsdaten zurückdatiert. Der Test beweist daher keinen Monatswechsel.

## Ablauf auf dem freigegebenen Testserver

1. App schließen, nur AP13-Testworker stoppen.
2. Geprüftes Werkzeug in einem separaten Git-Worktree bereitstellen; vorhandene
   laufende/gebundene Checkouts nicht verändern.
3. Generator mit vorhandener privater AP13-Konfiguration und exakt erwartetem
   Testmount aufrufen. Abschlussbericht auf `mode=applied`, `after.full_bytes`
   über 1 MiB und begrenzte Dateien prüfen. Die DB ist dann geändert, die Cloud
   noch nicht; `cloud_writes=0` bedeutet keine erfolgreiche DAV-Veröffentlichung.
4. Normalen AP13-Worker mit bisherigem Credential-Wrapper und einer Sekunde Pause
   starten. Snapshotpublikation abwarten. Keinen v1-Laborworker verwenden.
5. Beta10 öffnen, Synchronisation, alte und künstliche Einkaufsdetails mit Menge3
   prüfen; App neu öffnen. Eine normale Listenänderung muss bestätigt werden.
6. AP13-Worker neu starten, weitere normale Änderung bestätigen lassen.
7. Dateien mit Worker-DAV lesen und Bytes/SHA-256 mit den Referenzen vergleichen;
   aktueller Stand klein, mindestens eine reale Archivdatei über 1 MiB. Native
   DB-Projektion allein belegt diese Cloudbytes nicht.

Dieser Ablauf prüft v2-Publikation und App-Abruf nach synthetischer Vorbereitung.
Er ist kein massenhafter Handy-Upload-/Receipt-/Bereinigungsbenchmark. Das alte
Speedlabor bleibt v1 und verwendet einen separaten Laborbestand.

## Lokale Werkzeugprüfung

`python3 -m unittest tools.tests.test_ap13_size_seed -v` prüft Vorschau ohne
DB-Änderung, unveränderte bestehende Sequenzen/Journalzeilen/offene Posten,
Größenüberschreitung mit begrenzter v2-Projektion, Wiederholungsneutralität,
Fortsetzung nach Kauf-Commit, Mountprüfung und WriterLock. Zusätzlich wird die
unveränderte v2-Veröffentlichung über einen künstlichen DAV-Transport samt
größerem Archiv und Leerlauf nach Adapter-Neustart geprüft. Kein Actions-/APK-Lauf.

Realer Massennachtest noch offen. Die vorgemerkten AP14-UI-Korrekturen bleiben
bis zum Abschluss der Tests zurückgestellt.
