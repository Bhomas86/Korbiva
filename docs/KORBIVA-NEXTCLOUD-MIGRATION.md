# Vom WebDAV-Worker zur nativen Korbiva-App

Stand 07.12.2026. Der Pilot wurde auf der vorhandenen Nextcloud 35.0.3
mit einem Handy und einem zweiten Konto im Terminal bestätigt.
Acht Änderungen wurden in einem Auftrag in 236 ms bestätigt. Den
sichtbaren Abgleich auf dem zweiten Handy hat der Betreiber zurückgestellt.

## Erster Produktivstart

Der Betreiber hat am 11.12.2026 bestätigt, dass die bisherigen Bestände
ausschließlich Testumgebungen waren. Der erste Produktivstart verwendet
einen frisch angelegten nativen Bestand. Testlisten, Einkäufe, Historie,
Gerätebindungen und offene Testaufträge werden nicht übernommen.

Für den Produktivstart sind der leere Anfangsbestand, die aktuellen
Kontofreigaben sowie Schreiben und Synchronisierung über die normalen
App-Ansichten zu prüfen. Die folgenden Importproben bleiben als Nachweise
für die Datenabbildung dokumentiert.

### Erster Ablauf mit leerer allgemeiner Liste

Für diese Prüfung auf der bestehenden Nextcloud die bisherige native
Testgruppe verwenden. Der Test bestätigt den Ablauf für den späteren
Produktivstart. Sein Artikel zählt zum Testbestand.

1. In Nextcloud Korbiva 0.10.0 aktivieren. In **Administration → Korbiva**
   die Zugriffsgruppe prüfen und **Leere Liste einrichten** wählen. Die
   Einrichtung kann wiederholt werden und behält schon gespeicherte Artikel.
2. In Android Beta 24 mit der Nextcloud-Adresse anmelden. Der native Einstieg
   benötigt keinen Syncordner. Geräte mit einer gespeicherten
   Syncordner-Anmeldung wechseln über **Profil → Dieses Gerät abmelden /
   Konto wechseln**.
3. Die **Allgemeine Liste** muss zunächst leer sein. Einen neuen Artikel
   eingeben und auf **Hinzufügen** tippen. Prüfen, dass der Artikel nach
   Serverbestätigung einmal angezeigt wird.
4. Mit einem zweiten freigegebenen Konto denselben Artikel lesen. Für die
   Terminalprüfung dient `GET /ocs/v2.php/apps/korbiva/api/v1/list?format=json`
   mit dem Nextcloud-App-Passwort des zweiten Kontos.

Der erste Ablauf unterstützt Artikelnamen auf der allgemeinen Liste.
Die Tests unter `overview` und `shopping-test` verwenden weiterhin die dafür
vorgesehenen Testdaten. Ältere Betas verwenden `list` zum Lesen der allgemeinen
Liste und `list/items` zum Hinzufügen. Bei Verbindungsabbruch kann ein bereits
reservierter Auftrag mit derselben ID erneut gesendet werden.

### Listenübersicht und Verwaltung

Ab Nextcloud-App 0.11.0 und Android Beta 25 öffnet die native Anmeldung die
Listenübersicht. **Verwalten** zeigt die gemeinsam gespeicherten Artikel,
Geschäfte und Einheiten. Neue Geschäfte können auch direkt in der
Listenübersicht angelegt werden. Eine Geschäftsliste zeigt ihre eigenen
Posten. In jeder Liste lassen sich beim Hinzufügen eine optionale Menge und
Einheit angeben und später an der Zeile bearbeiten.

Für den Gerätetest ein Testgeschäft und einen Artikel in **Verwalten**
anlegen. Dann den Artikel mit `0,5 kg` in die Geschäftsliste aufnehmen
und die Menge aus einem zweiten freigegebenen Konto prüfen. Ein erneuter
Abruf von `GET /ocs/v2.php/apps/korbiva/api/v1/list/planning?format=json`
zeigt dazu `items`, `stores`, `products` und `units`. Die schon in der
allgemeinen Liste gespeicherten Artikel bleiben sichtbar.

### Geschäftslogos und Prüffälle aus AP14

- **Verwalten → Geschäfte → Logo** bietet eine gezielte Suche ab öffentlicher
  HTTPS-Adresse. Falls die Website kein geeignetes Bild liefert, kann eine
  quadratische Bilddatei gewählt werden. Speichern übernimmt das geprüfte
  PNG in die Nextcloud-Datenbank. Die Anzeige lädt es authentifiziert anhand
  von Geschäft und Prüfsumme. Die alte DAV-Pfadgrenze ist damit für diesen
  Ablauf gegenstandslos. Der Markt behält sein Kürzel, solange kein Bild
  angezeigt werden kann. In der Vorbereitung erscheint stattdessen der
  Geschäftsname. [Früherer Logo-Pfadfehler](tests/AP14-LOGO-DAV-PFAD.md)
- **Gerätenachtest für Logos** mit Aldi Süd und Lidl durchführen. Kurzadresse,
  Website mit Weiterleitung und Datei wählen prüfen. Anschließend speichern,
  mit dem zweiten Konto laden und das Logo ersetzen. Danach die App mit
  getrennter Verbindung neu öffnen. Der verschlüsselt gespeicherte Listenstand
  und das bereits geladene Logo sollten lesbar bleiben. Die Anzeige soll bei einem Fehler auf das Kürzel
  zurückfallen. Dynamische Websites müssen auf dem Gerät nachgetestet werden.
