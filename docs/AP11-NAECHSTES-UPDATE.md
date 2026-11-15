# Arbeitsplan: nächste Korbiva-Beta mit dauerhaftem Updateweg

Stand 15.11.2026. Nutzerauftrag: die drei gemeldeten UX-Punkte und den dauerhaften Updateweg im nächsten Update umsetzen; den einmaligen Übergang mit neuen Geräteordnern akzeptiert. Zuerst Aufwand/Modell planen und offene Fragen schrittweise klären. Keine Veröffentlichung, Schlüsselübertragung oder neue Serverumstellung allein durch diesen Plan.

## Ausgangslage und abgegrenzter Umfang

- Der bestehende Fachtest-Worker wurde vom Betreiber mit Version 37 und publizierten Handybindungen gestartet; beide Apps konnten anschließend verwendet werden. Der effektive ACL-Metadatentest für die neuen Konten/Geräte wurde mit 27/27 zurückgemeldet. Das ersetzt keine vollständige negative HTTP-/Recovery-Abnahme.
- Die drei gemeldeten Punkte sind im Quellcode nachvollzogen: fehlende passende Inhaltsfarben/Grundfläche im Hauptmenü; globale Eingabesperre während eines ausstehenden Auftrags; fehlender Namensübergang beim Produktdialog.
- Der Nutzer hat die [Update- und Übergangsstrategie](APP-UPDATES.md) zur Umsetzung beim nächsten Update angenommen: dauerhafte App-Kennung/Signatur, höhere Versionscodes, normale Updates ohne Deinstallation; einmaliger geplanter Wechsel aus der heutigen Test-App.
- Es gibt bereits einen **unveröffentlichten Implementierungsentwurf**, unter anderem für UI-Farben, Namensübergabe, dauerhafte Planungsaufträge und eine Room-Migration. Ein lokaler Build mit den vorhandenen JVM-Tests/Lint ist durchgelaufen. Neue Room-/Migrationsfälle und das Zusammenspiel sind **noch nicht vollständig geprüft**. Daraus wird kein fertiges Update oder Zeitersparnis als Garantie abgeleitet.
- Der Entwurf bleibt vorerst liegen. Erst die hier beschriebenen Entscheidungen klären; keine halbfertige APK als neue normale Beta ausliefern.

Die folgenden Kennungen sind **Unterpakete von AP-11 bzw. AP-12 für dieses Update**, keine Umnummerierung der bestehenden AP-10–14. AP-10 bleibt abgeschlossen. Frühere offene Punkte wie lernbasierte Vorschläge, Wischgeste, optionale Logos sowie übrige Betriebs-/Abnahmetests bleiben erhalten und werden durch die neue Beta nicht automatisch erledigt.

## Modell und Arbeitsweise

**Empfehlung für die zusammenhängende Implementierung: GPT-6.1 Sol · hoch (`high`).** Dasselbe Modell ist bereits im [bestehenden Testplan](tests/TESTPLAN.md) als zugelassen dokumentiert. Die anspruchsvollen Teile sind persistente Sequenzen/Outbox, Fehler-/Abhängigkeitsbehandlung, Room-Migration und Release-Signierung. Die einfachen UI-Korrekturen laufen im selben Arbeitsstrang mit, damit keine widersprüchlichen Annahmen zu Datenzustand oder Freigabe entstehen.

Die Modellwahl ist eine begründete Arbeitszuordnung, kein Benchmark oder Nachweis der Fehlerfreiheit. Verifikation durch Compiler/Lint, aussagekräftige automatisierte Tests, echte Installations-Updates und beide Zielhandys bleibt erforderlich. Keine Delegation/Unteragenten vorgesehen. Änderungen als prüfbare PRs, keine unbestätigte produktive Serveraktion.

## Nummerierter Aufwand und Abnahme

Geschätzte **aktive Entwicklungs-/Prüfzeit**, keine feste Echtzeitzusage. Zeiten umfassen die jeweilige Implementierung samt unmittelbar nötiger Featuretests. Paket U06 enthält nur die übergreifenden Prüfungen, um Tests nicht doppelt zu zählen. Betreiberantworten, Download-/CI-Wartezeiten und Gerätezutritt kommen kalendarisch hinzu.

