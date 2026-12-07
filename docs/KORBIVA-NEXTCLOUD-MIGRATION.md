# Vom WebDAV-Worker zur nativen Korbiva-App

Stand 07.12.2026. Der Pilot wurde auf der vorhandenen Nextcloud 35.0.3
mit einem Handy und einem zweiten Konto im Terminal bestätigt.
Acht Änderungen wurden in einem Auftrag in 236 ms bestätigt. Den
sichtbaren Abgleich auf dem zweiten Handy hat der Betreiber zurückgestellt.

## Zuerst den Quellbestand ermitteln

Der verwaltete AP15-Dienst verwendet eine lokale SQLite-Datenbank. Sie enthält
alle Einkäufe und Vorgänge, darunter entfernte Einträge, Bestätigungen,
Historie, Geräteeigentümer und weitere interne Datensätze. Die über DAV
veröffentlichte aktuelle Datei ist nur eine Teilansicht. Auch eine
vollständige rekonstruierte Drahtansicht enthält nicht alle internen SQLite-
Daten, zum Beispiel die Herkunft eines entfernten Artikels. Die neue
Testliste mit acht Artikeln ist ein getrennter Datenbestand.

Im Hauptverzeichnis eines Git-Arbeitsverzeichnisses auf der Revision
dieses Pakets ausführen:

```bash
sudo /usr/bin/python3 -m tools.nextcloud_migration_inventory
```

Der Befehl liest den Datenbankpfad aus `/etc/korbiva-ap15/worker.toml`.
Falls dieser Dienst einen älteren Testbestand statt des gewünschten
Einkaufsbestands enthält, den tatsächlich vorgesehenen Datenbankpfad mit
`--database /absoluter/pfad/zur/worker.sqlite3` ausdrücklich angeben.
Der Bericht lässt den Pfad weg und enthält keine Artikel-, Konto- oder
Gerätenamen, IDs oder Zugangsdaten. Er ist zur Weitergabe geeignet.

Die Prüfung liest eine konsistente SQLite-Transaktion im Lesemodus. Sie
prüft Identität, Schemaversion, SQLite-Integrität, grundlegende Verweise
zwischen Artikeln, Einheiten, Geschäften, Einkäufen und Kaufpositionen sowie
die Geräte-Sequenzen im Auftragsjournal. Sie zählt auch Inhalte außerhalb
des veröffentlichten Snapshots und meldet unbekannte Kategorien als Anzahl.
Es gibt keine Nextcloud-Verbindung und keinen Import. Bei einem negativen
Prüfergebnis den Bericht zur Einordnung verwenden. AP15 und Pilot können
für diese Bestandsaufnahme in ihrem aktuellen Betriebszustand bleiben.

## Vom Bericht zur Übernahmeprobe

1. Den fachlich richtigen Quellbestand anhand der Mengen und seines
   Stands auswählen. Mehrere Test- und Altbestände nicht zusammenführen.
2. Ein Zielschema für Produkte, Einheiten, Geschäfte, Listenposten,
   laufende und abgeschlossene Einkäufe und Kaufpositionen vorsehen.
   IDs, Revisionen, Mengen und historische Namen erhalten. Herkunft,
   Lernhistorie und Logos gehören in die Übernahmeplanung. Laufende
   Anwesenheitsanzeigen gelten nach dem Wechsel als neu aufzubauen.
3. Die Übernahme zuerst in einem getrennten Bestand der vorhandenen
   Nextcloud proben. Quell- und Zielzahlen und ausgewählte Vorgänge wie
   Wiederherstellung und Teilkäufe vergleichen. Historische Kontobindungen
   geben im Ziel keine neuen Gruppenrechte.
4. Vor der endgültigen Umstellung ausstehende Android- und DAV-Aufträge
   separat abgleichen. Auch ein sauberer SQLite-Bericht sagt darüber
   nichts aus. Die bisherige Datenbank und bestätigte Abrufansicht als
   Rückfallstand erhalten.

Fünf lokale Tests prüfen den vollständigen Altbestand einschließlich mehr
als drei abgeschlossener Einkäufe, unbekannte Objekte, unterbrochene
Gerätesequenzen, konsistente Sicht bei einem offenen Schreibvorgang und
die Auswahl einer Quelle aus der bestehenden Konfiguration.

## Bestandsbericht des AP15-Dienstes

Der Betreiber führte die lesende Prüfung am 07.12.2026 auf dem vorhandenen
Server aus. Der AP15-Datenbestand steht bei Version 13. Er enthält je ein
Produkt, Geschäft, eine Einheit und ein Logo, zwei entfernte Einträge,
neun Historieneinträge, neun Journalaufträge und zwei Gerätebindungen.
Offene Listenposten, Einkäufe und Kaufpositionen sind in dieser Quelle leer.
Die Referenz- und Sequenzprüfungen meldeten keine Auffälligkeiten. Ausstehende
Aufträge auf Geräten oder in DAV wurden nicht geprüft. Die Quelle eignet
sich für eine kleine Probe, deckt jedoch keine Übernahme von Einkäufen ab.
