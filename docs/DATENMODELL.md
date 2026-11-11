# Korbiva – Datenmodell für Nextcloud Tables

**Stand:** 11.11.2026  
**Status:** **Vorschlag zur fachlichen Abstimmung**, noch keine Tabellen auf dem Nextcloud-Server angelegt und keine Android-Implementierung.  
**Vorgaben:** Vorhandene **Nextcloud Tables** nutzen; **keine eigene Datenbank**, keine selbst entwickelte Nextcloud-App und kein zusätzlicher Container. Zwei eigene Nextcloud-Konten mit Tabellenfreigaben. Die Schreibkoordination (WebDAV-Dateisperre oder Zwei-Flag-Methode) bleibt bis zu späteren Tests offen.

## 1. Prinzipien

- **Ein gemeinsamer Artikelstamm**, getrennt von den Einkaufsposten und Kaufhistorien.
- **Eine allgemeine Liste und je Geschäftskette eine spezifische Liste.** Weil diese Listen eine einfache, feste Struktur haben, genügt in den Einkaufsposten ein `list_type` (`general`/`store`) mit optionalem `store_id`. Es ist zunächst **keine eigene Listen-Tabelle nötig**.
- Geschäftsketten wie Lidl/dm/Rewe, **keine Verwaltung einzelner Filialen**.
- Eindeutige, unveränderliche **fachliche UUID** pro Objekt und zusätzlich die technische **Tables-Row-ID** für API-PUT/DELETE; Referenzen zwischen Tabellen zunächst als UUID-Werte. Native Tabellenbeziehungen können später nach API-Validierung genutzt werden. **Tables erzwingt dadurch nicht automatisch Fremdschlüssel oder UUID-Unique-Constraints**.
- Bei Mengen gilt: `null` = nicht angegeben, **niemals implizit 1**. Mengen und Einheiten sind eigene Felder. Dezimalmengen unterstützen; bei Umrechnung nur kompatible Einheiten und geprüfte Faktoren.
- Ein Artikelstamm-Name wird normalisiert für Suche/Dublettenvorschläge, aber **nicht blind** mit ähnlich benannten Artikeln zusammengeführt.
- Aktive Einträge bei Löschen/Archivierung vorzugsweise mit Status markieren statt endgültig löschen: Synchronisierung, Undo, Wiederherstellung und Konsistenzprüfung bleiben möglich.
- Sensible Benutzeridentitäten dienen nur zur Zurechnung von Ereignissen, **keine festen Nutzerkonten oder Serveradressen im Code**.
- Nur **abgeschlossene und bestätigte Einkäufe** fließen in Einkaufsgewohnheiten ein; abgebrochene Versuche, Undo und wiederhergestellte Einkäufe dürfen Statistiken nicht verdoppeln.
- Vorschläge und Sortierungen werden **lokal berechnet**, die dazu nötige Historie bleibt in Nextcloud Tables. 3–5s Sync nur bei offener, aktiver App; bei geschlossener App keiner.

## 2. Vorgeschlagene Tabellen

| Nr. | Tabellenname (fachlich) | Zweck |
|---:|---|---|
| 1 | **Geschäfte** | Geschäftsketten, z. B. Lidl, dm, Rewe |
| 2 | **Artikel** | Gemeinsamer Artikelstamm, Namen und Suchvarianten |
| 3 | **Einheiten** | Einheitennamen und mögliche Umrechnungen |
| 4 | **Artikel-Einheiten** | Zulässige Einheiten je Artikel und Standardauswahl |
| 5 | **Einkaufsposten** | Aktive Einträge der allgemeinen und der Geschäftsliste |
| 6 | **Einkäufe** | Ein Einkaufsvorgang für ein bestimmtes Geschäft |
| 7 | **Einkaufspositionen** | Was im Einkauf abgehakt/gekauft wurde, mit Mengen-Snapshot |
| 8 | **Ereignisse** | Lernhistorie der Planungs- und Einkaufsaktionen |
| 9 | **Operationen** | Journal für sichere Wiederaufnahme mehrstufiger Schreibvorgänge |

**Optionale zehnte Tabelle „Steuerung“** nur dann, wenn die Zwei-Flag-Sperre verwendet wird. Bei bestätigter WebDAV-Dateisperre entfällt sie. Die Tabellenanzahl ist ein technisch sauberer Ausgangspunkt; mögliche Zusammenfassungen sollten erst nach Validierung der Tables-Spaltentypen, API-Abfragen und der Performance erfolgen.

## 3. Felder pro Tabelle (Vorschlag)

### 3.1 Geschäfte

