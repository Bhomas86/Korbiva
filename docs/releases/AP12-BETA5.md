# AP12 – Beta 5: Anwesenheit blockiert keinen Einkauf

Stand 16.11.2026. Ziel `0.2.1-beta.5`, Code **1005**; Beta 5 ist dauerhaft signiert und veröffentlicht. [PR #24](https://github.com/Bhomas86/Korbiva/pull/24) sammelt die bisherigen Beta-4-Gerätenachweise aus dem fortgesetzten Abnahme-Branch und die Korrektur des wiederkehrenden ausstehenden Auftrags beim Einkaufseintritt.

## Befund und Korrektur

Betreiber meldet nach Verbindungsprüfung kurz „Synchronisiert“ und beim erneuten Öffnen des Einkaufs wieder einen unbestätigten Auftrag. Der neue Meldungstext lautet lediglich „Änderung übertragen oder noch ungeklärt – fachliche Bestätigung steht aus.“; kein konkreter Verbindungsfehler wurde geliefert. Davor war die Ansicht kurz offline/veraltet bei Version 95 und der Worker arbeitete bis Version 96. Der einzelne Auftragstyp auf dem Handy wurde nicht ausgelesen.

Im Code nachgewiesen: `updatePresence` reiht beim Betreten/Verlassen und während des Einkaufs `presence.update` ein. Bisher zählt jeder solche Auftrag als offene Einkaufsänderung und `canEdit` sperrt dadurch sämtliche Kaufaktionen. Das widerspricht [Gemeinsame Einkäufe](../GEMEINSAME-EINKAEUFE.md): Anwesenheit ist eine Anzeigeinformation und keine Schreibsperre.

Beta 5 verwendet eine gemeinsame unveränderliche lokale Warteschlangensicht mit zwei Werten: gesamte transportierte Warteschlange und Anzahl echter Einkaufs-/Planungs-/Katalogänderungen. Anwesenheit bleibt dauerhaft gespeichert, geordnet übertragen und anhand Receipt plus Snapshot bestätigt. Sie belegt keine neue Einkaufsänderung und sperrt das Abhaken nicht. Ein echter unbestätigter Kauf blockiert nachfolgende revisionsgebundene Käufe/Abschluss/Restore weiterhin. Solange irgendein Auftrag offen ist, bleibt das aktive Polling erhalten; Hintergrundsynchronisierung wird nicht eingeführt.

Beim erneuten Verbindungsaufbau lautet die Einkaufsanzeige während der Prüfung „Verbindung wird geprüft · nur ansehen“. Tatsächliche Fehler und fehlende aktuelle Verbindung erhalten den Schreibschutz. Die frühere vorübergehende Offlineanzeige ist damit nicht nachträglich als bestimmter Netz-/HTTP-Fehler diagnostiziert.

Room bleibt Schema **4**; keine Änderungen an gebundenen Workerquellen, Sequenzen, IDs oder bereits reservierten Bytes. Vollständige vorhandene Beta-4-Korrekturen bleiben enthalten.

## Prüfung

[Prüfbericht](../test-results/ap12-beta5-2026-11-16.json). Zusätzliche künstliche Fixtures stammen aus tatsächlichen SQLite-Workertransaktionen: Anwesenheit an, Kauf eines Artikels mit offener Menge, Anwesenheit aus. JVM prüft gültige Snapshots, unveränderte Kaufrevision durch Anwesenheit, sichtbare echte Kaufwünsche und weiterhin abgewiesene ungültige Presence-Referenzen. Room prüft Kauf hinter Statusauftrag, Neustart mit identischen Bytes/Sequenzen, verlorene Antwort und ACK ohne Receipt für beide Auftragstypen. Lokal **88 JVM-Tests**, Lint, Review-APK mit Signatur-/Paket-/Versionsprüfung sowie acht Vertrags- und drei Release-Werkzeugtests erfolgreich. Room-Testquellen kompilieren. Vollständiger [CI-Paketlauf 43950183398](https://github.com/Bhomas86/Korbiva/actions/runs/43950183398) für Code `1a91abd` erfolgreich: **133 Tests** = 88 JVM + 23 NativeSync + neun CatalogQueue + vier PresenceQueue + sechs PlanningSwipe + drei ShoppingStart. Die ausdrücklich geprüften kritischen Suiten haben keine Fehler/Skips; Lint, Review-APK und Signaturprüfung grün. Worker-/Werkzeuglauf mit 126 Worker- und 271 Werkzeugfällen (acht optionale Skips), Vertrag ebenfalls grün. Danach nur Nachweise/Status ergänzt.

## Permanenter Release erfolgreich

[Lauf 43952150886](https://github.com/Bhomas86/Korbiva/actions/runs/43952150886) für main `edc13ff` erfolgreich: vollständige Tests/Lint, permanente Signierung, App-ID `de.korbiva.app`, Version/Code und Zertifikat gegen die hinterlegte Referenz sowie höheren Code gegenüber allen vorherigen permanenten Releases geprüft. [APK herunterladen](https://github.com/Bhomas86/Korbiva/releases/download/android-0.2.1-beta.5/korbiva.apk). Release-Tag unabhängig auf Commit `edc13ff` geprüft; Signaturbericht SHA-256 identisch zu Beta 1/2/4. [Nachweis](../test-results/ap12-beta5-permanent-release-2026-11-16.json). Prüfung anhand Runner, authentifizierter Asset-Metadaten und Git-Tag; kein unabhängiger lokaler APK-Download. Tatsächliches Beta-5-Update und neuer S10-Nachtest stehen aus.

## Gezielter S10-Nachtest

1. Bestehende Installation aktualisieren. Listen/Anmeldung erhalten; S10-Worker und App für die Prüfung aktiv halten.
2. Einkauf mehrfach öffnen und verlassen. Ohne eigene Einkaufsänderung darf kein offener Einkaufsauftrag erscheinen; nach bestätigter Verbindung bleibt Abhaken trotz einer laufenden Anwesenheitsmeldung möglich.
3. Einen Artikel abhaken und innerhalb der zwei Sekunden rückgängig machen: bleibt offen, kein Kaufauftrag. Erneut abhaken und Frist ablaufen lassen: echtes Warten auf Bestätigung bleibt sichtbar; danach im gemeinsamen Wagen.
4. Mehrere Produkt-/Geschäfts-/Mengenfolgeeingaben aus Beta 4 weiter prüfen. Bisher noch kein vollständiger Nachweis hierfür. Bereits bestätigte Update-/Listenerhalt- und Start-Ergebnisse beibehalten; zweites Gerät bleibt zurückgestellt.

Permanenter Release erfolgreich; neuer Gerätenachtest noch offen. Kein vollständiger AP12-Abschluss oder Produktions-/Autostartauftrag.
