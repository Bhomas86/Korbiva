# Korbiva – Nextcloud-API-Test (nur lesend)

**Stand:** 12.11.2026  
**Status:** Prüfskript erstellt, **noch nicht auf der privaten Nextcloud ausgeführt**. Keine Schreib-/LOCK-Tests.

## Vorbereitung

- Nextcloud-LXC oder anderes Gerät mit **Python 3** und regulärem HTTPS-Zugriff auf deine Nextcloud.
- Ein Nextcloud-Konto mit App-Passwort. Das Passwort **nur im Terminal** eingeben, nicht in GitHub oder Chat posten.
- Für vollständigen Zwei-Konten-Test das Skript danach mit dem zweiten eigenen Nextcloud-Benutzer ausführen.

## Ausführung

Nach Klonen/Aktualisieren des **privaten** GitHub-Repositories `Bhomas86/Korbiva` im lokalen Projektverzeichnis:

```bash
python3 tools/nextcloud_api_check.py --dav
```

Das Skript fragt die HTTPS-Serveradresse, den Benutzer und ein App-Passwort interaktiv ab. Das Passwort wird unsichtbar eingegeben. Bei mehreren sichtbaren Tabellen prüft es exemplarisch die **erste zugängliche Tabelle**. Für eine bestimmte Tabellen-ID und die Leserechte bei Tabellenfreigaben:

```bash
python3 tools/nextcloud_api_check.py --table-id 123 --shares --dav
```

`123` ist nur ein **Platzhalter**. Die echten Tabellen-IDs zeigt die erste Ausgabe; die Freigabenabfrage benötigt möglicherweise das Manage-Recht. `--url` und `--user` sind optional, für Passwörter gibt es **absichtlich keinen Kommandozeilen-Parameter**.

## Was getestet wird

| Prüfschritt | Zugriff | Aussage |
| --- | --- | --- |
| Serverstatus | `GET /status.php` | Version und Erreichbarkeit |
| Capabilities | `GET /ocs/v2.php/cloud/capabilities?format=json` | OCS und verfügbare Tables-/Files-Locking-Merkmale |
| Tabellen | `GET /apps/tables/api/1/tables` | Sichtbare Tabellen für dieses Konto |
| Tabellenschema | `GET /apps/tables/api/1/tables/{id}/scheme` | Schemazugriff |
| Spalten | `GET /apps/tables/api/1/tables/{id}/columns` | Spalten-API |
| Zeilen | `GET /apps/tables/api/1/tables/{id}/rows?limit=1&offset=0` | Lesen einer vorhandenen Zeile, ohne ihren Inhalt auszugeben |
| Freigaben (optional) | `GET /apps/tables/api/1/tables/{id}/shares` | Lesbare Freigaben, **Manage-Recht kann nötig sein** |
| WebDAV (optional) | `PROPFIND /remote.php/dav/` | Generelle WebDAV-Antwort, **kein** LOCK-Test |

Wenn ein Server Pretty-URL-Routing nicht aktiviert hat, wird bei einem 404 der Tabellenliste zusätzlich `/index.php/apps/tables/api/1/tables` versucht. HTTPS-Zertifikate werden geprüft; Weiterleitungen werden aus Sicherheitsgründen nicht automatisch verfolgt. Der Test nutzt **nur GET/PROPFIND**, zeigt keine Artikelzeilen und gibt keine Zugangsdaten aus.

## Auswertung

- `200` auf der Tabellenliste: authentifizierte Tabellen-API erreichbar.
- Leere Tabellenliste: entweder keine Tabellen vorhanden oder für das Konto keine sichtbar.
- `401`: Anmeldung/App-Passwort überprüfen. `403`: Berechtigung/Freigabe oder Sicherheitskonfiguration überprüfen.
- `403` **nur bei Freigabenabfrage** bedeutet nicht automatisch fehlende Lese-/Schreibrechte für Zeilen.
- PROPFIND erfolgreich: WebDAV erreichbar, **nicht** nachgewiesen ist die gemeinsame Dateiordnerfreigabe für Logos oder gegenseitiges LOCK.
- Verschiedene Tabellen-IDs oder unterschiedlicher Zugriff bei zwei Konten: Freigabe und gewählten gemeinsamen Datenbestand klären.

## Was noch offen bleibt

1. Beide echten Nextcloud-Konten getrennt mit Freigaben vergleichen.
2. CRUD-Tests **nur in einer ausdrücklich genehmigten isolierten Test-Tabelle** – nicht im produktiven Datenbestand.
3. Danach die bereits verschobene WebDAV-LOCK-/UNLOCK-Probe mit zwei Benutzern und einer eigenen Testdatei.
4. Parallele Schreib- und Konflikttests, Retry/Idempotenz, Sitzungsabschluss und Wiederherstellung unter der gewählten getesteten Sperrkoordination.
5. Pagination/Performance bei 3–5-Sekunden-Abgleich einer geöffneten App messen.

**Fazit:** Das Skript bestätigt bei erfolgreicher Ausführung den **lesenden API-Zugriff**. Es liefert **noch keinen Beweis**, dass gleichzeitige Schreiboperationen oder mehrzeilige Einkaufsabschlüsse sicher sind. Siehe [API-PRUEFUNG.md](API-PRUEFUNG.md) und [SCHREIBSPERRE.md](SCHREIBSPERRE.md).