- **Gerätenachtest für Listen** mit geöffneter Zifferntastatur ausführen.
  Hinzufügen muss erreichbar bleiben. Tastatur-OK schließt die Tastatur,
  ungültige Mengen bleiben zur Korrektur stehen. Zurück führt aus der Markt-
  oder allgemeinen Liste in die Übersicht. Als Suchfall nach `Apfel` suchen
  und `Äpfel` als Vorschlag prüfen.
- **Bei der Anbindung der übrigen Ansichten** bleiben die früheren Fehlerfälle
  Prüfkriterien: bestehende Produkteinheiten mit g/kg und ml/l sowie Abwahl
  unbenutzter Einheiten, Einkauf abschließen während noch eigene Haken auf
  Bestätigung warten und Wiederherstellung aus dem Verlauf mit klarer Sperre
  für ältere Einkäufe. [AP14-Korrekturrunde](AP14-KORREKTURRUNDE.md)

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

## S10-Bestand und privates Exportpaket

Der lesende Betreiberbericht vom 07.12.2026 bestätigt den früheren
S10-Bestand bei Version 1482 mit 13 Produkten, sechs Geschäften, elf
Einheiten, einem offenen und 377 entfernten Listenposten. Darin liegen
291 abgeschlossene Einkäufe und 320 Kaufpositionen, 1398 Historieneinträge,
zwei Logos und 1461 Journalaufträge, darunter sieben abgelehnte.
Integritäts-, Referenz- und Sequenzprüfungen waren erfolgreich. Für die
Übernahmeprobe nutzen wir diesen größeren Testbestand.

Der Export liest alle sieben bekannten Tabellen in einer konsistenten
SQLite-Transaktion. Das Paket bewahrt unter anderem die internen
Lebenszyklusdaten, die Originaldaten der Auftragsbestätigungen, exakte
Mengenzeichenfolgen und die historische Kontozuordnung. Abweichende
Versionen, unbekannte Tabellen oder Spalten und unklare Referenzen
stoppen den Export. Er erfordert die zuletzt geprüfte Quellversion.
Eine bestehende Paketdatei wird nicht ersetzt.

Im Arbeitsverzeichnis des Datenübernahme-Pakets ausführen:

```bash
(
  set -e
  transfer="$HOME/.local/state/korbiva/native-transfer"
  install -d -m 700 "$transfer"
  sudo /usr/bin/python3 -m tools.nextcloud_migration_bundle \
    --database "$HOME/.local/state/korbiva/model-lab/worker.sqlite3" \
    --expected-version 1482 \
    --output "$transfer/s10-v1482.json"
  sudo /usr/bin/php nextcloud/tests/verify_migration_bundle.php "$transfer/s10-v1482.json"
)
```

Der zweite Befehl überprüft unabhängig in PHP die Prüfsumme, alle
Tabellenzeilen und die Datensatzmengen. Der Bericht enthält nur Kennzahlen.
Das Paket selbst enthält die alten Artikeldaten und Kontozuordnungen und
bleibt als lokale Datei mit Modus 0600 auf dem Server. Die Prüfsumme schützt
vor unbeabsichtigter Veränderung. Der Validator stellt keine Verbindung zur
Nextcloud-Datenbank her. Die Ablage im getrennten Zielschema ist der
darauffolgende Schritt.

21 gezielte Python- und PHP-Tests erfolgreich, einschließlich exakter
Übernahme interner Zeilen, Verweigerung bei Versionsabweichung und
zusätzlichen Spalten, Schutz vorhandener Pakete sowie unabhängiger
PHP-Erkennung von Prüfsummen- und Mengenabweichungen.

## Probeimport auf der vorhandenen Nextcloud

Der Betreiber hat den S10-Export mit 2.856.386 Bytes und die unabhängige
PHP-Prüfung für Version 1482 bestätigt. Beide Berichte liefern dieselben
Mengen einschließlich 291 abgeschlossener Einkäufe, 320 Kaufpositionen und
1461 Aufträgen. Export und Prüfung haben keine Daten nach Nextcloud geschrieben.

Für die Übernahmeprobe wird die lokale App `korbiva_transfer` mit OCC auf
Nextcloud 35 aktiviert. Sie legt eine eigene Datenbanktabelle
`korbiva_transfer_rows` an. Die App hat keine HTTP-Endpunkte und keinen
Hintergrunddienst. Die Prüftabelle hält die exakten Quellzeilen für den
Vergleich. Das fachliche Zielschema und das Umschalten der Android-App
folgen erst nach dieser Prüfung. Historische Kontobindungen werden in der
Prüftabelle als Quelldaten gespeichert.

1. Im neuen Git-Arbeitsverzeichnis die lokale Prüf-App installieren.
   Bei einem vorhandenen Zielverzeichnis stoppt dieser Block.

   ```bash
   (
     set -e
     app=/var/www/nextcloud/apps/korbiva_transfer
     sudo mkdir -m 0755 -- "$app"
     sudo cp -R -- nextcloud/korbiva_transfer/. "$app/"
     sudo chown -R root:root -- "$app"
     sudo -u www-data /usr/bin/php /var/www/nextcloud/occ app:enable korbiva_transfer
     sudo -u www-data /usr/bin/php /var/www/nextcloud/occ help korbiva-transfer:rehearse
   )
   ```

2. Die geprüfte Exportdatei über die Standardeingabe einlesen. Dadurch
   kann die Datei am privaten Pfad mit ihren bestehenden Rechten bleiben.

   ```bash
   (
     set -e -o pipefail
     sudo -v
     sudo cat -- "$HOME/.local/state/korbiva/native-transfer/s10-v1482.json" |
       sudo -u www-data /usr/bin/php /var/www/nextcloud/occ korbiva-transfer:rehearse \
         --expected-version=1482 --write
   )
   ```

