# Sync v1 – Fachmodell 1 (AP-10a)

**Lokaler Entwicklungsstand, keine Produktionsfreigabe.** Ergänzung zu SYNC-API-V1; JSON-Umschlag/Dateipfade/Receipts bleiben Schema 1. Android erhält weiterhin ausschließlich bestätigte Snapshots. Modellkennung: genau ein `history`-Datensatz mit `record_type=dataset`, `model_version=1`, `id` als beständige Datensatz-UUID. Ohne diesen Marker keine fachliche Einkaufsprojektion freigeben.

## Aktivierung und Migration

Der gemergte Worker-Kern aus `8f99168288dc2a90870a7a1fa2a0c98445ddb739` wird fortgeführt. Seine SQLite-Schemaversion 1 erhält drei additive Tabellen: `domain_objects(kind,id,body)` und `domain_settings(id,active)` und `device_owners(device_id,uid)`. Erstellung in eigener SQLite-Transaktion, keine Änderung vorhandener `entries`, Operationsjournale, Receipts, ACKs oder State-Version. Bestehende Inboxes/Transportpfade bleiben unverändert. Modellversion und SQLite-Version sind unterschiedliche Größen.

Vorhandene Staging-Posten sind zunächst weiterhin Legacy-Daten. Zuerst Katalogobjekte mit denselben IDs und nachweislich richtigen Namen/Einheiten anlegen; dann `catalog.activate` mit `expected_state_version`. Aktivierung prüft alle historischen/aktiven Produkt-, Einheiten- und Geschäftsreferenzen atomar. Nicht auflösbare Referenzen verhindern Aktivierung. Insbesondere keine Namen, Standardmengen oder Einheiten für alte Null-Referenzen erfinden. Solche Bestände erfordern einen separat geprüften Migrationsplan. Schon bestehende Receipts bleiben unverändert wiederholbar. Ab Aktivierung gelten Katalogreferenzen und die neuen Fachregeln.

Kataloganlage und Aktivierung sind selbst journalisierte Mutationen. Dadurch Änderungen im Cloud-Fachzustand stets mit neuer State-Version; reine additive Migration veröffentlicht keine heimliche Fachänderung. Vor echtem Upgrade: SQLite-Backup, Betrieb stoppen, isolierte Wiederherstellung/Migration prüfen und Snapshot vergleichen. Nie eine alte DB auf einen neueren Mount schreiben. Nach ersten neuen Fachmutationen kein Downgrade auf den alten Worker; dann geprüftes Backup/Restore-Verfahren erforderlich. Kein automatisches Deployment aus diesem Paket.

## Snapshotzeilen

Die acht `data`-Arrays bleiben erhalten. IDs sind kanonische UUIDs ohne Trennzeichen, Dezimalwerte Strings, unbekannte Mengen `null`. Keine Kategorien, Filialen oder geparkten Posten.

| Array | Felder |
| --- | --- |
| `stores` | `id`, `name`, positive `revision` |
| `units` | `id`, `name`, `symbol`, `compatibility_key`, positiver `base_factor`, `revision`; Faktoren unveränderlich |
| `products` | `id`, aktueller `name`, `unit_ids`, `default_unit_id`, `revision`; erlaubte Einheiten nur ergänzen |
| `entries` | bisherige `entry_id`, `product_id`, `list_scope`, `store_id`, `quantity`, `unit_id`, `revision`, `removed`; nur `removed=false` ist offen |
| `trips` | `id`, `store_id`, `store_name_fallback`, `state` active/closed/ended_empty, `revision`, `creation_ordinal`, `started_at`, `first_completion_ordinal`, `first_finished_at`, `finished_at`, `completion_revision`, `is_final` |
| `purchased_entries` | `id`, `trip_id`, `product_id`, `product_name_fallback`, `source_entry_id`, `list_scope`, `store_id`, `original_quantity`, verbleibende `quantity`, `returned_quantity`, unveränderlicher `unit_snapshot`, `revision`, `status` checked/archived/cancelled, `checked_at`, `checked_by`, `check_order` |
| `history` | Datensatzmarker sowie Operationsereignisse mit `record_type=operation`, `id` = Operation-ID, `device_id`, `actor_user_id`, vollständiger `operation`, `state_version`, serverseitigem `at`, `planning_session_id` und `planning_capture`, nur betroffene `before_entries`/`after_entries` für konfliktbewusstes Planungs-Undo |
| `presence` | vorerst leer; Vordergrund-Presence/TTL folgt echter Schreibintegration |

Aktuelle Produkt-/Geschäftsnamen auch im Archiv über IDs auflösen; Namensfallback nur bei fehlendem Stammobjekt. Kaufmengen und Einheitensnapshots niemals durch Umbenennen oder neuen Standard umdeuten. Gekaufte Posten sind eigene Quellanteile; `entries.removed` bei vollständigem Kauf bedeutet ausschließlich, dass keine offene Restmenge bleibt. Für Archiv/Undo die Kaufanteile verwenden, keine Posten allein anhand dieses Flags rekonstruieren.

