# Korbiva – Nextcloud-Anmeldung und Rechte
Stand 13.11.2026. **Nextcloud Login Flow v2 bleibt beschlossen; Transport jetzt Nextcloud Files/WebDAV** statt Nextcloud Tables. Technische Details und genaue Freigabestruktur sind vor Produktivbetrieb zu verifizieren.

## Ziel
Einmalig anmelden, anschließend ohne regelmäßige erneute Anmeldung die Einkaufsliste nutzen. Jedes Smartphone und jeder Nextcloud-Benutzer besitzt eigene Zugangsdaten, die serverseitig individuell widerrufen werden können. Korbiva enthält im Auslieferungszustand keine Nextcloud-Adresse, keine Benutzerkennung und keine Zugangsdaten.

## Ersteinrichtung
1. Nutzer gibt seine eigene öffentlich erreichbare **HTTPS-Nextcloud-Adresse** ein.
2. App startet den offiziellen **Nextcloud Login Flow v2**, öffnet die erhaltene Login-URL im Standardbrowser.
3. Nutzer meldet sich mit vorhandenen Nextcloud-Zugangsdaten und gegebenenfalls 2FA an und autorisiert Korbiva.
4. Die App erhält für diese Anmeldung `server`, `loginName` und ein **langfristiges, gerätespezifisches `appPassword`**. Es ist kein regelmäßig neu zu beschaffendes OAuth-Access-Token. Der kurzfristige Login-Flow-`poll`-Token ist nur Teil der **Erstanmeldung**, nicht der laufende Zugriff.
5. App speichert den gerätespezifischen Schlüssel sicher auf dem Endgerät (Android-Keystore-gestützte Verschlüsselung), verwendet ihn für autorisierte API-Anfragen und prüft den Zugriff auf die gemeinsamen Daten.
6. Beim Austausch des S10 erfolgt eine neue Anmeldung auf dem Ersatzgerät; der alte App-Token kann separat in Nextcloud widerrufen werden.

## Langfristige Anmeldung
- **Beschlossen:** Kein Login bei jedem Start. Angemeldet bleiben, bis der Benutzer sich abmeldet, der Zugriff serverseitig entzogen wird oder ein Token ungültig wird.
- Nextcloud kann **lange ungenutzte** App-Passwörter automatisiert löschen (laut Administrationsdokumentation standardmäßig nach 365 Tagen ohne Nutzung, serverseitig konfigurierbar). Daher keine Zusage, ein Token könne niemals ablaufen.
- Jeder Nutzer verwendet **sein eigenes** Nextcloud-Konto und einen gerätespezifischen App-Token. Keine gemeinsame Passwortweitergabe.
- App-Adresse und autorisierte Identität sind ausschließlich lokale, nach der Anmeldung erfasste Einstellungen, keine fest einprogrammierten Defaults.
- Gespeicherte Tokens nicht in Logs, Telemetrie, Crashreports, Git, Backups ungeschützt oder Android Auto Backup übernehmen; Backup-/Restore-Ausschluss prüfen.

## Fehler- und Sicherheitsfälle
| Situation | Soll-Verhalten |
| --- | --- |
| App schließen | Kein Hintergrund-Polling; Token bleibt lokal für den nächsten Start gespeichert |
| App neu öffnen | Mit vorhandenem App-Passwort versuchen; bei Erfolg aktuelle Daten laden |
| Vorübergehend keine Verbindung | Zuletzt geladene Liste sichtbar, aber **schreibgeschützt** und als möglicherweise veraltet markiert; kein voreiliges Löschen von Tokens |
| Anmeldedaten dauerhaft ungültig (z. B. widerrufen) | Erklärung anzeigen, erneute Anmeldung über Login Flow v2 anbieten; sensible Daten nicht ungeprüft an eine andere Identität weitergeben |
| Freigaberechte entzogen | Schreib-/Lesezugriff verweigern und nicht mehr berechtigte lokal gecachte Daten sicher entfernen; neue Freigabe erfordert erneute Berechtigungsprüfung |
| Manuelle Abmeldung | Wenn online, eigenes App-Passwort serverseitig widerrufen; unabhängig vom Serverergebnis lokales Token und lokale Einkaufsdaten löschen; ggf. fehlgeschlagenen Serverwiderruf kenntlich machen |
| Geräteverlust | Token kann in Nextcloud beim betreffenden Gerät widerrufen werden; verlorenes Gerät muss keinen physischen Zugriff mehr haben |
| Benutzerwechsel am selben Handy | Alte Identität und deren lokale Daten bereinigen, dann neue Kontoautorisierung verlangen |

## Berechtigungstrennung für neue Sync-API v1

- Das eigene App-Passwort berechtigt das Handy zu **Nextcloud WebDAV**, nicht zum direkten Zugriff auf die SQLite-Datenbank. URLs/Dateipfade/Schema siehe [SYNC-API-V1.md](SYNC-API-V1.md).
- **Jedes Gerät darf nur seine eigene Inbox beschreiben**, seinen gültigen Snapshots/Receipts lesen; **nur der Worker** darf bestätigte Snapshots und Receipts ändern. Diese Rechte müssen serverseitig über echte Freigaben/ACLs erzwungen werden. Eine bloße `device_id` im JSON ist **keine Authentifizierung**.
- Der Worker bekommt eine **separate** Nextcloud-Identität oder dediziertes Worker-App-Passwort, das ausschließlich auf dem LXC in systemd Credential bzw. einer mit `0600` geschützten Datei gespeichert wird. Dieses Passwort niemals auf dem Android-Gerät hinterlegen oder mit Endnutzern teilen.
- Ein einzelner gemeinsamer editierbarer Pilotordner funktioniert für Tests, erfüllt diese Anforderungen aber **nicht**. Keine Produktivfreigabe ohne nachgewiesene Identitäts-/Schreibrechte.
- Session-Wechsel/Abmeldung muss den lokalen Cache, Account-spezifische Outbox und Gerätezuordnung getrennt bereinigen, damit nicht aus Versehen Aufträge unter einer neuen Identität neu verwendet werden.

## Sicherheit und Implementierung
- Offiziellen Nextcloud Login Flow v2 verwenden, keine selbst gebaute Passwortabfrage.
- Ausschließlich geprüfte HTTPS-Verbindungen; keine unsichere Zertifikatsumgehung für produktive Server.
- Berechtigungen für die gemeinsam genutzten Daten **auf dem Server bei jedem relevanten API-Aufruf** prüfen.
- Temporäre Netzwerkfehler von 401/403-Fehlern unterscheiden; 401 nicht blind als Netzwerkfehler behandeln und 403 nicht immer als ungültigen Token interpretieren.
- App-Passwort gemäß offizieller Nextcloud-API verwenden. Bei Abmeldung nach Möglichkeit das Nextcloud-App-Passwort-DELETE-Endpunkt verwenden.
- Android-Sicherheitsprüfung und Zweigerätetests als Voraussetzung vor Veröffentlichung.

## Offizielle Dokumentation
- Login Flow v2: https://docs.nextcloud.com/server/stable/developer_manual/client_apis/LoginFlow/index.html
- Nextcloud App-Passwörter und automatische Bereinigung: https://docs.nextcloud.com/server/stable/admin_manual/configuration_user/authentication.html