Der Befehl überprüft Quellversion und Prüfsumme, schreibt in einer
Datenbanktransaktion und vergleicht jede Zeile vor dem Commit. Der
Ergebnisbericht zählt nur Quellzeilen in `rows_written` und
`rows_verified`. Das Werkzeug speichert zusätzlich eine Prüfzeile mit
der Paketkennung. Bei einem Vergleichsfehler wird die Transaktion
zurückgerollt. Eine Wiederholung mit demselben Paket vergleicht den
gespeicherten Bestand mit `rows_written: 0`. Dazu kann `--write`
weggelassen werden. Ein anderes Paket wird in dieser Tabelle abgewiesen.

### Betreiberprüfung auf der vorhandenen Nextcloud

Am 07.12.2026 aktivierte der Betreiber `korbiva_transfer` 0.1.0 aus
Revision `14904ca`. Der erste OCC-Lauf meldete `verified: true` für
Quellversion 1482 mit 4268 geschriebenen und zurückgelesenen Quellzeilen.
Ein neuer OCC-Aufruf mit derselben Datei und ohne `--write` meldete erneut
`verified: true`, 4268 zurückgelesene Zeilen und null Schreibvorgänge.
Beide Läufe bestätigten dieselben Mengen wie der Export. Dazu zählen 291
abgeschlossene Einkäufe, 320 Kaufpositionen, 1398 Historieneinträge, ein
offener und 377 entfernte Listenposten, zwei Logos und 1461 Journalaufträge.
Die Läufe bestätigen die dauerhafte Übernahme in die Prüftabelle.
Veränderte oder fehlende Zeilen, ein fremdes Paket und das Rückrollen
wurden lokal mit einer nachgebildeten Datenbank geprüft.

### Nächster Abschnitt der Migration

Die importierten Zeilen bilden eine geprüfte Quelle für die Abbildung in
ein fachliches Datenmodell. Der vorhandene API-Pilot speichert nur seine
acht Testartikel. Für das neue Modell gelten die Beziehungen der
Worker-Daten und die Abläufe im [Synchronisationsvertrag](SYNC-API-V1.md).

| Quelle | Abbildung im nativen Datenmodell |
| --- | --- |
| Geschäfte, Produkte, Einheiten | Stabile IDs und Revisionen, erlaubte Einheiten je Produkt und dessen Standardeinheit erhalten. |
| Listenposten und Lebenszyklus | Allgemeine und geschäftsbezogene Herkunft, ursprüngliche Mengen und Einheiten sowie entfernte Posten erhalten. |
| Einkäufe und Kaufpositionen | Sitzungs-ID, Zustände, Verweis auf den Quellposten, Abhakgruppe, Teilmengen und historische Namens- und Einheitendaten erhalten. |
| Historie und Logos | Lernhistorie und Logo-Verweise samt Inhalt für den neuen Bestand verfügbar machen. Anwesenheit aus aktuellen Sitzungen aufbauen. |
| Journal und Geräte | Historische Bestätigungen und Zuordnungen für den Abgleich aufbewahren. Berechtigungen aus der aktuellen Nextcloud-Gruppenmitgliedschaft ableiten. |

Für die fachliche Probe zuerst den vollständigen Altbestand in einem
getrennten Testbestand abbilden. Beziehungen und Mengen beim Lesen
prüfen. Die anschließenden Funktionstests decken einen Teilkauf mit
offener Restmenge in der ursprünglichen Liste und die Wiederherstellung
eines abgeschlossenen Einkaufs ab. Beim Wiederherstellen bleibt dieselbe
Sitzungs-ID erhalten und die gekauften Positionen bleiben im Einkaufswagen.

## Nativen Testbestand importieren

Die lokale App `korbiva` 0.1.0 legt für diesen Test eigene Tabellen an.
Der OCC-Befehl erwartet die bereits bestätigte Exportdatei und vergleicht
sie erneut mit der Prüftabelle von `korbiva_transfer`. Er übernimmt die
Fachdatensätze unter ihren ursprünglichen IDs, prüft ihre Beziehungen und
liest jede gespeicherte Zeile vor dem Commit zurück. Historische
Gerätebindungen und Auftragsbestätigungen bleiben in der Prüftabelle.
Historische Lernereignisse und Logos werden ins Fachmodell übernommen.
Die App stellt in diesem Stand keine HTTP-Schnittstelle bereit.

Im Git-Arbeitsverzeichnis der geprüften Revision ausführen:

```bash
(
  set -e
  app=/var/www/nextcloud/apps/korbiva
  sudo mkdir -m 0755 -- "$app"
  sudo cp -R -- nextcloud/korbiva/. "$app/"
  sudo chown -R root:root -- "$app"
  sudo -u www-data /usr/bin/php /var/www/nextcloud/occ app:enable korbiva
)
```

```bash
(
  set -e -o pipefail
  sudo -v
  sudo cat -- "$HOME/.local/state/korbiva/native-transfer/s10-v1482.json" |
    sudo -u www-data /usr/bin/php /var/www/nextcloud/occ korbiva:import-rehearsal \
      --expected-version=1482 --write
)
```

Für Version 1482 erwarten wir 2795 Fachdatensätze, darunter 378 offene
und entfernte Listenposten, 291 Einkäufe und 320 Kaufpositionen. Der
Befehl testet einen Teilkauf an Testzeilen im Arbeitsspeicher mit einem
übernommenen Produkt und einer übernommenen Einheit. Er prüft die
Wiederherstellung an einem dafür zulässigen übernommenen Einkauf.
Die Teständerungen bleiben im Arbeitsspeicher. Wenn kein Einkauf für
die Wiederherstellung zulässig ist, meldet der Bericht `no_eligible_purchase`.
Eine Wiederholung ohne `--write` vergleicht den Bestand erneut und meldet
`records_written: 0`. Ein anderes Exportpaket wird abgewiesen.

