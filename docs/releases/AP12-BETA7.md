# Beta 7 – Android-12-kompatible Serverzeiten

Nutzerauftrag 17.11.2026: reproduzierte Zeitformat-Inkompatibilität beheben und nächste App-Version für den S10-Test vorbereiten. Version 0.2.1-beta.7 / Code 1007; gleicher permanenter Signierschlüssel, keine Datenmigration und keine Workeränderung.

## Ursache und Korrektur

Der Worker erzeugt Anwesenheits-, Historien- und Abschlusszeiten mit numerischem UTC-Offset (+00:00). Der ältere Instant-Parser lehnt diesen Offset ab; der JDK21-Host der bisherigen JVM-/Robolectric-Tests akzeptiert ihn. Dadurch schlägt bei aktiver Anwesenheit die Snapshotprüfung fehl und ConnectionModel beendet den Abgleich. Ein späterer Snapshot ohne Anwesenheit kann nach manuellem Retry wieder gelesen werden.

Nachgewiesen mit unveränderten Validatorquellen und echten künstlichen Worker-Snapshots auf Java11.0.13: ohne/abgelaufene Presence akzeptiert, aktive Presence verworfen, direkte Ursache DateTimeParseException in DomainContract. Kein Mitschnitt der konkret abgelehnten S10-Antwort liegt vor; die hochgeladenen Dateien mit leerer Presence waren gültig. Android12 wurde vom Nutzer bestätigt. Diese Unterscheidung bleibt erhalten.

Gemeinsamer parseServerInstant verwendet ISO_OFFSET_DATE_TIME und wandelt nach Instant um. Zulässig sind Datum/Zeit mit Sekunden, optional 1–9 Nachkommastellen und explizitem Z oder numerischem Offset. Ohne Zeitzone, mit ungültigem Datum oder überlangen Nachkommastellen wird weiterhin abgelehnt. Eingesetzt für generated_at, Presence-Validierung und -Anzeige sowie Planungs- und abgeschlossene Einkaufszeiten im Lernranking. Bestehende Serverdaten bleiben unverändert.

## Dauerhafte Regression

Vier ServerTimeTest-Fälle prüfen UTC-Äquivalenz, positive/negative Offsets mit Tageswechsel, Präzision und ungültige Werte. tools/check_android_time_compat.py kompiliert unveränderte reine Produktionsquellen für JVM11 und führt ServerTimeCompatibility auf tatsächlicher Java11.0.13 aus. Negative Kontrolle: alter Instant.parse muss +00:00 verwerfen. Anschließend echter künstlicher Worker: Start, aktive Presence, Kauf, Abschluss, Restore, Expiration; alle Snapshots, Planungslernen und abgeschlossener Einkauf werden geprüft. Keine privaten Fixtures oder Zugangsdaten. Dieser Schritt wird im Android-Paketworkflow zusätzlich zu den bisherigen Tests ausgeführt.

## Auslieferung und gezielter Gerätenachtest

[Paketlauf 44038793171](https://github.com/Bhomas86/Korbiva/actions/runs/44038793171) für Code a804182 erfolgreich: 192 Android-Tests und Lint sowie zusätzliche Java11.0.13-Regression durch alle sechs Zustände. Lokal120 JVM-Tests/Lint grün. Worker126/Werkzeuge283 (acht optionale Auslassungen) und Vertrag grün. [Strukturierter Nachweis](../test-results/ap12-beta7-2026-11-17.json). Keine-APK-Prüfung erfolgreich. Noch keine Beta-7-APK veröffentlicht. Veröffentlichung über android-release.yml auf main nach erfolgreicher Paketprüfung; bestehender Schlüssel.

Auf S10 als Update ohne Deinstallation installieren. Vorhandene Aufträge durch regulären Abgleich klären, keine Sequenzen/Dateien löschen. Bei laufendem zuständigen Worker prüfen: Einkauf öffnen, aktive Anwesenheit abgleichen, Artikel abhaken, bestätigten Wagen prüfen, Abschluss, Verlauf und Restore derselben Sitzung. Diagnosebericht bei Abweichung sichern. Keine erfolgreiche Geräteabnahme aus internen Tests ableiten; echter Worker-/Publikationsstand bleibt getrennt zu prüfen.

## Nachtrag: Veröffentlichung und Rückmeldung

[Release-Lauf 44044921040](https://github.com/Bhomas86/Korbiva/actions/runs/44044921040), Quelle 254cda5, erfolgreich. APK-SHA256 `0cba629a0c4fa681950acef831d51c1d7c55169e700b289daa49edf4d7e93b07`; Signaturbericht-SHA256 `ab5e0f4d61b3632d5e12bf4283348b5058d9b8a85058cb3e1723b5162dca03b6`, unveränderter permanenter Signierer. Nutzer bestätigt Installation und funktionierenden vorherigen Fehlerpunkt. Weitere Bedienprobleme sind getrennt erfasst; keine vollständige Einkaufs-/Zweigeräteabnahme.
