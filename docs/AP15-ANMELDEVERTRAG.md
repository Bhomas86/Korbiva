# AP15 – vorgesehener Anmelde- und Einrichtungsvertrag

Technische Konkretisierung der Nutzerentscheidung; noch keine implementierte
Server-Schnittstelle und keine Betriebsfreigabe.

Die Gruppenzuweisung durch den Administrator ist die Freigabe. Die App verwendet
Nextcloud Login Flow v2 mit eigenem Gerätetoken. Sie benötigt weder ein
Workerpasswort noch eine zweite Administratorbestätigung pro Gerät.

## Anmeldung vor der gemeinsamen Ordnerzuweisung

Der gemeinsame Ordner kann vor der Einrichtung für den Nutzer unsichtbar sein.
Die Anmeldung darf deshalb nicht davon abhängen, dass bereits in diesem Ordner
geschrieben werden kann. Vorgesehener Bootstrap über Nextcloud Files/WebDAV im
persönlichen Nextcloud-Dateibereich des angemeldeten Nutzers: ein abgegrenztes
Korbiva-Anmeldeverzeichnis mit unveränderlicher Geräteanfrage und separater
Statusdatei. Kein neuer öffentlicher Workerport und keine App-Passwörter in
Anfragedateien. Benötigte Schreibrechte im persönlichen Bereich zunächst prüfen;
fehlende Quote oder Rechte verständlich anzeigen.

Eine lokale privilegierte Einrichtungskomponente liest nur die entsprechenden
Anmeldeverzeichnisse der konfigurierten Gruppenmitglieder über Nextcloud-APIs.
Der native Benutzer-Dateibereich bestimmt die UID des Antragstellers. Eine
mitgesendete UID oder gleichnamige Datei aus einem gemeinsam beschreibbaren
Ordner ist ausdrücklich kein Identitätsnachweis. Der eingeschränkte normale
Worker erhält keinen allgemeinen Zugriff auf persönliche Dateien.

Die Anfrage bindet eine neue zufällige Gerätekennung, eine zufällige Anfrage-ID,
die Protokollversion und den gewünschten konfigurierten Bestand. Größen,
Gerätezahl, Dateinamen und Verarbeitungsfrequenz begrenzen. Den eingegebenen
Ordnernamen nur innerhalb der zuvor administrativ gebundenen Gruppen-/Bestands-
Zuordnung auflösen; keine beliebigen Serverpfade/Ordner anlegen. Wiederholung
mit gleicher ID und gleichen Bytes ist idempotent; geänderte Bytes oder eine
bereits fremd gebundene Gerätekennung führen zum sichtbaren Konflikt.

## Einrichtungsreihenfolge

1. Aktuellen nativen Benutzerstatus, Gruppenmitgliedschaft und Bestandsbindung prüfen.
2. Zuweisung des gemeinsamen Ordners und erforderliche Geräte-Unterordner/ACLs
   idempotent einrichten, private administrative Fortschrittsakte führen.
3. Effektive Rechte aus frischen Nextcloud-Prozessen prüfen; vor Aktivierung erneut
   Mitgliedschaft prüfen. Teilfehler dürfen keine Schreibfreigabe behaupten.
4. Verifizierte UID-/Gerätebindung an den Single-Writer übergeben, seine tatsächliche
   Bestätigung abwarten und erst danach den Anmeldestatus als bereit veröffentlichen.
   Die App muss den bestätigten Zustand und ihre eigenen effektiven Rechte laden.

Status entspricht den vier Nutzer-Schritten mit Zeitpunkt und tatsächlichem
Worker-Heartbeat. Keine simulierten Erfolgsstufen oder fester Countdown. Bei
Unterbrechung erneute Prüfung des Iststands statt Datenreset oder doppelter Anlage.

Gruppenentzug sperrt die native Freigabe und Geräte-Schreibberechtigung. Die
Einrichtungskomponente muss Änderungen mit der Verarbeitung koordinieren; eine
bereits bestätigte Operation bleibt historisch erhalten. Offline bereits geladene
Daten können nicht rückwirkend aus einem ausgeschalteten Gerät entfernt werden.

## Noch erforderliche Integration

Die persönlichen Anmeldeverzeichnisse, der native Scan, die automatische
Groupfolders-Zuweisung und der Android-Einrichtungsdialog sind noch zu implementieren
und als zusammenhängender Rechte-/Wiederaufnahmetest zu prüfen. Die bisherigen
AP12-Adapter sind versionsgebunden und werden nicht global geöffnet. Vor der
Implementierung die installierte Nextcloud-/Groupfolders-Version bestätigen.
