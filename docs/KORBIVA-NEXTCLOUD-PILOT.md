# Korbiva als native Nextcloud-App auf dem vorhandenen Server

Am 06.12.2026 hat der Betreiber den Einstieg in eine native PHP-App und den Test
auf seiner vorhandenen Nextcloud gewählt. Der Pilot verwendet die bestehenden
Nextcloud-Konten. Die App hat eine eigene ID, eine eigene Tabelle und eine
separate Gruppe für die Testberechtigung. Die acht Startartikel sind künstlich.
Der bestehende Dateienbestand und die beiden AP15-Dienste bleiben von der
Pilotinstallation getrennt. Der Papierkorb-Fix und der AP15-Wiederanlauf sind
weiterhin ein eigener Betriebsnachweis.

## Test auf der eigenen Nextcloud 35

Voraussetzung ist Nextcloud 35 mit funktionierendem `occ status`. Die folgenden
Befehle gelten für die bisherige Installation unter `/var/www/nextcloud`.
Im Hauptverzeichnis eines sauberen Git-Arbeitsverzeichnisses auf dem geprüften
PR-Commit ausführen. Die Installation legt die separate App und deren
Testtabelle an. Bei bereits vorhandenem Zielverzeichnis stoppt der Block.

```bash
(
  set -e
  ziel=/var/www/nextcloud/apps/korbiva_pilot
  sudo test ! -e "$ziel"
  sudo install -d -m 0755 "$ziel"
  sudo cp -R nextcloud/korbiva_pilot/. "$ziel/"
  sudo chown -R root:root "$ziel"
  sudo -u www-data /usr/bin/php /var/www/nextcloud/occ app:enable korbiva_pilot
)
```

Der API-Zugriff ist zunächst gesperrt. Die Gruppe `Korbiva-Pilot` dient
ausschließlich dem Test. Bei einer bestehenden gleichnamigen Gruppe vor der
Verwendung deren Mitglieder prüfen. Gib bei der Abfrage zwei verschiedene
vorhandene Benutzernamen ein.

```bash
(
  set -e
  occ() { sudo -u www-data /usr/bin/php /var/www/nextcloud/occ "$@"; }
  read -r -p "Nextcloud-Benutzername für Konto A: " konto_a
  read -r -p "Nextcloud-Benutzername für Konto B: " konto_b
  test -n "$konto_a" && test -n "$konto_b" && test "$konto_a" != "$konto_b" || exit 1
  occ group:add Korbiva-Pilot
  occ group:adduser -- Korbiva-Pilot "$konto_a"
  occ group:adduser -- Korbiva-Pilot "$konto_b"
  occ config:app:set korbiva_pilot group_id --value=Korbiva-Pilot
)
```

Der Testclient prüft gleiche Listen auf beiden Konten, eine Anfrage mit acht
Bestätigungen, die Sichtbarkeit auf dem zweiten Konto und die identische
Wiederholung. Die App-Passwörter werden verdeckt abgefragt. Für diesen Test
eigene vorübergehende Nextcloud-App-Passwörter verwenden. Die URL wird in der
Shell abgefragt. Der Client folgt keinen Weiterleitungen und prüft das
TLS-Zertifikat mit dem Systemvertrauen.

```bash
read -r -p "Nextcloud-Adresse (https://…): " korbiva_url
python3 nextcloud/tests/pilot_smoke.py "$korbiva_url"
```

Für den Gruppenentzug Konto B nur aus `Korbiva-Pilot` entfernen, den Client mit
`--verify-denied` und dem App-Passwort von Konto B ausführen und Konto B
anschließend wieder dieser Gruppe hinzufügen. Der Negativtest erwartet HTTP 403
für Datenversion, Liste und Schreibanfrage. Ein leerer Schreibstapel im
Negativtest kann auch bei Fehlkonfiguration keine Artikel ändern.
Für den erneuten Zwei-Konten-Test den Client ohne Option aufrufen.

Um die App zu pausieren, `occ app:disable korbiva_pilot` verwenden. Die
Testdaten bleiben bis zu einem gesonderten Rückbau erhalten.

