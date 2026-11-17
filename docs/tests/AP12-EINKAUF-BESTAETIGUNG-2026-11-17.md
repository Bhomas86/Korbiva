# AP12 – Fortsetzung der Einkaufsprüfung am 17.11.2026

Der Auftrag bleibt die vollständige Kette Abhaken → zwei Sekunden lokales Undo → Serverbestätigung → Wagen → Rücknahme/Teilmengen → gemeinsamer Abschluss → Verlauf → Wiederherstellung derselben Sitzung. Die [interne Prüfung vom 16.11.](AP12-EINKAUF-GESAMTPRUEFUNG.md) und deren 179 erfolgreiche Runner-Tests bleiben ein historischer Nachweis für `0b91a32`. Sie belegen keine Behebung des jetzt am S10 beobachteten Formatfehlers.

## Neue reale Befunde

- Betreiber aktualisiert die Server-Arbeitskopie auf `11837fb` und startet erstmals den neuen Sitzungshalter. Nach zunächst laufendem Preflight: Prozess läuft, erster Bereitschaftszyklus Version 100, zwei Aufträge angewandt/bereinigt, keine Ablehnung, Wiederholung oder Lücke. Der Status wiederholt ausdrücklich den **ersten**, nicht den neuesten Zyklus. Fortlauf nach SSH-Abmeldung ist noch nicht beobachtet.
- Screenshots bestätigen die installierte Beta 5. Laut Betreiber zunächst synchron, beim Einkauf/Abhaken anschließend schreibgeschützt offline. Profil zeigt gespeicherte Version 101 mit Formatfehler, später Version 103 mit einer auf vorherige Änderungen wartenden Aktion. Keine privaten Screenshotinhalte in diesen Bericht übernehmen.
- Lesende Datenbankabfrage: Serverversion 106. Ein `trip.check_group` ist bei Version 100 tatsächlich angewandt; Zuordnung zum letzten Tippen nicht belegt. Weitere gezeigte angewandte Aufträge haben keine Fachhistorie und eine leere Objektrevision. Dies ist für Presence zulässig; die Historienlücke allein identifiziert den Auftragstyp nicht.
- Für die acht geprüften Receipts der Versionen 106, 104, 102, 100, 99, 98, 96 und 94 bestätigt der Betreiber HTTP 200 sowie Byte-, JSON- und Schlüsselgleichheit zum Journal. Dies wurde mit der **Workeridentität** gelesen. Handyidentität, Handyabruf und lokale Erledigung sind dadurch nicht bewiesen.

Die genannte Erstellungs-/Installationszeit war laut Betreiber nur ein Hinweis aus dem früheren Bild-/Builddurchlauf. Sie begründet keinen zusätzlichen Zeitstempel-Prüfauftrag.

## Abgrenzung innerhalb der Kette

| Übergang | Beleg und Grenze |
| --- | --- |
| Abhaken und lokales Undo | Früherer S10-Teilnachweis bleibt erhalten. Neue Screenshots zeigen weiterhin einen fehlschlagenden Einkaufsablauf. |
| Dauerhafter Kaufauftrag und Server-COMMIT | Ein Kaufauftrag ist bei Version 100 angewandt. Keine ungeprüfte Gleichsetzung mit dem jüngsten Tippen. |
| Veröffentlichung des Ergebnisses | Acht Receipts mit Workerzugang bytegleich gelesen. Kein Nachweis der Antwort an die Handyidentität. |
| Receipt/Snapshot → lokale Erledigung → Wagen | Aktuelle reale Abbruchstelle liegt noch nicht genau fest. Der angezeigte Formatfehler konnte von mehreren Prüfstellen stammen und durch spätere Aktionen verdeckt werden. |
| Mengenrücknahme, gemeinsamer Abschluss, Verlauf, Restore | Intern zusammenhängend geprüft; reale S10-Abnahme offen. Restore muss dieselbe Sitzung und vorhandene Käufe erhalten. |

## Ergänzte interne Durchläufe

Zwei gemeinsame Szenarien verwenden weiterhin tatsächliches ConnectionModel, Undo-Timer, DAV-Adapter und echte künstliche SQLite-Engine. Sie sind zusätzlich für Native Room eingetragen:

1. Kauf ist committed, danach erhält die App absichtlich ein ungültiges Receipt.
2. Kauf ist committed, danach erhält die App absichtlich einen ungültigen Snapshot.

Beide prüfen: schreibgeschützter Zustand, Erhalt des angezeigten bestätigten Stands und der unveränderten Auftragsbytes, erhaltene Diagnose bei einer nachfolgenden blockierten Aktion, Modellneustart mit ursprünglicher Identität/Sequenz, genau ein ursprünglicher Kauf ohne erneuten Upload, bestätigter Wagen, ein weiterer bezifferter Kauf, Abschluss, Wiederherstellung derselben Sitzung mit denselben Kaufpositionen, Rücknahme des unbezifferten Kaufs und erneuter Abschluss ohne Doppelarchiv oder Mengenverlust. Beim Receiptfehler kann Room bereits einen neueren Snapshot kennen als die geschützte Sitzungsablage.

**Fehlerinjektion ist keine Reproduktion der realen Serverantwort des S10.** Die Herkunft seines konkreten Formatfehlers bleibt offen. Die neuen Tests erweitern den Wiederanlaufnachweis; sie dürfen nicht als erfolgreiche Geräteabnahme bezeichnet werden.

## Kleine Korrektur innerhalb dieses Pakets

Formatfehler erhalten feste, datensparsame Herkunftsangaben für Kontoantwort, Datenstand oder Auftragsbestätigung. Es werden keine Antwortinhalte, URLs oder Kennungen in Meldungen übernommen. Eine neue Aktion bei unterbrochener Verbindung überschreibt die vorhandene Ursache nicht mehr mit der pauschalen Meldung über vorherige Änderungen. Parser-, Identitäts-, Sequenz-, Receipt- und Snapshotprüfungen bleiben streng; ein HTTP-Upload wird weiterhin nicht als COMMIT behandelt.

Die zwei neuen Szenarien scheiterten zunächst an der fehlenden Herkunftsangabe. Ein anschließender Durchlauf deckte eine unzutreffende neue Testannahme auf: Nach Rücknahme des einzigen Kaufs wäre ein leerer Abschluss korrekt kein zweiter finaler Abschluss. Der Test kauft nun zusätzlich eine bezifferte Gruppe und prüft deren Menge vor und nach Restore/erneutem Abschluss; die Assertion für genau zwei finale Abschlüsse bleibt erhalten. Dies war keine reproduzierte App-Abschlussstörung.

Ausführung und aktueller Umfang werden im [strukturierten Folgebericht](../test-results/ap12-shopping-confirmation-followup-2026-11-17.json) geführt. Keine neue APK, keine Serverumschaltung, kein neuer Geräteplan, keine Datenbereinigung und keine Änderung gebundener Quellen.
