# Korbiva – Kotlin-API-Anbindung

**Stand:** 12.11.2026. **Status:** Eigenständiges Kotlin/JVM-Modul auf einem Entwicklungsbranch; noch **nicht** auf der privaten Nextcloud und noch **nicht** in Android getestet. Es greift nicht auf den Produktionsserver zu.

## Enthaltene Bausteine

- `NextcloudEndpoint`: Benutzer gibt eine HTTPS-Serveradresse ein, optional mit Nextcloud-Unterverzeichnis. Keine Adresse fest im Quelltext.
- `LoginFlowV2`: anonymer POST an `index.php/login/v2`, Browser-URL und einmaligen Poll-Token erhalten. Die Android-App öffnet die URL im **Systembrowser**; die Poll-Abfrage läuft **nur bei geöffneter Anmeldung**, maximal 20 Minuten. Nach Erfolg erhält die App `server`, `loginName` und ein gerätespezifisches `appPassword`.
- `NextcloudCredentials` und `CredentialsStore`: Passwort nur während der laufenden Sitzung im Speicher; der **Android-Keystore-gestützte Speicher** ist eine Schnittstelle und muss erst im Android-Projekt implementiert werden. Kein SharedPreferences-Klartext.
- `UrlConnectionTransport`: HTTPS mit Standard-Zertifikatsprüfung, keine automatischen Redirects, Zeitlimits, maximal 2 MiB Antwort und keine vertraulichen Daten in Exceptions/`toString()`.
- `NextcloudTables`: **ausschließlich GET** für Tabellen, Schema, Spalten, paginierte Zeilen, Einzelzeile und Freigaben. OCS-Benutzer/Capabilities als optionale Diagnose.
- `KorbivaTableDiscovery`: erwartete zehn Korbiva-Tabellennamen erkennen; fehlen Tabellen oder sind Namen doppelt, erfolgt **keine stille Auswahl** und keine automatische Erstellung.
- Tests mit simulierten HTTP-Antworten für Adressvalidierung, Login-Polling, API-Routing, Berechtigungsfehler und doppelte Tabellennamen.

## Testen

Im privaten Repo-Checkout **mit Java 17 und Gradle**:

```bash
gradle -p api-client test
```