| Unterpaket | Ergebnis und Abnahmekriterium | Aufwand | Abhängigkeit / Status |
| --- | --- | --- | --- |
| AP-11-U01 | Dauerhafter Signierschlüssel: Eigentümer/Verwahrung festgelegt, verschlüsselte Sicherung außerhalb des alleinigen Build-/LXC-Standorts, öffentlicher Fingerabdruck dokumentiert; kein privater Schlüssel in Git/Chat/Artefakten | 2–4 h | Verwahrung F01 entschieden; technische Einrichtung F02 offen |
| AP-11-U02 | Regulärer Release-Build mit endgültiger App-ID, steigenden Codes, geschützter GitHub-Release-Pipeline, Signatur-/Versionsprüfung und fehlersicherem Abbruch ohne Schlüssel. PR-Builds getrennt ohne dauerhaftes Signiergeheimnis | 4–6 h | Nach U01; bisher nur Konzept |
| AP-11-U03 | Hauptmenü Hell/Dunkel lesbar: konsistente Grundfläche und Inhaltsfarben auf mint-/pastell-/gelben Karten; freigegebene Gestaltung erhalten | 1–2 h | Ursache geprüft, unveröffentlichter Entwurf vorhanden |
| AP-11-U04 | Neuer Produktdialog übernimmt eingegebenen Namen; Mengen-/Einheitenentwurf bleibt erhalten; Speichern führt nachvollziehbar zurück in die Listenplanung | 0,5–1 h | Ursache geprüft, Entwurf vorhanden; Abschlussverhalten F03 klären |
| AP-11-U05 | Mehrere Artikel und unabhängige Planungsänderungen ohne Warten auf jeden Server-ACK. Dauerhafte lokale Aufträge mit stabilen IDs/Bytes, sichtbares „ausstehend“, geordnete Übertragung, Wiederanlauf, erkennbare Ablehnung und gesicherte Abhängigkeiten beim neuen Produkt | 8–16 h | Verhaltensfrage F04 vor endgültiger Umsetzung; vorhandener Entwurf unvollständig abgenommen |
| AP-11-U06 | Übergreifender Nachweis: Migration erhält Identität/Outbox; schnelle Erfassung, Neustart, Netzabbruch und Konflikte; zwei dauerhaft gleich signierte APKs werden tatsächlich übereinander installiert | 4–8 h | Nach U02–U05; zusätzlich echte Geräte nötig |
| AP-12-U07 | Erste dauerhafte Beta verteilen, alte Outbox klären, einmalig neue App-Geräteordner/UID-Zuordnung und Rechte prüfen, Serverbestand vergleichen, beide Handys abnehmen. Bisherige App erst danach ablösen | 2–4 h | Nach allen vorigen Paketen und konkreter Übergabe-/Releasefreigabe |

**Summe: 21,5–41 aktive Stunden, ungefähr 3–6 Entwicklungstage.** Bei erstmaliger Schlüssel-/CI-Einrichtung und noch ungeklärter Bedienung ist die obere Hälfte realistischer als eine Punktzusage. Die bisher genannte Schätzung von 2–3 Tagen bezog sich auf die drei UX-Punkte; die dauerhafte Releasebasis und der einmalige Geräteübergang kommen hinzu. Bereits begonnener Code kann Aufwand reduzieren, muss aber noch gegen den geklärten Zielablauf geprüft werden.

Wenn F04 bereits vollständig editierbare/entfernbare noch ausstehende Zeilen verlangt, zusätzlich **4–8 h** für dauerhafte Entwürfe/Abhängigkeiten, Zustandswechsel vor/nach Upload und passende Recoverytests einplanen. Dann Gesamtrahmen etwa 25,5–49 h. Kein stilles Ausweiten zu allgemeinen Offline-Eingaben.

## Bereits festgelegt – nicht erneut abfragen

1. Die drei UX-Punkte gehören in das nächste Update.
2. Dauerhafte Signierung und reguläre Updates ohne Deinstallation werden jetzt aufgebaut.
3. Der einmalige neue Geräteübergang einschließlich erneuter Ordner-/Rechteeinrichtung ist akzeptiert.
4. Derselbe gemeinsame Serverbestand bleibt erhalten; keine neue leere Worker-DB.
5. Online-first gilt weiter. Bereits bei Verbindung begonnene ausstehende Aufträge bleiben dauerhaft erhalten; neue Offline-Eingaben sind kein zusätzlich beauftragtes Feature.
6. Beta-Download zunächst als geprüfte APK, normale Android-Installationsbestätigung. Ein automatischer Hintergrund-Updater/Store ist nicht Voraussetzung dieses Updates.
7. Schlüsselverwahrung ausdrücklich entschieden: geschützte GitHub-Secrets für Release-Builds; Passwortmanager für die dauerhafte Sicherung von Keystore und Zugangsdaten. Noch kein Schlüssel erzeugt und noch keine Secrets hinterlegt.

## Entscheidungen und offene Fragen – nächster Schritt F03, dann F04, danach technische Einrichtung F02

### F01: Schlüsselverwahrung – entschieden

Der Nutzer hat GitHub-Secrets für das Bauen und den Passwortmanager für die dauerhafte Sicherung ausdrücklich gewählt. Das wird nicht erneut zur Auswahl gestellt. Der Schlüssel wird nur beim Signieren veröffentlichter APKs benötigt, nicht zur App-Laufzeit, beim Synchronisieren oder bei der Installation auf den Handys. Die endgültige Einrichtung darf keinen privaten Schlüssel oder Passwortwert in Chat, Git oder Build-Artefakte ausgeben.