- `store_uuid` (Text, stabile ID)
- `name` (Text: „Lidl“, „dm“, …)
- `name_normalized` (Text: Such-/Vergleichsschlüssel)
- `active` (Boolean/Checkbox)
- `created_at` (Zeitpunkt)

**Keine Filialen**. Die Lernreihenfolge ist pro `store_uuid`, nicht pro Standort.

### 3.2 Artikel

- `product_uuid` (Text, stabile ID)
- `name` (Text, z. B. „Vollmilch“)
- `name_normalized` (Text; für Groß-/Kleinschreibung, Leerzeichen)
- `aliases` (optionale alternative Begriffe; Format und Eingabe noch zu definieren)
- `active` (Boolean)
- `created_at`, `updated_at`

Nicht im Artikelstamm speichern: Einkaufsliste, gerade gewünschte Menge, gekauft/offen. Diese gehören zu konkreten Einkaufsposten/Einkäufen.

### 3.3 Einheiten

- `unit_uuid` (Text)
- `name` (z. B. „Liter“, „Stück“, „Gramm“, „Becher“)
- `symbol` (z. B. „l“, „Stk.“, „g“)
- `dimension` (z. B. Volumen, Masse, Anzahl, frei)
- `base_factor` (optional; z. B. ml → l; nur innerhalb kompatibler Dimension)
- `active`

**Keine automatische Umrechnung** von „Becher“ in „Gramm“ ohne artikelspezifisch hinterlegte Größe. In der Auswahl häufigste 5 Einheiten, dann alphabetisch; Häufigkeit kann aus `Ereignisse` und `Einkaufsposten` berechnet werden.

### 3.4 Artikel-Einheiten

- `product_unit_uuid`
- `product_uuid`
- `unit_uuid`
- `is_default` (Boolean, je Artikel genau ein Standardwert als **App-Regel**)
- `last_used_at` (optional)

Beim erstmaligen Anlegen eines Artikels mindestens eine erlaubte Einheit hinterlegen. Ein Artikel kann mehrere erlaubte Einheiten besitzen, etwa Joghurt in Becher oder Gramm.

### 3.5 Einkaufsposten

- `entry_uuid`
- `product_uuid`
- `list_type` (`general` oder `store`)
- `store_uuid` (bei `general` leer; sonst Geschäftskette)
- `quantity` (optional, Dezimalzahl, `null` ausdrücklich zulässig)
- `unit_uuid` (gewählte Einheit)
- `status` (`open`, `checked`, `parked`, `archived`, `deleted`)
- `current_trip_uuid` (optional, wenn abgehakt)
- `revision` (Anwendungszähler, **kein serverseitiges CAS**)
- `created_at`, `updated_at`; `created_by`, `updated_by` (Nextcloud-Identität)
- `last_operation_uuid` (für Wiederaufnahme/Fehlersuche)

**Entschieden:** Allgemeine und geschäftsspezifische Posten desselben `product_uuid` erscheinen beim Einkauf **als eine sichtbare Artikelzeile**. Kompatible Mengen werden addiert; bei inkompatiblen oder fehlenden Mengen wird eine gemeinsame Zeile mit klar getrennten Mengenbestandteilen angezeigt. Alle `entry_uuid`-Posten bleiben separat. Die vollständigen Regeln für Abhaken, Teilkauf, Undo und Historie stehen in [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md).

### 3.6 Einkäufe

- `trip_uuid`
- `store_uuid`
- `state` (`active`, `closing`, `closed`, `restoring`, `restored`, `needs_recovery`)
- `started_at`, `finished_at`, `restored_at` (jeweils optional außer Start)
- `finished_by`
- `operation_uuid` (idempotente Abschluss-/Restore-Zuordnung)

Ein Einkauf ist einer **Geschäftskette** zugeordnet. Ungekaufte Posten bleiben in ihren Herkunftslisten. Mehrere gleichzeitige Einkäufe für dieselbe Geschäftskette sowie Session-Zuordnung zweier Nutzer werden vor Implementierung gesondert spezifiziert.

### 3.7 Einkaufspositionen

- `trip_item_uuid`
- `trip_uuid`
- `purchase_group_uuid` (gemeinsamer Logik-/Haken-Vorgang für mehrere Herkunftsanteile eines sichtbaren Artikels)
- `source_entry_uuid` (Herkunft)
- `product_uuid` und `product_name_snapshot`
- `source_list_type`, `source_store_uuid` (Herkunft im Moment des Kaufens)
- `quantity_purchased` (optional bei nicht bezifferten Artikeln)
- `unit_uuid`
- `check_order` (Reihenfolge bestätigter Haken innerhalb des Einkaufs)
- `checked_at` (Zeitpunkt **nach** lokalem 2s-Undo-Fenster)
- `state` (`checked`, `cancelled`, `archived`, `restored`)
- `last_operation_uuid`

