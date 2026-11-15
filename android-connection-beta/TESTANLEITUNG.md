# T-15: Anmeldung und Lesen auf zwei Handys

Diese rekonstruierte Beta prüft den lesenden Zugang. Sie schließt AP-10 nicht automatisch ab; Ergebnisse müssen dem neuen APK-/Quellstand zugeordnet werden. Keine Schreib-/Presence-/AP-12-Abnahme daraus ableiten.

## Vorbereitung

1. Auf dem ausgewählten S10 und S25 jeweils dieselbe veröffentlichte APK installieren. Tatsächliches Modell, Android-/Build-Version, APK-SHA-256 und Quellcommit aus BUILD-INFO festhalten. Eine eventuell schon installierte andere Korbiva-App nicht löschen.
2. Den bestehenden isolierten Fachtestbestand aus dem erfolgreichen Labor verwenden; kein neues Labor und keine neuen Serverordner anlegen. Der lesende Test verändert weder Inbox noch Fachbestand. Nicht mit den Python-Testgeräten schreiben.
3. Jedes Handy verwendet sein eigenes Nextcloud-Konto. HTTPS-Nextcloud-Basisadresse und den für dieses Konto sichtbaren relativen Syncordner bereithalten. Der Ordner enthält `state/current.json`; nicht diese Datei selbst als Ordner angeben.

## Prüffolge

| Fall | Aktion | Erwartung |
| --- | --- | --- |
| A | Auf Handy A Adresse/Ordner eingeben, „Mit Nextcloud anmelden“, im Browser Konto A autorisieren und zur App wechseln. | Eigenes Konto, bestätigte Verbindung. Keine Passwortabfrage in der App. |
| B | Auf Handy B mit Konto B ebenso anmelden. Im Browser gegebenenfalls vorher bewusst das richtige Konto wählen. | Andere OCS-Kennung; Dataset, Version und Snapshot-Prüfsumme stimmen bei unverändertem Bestand überein. |
| C | App vollständig beenden und wieder öffnen. | Kein erneuter Login nötig; zunächst gespeicherter, danach online bestätigter Stand. |
| D | Flugmodus aktivieren und erneut prüfen; danach App neu öffnen. | Gespeicherter Stand bleibt als veraltet/nur lesbar sichtbar, kein falsches Online-Ergebnis. |
| E | Flugmodus ausschalten, App im Vordergrund lassen. | Automatischer lesender Abgleich wird wieder aufgenommen. |
| F | Auf A „Dieses Gerät abmelden“ bestätigen. | Lokaler Cache/Konto entfernt; eigener Tokenwiderruf bestätigt oder ausdrücklich unbestätigt. B bleibt verbunden; Serverbestand unverändert. |
| G | Auf A mit anderer bewusst gewählter Testidentität anmelden. | Keine Profil-/Datenreste des alten Kontos. Der Browser kann ein zuvor angemeldetes Konto vorschlagen; dort die richtige Identität wählen. |
| H | Nur den für diese Beta erstellten Gerätetoken in Nextcloud widerrufen; dann App erneut prüfen. | HTTP 401 bzw. klarer Rechtefehler, keine veraltete Erfolgsanzeige. Bei 401 lokale Kontodaten entfernt, bei verweigertem DAV-Zugriff lokaler Snapshot entfernt. |

Für den Modell-1-Bestand erscheinen Dataset-ID, Geschäfts-/Produktzähler und Geschäftsnamen. Bei Legacy-Daten nur Versions-/Verbindungsmetadaten; das ist kein vollständiger Fachtest.

Keine neuen Netzwerkabfragen sollen bei geschlossener bzw. im Hintergrund befindlicher App beginnen. Eine bereits laufende Anfrage darf auslaufen. Ein genauer Nachweis hierfür braucht Beobachtung des eigenen Testverkehrs und ist nicht allein durch das sichtbare UI erbracht.

## Ergebnis an ChatGPT zurückmelden

Pro Schritt: `bestanden / fehlgeschlagen / blockiert`, tatsächliches Verhalten und Handy/Android nennen. Bei Fehlern den sichtbaren Wortlaut ohne private Adresse senden. Screenshots dürfen vorher geschwärzt werden; keine Tokens, Kennwörter oder vollständigen privaten Diagnosedateien senden. APK-Hash und Quellcommit sind unkritische technische Nachweise.

```text
APK-SHA256:
Quellcommit:
Gerät A / Android:
Gerät B / Android:
A:
B:
C:
D:
E:
F:
G:
H:
```

Kein Daten-Reset, keine Neuplanung des Labors und keine Wiederholung bereits bestandener Backendtests erforderlich. Die Beta benötigt weder Worker-Passwort noch einen zusätzlichen Serverdienst.