### F02: technische Einrichtung – nach den Bedienungsfragen

Vor der eigentlichen Schlüsselerzeugung noch den geeigneten Einrichtungsrechner bestimmen und prüfen, wie Schlüsseldatei und Zugangsdaten im vorhandenen Passwortmanager gesichert/wiederhergestellt werden können. Die frühere Frage Windows/Linux/Server betrifft nur diesen technischen Ablauf; die Verwahrungsentscheidung F01 ist damit bereits beantwortet. Noch keine neue abhängige Schlüssel-/Secret-Einrichtung beginnen. Die Release-Einrichtung wird anschließend mit dem Betreiber in geschützten Eingabefeldern durchgeführt; keine Geheimnisse im Chat anfordern. Diese technische Frage blockiert nicht die vorherige Klärung von F03/F04.

### F03: Abschluss beim Anlegen eines fehlenden Produkts

Vorschlag: Die schon eingegebenen Daten übernehmen; nach Bestätigung im Produktdialog Produkt **und den gewünschten Listenposten** gemeinsam dauerhaft vormerken. Danach ist das Eingabefeld für den nächsten Artikel frei. Alternative: nur Produkt anlegen und mit vorausgefülltem Artikel zur Liste zurückkehren; dort ein zweites Mal „Hinzufügen“. Der Nutzer hat die Namensübernahme ausdrücklich verlangt; das automatische Hinzufügen als zweiter Schritt war noch nicht separat entschieden. Kein neuer Dialog für einen bereits eindeutig gewählten vorhandenen Artikel.

### F04: Weiterbearbeitung noch ausstehender Zeilen

Mindestens verlangt: verschiedene Artikel schnell nacheinander erfassen, ohne globale Warte-Sperre. Zu klären ist das Verhalten beim erneuten Ändern/Löschen **derselben noch unbestätigten Zeile**. Variante 1: diese konkrete Zeile bis zur Bestätigung kenntlich sperren, andere Artikel weiter erfassen. Variante 2: dieselbe Zeile sofort weiter bearbeiten; daraus dauerhafte, sauber abhängige Folgeänderungen bilden. Bereits hochgeladene Auftragsbytes dürfen dabei niemals geändert werden. Variante 2 ist umfangreicher; ein bloßes Entfernen der globalen Sperre genügt für keine der Varianten.

### F05: konkreter Übergabezeitpunkt

Erst wenn Build, Schlüssel und Prüfungen fertig sind: Zeitpunkt für die einmalige App-/Geräteübergabe abstimmen. Vorher sicherstellen, dass die alte App keine ungeklärten Aufträge mehr hält. Die frühere Akzeptanz neuer Geräteordner ist bereits vorhanden; keine pauschale Wiederholung der alten Servereinrichtung und keine automatische Löschung alter Journal-/Receipt-Daten.

## Umsetzungsschritte nach der Klärung

1. F03/F04 einzeln klären; damit sind Zielablauf und Umfang der schnellen Eingaben festgelegt.
2. Die technische Einrichtung F02 auf Basis der bereits festgelegten Verwahrung durchführen; U01/U02 bis zum prüfbaren Releasepfad umsetzen. U03/U04 als kleine UI-Änderungen und U05 als eigenes Paket für die Daten-/Sync-Änderungen fertigstellen. Noch keine ungetestete Endnutzer-APK verteilen.
3. Featuretests und danach U06 ausführen. Insbesondere dürfen lokale Entwürfe nie als Serverbestätigung erscheinen; Ablehnungen müssen den betroffenen Artikel nennen und die Eingabe nachvollziehbar erhalten. Keine ID-/Sequenz-Neuvergabe beim Wiederanlauf.
4. Erste dauerhaft signierte Beta mit festem Code und dokumentiertem Zertifikat bauen; Installations-Update mit einer zweiten ebenso signierten Fassung prüfen. Das ist getrennt vom einmaligen Wechsel der heutigen Test-App.
5. Erst nach F05 kontrolliert auf beiden Handys übergeben. Anschließend Updates derselben App-ID und Signatur durchführen; eine neue App-Version allein verlangt keine neue Worker-Freigabe.

## Nachweise und Abschlussgrenzen

Ein lokaler Build des begonnenen Entwurfs ist kein bestandener Migrations-, Schlüssel-, Update- oder Handynachweis. Zahlen aus bisherigen Worker-/Android-Tests behalten ihren jeweiligen Quell-/Prüfstand; sie werden nicht auf neue Queue-/Migrationstests umetikettiert. Dieses Planupdate führt keine neue Serveraktion, Gerätefreischaltung oder APK-Veröffentlichung durch. AP-11/AP-12 bleiben bis zur dokumentierten jeweiligen Abnahme offen.
