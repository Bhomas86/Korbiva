# AP15 – Betrieb, Installation und übernommene Korrekturen

Begonnen am18.11.2026 auf Nutzerauftrag nach dem Merge von PR34.
Gedankenstufe mittel; Änderungen als gemeinsames Paket sammeln, lokale
Prüfungen zuerst, Actions erst für den abschließend prüfbaren Stand.

## Bestätigter Plattformumfang

Der Worker wird zunächst auf demselben Linux-Server wie Nextcloud installiert.
Privilegierte Einrichtung über lokale Nextcloud-APIs/occ ist vom laufenden
eingeschränkten WebDAV-Worker zu trennen. Keine Installation auf dem echten
Server durch die Codearbeit; bestehende Dienste und Datenbestände erhalten.
Der Installer fragt Worker-Konto und App-Passwort verdeckt ab, bindet genau
einen Nextcloud-Bestand und führt vor Änderungen eine lesende Vorschau aus.
Einmalige Verwaltungsrechte dürfen nicht als dauerhafte Workerrechte enden.
Die Anforderungen aus AP15-ORDNER-UND-RECHTE.md bleiben verbindlich, insbesondere
frische Prozesse für ACL-Nachprüfung und private, wiederaufnehmbare Journale.

Noch zur Nutzerentscheidung vorgelegt: eigene Nextcloud-Anmeldung des neuen
Geräts mit einmaliger ausdrücklicher Verwalterfreigabe, anschließend automatische
Einrichtung seiner Ordner/Rechte; als Alternative Einladungscode. Vor der
Entscheidung keine automatische Zulassung unbekannter Geräte implementieren.

## Übernommene Gerätenachweise Beta12

- Tastatur/Hinzufügen und Tastatur-OK vom Nutzer als funktionierend bestätigt.
- Android-Zurück führt zum vorherigen Menü: bestätigt.
- Sofortiger lokaler Abschluss: bestätigt; Nutzer empfindet Verarbeitung
  weiterhin als sequenziell. Innerhalb desselben Trips besteht eine echte
  Revisionsabhängigkeit; nicht durch spekulative Folgeoperationen umgehen.
- Worker mit PR34-Korrektur läuft wieder; gemeldeter Stand1459 in Leerlaufzyklen.
  Logo wird geladen/gespeichert, bleibt nach Online-Neustart, Logo-Wechsel bleibt
  erhalten und das zweite Konto lädt die Änderung: jeweils Nutzerbestätigung.
- Offline-Logos fehlen: fehlgeschlagen. Ob nur das Logo oder weitere gespeicherte
  Daten fehlen, wurde nicht beantwortet; keinen vollständigen Cacheverlust behaupten.
- Einheiten-Nachtest fehlgeschlagen, vom Nutzer ausdrücklich zurückgestellt.
  Saubere Produktivdaten sind kein Nachweis einer behobenen Einheitenänderung.
- Ähnliche Schreibweisen sollen als auswählbare Vorschläge erscheinen;
  keine automatische Produktzusammenführung. Einzelne Vorschläge per Wischgeste
  ausblenden bleibt die separate, hinsichtlich Dauer ungeklärte Komfortidee.

## Erste Korrekturen im Arbeitsbranch

Offline-Logo: StoreBadge stößt den Cacheabruf auch ohne Onlinebestätigung an.
LogoFiles prüft zuerst konten-/datasetgebundene Bytes und SHA256; ein neuer
Netzabruf ist ausschließlich bei aktiver und online bestätigter App erlaubt.

Suche: Zusätzlicher Vergleich für Umlaut-/Ersatzschreibweisen und ß/ss.
Originalname, Produktidentität und Katalog bleiben unverändert; exakte Namen
haben Vorrang. Der gemeldete Fall Apfel/Äpfel ist zusätzlich am Gerät nachzutesten;
aus einer erfolgreichen Funktionsprüfung keine bewiesene bisherige UI-Ursache ableiten.

## Noch im Paket umzusetzen und zu prüfen

Installer mit unterstützten Nextcloud-/Groupfolders-Versionen, verdeckter
Credential-Erfassung, lokalem Dienstkonto und systemd-Konfiguration; Updates und
Rollbacks ohne Datenreset oder zweiten Writer. Gerätezulassung entsprechend der
noch offenen Auswahl, administrative Rechteprüfung und Wiederaufnahme nach
Teilfehlern. Backup/Restore über SQLite-Backup-API, Monitoring und verständliche
Diagnose. Abhängige Einkaufsfolge auf sichere Verkürzung von Pollpausen prüfen.

Noch keine AP15-Abnahme, keine neue APK und keine produktive Betriebsfreigabe.