### Betreiberprüfung des nativen Testbestands

Am 08.12.2026 bestätigte der Betreiber den Import aus Revision `aef9e0a`
in seiner Nextcloud. Für Quellversion 1482 meldete der Befehl
`verified: true`, 2795 geschriebene und 2795 verifizierte Fachdatensätze.
Die Mengen entsprachen dem bestätigten Bestand einschließlich 291
Einkäufen, 320 Kaufpositionen und 1398 Historieneinträgen. Der Teilkauf
und die Wiederherstellung im Arbeitsspeicher meldeten jeweils `passed`.
`changes_saved: false` bestätigt, dass die beiden Prüfungen keine
Änderungen an den übernommenen Datensätzen gespeichert haben.

Ein neuer OCC-Aufruf ohne `--write` verifizierte alle 2795 Datensätze und
meldete `records_written: 0`. Teilkauf und Wiederherstellung waren erneut
erfolgreich. Damit ist der native Import des S10-Testbestands bestätigt.
Die nachfolgenden Abschnitte halten die Anbindung an die authentifizierte
native API fest.

## Native Leseübersicht

Ab Korbiva 0.9.0 erscheint **Korbiva** unter **Verwaltungseinstellungen**
in Nextcloud. Die Seite zeigt Installation, Aktivierung und Version der
Nextcloud-App **Team-Ordner** (`groupfolders`). Der Status dient zur
Diagnose. Der native Bestand verwendet die Nextcloud-Datenbank.

Für eine neue Installation legt **Korbiva-Gruppe einrichten** die leere
Gruppe `korbiva-users` für den Zugriff auf den nativen Bestand an. Eine
bereits konfigurierte Gruppe wird weiterverwendet. Der Administrator
kann vorhandene Nextcloud-Konten mit ihrem Benutzernamen hinzufügen
und sie in der Mitgliederliste entfernen. Der Entzug sperrt neue
Abrufe des nativen Bestands. Einkaufsdaten und Historie bleiben erhalten.
Ab 0.9.1 zeigt das Feld nach zwei Zeichen passende aktive Konten an. Die Suche
verwendet Benutzername und Anzeigename und überspringt vorhandene Mitglieder.
Bei einer gemeinsam genutzten Gruppe wirken Änderungen auch auf deren
weitere Nextcloud-Freigaben. Schreibtests haben ihre eigene Testgruppe.

Am 11.12.2026 auf Nextcloud 35.0.3 bestätigt: Die Benutzerverwaltung
zeigt Vorschläge ab zwei Zeichen. Nach dem Hinzufügen erhielt das
zweite Konto HTTP 200 für den nativen Bestand. Nach dem Entfernen
erhielt dasselbe Konto HTTP 403.

Korbiva 0.2.0 bietet `GET /ocs/v2.php/apps/korbiva/api/v1/overview?format=json`.
Der Endpunkt benötigt eine aktive Nextcloud-Anmeldung und die Mitgliedschaft
in der unter `korbiva` als `read_group_id` eingetragenen Gruppe. Ohne diese
Konfiguration ist der Zugriff gesperrt. Die Antwort liefert den Datenstand,
die Anzahl der Geschäfte, der offenen Posten und der abgeschlossenen
Einkäufe sowie bis zu 50 offene Posten und die letzten fünf abgeschlossenen
Einkäufe. Die Leseübersicht enthält keine Gerätebindungen, Journalaufträge,
Lernereignisse oder Bilddaten. Antworten dürfen nicht im HTTP-Cache bleiben.

Die vorhandene lokale App `korbiva` auf dem Nextcloud-Server aus dem neuen
Arbeitsverzeichnis aktualisieren. Die bekannten Datenbankmigrationen sind
unverändert. Das erneute Aktivieren übernimmt die App-Version.

```bash
(
  set -e
  app=/var/www/nextcloud/apps/korbiva
  occ() { sudo -u www-data /usr/bin/php /var/www/nextcloud/occ "$@"; }
  sudo test -f "$app/appinfo/info.xml"
  test "$(occ config:app:get korbiva installed_version)" = 0.1.0
  occ app:disable korbiva
  sudo cp -R -- nextcloud/korbiva/. "$app/"
  sudo chown -R root:root -- "$app"
  occ app:enable korbiva
)
```

Eine Nextcloud-Gruppe mit den gewünschten Testkonten ausdrücklich als
Lesergruppe einstellen. Vor dem Setzen die Mitglieder der Gruppe prüfen.

```bash
(
  set -e -o pipefail
  occ() { sudo -u www-data /usr/bin/php /var/www/nextcloud/occ "$@"; }
  read -r -p "Nextcloud-Gruppe für den nativen Lesetest: " group
  test -n "$group"
  occ group:list --output=json -- "$group" |
    python3 -c 'import json,sys; users=json.load(sys.stdin).get(sys.argv[1]); sys.exit("Keine Mitglieder gefunden.") if not users else print("Mitglieder:\n" + "\n".join(users))' "$group"
  read -r -p "Dieser Gruppe Zugriff auf den Testbestand geben? [ja/NEIN]: " confirm
  test "$confirm" = ja
  occ config:app:set korbiva read_group_id --value="$group"
)
```

Für einen berechtigten Nutzer den HTTPS-Abruf mit einem Nextcloud-App-Passwort
testen. Die Zahlen werden ohne Artikelnamen ausgegeben. Ein angemeldetes Konto
außerhalb der freigegebenen Gruppe muss HTTP 403 erhalten.