Diese Position entsteht **erst nach Ablauf der lokalen 2 Sekunden** und bestätigter Synchronisierung, nicht bei flüchtigem Antippen. Nach dem Abschluss bleibt sie als Kaufhistorie erhalten; bei einem versehentlich abgeschlossenen Einkauf wird sie logisch als `restored` markiert, nicht als neuer Kauf gewertet.

**Teilmenge gekauft:** Kaufposition enthält die gekaufte Menge (z. B. 1 l), ursprünglicher Einkaufsposten behält nach Prüfung seine offene Restmenge (z. B. 2 l). Normaler Haken = die vollständige Menge kaufen.

### 3.8 Ereignisse (Lernhistorie)

- `event_uuid`
- `event_type` (z. B. `planning_started`, `item_added`, `suggestion_used`, `item_checked`, `item_unchecked`, `trip_closed`, `trip_restored`)
- `product_uuid` (optional)
- `store_context_uuid` (bei Planung bzw. Einkauf gewähltes Geschäft, auch für Artikel aus Allgemein)
- `list_type` (optional: Herkunft)
- `trip_uuid` / `planning_session_uuid` (optional)
- `actor_user_id` (Nextcloud-ID)
- `occurred_at`
- `sequence_index` (Eingabe-/Abhakreihenfolge)
- `operation_uuid` (zur Deduplizierung)
- `valid_for_learning` bzw. Ableitung aus dem Status der verknüpften Einkaufssession

Damit sind **Häufigkeit, Geschäftskontext, zuletzt benutzt, Saison, typische Planungsreihenfolge und Abhakfolge** ohne Kategorien auswertbar. Erst nach ca. 10 sinnvollen Planungen/Einkäufen die Reihenfolgemuster schrittweise gewichten. Kauf-/Undo-/Restore-Ereignisse müssen bei Auswertung korrekt entwertet werden, statt die Historie physisch mehrfach zu erzeugen.

### 3.9 Operationen (Wiederherstellungsjournal)

- `operation_uuid` (von Android für eine konkrete Aktion **einmalig** erstellt, auf Retrys wiederverwendet)
- `action_type` (z. B. `merge_entry`, `check_item`, `finish_trip`, `restore_trip`)
- `target_uuid` (betroffener Posten/Einkauf)
- `state` (`pending`, `applying`, `done`, `needs_recovery`)
- `step_index`, `created_at`, `updated_at`
- `actor_user_id`
- `payload` (nur minimal nötige technische Parameter, vorerst kompakter Text/JSON)

Dieser Datensatz ist ein **Wiederaufnahmemerkzettel**, keine Tables-eigene Datenbanktransaktion. Vor einem Retry muss Korbiva den Status und die `last_operation_uuid` der betroffenen Zeilen ermitteln, um Änderungen nicht erneut zu addieren oder Positionen nicht doppelt anzulegen. Eine eindeutige Client-UUID ist **keine serverseitig garantierte Unique-Constraint**.

### 3.10 Optional: Steuerung für Zwei-Flag-Verfahren

Eine einzige Zeile, Spalten `lock_a` / `lock_b`; zunächst `0/0`. Weitere Felder nur, wenn für Wiederherstellung/Diagnostik notwendig. **Entfällt bei geeignetem, später verifiziertem WebDAV-Locking.** Details: [SCHREIBSPERRE.md](SCHREIBSPERRE.md).

## 4. End-to-End-Beispiele

### Beispiel A: Artikel planen

1. Nutzer öffnet „Lidl“, schlägt „Vollmilch“ vor und speichert Menge 2 l.
2. App findet den bereits existierenden Artikel anhand der `product_uuid` im Artikelstamm.
3. `Einkaufsposten` enthält eine Zeile: `list_type=store`, `store_uuid=Lidl`, `quantity=2`, `unit=l`.
4. `Ereignisse` erhält eine Bestätigung der Hinzufügung samt Geschäftskontext, Benutzer und Planungsreihenfolge.
5. Wird dieselbe Milch im selben Geschäft nochmals mit 1 l hinzugefügt, wird unter der **noch zu testenden gemeinsamen Schreibsperre** neu gelesen und auf 3 l erhöht; die alte 2-l-Angabe wird nicht einfach überschrieben.

### Beispiel B: Zusammengeführter Einkauf

