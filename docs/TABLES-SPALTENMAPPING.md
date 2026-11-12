# Korbiva – Spaltenzuordnung zu Nextcloud Tables

**Schema-Vertrag:** Version 1, ausgearbeitet am 12.11.2026. **Noch keine Tabellen auf der produktiven Nextcloud angelegt und keine Live-Prüfung.** Fachliche Quelle ist [DATENMODELL.md](DATENMODELL.md); Code in [KorbivaSchemaContract.kt](../api-client/src/main/kotlin/de/korbiva/nextcloud/KorbivaSchemaContract.kt), [KorbivaSchemaResolver.kt](../api-client/src/main/kotlin/de/korbiva/nextcloud/KorbivaSchemaResolver.kt) und [KorbivaRowDecoder.kt](../api-client/src/main/kotlin/de/korbiva/nextcloud/KorbivaRowDecoder.kt).

## Prinzip der Zuordnung

1. Der Client fragt mit dem eigenen Nextcloud-App-Passwort die sichtbaren Tables-Tabellen ab und sucht die zehn fachlichen **Tabellentitel**. Titelvergleich ist nur ein **Kandidat**, noch keine bestätigte Auswahl des gemeinsamen Datenbestands.
2. Für jede eindeutige Tabelle werden ihre Spalten per `GET /apps/tables/api/1/tables/{tableId}/columns` gelesen.
3. Pro Spalte werden die tatsächlich gemeldete `id`, `tableId`, `technicalName`, `type` und `subtype` geprüft. **Nur** der exakte `technicalName` wird dem fachlichen Feld zugeordnet. Der frei übersetzbare Anzeigename `title` dient ausdrücklich **nicht** als Fallback. Keine im App-Code feststehenden numerischen Spalten-IDs.
4. Fehlende Pflichtspalten, doppelte Technical Names, doppelte IDs, eine falsche Tabellenzuordnung oder unpassende Datentypen sind **blockierende Fehler**. Fehlende optionale Spalten sind nur Warnungen. Ohne kompatibles Schema darf die App keine scheinbar leere Liste zeigen.
5. Selbst ein vollständiges Schema bestätigt **nicht**, dass beide Nextcloud-Konten denselben Datenbestand verwenden. Die Auswahl der richtigen geteilten Tabellen-IDs und Freigaben wird separat geprüft und beim Einrichten bestätigt.
6. Diese Validierung ermöglicht **nur lesende** Zugriffe. Schreibrechte, gegenseitiges Locking, Journaling und Konfliktsicherheit sind damit nicht bewiesen.

**Datentypen für Vertrag v1:** `text` für UUIDs, Namen und Zustands-Codes wie `open` oder `closed`; `number` für Mengen und Zähler; `datetime` für Zeitpunkte; `selection` mit `subtype=check` für Wahr/Falsch. Die Statuswerte sind einfache Text-Codes, keine Nextcloud-Selection-Optionen mit eigenen IDs.

**Wichtig:** „Pflichtspalte“ heißt nur, dass die **Spalte vorhanden** sein muss. Der **Wert einer einzelnen Tabellenzeile darf trotzdem `null` sein**, beispielsweise `quantity`, `quantity_purchased`, `current_trip_uuid`, `finished_at` oder `source_store_uuid`. Eine unbekannte Menge wird niemals automatisch zu 1 oder 0.

## Vollständiger Vorschlag: zehn Tabellen

| Tabelle | Schema-Pflichtspalten | Optionale Spalten |
| --- | --- | --- |
| **Geschäfte** | `store_uuid` (text), `name` (text), `name_normalized` (text), `active` (selection/check) | `website_url` (text), `logo_file_path` (text), `logo_revision` (text), `logo_source_url` (text), `logo_updated_at` (datetime), `created_at` (datetime) |
| **Artikel** | `product_uuid` (text), `name` (text), `name_normalized` (text), `active` (selection/check) | `aliases` (text), `created_at` (datetime), `updated_at` (datetime) |
| **Einheiten** | `unit_uuid` (text), `name` (text), `symbol` (text), `dimension` (text), `active` (selection/check) | `base_factor` (number) |
| **Artikel-Einheiten** | `product_unit_uuid` (text), `product_uuid` (text), `unit_uuid` (text), `is_default` (selection/check) | `last_used_at` (datetime) |
| **Einkaufsposten** | `entry_uuid` (text), `product_uuid` (text), `list_type` (text), `store_uuid` (text), `quantity` (number), `unit_uuid` (text), `status` (text), `current_trip_uuid` (text), `revision` (number), `last_operation_uuid` (text) | `created_at` (datetime), `updated_at` (datetime), `created_by` (text), `updated_by` (text) |
| **Einkäufe** | `trip_uuid` (text), `store_uuid` (text), `state` (text), `started_at` (datetime), `finished_at` (datetime), `restored_at` (datetime), `finished_by` (text), `operation_uuid` (text) | — |
| **Einkaufspositionen** | `trip_item_uuid` (text), `trip_uuid` (text), `purchase_group_uuid` (text), `source_entry_uuid` (text), `product_uuid` (text), `product_name_snapshot` (text), `source_list_type` (text), `source_store_uuid` (text), `quantity_purchased` (number), `unit_uuid` (text), `check_order` (number), `checked_at` (datetime), `state` (text), `last_operation_uuid` (text) | — |
| **Ereignisse** | `event_uuid` (text), `event_type` (text), `product_uuid` (text), `store_context_uuid` (text), `list_type` (text), `trip_uuid` (text), `planning_session_uuid` (text), `actor_user_id` (text), `occurred_at` (datetime), `sequence_index` (number), `operation_uuid` (text) | `valid_for_learning` (selection/check) |
| **Operationen** | `operation_uuid` (text), `action_type` (text), `target_uuid` (text), `state` (text), `step_index` (number), `created_at` (datetime), `updated_at` (datetime), `actor_user_id` (text), `payload` (text) | — |
| **Teilnahmen** | `presence_uuid` (text), `trip_uuid` (text), `user_id` (text), `display_initials` (text), `active` (selection/check), `last_seen_at` (datetime) | — |