```bash
(
  set -e -o pipefail
  read -r -p "Nextcloud-Adresse (https://…): " server
  read -r -p "Nextcloud-Benutzername: " login
  curl --proto '=https' --max-time 20 --silent --show-error --fail \
    -H 'OCS-APIRequest: true' --user "$login" \
    "${server%/}/ocs/v2.php/apps/korbiva/api/v1/overview?format=json" |
    python3 -c 'import json,sys; o=json.load(sys.stdin)["ocs"]; assert o["meta"]["status"] == "ok"; d=o["data"]; print({k:d[k] for k in ("version","stores_count","open_count","closed_count")})'
)
```

Android zeigt die Übersicht im Profil ab `0.2.1-beta.17` unter **Beta ·
Nativer Korbiva-Bestand**. Verwendet wird die gespeicherte Nextcloud-Anmeldung.
Der Abruf läuft auf Anforderung im Vordergrund. Beim Schließen der Übersicht
oder Wechsel in den Hintergrund werden die angezeigten Daten verworfen.
Der normale Einkauf bleibt im bestehenden WebDAV-Client.

Am 08.12.2026 bestätigte der Betreiber die Aktualisierung auf Korbiva 0.2.0
und den HTTPS-Abruf von Version 1482 mit sechs Geschäften, einem offenen
Posten und 291 abgeschlossenen Einkäufen. Ein mit eigenem App-Passwort
angemeldetes Konto außerhalb der Lesergruppe erhielt HTTP 403. Auf dem
Android-Gerät zeigte Beta 17 denselben Datenstand, den offenen Posten und
fünf abgeschlossene Einkäufe. Der Wechsel in den Hintergrund schloss die
Übersicht. Nach erneutem Abruf erschien wieder Stand 1482.

## Native Mengenänderung im Schreibtest

Korbiva 0.3.0 stellt einen einzelnen aus dem bestätigten Bestand kopierten
Posten in der eigenen Tabelle `korbiva_quantity_test` bereit. Der erste
Schreibvorgang ändert die Menge in der vorhandenen Einheit. Geprüft werden
nächste Revision, Wiederholung, parallele Änderungen und Kontobindung.
Die Leseübersicht und der bestehende Einkauf verwenden weiterhin ihre
bisherigen Datensätze.

Die Server-App im geprüften Arbeitsverzeichnis wie beim Lesezugriff
aktualisieren. Ausgangsversion ist 0.2.0. Das erneute Aktivieren übernimmt
die neue Tabelle. Danach den Schreibtest mit dem geprüften Quellstand
vorbereiten. Eine Wiederholung erhält den vorhandenen Teststand.

```bash
(
  set -e
  app=/var/www/nextcloud/apps/korbiva
  occ() { sudo -u www-data /usr/bin/php /var/www/nextcloud/occ "$@"; }
  sudo test -f "$app/appinfo/info.xml"
  test "$(occ config:app:get korbiva installed_version)" = 0.2.0
  occ app:disable korbiva
  sudo cp -R -- nextcloud/korbiva/. "$app/"
  sudo chown -R root:root -- "$app"
  occ app:enable korbiva
  occ korbiva:prepare-write-test --expected-version=1482
)
```

Eine eigene Nextcloud-Gruppe mit zwei ausgewählten Testkonten unter
`korbiva` als `write_test_group_id` konfigurieren. Die Gruppenfreigabe gilt
für die Schreibprobe. Das Konto braucht für deren Abruf und Änderung ein
gültiges Nextcloud-App-Passwort. Fehlende Gruppenfreigabe ergibt HTTP 403.
Mit dem folgenden Test wird der Posten in der Schreibprobe verändert.

```bash
read -r -p "Nextcloud-Adresse (https://…): " server
python3 nextcloud/tests/native_write_smoke.py "$server"
```

Beide Konten senden gleichzeitig verschiedene Mengen mit derselben
erwarteten Revision. Ein Konto erhält eine Bestätigung, das andere HTTP 409.
Beide sehen anschließend die bestätigte Menge und genau eine zusätzliche
Revision. Der Client prüft identische Wiederholung, veränderten Inhalt
unter derselben ID und Wiederverwendung einer ID durch das andere Konto.
Der Modus `--verify-denied` prüft den Gruppenentzug mit einem angemeldeten
Konto. Bei diesem Zugriffstest werden keine Mengen geändert.
Die Benutzernamen lassen sich mit `--user-a` und `--user-b` vorgeben. Im
Modus `--verify-denied` genügt `--user-a`. Das Skript fragt weiterhin für
jedes Konto verdeckt nach dem App-Passwort.

Die Routen liegen unter `/ocs/v2.php/apps/korbiva/api/v1/`.

| Methode und Route | Inhalt |
| --- | --- |
| GET `write-test` | Ursprünglicher Quellstand und aktueller Testposten einschließlich Revision |
| POST `write-test/quantity` | JSON-Objekt mit `operation` und den Feldern `id`, `entry_id`, `expected_revision` und `quantity` |

Auftrags- und Posten-ID bestehen aus 32 kleinen Hexadezimalzeichen. Die Menge
ist ein Dezimaltext mit höchstens sechs Nachkommastellen oder `null` für
eine offene Mengenangabe. Eine fachliche Antwort und der daraus folgende
Datenstand werden mit einem einzigen bedingten Datenbankupdate gespeichert.
Die Warteschlange des bisherigen Android-Clients wird hier nicht verwendet.
Die Testtabelle nimmt bis zu 512 Ergebnisse auf. Danach bleiben diese
abrufbar, und neue Aufträge erhalten HTTP 507.