Bei komplett zurückgegebenem beziffertem Kauf kann die verbleibende `quantity` den Wert `"0"` haben, ausschließlich zusammen mit `status=cancelled`; keine offene Nullmenge erzeugen. Ursprüngliche Menge und Rückgabesumme bleiben erhalten. Bei unbestimmtem Kauf original/remaining null, keine implizite 1. `check_order` ist die globale Fachversion des Kaufs; Quellanteile einer Gruppenoperation teilen dieselbe Ordnung.

**Identität/Lernen:** Der Worker vertraut keinem frei mitgesendeten Nutzernamen. Optionale, ausschließlich vom Betreiber gesetzte `[worker.device_owners]`-Konfiguration bindet Geräte an nach OCS-/ACL-Prüfung bestätigte Nutzer-UIDs. Die Zuordnung wird dauerhaft gespeichert; eine bestehende Geräte-ID darf nicht auf einen anderen Nutzer umgebunden werden. Ohne Zuordnung bleiben `actor_user_id` und `checked_by` ausdrücklich null. `planning_complete` und `purchases_complete` im Datensatzmarker bleiben false. Persönliche Lernmodelle bis zur geprüften gerätebezogenen UID-Zuordnung und Abdeckungsprüfung nicht freigeben. Eine Geräte-ID darf nicht als Nutzer-ID ausgegeben werden. Die tatsächliche Konfiguration/OCS-/ACL-Prüfung ist vor echter Schreibfreigabe in AP-11 erforderlich; fehlende Historie ergibt den bestehenden neutralen Fallback.

## Operationen

Alle Felder in jeder Zeile sind Pflichtfelder, unbenutzte Nullable-Felder ausdrücklich null. Alle Änderungen und endgültige Receipts in einer `BEGIN IMMEDIATE`-Transaktion. Fehler nach Teiländerungen rollen zum Savepoint zurück, werden rejected journalisiert und konsumieren die Geräte-Sequenz. Unbekannte/kaputte Umschläge konsumieren keine Sequenz.

| Typ | Fachfelder |
| --- | --- |
| `store.create` | `id`, `name` |
| `unit.create` | `id`, `name`, `symbol`, `compatibility_key`, `base_factor` |
| `product.create` | `id`, `name`, `unit_ids`, `default_unit_id` |
| `store.rename`, `product.rename` | `id`, `expected_revision`, `name` |
| `product.units.set` | `id`, `expected_revision`, `unit_ids`, `default_unit_id`; seit AP14-Korrekturrunde dürfen unbenutzte Zuordnungen entfernt werden. Jede in Posten (auch entfernten) oder Kaufhistorie verwendete Einheit bleibt Pflicht. Einheitendefinitionen und historische Snapshots werden nie verändert. |
| `catalog.activate` | `expected_state_version`; nur einmal, alle Referenzen vorher auflösen |
| `entry.add` | bisherige sieben Fachfelder, optional `planning_session_id` als UUID für persönliche Erfassungssitzungen und `merge_source_revisions` als vollständige ID→Revision-Map aller ausdrücklich zusammenzulegenden fremden Quelllisten; aktive Katalog-/Listenreferenzen prüfen; in derselben Liste kompatibel addieren, null+null bleibt null, null+Zahl beziffern, Zahl+null behalten; andere Listen getrennt lassen |
| `entry.quantity.set`, `entry.quantity.adjust`, `entry.remove` | bisheriger Vertrag; Revision bei absoluten Änderungen/Löschen, exakte Deltas |
| `entry.move` | `entry_id`, `expected_revision`, `destination_scope`, nullable `store_id`, `mode` move/copy/split, `target_duplicate` ask/merge, nullable `split_amount`, frische `new_entry_id`; Zielduplikat ohne explizites merge ablehnen |
| `planning.undo` | `operation_id` des eigenen bestätigten Planungsvorgangs; nur betroffene unverändert gebliebene Posten, monotone Revisionen, kein wiederholtes Undo; fremdes Gerät abweisen |
| `trip.start` | `trip_id`, `store_id`; mindestens ein offener relevanter Posten; vorhandene aktive Sitzung desselben Geschäfts bleibt dieselbe. Ihre ID aus bestätigtem Snapshot anhand Geschäft ermitteln |
| `trip.check_group` | `trip_id`, `expected_revision`, `product_id`, `source_revisions` als vollständige ID→Revision-Map aller offenen Produktquellen |
| `trip.buy_partial` | wie check_group, zusätzlich `source_amounts` als nichtleere Teilmenge der Quellen mit positiven Mengen in deren Einheiten; automatische Verteilung entscheidet der Client nach beschlossener Geschäft-vor-Allgemein-Regel und bestätigt konkrete Quellen |
| `trip.undo_group` | `trip_id`, `expected_revision`, `product_id`, vollständige `purchase_revisions` aller noch wirksamen Käufe dieses Produkts |
| `trip.return_partial` | `trip_id`, `expected_revision`, `purchase_revisions` und nichtleere `source_amounts`, jeweils Kauf-ID→Revision/Menge für exakt die ausgewählten Anteile |
| `trip.finish` | `trip_id`, `expected_revision`, vollständige `open_source_revisions` der relevanten Listen, vollständige `purchase_revisions`; kein Abschluss ohne wirksame Käufe |
| `trip.restore` | `trip_id`, `expected_revision`; dieselbe Sitzung, Käufe bleiben im Wagen; sperren bei späterer Eröffnung derselben Kette oder mindestens drei neueren ersten Abschlüssen über alle Ketten |
| `trip.end_empty` | `trip_id`, `expected_revision`; reine Koordinationsoperation, keine manuelle Verwerfen-UI. Der Kern beendet leere aktive Sitzungen außerdem automatisch nach erfolgreichen Mutationen |