## Schnittstelle und Grenzen

Die OCS-v2-Routen liegen unter
`/ocs/v2.php/apps/korbiva_pilot/api/v1/`. Der Client verwendet das Konto mit
App-Passwort und den üblichen Header `OCS-APIRequest: true`. Die Routen bleiben
bei Nextclouds Authentifizierung und CSRF-Prüfung. Jede Route prüft zusätzlich
die konfigurierte Gruppenmitgliedschaft und einen aktiven Benutzer. Eine
fehlende Einstellung oder Gruppe sperrt den Zugriff.

| Methode und Route | Inhalt |
| --- | --- |
| GET `version` | Zahl der veröffentlichten Listenänderungen |
| GET `list` | Aktuelle Version und acht Artikel mit individueller Revision |
| POST `checks` | JSON-Objekt mit `operations`, maximal 32 Bestätigungen |

Eine Operation enthält `id` (32 kleine Hexadezimalzeichen), `item` (1 bis 8),
`expected_revision` und `checked` (Boolean). Die Antwort listet in derselben
Reihenfolge `confirmed`, `revision_conflict` oder `operation_id_conflict`.
Eine Konfliktantwort enthält nur beim Revisionskonflikt den aktuellen Artikel.
Eine identische Wiederholung desselben Kontos liefert die gespeicherte
Bestätigung. Dieselbe ID mit anderem Inhalt oder Konto ist ein Konflikt.
Wenn eine andere Anfrage die Daten inzwischen geändert hat, lädt der Speicher
den aktuellen Stand und wertet die Revisionen erneut aus. Datenstand und
Bestätigungen werden gemeinsam durch ein bedingtes Datenbankupdate gespeichert.
Der Pilot nimmt maximal 512 neue Auftrags-IDs an. Danach erhält ein neuer Stapel
HTTP 507 und der Testbestand bleibt für Auswertung und Wiederholung erhalten.

Die Testergebnisse des CLI-Aufrufs messen die Zeit für die HTTP-Bestätigung
und den ersten Versionsabruf mit Konto B. Die Messung erfasst weder die
Zwei-Sekunden-Undo-Frist noch den Anzeigezyklus auf einem zweiten Handy.
Die Android-Anbindung, Einkaufshistorie, Migration und Store-Veröffentlichung
sind spätere Schritte. Die erste App-Version ist auf Nextcloud 35 begrenzt.

Lokal geprüft werden PHP-Syntax, die Verarbeitung und Identität von Stapeln
sowie die Autorisierung mit synthetischen Konten vor Datenbankzugriff.
Die echte Nextcloud-Routenregistrierung, Datenbankmigration und Anmeldung
mit zwei Konten werden auf dem vorhandenen Server mit der Pilotgruppe geprüft.

### Nachweis bei der Erstinstallation

Auf Nextcloud 35 wurde die Pilot-App aktiviert, und die Gruppenzuordnung
wurde angenommen. Der erste Listenabruf mit gültigen Zugangsdaten meldete
HTTP 500, weil der Datensatz für die Testliste fehlte. Nextcloud führt bei
der Erstinstallation Schema-Migrationen aus und überspringt deren
Post-Schema-Schritte. Der Testbestand wird deshalb über einen ausdrücklich
registrierten Installationsschritt angelegt. Der Schritt fügt höchstens die
fehlende einzelne Zeile der Pilottabelle ein und erhält bestehende Testdaten.

## Betreiberprüfung auf der vorhandenen Nextcloud

Am 06.12.2026 bestätigte der Betreiber unter Nextcloud 35.0.3 den API-Pilot
mit zwei getrennten Konten. Nach einmaligem Anlegen der Pilotliste lieferte
ein Stapel mit acht Bestätigungen nach 132 ms seine Antwort. Nach rund 235 ms
war die neue Version über das zweite Konto abrufbar. Die Liste entsprach den
Änderungen und die identische Wiederholung lieferte die gleichen Bestätigungen.
Nach Entfernen des zweiten Kontos aus der Pilotgruppe verweigerten die API-Routen
Lesen und Schreiben mit HTTP 403. Nach Wiederaufnahme war die Liste mit demselben
App-Passwort wieder mit HTTP 200 abrufbar.