Am 08.12.2026 bestätigte der Betreiber den Schreibtest auf seiner Nextcloud.
Zwei gleichzeitige Änderungen ergaben eine Bestätigung, einmal HTTP 409
und genau eine erhöhte Revision. Beide Konten sahen denselben Stand. Eine
identische Wiederholung lieferte dieselbe Bestätigung. Abweichender Inhalt
und Wiederverwendung einer ID durch das andere Konto wurden abgewiesen.
Nach dem Gruppenentzug waren Lesen und Schreiben für das betroffene Konto
mit HTTP 403 gesperrt.

## Schreibprobe auf Android

Ab Beta 18 öffnet **Profil → Beta · Nativer Schreibtest → Schreibtest
öffnen** den kopierten Posten. **Testmenge speichern** sendet die eingegebene
Menge in der angezeigten Einheit. Eine leere Eingabe setzt die Menge auf
offen. Die App zeigt die bestätigte Menge und Revision aus der anschließenden
Serverabfrage.

Bei einer unklaren Antwort bleibt der Auftrag lokal für denselben Server und
das Konto erhalten. Das App-Verzeichnis ist von Backups ausgenommen. **Erneut
senden** übermittelt denselben Inhalt mit derselben ID. Eine bestätigte
Revision oder ein zur Auftrags-ID passender Konflikt schließt den Auftrag
ab. Die App lädt den aktuellen Stand. Ein Revisionskonflikt überschreibt die
zwischenzeitlich bestätigte Menge nicht. Beim Verlassen der App schließt sich
die Schreibprobe. Der Auftrag bleibt für das angemeldete Konto abrufbar.

Für den Handytest mit einem Konto der Schreibtestgruppe eine neue Menge
speichern. Bestätigung und eine um eins erhöhte Revision prüfen. Anschließend
den Testposten mit einem zweiten berechtigten Konto abrufen. Eine konkurrierende
Änderung lässt sich wie im bestätigten Terminaltest auslösen, während das
Handy eine ältere Revision anzeigt. Die alte Revision muss als Konflikt
gemeldet werden, dann zeigt die App die aktuelle Menge.


Die Mengenänderung in Beta 18 wurde auf dem Handy gespeichert. Ein zweites
Konto las anschließend dieselbe Revision von Nextcloud. Der Konflikttest
über zwei Konten wurde über die Server-API bestätigt. Die Darstellung dieses
Konflikts auf dem Handy ist zurückgestellt.

## Native Mengenänderungen im Stapel

Korbiva 0.4.0 ergänzt acht künstliche Posten für den Stapelschreibtest.
Der Stapel verwendet dieselbe Schreibtestgruppe. Die Posten werden
einmalig in derselben Testtabelle angelegt. Der kopierte Posten aus der
Einzelprobe und seine gespeicherten Bestätigungen bleiben erhalten.

Nach dem serverseitigen Update lässt sich der Stapel im vorhandenen
Schreibtest einmalig vorbereiten:

```bash
sudo -u www-data /usr/bin/php /var/www/nextcloud/occ \
  korbiva:prepare-write-test --expected-version=1482 --with-batch
```

Zur Lese- und Schreibprobe dient `/ocs/v2.php/apps/korbiva/api/v1/write-test/batch`.
`GET` liefert die acht Posten. `POST` erwartet `operations` mit bis zu
32 Mengenänderungen nach dem Format der Einzelprobe. Alle Eingaben werden
vor der Verarbeitung geprüft. Gleiche Auftrags-IDs innerhalb derselben
Anfrage werden abgewiesen. Das Ergebnis enthält in Auftragsreihenfolge
jeweils eine Bestätigung oder einen Konflikt. Die Menge eines Postens
bleibt bei einem Konflikt erhalten. Änderungen an anderen Posten im
selben Stapel können bestätigt werden. Neue Zustände und Bestätigungen
werden mit einer gemeinsamen bedingten Aktualisierung gespeichert.
Wiederholungen derselben Aufträge liefern die gespeicherten Antworten.

Der Terminaltest verwendet zwei Konten der Schreibtestgruppe. Der erste
Stapel bestätigt alle acht Mengenänderungen und misst die Dauer der
HTTP-Anfrage. Danach ändert Konto B einen Posten, bevor Konto A einen
Stapel mit älteren Revisionen sendet. Erwartet sind sieben Bestätigungen
und ein Konflikt. Der Test prüft noch dieselben Ergebnisse bei
Wiederholung, den gemeinsamen Endstand und den separaten Einzeltest.

```bash
python3 nextcloud/tests/native_batch_smoke.py "https://nextcloud.example" \
  --user-a konto-a --user-b konto-b
```

Am 08.12.2026 bestätigte der Betreiber den Stapeltest auf seiner Nextcloud
mit Korbiva 0.4.0 aus Revision `bf1bc6c`. Die erste HTTPS-Anfrage bestätigte
acht Mengenänderungen in 129 ms. Der gemischte Stapel lieferte sieben
Bestätigungen und einen Revisionskonflikt. Die Wiederholungen lieferten
dieselben Antworten und beide Konten sahen denselben Endstand. Die Dauer
stammt aus einem einzelnen Terminalaufruf.

### Stapelschreibtest auf Android

Ab Beta 19 öffnet **Stapeltest öffnen** im Profil unter **Beta · Nativer Schreibtest**
die acht künstlichen Posten. **Alle Testmengen ändern** füllt die acht Felder
mit neuen Mengen. **Stapel speichern** sendet die geänderten Mengen in einer
Anfrage. Die App zeigt die Anzahl der Bestätigungen und Revisionskonflikte
sowie die Ergebnisse bei den jeweiligen Posten. Nach einem Konflikt zeigt
sie die aktuelle Menge und Revision aus Nextcloud an.