Ein offener Posten stammt aus `general` (Milch 2 l), ein anderer aus `store=Lidl` (Milch 1 l). Der Einkaufsmodus für Lidl zeigt **eine Zeile Milch 3 l**; intern bleiben es **zwei** Quellposten. Ein bestätigter Haken erfasst **beide** Herkunftsanteile, denen eine gemeinsame `purchase_group_uuid` zugewiesen wird. Pro betroffenem Quellposten entsteht eine `Einkaufsposition` mit genauem Mengensnapshot und Herkunft. Für Einkaufsreihenfolge/Statistik wird dieser Gruppenkauf einmal pro Produkt/Einkauf gewertet. Details: [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md).

### Beispiel C: Abschluss + Wiederherstellung

Die App protokolliert `finish_trip` in `Operationen`. Die zugehörigen `Einkaufspositionen` werden im Verlauf der Abschlussoperation auf `archived` gesetzt; die betroffenen `Einkaufsposten` wechseln auf `archived`; offene Posten bleiben. Erst wenn alle Schritte bestätigt sind, wird `Einkäufe.state=closed` und `Operationen.state=done`. Nach einem Abbruch muss Korbiva den Zustand **vor einem erneuten Versuch** rekonstruieren. Bei `restore_trip` mit denselben Idempotenzregeln werden betroffene Posten nur konfliktbewusst wieder geöffnet und bisherige Kaufpositionen entwertet. Achtung: Dieses Ablaufmodell ist **keine garantiert atomare Transaktion**.

## 5. Datenfreigaben, Synchronisierung und Effizienz

- Sämtliche fachlichen Tabellen müssen für die zwei berechtigten Nextcloud-Konten mit passenden CRUD-Rechten freigegeben sein. Nicht einfach Freigaben auf einen Ordner übertragen und annehmen, dass Tables dadurch geteilt ist.
- Lesende Polling-Aufrufe alle **3–5 Sekunden nur bei aktiver, geöffneter App**. **Nicht alle historischen Tabellen vollständig alle 3 Sekunden laden.** Aktive Posten/Geschäfte und ggf. Aktualisierungsmarker abrufen; historisches Material erst bei Öffnen/Planung/Analyse nachladen. Konkrete API-Filter- und Änderungsabfrage-Möglichkeiten sowie deren Kosten auf der installierten Tables-Version prüfen.
- Nach App-Schließen keinerlei Hintergrundsync. Bei fehlender Verbindung nur zuletzt geladene Liste schreibgeschützt.
- Bei Release im Android-APK keine fest hinterlegte Nextcloud-Adresse oder Benutzeridentität. Gerätetoken durch Nextcloud Login Flow v2.
- Bei 3–5s Polling und neun Tabellen sind unnötig viele GET-Anfragen zu vermeiden; möglichst inkrementell/paginiert laden. Es ist bislang **nicht bestätigt**, dass Tables eine globale, konsistente Änderungssequenz über mehrere Tabellen bietet.
- Bei Freigabeentzug und Abmelden Caches/Token sicher entfernen, wie in [AUTHENTIFIZIERUNG.md](AUTHENTIFIZIERUNG.md).

## 6. Vorläufig offene Entscheidungen

- **Zusammenfassung entschieden:** identischer kanonischer Artikel aus Allgemein + gewähltem Geschäft wird als **eine Einkaufszeile** dargestellt; Herkunftsanteile und Einkaufshistorie bleiben getrennt. [Detailregeln](ZUSAMMENGEFASSTE-ARTIKEL.md).
- **Echte Einkaufs-Sessions:** darf es für ein Geschäft gleichzeitig mehrere aktive Sessions geben? Welcher Benutzer schließt ab?
- **Status bei zurückgestellten Artikeln:** ob `parked` als eigene Behandlung vollständig benötigt wird, anhand konkreter Bedienfälle bestätigen.
- **Einheitumrechnung:** nur sichere, bekannte Faktoren; weitere Konversionen erst bei Bedarf.
- **Sperrmechanismus:** WebDAV-Dateisperre (auf Nextcloud `files_lock 34.0.1` aktiviert, Funktionstest verschoben) **oder** Zwei-Flag-Verfahren. Keine Methode bislang gegen zwei Benutzer validiert.
- **Tables-Spaltentypen/Relationen/Filter/Performance** auf der tatsächlich installierten Tables-Version prüfen. Keine automatische Erstellung auf der Produktivinstanz.
- **Operationen-Journal und Idempotenz:** praxisnaher Ausfall-/Wiederanlauf-Test; wichtige Einschränkung wegen fehlender serverseitiger Transaktionen.
- **Granularität persönlicher Lernstatistik** gegenüber gemeinsamer Einkaufsstatistik.

**Nächster Schritt:** Fachliche Entscheidungen zum Verhalten identischer Artikel im selben Einkauf und zu gleichzeitigen Einkaufs-Sessions; danach Datenschema konsolidieren und den visuellen Android-Entwurf vorbereiten.