Die Werte stammen aus einem einzelnen CLI-Testlauf und messen weder Android-UI
noch die Hostlast. Der korrigierte Installationsschritt wurde lokal geprüft.
Auf dem Server wurde die fehlende initiale Pilotzeile gezielt nachgetragen.

## Android-Pilot mit einem Handy

Beta16 ergänzt im Profil den Bereich **Beta · Nextcloud-Pilotliste**. Er
verwendet den bereits gespeicherten Nextcloud-Login und die Pilot-API auf
demselben Server. Für den Einstieg muss das Konto Mitglied der Pilotgruppe
sein. Die Liste ist separat von der WebDAV-Synchronisierung der normalen App.
Der Beta-Bereich ruft bei geöffnetem Profil und geöffneter Pilotliste alle
zwei Sekunden die Version ab und erst bei einer Änderung die Artikel.

Wenn acht Artikel schnell getippt werden, sammelt der Pilot die Änderungen
und sendet sie zwei Sekunden nach dem letzten Häkchen zusammen. Vor dem
Versand lässt sich ein Häkchen zurücknehmen. Noch nicht zum Versand
gesicherte Entwürfe entfallen beim Schließen oder Hintergrundwechsel.
Der versandbereit gespeicherte Stapel bleibt über Unterbrechungen erhalten
und wird mit exakt denselben Auftrags-IDs wiederholt. Ein zweites Konto oder
ein anderer Server erhält diesen lokal gespeicherten Stapel nicht. Die
Anzeige nennt die Anzahl der Bestätigungen und Konflikte sowie die
Zeit für den API-Aufruf. Die Undo-Frist ist in dieser Zeit nicht enthalten.

Ein Handy reicht für den ersten Test. Auf dem Handy im Beta-Profil die
Pilotliste öffnen, das Ausgangsbild prüfen und alle acht Häkchen zügig in
dieselbe Richtung ändern. Nach dem Versand muss der Bericht acht Aufträge
und acht Bestätigungen zeigen. Anschließend auf dem Server mit einem
anderen berechtigten Konto ausschließlich lesen:

```bash
read -r -p "Nextcloud-Adresse (https://…): " korbiva_url
python3 nextcloud/tests/pilot_smoke.py "$korbiva_url" --read-only
```

Dieser Abruf gibt Version, Artikelzahl und Zahl der Häkchen aus. Der
sichtbare Live-Abgleich auf einem zweiten Handy folgt, sobald es verfügbar
ist. Die Android-Anbindung ist vorerst ein Beta-Profil für diese acht
Testartikel. Eine Migration des normalen Einkaufsbestands folgt separat.

## Erste Android-Beobachtung mit Beta16

Der Betreiber bestätigt am 07.12.2026 auf einem Handy zunächst einen Stapel
mit vier Aufträgen, vier Bestätigungen, null Konflikten und 231 ms API-Zeit
bei Version 18. Die Kontrollabfrage über das zweite Konto las später
Version 20 mit acht offenen Artikeln. Ausgehend von diesem Stand bestätigte
Beta16 acht Aufträge in einem einzigen Stapel ohne Konflikte in 236 ms
und zeigte Version 28 mit acht abgehakten Artikeln. Die Messung erfasst
nur den API-Aufruf. Der Betreiber bestätigte anschließend, dass die
lesende Terminalabfrage mit einem zweiten Konto dieselbe Version 28 und
alle acht Häkchen zeigte. Der sichtbare Abgleich zwischen zwei Handys und
dessen Dauer bleiben offen.

Die Häkchen verfärbten sich während der regelmäßigen Versionsabfrage. Beta16
hat auch für diesen reinen Lesezugriff die Eingabe kurz gesperrt. Die Sperre wird
jetzt auf das erste Laden und den Zeitraum von der Stapelsicherung bis zum
bestätigten Abgleich beschränkt. Der Hintergrundabruf einer bereits geladenen
Liste lässt die Häkchen bedienbar.