Für den gemeinsamen Handytest zunächst alle acht Mengen speichern und die
Bestätigungen prüfen. Für den Konflikttest nach dem Laden der Ansicht mit
dem zweiten Konto einen Posten ändern und anschließend alle acht Mengen
auf dem Handy speichern. Erwartet sind sieben Bestätigungen und ein
Revisionskonflikt. Bei einer unterbrochenen Übertragung bleibt der Auftrag
lokal für dieses Konto und diesen Server gespeichert. **Erneut senden**
verwendet dieselben Auftragsnummern und Anfragedaten.

## APKs für native Arbeitspakete

Server- und API-Prüfungen laufen während der Entwicklung. Die ausstehenden
Android-Gerätetests eines Arbeitspakets werden gesammelt und mit einer
gemeinsamen signierten APK durchgeführt. Für den Terminaltest der
Stapelverarbeitung genügt die bereits installierte Android-App.

## Nativer Einkaufstest

Korbiva 0.5.0 ergänzt einen künstlichen Einkauf mit zwei offenen
Quellposten und einer bereits gekauften Position. Der Einkauf liegt in
einer eigenen Testtabelle. Nach dem Update der Testinstallation richtet
der folgende Befehl den Testbestand einmalig ein. Eine Wiederholung
liest denselben Testbestand.

```bash
sudo -u www-data /usr/bin/php /var/www/nextcloud/occ korbiva:prepare-shopping-test
```

Die beiden Konten benötigen die vorhandene Schreibtestgruppe
(`write_test_group_id`). **GET** auf
`/ocs/v2.php/apps/korbiva/api/v1/shopping-test` liefert Sitzung, offene
Posten und Wagen. **POST** auf denselben Pfad erwartet `operation` mit
`id`, `action`, `trip_id` und `expected_revision`. `restore` öffnet die
bisherige Sitzung mit ihrem Wagen. Für `partial_purchase` kommen
`product_id`, `expected_sources` mit den Revisionen aller offenen Quellen
und `amounts` mit den Teilmengen je gewählter Quelle hinzu. Ein
Revisionskonflikt ergibt HTTP 409. Bei identischer Wiederholung mit
demselben Konto liefert die API die gespeicherte Antwort.

```bash
python3 nextcloud/tests/native_shopping_smoke.py "https://nextcloud.example" \
  --user-a konto-a --user-b konto-b
```

Konto A stellt den Einkauf unter derselben Sitzungs-ID wieder her. Konto B
kauft von 2,1 Stück aus der allgemeinen Liste 1,2 Stück und den
Geschäftsposten vollständig. Beide sehen anschließend 0,9 Stück auf der
allgemeinen Liste und drei Positionen im Wagen. Der Prüfer übernimmt
einen bereits erreichten Stand nach einer Unterbrechung und prüft das
verbleibende Szenario oder den gemeinsamen Endstand.

Der Betreiber bestätigte am 09.12.2026 auf seiner Nextcloud die
Wiederherstellung unter derselben Sitzungs-ID, den übernommenen Wagen,
die identische Wiederholung und den Revisionskonflikt. Nach dem Teilkauf
sahen beide Konten 0,9 Stück auf der allgemeinen Liste sowie drei
Wagenpositionen.

### Einkaufsprobe auf Android

Beta 20 verwendet mit der Nextcloud-App 0.5.1 einen eigenen Testeinkauf in
derselben Testtabelle. Nach dem Nextcloud-App-Update wird er mit
`korbiva:prepare-shopping-test --android` vorbereitet. Die App fordert
ihn über `shopping-test?format=json&sample=android` an. Der bisherige
Terminaltest arbeitet weiterhin mit dem Standardbestand.

1. Im Profil **Beta · Nativer Einkaufstest** öffnen. Erwartet werden ein
   abgeschlossener Testeinkauf und eine Position im Einkaufswagen.
2. **Einkauf wiederherstellen** antippen. Der Testeinkauf wird geöffnet,
   die Revision erhöht sich um eins und der Wagen enthält die bisherige
   Position.
3. **2,2 Stk in den Wagen** antippen. Im Wagen erscheinen drei
   Positionen. Auf der allgemeinen Liste bleiben 0,9 Stück offen.

Bei einer unklaren Antwort speichert die App den Auftrag für dasselbe
Konto und denselben Server. **Auftrag erneut senden** wiederholt ihn
mit denselben Anfragedaten.

### Testeinkauf abschließen

Nach dem bestätigten Teilkauf kann Korbiva 0.6.0 den vorhandenen
Testeinkauf abschließen. Ein Auftrag mit `action: "finish"` enthält
die Sitzungsrevision, `expected_sources` mit allen offenen Quellrevisionen
und `expected_purchases` mit allen Wagenrevisionen. Der Abschluss
archiviert die gekauften Positionen unter derselben Sitzungs-ID. Die
offenen Quellposten werden mit ihren bisherigen Mengen und Revisionen
weitergeführt. Eine identische Wiederholung liefert dieselbe Bestätigung.

```bash
python3 nextcloud/tests/native_shopping_smoke.py "https://nextcloud.example" \
  --user-a konto-a --user-b konto-b --finish
```

Für die gemeinsame Handyprüfung am Ende des Arbeitspakets öffnet
**Testeinkauf abschließen** im aktiven Android-Testeinkauf den Abschluss.
Danach sind **Archiv · 3 Positionen** und **0,9 Stk offen** zu sehen.
Die Probe verwendet den bereits für Beta 20 vorbereiteten Bestand.

Der Betreiber bestätigte den Abschluss auf seiner Nextcloud mit drei
archivierten Positionen und 0,9 Stück auf der allgemeinen Liste.
Beide Konten sahen denselben Stand.