Kauf-/Undo-Guards sind gegen fremde Änderungen geprüft; keine Gruppenteilmutation stehen lassen. Rückgabe in ursprüngliche Liste, kompatibel mit neuem offenen Bestand zusammenführen; bei mehrdeutiger/unbestimmter Mischung Konflikt anzeigen. Neue Posten-ID bei Rückgabe ohne offenen Zielposten, historische `source_entry_id` bleibt als Herkunft bestehen. `first_completion_ordinal` zählt jede Sitzung nur einmal, erneuter Abschluss erhöht nur `completion_revision`. Leerbeendigung erhält die Eröffnungsordinalzahl und damit Restore-Sperren.

## ACK und Fachversion (Python/Kotlin gemeinsam)

Bei gleicher State-Version müssen `data` exakt gleich bleiben. `generated_at`, ETag und `processed_sequences` dürfen sich ändern, da abgelehnte Operationen den ACK fortschreiben. Für jedes vorher bekannte Gerät muss der neue ACK vorhanden und mindestens gleich hoch sein, auch bei höherer Fachversion. Neue Geräte zulässig. Rückläufige Fachversion/ACK oder veränderte Fachzeilen bei gleicher Version sicher abweisen. Ein fortgeschrittener ACK ist niemals ein applied-Receipt und bestätigt keinen Fachkauf.

## Grenzen der Abnahme

Lokale Python-/JVM-Nachweise ersetzen weder echten Login noch einen Android-Zweigerätetest. Die neue Fachprojektion bleibt in Android bis AP-10-Leseadapter gesperrt. Kein produktives Upgrade, kein Autostart, keine Bereinigung und keine Actions aus diesem Dokument. Tatsächlicher Nachweis der konfigurierten UID-/Gerätezuordnung, vollständige Lernabdeckung, Presence und echte Schreib-/Receipt-Anbindung vor deren Freigabe in AP-11 ergänzen.


**AP-11-Konkretisierung (14.11.2026):** Explizites listenübergreifendes Zusammenlegen wird nur mit vollständiger, aktueller `merge_source_revisions`-Map in derselben Mutation ausgeführt. Fehlt eine Quelle oder hat sie eine andere Revision, gesamte Mutation ablehnen. Inkompatible bezifferte Quellen dabei nicht zwangsumrechnen. Innerhalb einer Liste inkompatible Posten getrennt erhalten. Interne Lebenszyklusmetadaten sichern die Rückgabe gegen inzwischen gelöschte/verschobene Ursprungsquellen; keine stille Wiederbelebung. Planungs-Undo eines anderen Geräts nur bei identischer betreiberbestätigter UID. Native Schreibfreigabe noch gesperrt; [Prüfstand und Gates](PRUEFBERICHT-AP11.md).

## AP12: prospektive Lernhistorie

Ab dem AP12-Worker ergänzt die bereits versionierte Veröffentlichung verifizierter Gerätebindungen die Capability `learning.cohort.v1` und `learning_since_version` (positive State-Version). Der Startwert wird einmal innerhalb derselben Transaktion gesetzt und später nicht verschoben. Die alten Vollständigkeitsflags bleiben false; es wird keine Aussage über importierte Historie getroffen. Android darf innerhalb dieser Grenze auf tatsächlich erfasste, passend gebundene Actor-Ereignisse zurückgreifen. Planungs-Undo entfernt das ursprüngliche Signal. Für Abhaklernen müssen der gebundene Sitzungsstart und die Käufe innerhalb der Grenze liegen und die Sitzung aktuell final sein. Fehlen die Capability, Grenze, Identität oder ausreichende Muster, bleibt das neutrale alphabetische Fallback. Der veröffentlichte Marker allein ist kein erfolgreicher ACL-/Produktionsnachweis.