**Optionale elfte Tabelle `Steuerung`:** Erst erforderlich, falls nach realen Tests das Zwei-Flag-Sperrprotokoll gewählt wird. Sie enthält zwei Zahlenspalten `lock_a` und `lock_b`. Der normale Lese-Resolver erwartet diese Tabelle **nicht**. Die reine Schemaexistenz beweist keine sichere Sperre.

## Zeilenformat und Metadaten

Das Nextcloud-Tables-Row-JSON enthält eine numerische Zeilen-ID, Tabellen-ID und eine Liste `data = [{columnId, value}, …]`. Der neue Row-Decoder verbindet `columnId` mit den **zuvor geprüften** Feldzuordnungen. Er erkennt unzulässige Tabellen-IDs und doppelte Zellen. Nicht gesetzte Werte und `JsonNull` werden unterschieden; Zahlen werden mit `BigDecimal` und nicht als unpräzise `Double` verarbeitet.

Nextcloud liefert teilweise schon Zeilenmetadaten wie `createdAt`, `lastEditAt`, `createdBy`, `lastEditBy`. Optionale eigene Felder wie `created_at` können eventuell daraus abgeleitet werden. Geschäftlich bedeutende Zeiten (`checked_at`, `occurred_at`) bleiben explizit.

Beispiel nur mit **erfundenen** IDs:

```json
{"id":88,"tableId":12,"data":[
  {"columnId":101,"value":"milch-uuid"},
  {"columnId":102,"value":null}
]}
```

Hat die Schemaantwort der Tabelle 12 die Zuordnung `101 → product_uuid`, `102 → quantity` ergeben, liest Korbiva `product_uuid="milch-uuid"`, `quantity=null`, nicht `1`.

## Verwendung im Kotlin-Client

```kotlin
val api = NextcloudTables(credentials, transport)
val report = api.inspectKorbivaSchema()
if (report.schemaCompatible) {
    // ZUSÄTZLICH den richtigen geteilten Datenbestand explizit bestätigen.
    val table = report.requireCompatibleForReading().getValue("Einkaufsposten")
    val rows = api.mappedRows(table, limit = 50, offset = 0)
} else {
    // Schemafehler anzeigen; nicht still auf eine leere Liste wechseln.
}
```

Die Prüfung erfolgt bei Ersteinrichtung und bei Schemaänderungen, **nicht bei jedem 3–5-Sekunden-Polling**. Caches sind bei geänderter Schema-/Tabellen-ID ungültig. Die bestehende Offline-v1-Regel (zuletzt geladene Daten nur lesen) bleibt bestehen.

## Tests / nächste Freigabe

Es existieren synthetische Tests für abweichende Server-IDs, fehlende/doppelte/falsch typisierte Felder, falsche Tabellenzuordnung, Mengen mit `null`, Dezimalstellen und doppelte Zellen. **GitHub Actions hat am 12.11.2026 alle 18 Unit-Tests mit Java 17/Gradle 8.10.2 erfolgreich ausgeführt** ([Testlauf](https://github.com/Bhomas86/Korbiva/actions/runs/43280251867)). Es sind jedoch ausschließlich **simulierte API-Antworten**; die tatsächlich installierten Nextcloud-Tabellen und ihre IDs konnten noch nicht geprüft werden.

Beim späteren Zugriff vom Rechner aus müssen wir mit **beiden** Nextcloud-Konten echte Schemaantworten, Freigaberechte und die gewählte gemeinsame Tables-Instanz validieren. Erst nach isolierten Sperr-/Konflikttests dürfen schreibende Funktionen implementiert werden.

Quellreferenzen: [Tables-v2.4.0-Routen](https://github.com/nextcloud/tables/blob/v2.4.0/appinfo/routes.php), [Spaltenformat](https://github.com/nextcloud/tables/blob/v2.4.0/lib/Db/Column.php), [Zeilenformat](https://github.com/nextcloud/tables/blob/v2.4.0/lib/Db/Row2.php).