### Teilmenge aus dem Wagen zurücklegen

Nextcloud-App 0.6.1 ergänzt im Testbestand `action: "return_partial"`.
Der Auftrag bindet Sitzungsrevision, Kaufposition und Kaufrevision,
alle offenen Quellrevisionen dieses Produkts und die Rückgabemenge.
Die Teilmenge geht in die ursprüngliche Liste und Einheit zurück.
Bei einem vollständig gekauften Quellposten ohne passenden offenen
Posten wird eine neue Position in derselben Liste angelegt.

```bash
python3 nextcloud/tests/native_shopping_smoke.py "https://nextcloud.example" \
  --user-a konto-a --user-b konto-b --return-partial
```

Der Terminaltest öffnet den abgeschlossenen Testeinkauf erneut. Er legt
0,4 Stück aus der Wagenposition mit 1,2 Stück zurück. Beide Konten
sehen danach 1,3 Stück in der allgemeinen Liste und 0,8 Stück in der
betroffenen Wagenposition. Der Prüfer kontrolliert eine identische
Wiederholung und einen Auftrag mit veralteter Revision.

Der Betreiber bestätigte diesen Endstand auf seiner Nextcloud mit 0.6.1.

Für den gemeinsamen Handytest mit Beta 21 und Nextcloud-App 0.6.1 den
Android-Testeinkauf aus Beta 20 öffnen. Nach dem Teilkauf **0,4 Stk zurücklegen**
antippen und die beiden Mengen prüfen. Wird anschließend abgeschlossen,
stehen drei Positionen im Archiv und 1,3 Stück auf der allgemeinen Liste.

### Gemeinsamen Einkauf starten

Nextcloud-App 0.7.0 ergänzt einen separaten Starttest mit zwei offenen
Posten. Nach dem Update bereitet `korbiva:prepare-shopping-test --start`
den Bestand einmalig vor. Beide Konten verwenden die vorhandene
Schreibtestgruppe. Der Testbestand ist unter `shopping-test?format=json&sample=start`
erreichbar. Der Startauftrag enthält `id`, `action: "start"`, `store_id`
und eine vorgeschlagene `trip_id`.

Die erste erfolgreiche Anfrage legt eine aktive Sitzung an. Bei einer
konkurrierenden Anfrage prüft der Server den aktuellen Stand erneut und
bestätigt dieselbe Sitzung. Beide Antworten enthalten die tatsächliche
Sitzungs-ID. Eine identische Wiederholung liefert dieselbe Bestätigung.
Die offenen Posten bleiben auf ihren Listen und der Wagen ist leer.

```bash
python3 nextcloud/tests/native_shopping_smoke.py "https://nextcloud.example" \
  --user-a konto-a --user-b konto-b --start
```

Der Prüfer sendet zwei Startaufträge mit unterschiedlichen vorgeschlagenen
Sitzungs-IDs parallel. Er erwartet genau eine aktive Sitzung und denselben
Stand für beide Konten. Bei einem erneuten Lauf prüft er, ob die bereits
aktive Sitzung gemeinsam übernommen wird.

Der Betreiber bestätigte am 10.12.2026 auf seiner Nextcloud zwei
erfolgreiche Aufträge, eine gemeinsame aktive Sitzung und zwei offene
Posten.

### Einkaufsstart auf Android

Nextcloud-App 0.7.1 verwendet für die Handyprüfung einen eigenen
Startbestand. `korbiva:prepare-shopping-test --android-start` legt ihn
einmalig an. Unter **Beta · Nativer Einkaufstest** öffnet
**Einkaufsstart testen** die neuen Testposten.

**Testeinkauf starten** öffnet die Sitzung mit leerem Wagen und zwei
offenen Posten. **Aktiven Einkauf übernehmen** bestätigt dieselbe
aktuelle Sitzungs-ID. Eine unterbrochene Antwort kann mit demselben
Auftrag erneut abgefragt werden. Die Handyprüfung wird für die gemeinsame
APK des Arbeitspakets gesammelt.

### Testartikel aus der gestarteten Sitzung abhaken

Nextcloud-App 0.8.0 ergänzt `action: "check_group"` für die bereits aktive
Testsitzung. Der Auftrag enthält deren Revision, `product_id` und
`expected_sources` mit den Revisionen aller offenen Quellposten dieses
Artikels. Der Server übernimmt ihre vollständigen Mengen mit Herkunft und
Einheit in den Wagen. Zwei gleichzeitige Haken ergeben eine Bestätigung und
einen Revisionskonflikt. Eine identische Wiederholung liefert dieselbe Bestätigung.

```bash
python3 nextcloud/tests/native_shopping_smoke.py "https://nextcloud.example" \
  --user-a konto-a --user-b konto-b --check
```

Der Prüfer setzt beim bestätigten gemeinsamen Terminal-Start an. Danach
sehen beide Konten zwei Wagenpositionen und keine offenen Posten. Ein
erneuter Aufruf prüft den bereits gespeicherten Stand.

Der Betreiber bestätigte am 10.12.2026 auf seiner Nextcloud eine Bestätigung,
einen Revisionskonflikt und denselben Endstand für beide Konten mit zwei
Wagenpositionen und leerer Liste.

In der gemeinsamen Handyprüfung mit Beta 22 und Nextcloud-App 0.8.0
zuerst **Testeinkauf starten** und dann
**Testartikel abhaken** antippen. Innerhalb von zwei Sekunden ist
**Rückgängig** verfügbar. Nach einem bestätigten Haken enthält der Wagen
zwei Positionen und die Liste ist leer.