Das Modul hat bewusst **noch keinen Android-App-Scaffold und keinen Gradle-Wrapper**. **Aktualisierung 12.11.2026:** Die Kotlin- und Testquellen wurden in GitHub Actions mit **Java 17 und Gradle 8.10.2** erfolgreich kompiliert. Alle **18 Unit-Tests** liefen erfolgreich durch ([Workflow-Lauf](https://github.com/Bhomas86/Korbiva/actions/runs/43280251867)). Dies sind **isolierte Tests mit simulierten HTTP-Antworten**, kein Live-Test der privaten Nextcloud. Der Branch bleibt bis zum Review als Draft PR bestehen.

## Bindung der Korbiva-Datenfelder

Der neue [Schema-v1-Vertrag und seine Feldmatrix](TABLES-SPALTENMAPPING.md) definieren zehn fachliche Tabellen, Pflicht-/optionale Spalten sowie `technicalName`/`type`/`subtype`. `NextcloudTables.inspectKorbivaSchema()` fragt Schema-Kandidaten lesend ab; `NextcloudTables.mappedRows(...)` entschlüsselt die Zahlen-IDs der Zeilenzellen über den geprüften Vertrag. Fehlende/mehrdeutige Felder und inkompatible Datentypen blockieren die Zuordnung. Die letzte Auswahl der geteilten Instanz und ihre Freigaben erfordern weiterhin den echten Zwei-Konten-Test. Ein `null` bei Mengen ist korrekt und wird nicht zu 1. Der bisherige API-Client bleibt **ausschließlich lesend**.

## API-Endpunkte

| Zweck | Methode / relativer Pfad |
| --- | --- |
| Login starten | `POST index.php/login/v2` (ohne Auth) |
| Login prüfen | `POST poll.endpoint` aus Serverantwort (Formularfeld `token`, ohne Auth) |
| Tabellen | `GET apps/tables/api/1/tables` |
| Tabelle/Schema | `GET apps/tables/api/1/tables/{id}` und `/scheme` |
| Spalten | `GET apps/tables/api/1/tables/{id}/columns` |
| Zeilen | `GET apps/tables/api/1/tables/{id}/rows?limit=50&offset=0` |
| Zeile | `GET apps/tables/api/1/rows/{id}` |
| Freigaben (Manage-Recht) | `GET apps/tables/api/1/tables/{id}/shares` |
| Benutzer/Capabilities | `GET ocs/v2.php/cloud/user?format=json`, `cloud/capabilities?format=json` |

Wenn die Tabellenliste unter Pretty URLs `404` liefert, versucht der Client **nur dann** `index.php/apps/tables/api/1/...`. Ein `401` oder `403` löst **keinen Fallback** aus. Standard- und OCS-JSON-Antworten werden unterstützt; unerwartete Antworten sind Fehler.

## Geplante Android-Einbindung

1. Auf der freigegebenen Anmeldeseite HTTPS-Adresse erfassen. `LoginFlowV2.begin()` im Hintergrund-Thread aufrufen, die Browser-URL öffnen.
2. Solange der Anmeldebildschirm sichtbar ist, `poll(session)` aus einem Coroutine-Job abfragen. Dieser Job wird beim Verlassen der Seite beendet. **Keine Hintergrundsynchronisierung**, keine dauernden Poll-Aufrufe nach Ablauf.
3. `Authorized.credentials` im Android-Keystore-gestützten Speicher sichern; die konkrete Adapterimplementierung ist ein separater Android-Auftrag.
4. Nach sicherer Anmeldung `NextcloudTables(credentials, transport).listTables()` und `KorbivaTableDiscovery.inspect(...)` verwenden. Die tatsächlichen Tables-IDs und fachlichen Spalten-IDs erst nach einem Live-Schema-Test zuordnen.
5. Gemeinsame Tabellen für Benutzer A und B **separat** freigeben und prüfen. Tabellenfreigaben ersetzen **nicht** die Dateifreigabe des späteren Logo-Ordners.
6. Nur erfolgreich verifizierte Listen in die Startseite übernehmen; bei Offline/403 keine scheinbar leere Liste ausgeben.

## Warum noch keine Schreibzugriffe?

Tables v1 besitzt CRUD-Routen, aber keine nachgewiesene atomare Revisionsbedingung, kein sicheres Delta-Inkrement und keine Transaktion über die gesamte Kaufabwicklung. Die für Korbiva nötigen Schreiboperationen (Artikel hinzufügen, Menge erhöhen, gemeinsames Abhaken, Abschluss, Wiederherstellung) dürfen erst nach einem **isolierten Zwei-Benutzer-Test** der gewählten Sperrstrategie und nach Implementierung des Operationsjournals verwendet werden.

- Erst den vorhandenen [nur lesenden Live-API-Test](API-READONLY-TEST.md) für beide Konten ausführen.
- Dann auf ausdrücklich freigegebenen Testdaten den WebDAV-Dateilock oder die Zwei-Flag-Alternative sowie Konkurrenz-/Crash-/Timeoutfälle testen.
- Danach verifizierte Tabellen- und Spalten-IDs, Schreibrechte, Seitengrößen und Response-Formate in das Android-Repository übernehmen. Keine produktiven Tabellen automatisch erzeugen.
- Neuste v2-API ist nicht blind austauschbar: [Issue #3261](https://github.com/nextcloud/tables/issues/3261) berichtet ein Row-Update-Formatproblem, Stand 11.11.2026.

## Quellen

- [Nextcloud Login Flow v2](https://docs.nextcloud.com/server/stable/developer_manual/client_apis/LoginFlow/index.html)
- [Nextcloud OCS API](https://docs.nextcloud.com/server/stable/developer_manual/client_apis/OCS/ocs-api-overview.html)
- [Tables-Routen v2.4.0](https://github.com/nextcloud/tables/blob/v2.4.0/appinfo/routes.php)
- [Tables API v1 Controller v2.4.0](https://github.com/nextcloud/tables/blob/v2.4.0/lib/Controller/Api1Controller.php)
- [Datenmodell](DATENMODELL.md) · [Schreibkoordination](SCHREIBSPERRE.md)
