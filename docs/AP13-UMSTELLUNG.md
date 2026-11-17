# AP13 – Paketprüfung und koordinierte Umstellung

Stand 17.11.2026, gemeinsamer [PR #31](https://github.com/Bhomas86/Korbiva/pull/31). Code ist vorbereitet; Paketprüfung läuft. AP12 bleibt abgeschlossen. Kein produktiver Start, neue Ordnerrechte oder APK-Release durch diesen Zwischenstand.

## Was sich ändert

`state/current.json` verwendet bei ausdrücklich aktiviertem AP13-Worker Wire v2, begrenzt auf 1 MiB. Katalog separat unter `catalog/current.json`, Monatsarchive unter `archive/YYYY-MM.json`, kleines Inhaltsverzeichnis unter `archive/index.json`. Referenzen verwenden Bytezahl und SHA-256. Dateidatum allein reicht nicht. Ressourcen bleiben auf jeweils 4 MiB begrenzt; große aktive Bestände/Einzelmonate werden mit erkennbarem Fehler angehalten und nicht abgeschnitten.

Die serverlokale SQLite-Datenbank, ihr Journal, Kauf- und Restore-IDs bleiben vollständig. Der bisherige v1-Worker einschließlich seiner AP12-Quellbindungen wird nicht verändert. AP13 besitzt einen getrennten Einstieg, Konfigurationsprüfung für 1–300 Sekunden und denselben Datenbank-Writer-Lock. Fehlender `poll_seconds`-Wert bedeutet eine Sekunde; vorhandene explizite Werte werden respektiert. CLI `--poll-seconds 1` setzt den neuen Standard gezielt. Verarbeitung/HTTP kommt zur Pause hinzu. HTTP423 wird mit denselben Requestdaten höchstens viermal versucht (500/1000/2000 ms); danach Zyklus mit Transport-Backoff wiederholen, niemals eine Mutation ungeprüft neu anwenden.

Android liest v1 weiter. Wire v2 wird erst nach Prüfung des benötigten Katalogs als vollständige Arbeitsansicht übernommen. Fehlende/falsche Generation: höchstens drei Manifestversuche, danach bisherige bestätigte Ansicht behalten. Geräte-ID, Sequenz und ungeklärte Aufträge bleiben erhalten. Room-Migration 4→5 ergänzt ausschließlich dauerhafte Folgeaktionen; kein destruktiver Fallback.

Stapel gilt für die vorhandenen Listenbereiche Allgemein/Geschäft, Stammdaten und Einkaufen. Neue frei benannte Listen sind kein eingeführter Fachtyp. Revisionen, Einzelreceipts, Zwei-Sekunden-Undo und Konflikte bleiben erhalten. Nachfolgende Aktionen derselben Sitzung bekommen erst nach erfolgreichem Vorgänger-Receipt unveränderliche Auftragsbytes. Damit wird das normale Stapelverhalten von den absichtlich spekulativen Käufen des Messlabors unterschieden; dessen Konfliktprofil bleibt unverändert.

## Gezielte Paketprüfung

- Python Worker-/Werkzeugsuiten einschließlich Größenüberschreitung, Crash nach Ressourcen-PUT, idempotentem Replay, Veröffentlichung vor Receipts/Cleanup, drei Abschlüssen und Restore-Invalidierung.
- Generierte synthetische Python-/Android-Vertragsfälle: `python3 tools/generate_ap13_contracts.py`.
- Android JVM, Native Room, Orchestrierung/Compose und Lint; neue Pflichtsuiten `PartitionedSnapshotTest` und `TripBatchQueueTest`. Legacy-Java11-Zeitprüfung und kompilierter Stable-Ausschluss des Messmoduls bleiben Pflicht.
- Kein APK während der Paketprüfung. `0.2.1-beta.10` / Code1010 ist nur vorbereitet. Permanente Signierung/Veröffentlichung und echte Handyprüfung sind getrennte nächste Schritte.

Lokale Android-Vollprüfung ist zunächst vor der Kompilierung blockiert: Kapt-Plugin nicht im vorhandenen Offline-Gradlecache. Dieser Befund ist kein bestandener Androidtest. Für die Abschlussprüfung den vorhandenen GitHub-Paketworkflow verwenden, ohne Review-APK. Erfolgreiche vorhandene Python-Prüfungen nur nach relevanter Änderung wiederholen.

## Reihenfolge einer später ausdrücklich freigegebenen Testaktivierung

1. Datenbank mit der vorhandenen geprüften SQLite-Backupmethode sichern; offene Geräteaufträge/Sequenzen erhalten. Kein Reset und keine automatische Löschung.
2. Kompatible App installieren und mit bisherigem v1-Worker prüfen. Die alte Beta9 kann Wire v2 nicht lesen. Alle beteiligten Geräte vor Umschaltung aktualisieren.
3. Ausschließlich im freigegebenen Testbestand bestehende `catalog/`- und `archive/`-Ordner sowie die benötigten Leser-/Workerrechte nachweisen. Dieses Paket provisioniert keine Ordner oder ACLs; produktives Onboarding gehört zu AP15.
4. Alten Vordergrundworker kontrolliert beenden; mit derselben SQLite-DB und gültiger Konfiguration den neuen Einstieg zunächst lesend prüfen:

   ```bash
   python3 -m worker.partitioned_service --config /geschuetzter/pfad/worker.toml check
   ```

5. Erst mit ausdrücklicher Aktivierungsfreigabe denselben Einstieg im Schreibmodus ausführen:

   ```bash
   python3 -m worker.partitioned_service --config /geschuetzter/pfad/worker.toml --enable-writes --poll-seconds 1 run
   ```

   Die Pfade sind Platzhalter, keine Serverkonfiguration. Der gemeinsame Lock verhindert einen zweiten Writer. Der Einstieg ersetzt keinen AP12-Aktivierungsplan und behauptet keine Produktionsfreigabe.

6. Echten Grenz-/Wiederaufnahmefall, Katalogcache, Monatswechsel, Einkauf/Undo/Restore und schnelle Stapel auf dem Handy gezielt prüfen. Frühere AP12-Abnahme nicht pauschal wiederholen. Kein Zweibenutzer-ACL-Beweis durch zwei virtuelle Geräte desselben Kontos.

Nach der ersten v2-Publikation den alten Worker nicht einfach wieder starten: Er stoppt bei unbekanntem Schema. Rückwechsel muss ausdrücklich koordiniert werden; keine ungeprüfte Rücksetzung von Cloudversion, DB oder Gerätefolgen.
