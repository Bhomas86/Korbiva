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
| AP-11-U04 | Neuer Produktdialog übernimmt eingegebenen Namen; Mengen-/Einheitenentwurf bleibt erhalten; Speichern führt nachvollziehbar zurück in die Listenplanung | 0,5–1 h | Verhalten F03 entschieden; Entwurf abschließend prüfen |
| AP-11-U05 | Mehrere Artikel und unabhängige Planungsänderungen ohne Warten auf jeden Server-ACK. Dauerhafte lokale Aufträge mit stabilen IDs/Bytes, sichtbares „ausstehend“, geordnete Übertragung, Wiederanlauf, erkennbare Ablehnung und gesicherte Abhängigkeiten beim neuen Produkt | 12–24 h | F04 entschieden: auch dieselbe ausstehende Zeile sofort ändern/entfernen; Entwurf dafür erweitern und prüfen |
| AP-11-U06 | Übergreifender Nachweis: Migration erhält Identität/Outbox; schnelle Erfassung, Neustart, Netzabbruch und Konflikte; zwei dauerhaft gleich signierte APKs werden tatsächlich übereinander installiert | 4–8 h | Nach U02–U05; zusätzlich echte Geräte nötig |
| AP-12-U07 | Erste dauerhafte Beta verteilen, alte Outbox klären, einmalig neue App-Geräteordner/UID-Zuordnung und Rechte prüfen, Serverbestand vergleichen, beide Handys abnehmen. Bisherige App erst danach ablösen | 2–4 h | Nach allen vorigen Paketen und konkreter Übergabe-/Releasefreigabe |

**Summe nach Entscheidung F04: 25,5–49 aktive Stunden, ungefähr 4–7 Entwicklungstage.** Bei erstmaliger Schlüssel-/CI-Einrichtung und noch ungeklärter Bedienung ist die obere Hälfte realistischer als eine Punktzusage. Die bisher genannte Schätzung von 2–3 Tagen bezog sich auf die drei UX-Punkte; die dauerhafte Releasebasis und der einmalige Geräteübergang kommen hinzu. Bereits begonnener Code kann Aufwand reduzieren, muss aber noch gegen den geklärten Zielablauf geprüft werden.

F04 ist entschieden: Ausstehende Zeilen müssen sofort editierbar und entfernbar sein. Die dafür veranschlagten **zusätzlichen 4–8 h** für dauerhafte Folgeänderungen/Abhängigkeiten und Recoverytests sind jetzt in U05 und der Gesamtsumme enthalten, nicht zusätzlich aufzuschlagen. Das ist keine Erweiterung zu allgemeinen Offline-Eingaben.

## Bereits festgelegt – nicht erneut abfragen

1. Die drei UX-Punkte gehören in das nächste Update.
2. Dauerhafte Signierung und reguläre Updates ohne Deinstallation werden jetzt aufgebaut.
3. Der einmalige neue Geräteübergang einschließlich erneuter Ordner-/Rechteeinrichtung ist akzeptiert.
4. Derselbe gemeinsame Serverbestand bleibt erhalten; keine neue leere Worker-DB.
5. Online-first gilt weiter. Bereits bei Verbindung begonnene ausstehende Aufträge bleiben dauerhaft erhalten; neue Offline-Eingaben sind kein zusätzlich beauftragtes Feature.
6. Beta-Download zunächst als geprüfte APK, normale Android-Installationsbestätigung. Ein automatischer Hintergrund-Updater/Store ist nicht Voraussetzung dieses Updates.
7. Schlüsselverwahrung ausdrücklich entschieden: geschützte GitHub-Secrets für Release-Builds; Passwortmanager für die dauerhafte Sicherung von Keystore und Zugangsdaten. Noch kein Schlüssel erzeugt und noch keine Secrets hinterlegt.
8. Beim Speichern eines fehlenden Produkts wird es direkt mit der zuvor eingegebenen Menge/Einheit auf die aktuelle Liste gesetzt. Kein zweites „Hinzufügen“ verlangen; Name und Mengenentwurf gehen beim Dialogwechsel nicht verloren.
9. Auch dieselbe noch unbestätigte Zeile muss sofort änderbar und entfernbar sein. Keine Sperre dieses Postens bis zur Serverbestätigung als Endlösung.

## Entscheidungen und offene Fragen – Bedienung F03/F04 entschieden; nächster Schritt technische Einrichtung F02

### F01: Schlüsselverwahrung – entschieden

Der Nutzer hat GitHub-Secrets für das Bauen und den Passwortmanager für die dauerhafte Sicherung ausdrücklich gewählt. Das wird nicht erneut zur Auswahl gestellt. Der Schlüssel wird nur beim Signieren veröffentlichter APKs benötigt, nicht zur App-Laufzeit, beim Synchronisieren oder bei der Installation auf den Handys. Die endgültige Einrichtung darf keinen privaten Schlüssel oder Passwortwert in Chat, Git oder Build-Artefakte ausgeben.

### F02: technische Einrichtung – nach den Bedienungsfragen

Vor der eigentlichen Schlüsselerzeugung noch den geeigneten Einrichtungsrechner bestimmen und prüfen, wie Schlüsseldatei und Zugangsdaten im vorhandenen Passwortmanager gesichert/wiederhergestellt werden können. Die frühere Frage Windows/Linux/Server betrifft nur diesen technischen Ablauf; die Verwahrungsentscheidung F01 ist damit bereits beantwortet. Noch keine neue abhängige Schlüssel-/Secret-Einrichtung beginnen. Die Release-Einrichtung wird anschließend mit dem Betreiber in geschützten Eingabefeldern durchgeführt; keine Geheimnisse im Chat anfordern. Diese technische Frage blockiert nicht die vorherige Klärung von F03/F04.

### F03: Abschluss beim Anlegen eines fehlenden Produkts – entschieden

Der Nutzer hat ausdrücklich entschieden: Die schon eingegebenen Daten übernehmen; nach Bestätigung im Produktdialog Produkt **und den gewünschten Listenposten** gemeinsam dauerhaft vormerken. Der Artikel steht direkt mit eingegebener Menge/Einheit auf der aktuellen Liste; danach ist die Eingabe für den nächsten Artikel frei. Kein erneutes Eingeben des Namens und kein zweiter Klick auf „Hinzufügen“. Die fachliche Serverbestätigung bleibt vom lokalen Vormerken getrennt sichtbar. Abhängige Schritte und Fehler müssen korrekt behandelt werden: Scheitert die Produktanlage, darf kein scheinbar bestätigter Listenposten übrigbleiben und der Eingabeinhalt muss nachvollziehbar erhalten bleiben.

### F04: Weiterbearbeitung noch ausstehender Zeilen – entschieden

Der Nutzer hat ausdrücklich die sofortige Bearbeitung und Entfernung **derselben noch unbestätigten Zeile** gewählt. Weitere Artikel können ebenfalls ohne globale Warte-Sperre erfasst werden. Die Oberfläche zeigt den zuletzt lokal gewünschten Zustand und kennzeichnet weiterhin, was noch nicht serverbestätigt ist.

Für die Implementierung und Abnahme verbindlich:

- Noch nicht übertragene lokale Entwürfe und bereits eingefrorene/übertragene Aufträge unterscheiden. Bereits vergebene Operation-IDs/Sequenzen und unveränderliche Bytes nicht nachträglich umschreiben, verwerfen oder unter neuer Identität wiederholen.
- Erneute Mengenänderung/Entfernung dauerhaft mit der vorigen Änderung verknüpfen; auch nach App-Neustart oder verlorener Uploadantwort darf keine Aktion verlorengehen oder doppelt wirken.
- Scheitert eine vorausgesetzte Produkt-/Listenanlage, abhängige Aktionen nicht als erfolgreich anzeigen; Inhalt und Konflikt verständlich erhalten. Keine stillschweigende neue Verknüpfung zu einem fremden Produkt/Posten.
- Andere Geräteänderungen weiterhin mit Revisions-/Konfliktregeln behandeln. Ein neuer bestätigter Stand darf nicht bloß als Vorwand dienen, alte absolute Eingaben ungeprüft mit frischen Guards zu überschreiben.
- Testfälle: hinzufügen → Menge ändern; hinzufügen → entfernen; mehrfach ändern → entfernen; neuer Artikel samt Listenposten → sofort ändern; Neustart/Netzabbruch während dieser Folgen; gleichzeitige Änderung am zweiten Handy.

Der bereits begonnene einfache Queue-Entwurf muss entsprechend erweitert werden; der bisherige Ansatz, nur andere Artikel freizugeben und denselben Posten zu sperren, erfüllt die Entscheidung nicht. Die Zusatzzeit ist in U05 enthalten.

### F05: konkreter Übergabezeitpunkt

Erst wenn Build, Schlüssel und Prüfungen fertig sind: Zeitpunkt für die einmalige App-/Geräteübergabe abstimmen. Vorher sicherstellen, dass die alte App keine ungeklärten Aufträge mehr hält. Die frühere Akzeptanz neuer Geräteordner ist bereits vorhanden; keine pauschale Wiederholung der alten Servereinrichtung und keine automatische Löschung alter Journal-/Receipt-Daten.

## Umsetzungsschritte nach der Klärung

1. Die Entscheidungen F03/F04 bei der Umsetzung anwenden; beide Bedienungsfragen sind geklärt und werden nicht erneut gestellt.
2. Die technische Einrichtung F02 auf Basis der bereits festgelegten Verwahrung durchführen; U01/U02 bis zum prüfbaren Releasepfad umsetzen. U03/U04 als kleine UI-Änderungen und U05 als eigenes Paket für die Daten-/Sync-Änderungen fertigstellen. Noch keine ungetestete Endnutzer-APK verteilen.
3. Featuretests und danach U06 ausführen. Insbesondere dürfen lokale Entwürfe nie als Serverbestätigung erscheinen; Ablehnungen müssen den betroffenen Artikel nennen und die Eingabe nachvollziehbar erhalten. Keine ID-/Sequenz-Neuvergabe beim Wiederanlauf.
4. Erste dauerhaft signierte Beta mit festem Code und dokumentiertem Zertifikat bauen; Installations-Update mit einer zweiten ebenso signierten Fassung prüfen. Das ist getrennt vom einmaligen Wechsel der heutigen Test-App.
5. Erst nach F05 kontrolliert auf beiden Handys übergeben. Anschließend Updates derselben App-ID und Signatur durchführen; eine neue App-Version allein verlangt keine neue Worker-Freigabe.

## Später vorgemerkt: AP-11-S01 – metrische Einheiten und Umrechnung

**Nutzerwunsch erfasst, ausdrücklich nicht Bestandteil des jetzt geplanten Updates.** Vorbelegte kompatible Mengen-/Einheitenfamilien anbieten, insbesondere Milliliter/Liter und Gramm/Kilogramm; passende Mengen desselben Produkts umrechnen und zusammenrechnen. Beispiele: `500 ml + 1 l = 1,5 l` und `250 g + 0,5 kg = 750 g`. Weitere Präfixe können im späteren Paket festgelegt werden, ohne jetzt zusätzliche Einheiten zu versprechen.

Die vorhandene Worker-/App-Basis kennt bereits `compatibility_key`, `base_factor`, Decimal-Rechnung und historische Einheitensnapshots. Der spätere Aufwand liegt daher insbesondere bei sinnvollen Vorbelegungen, Produktauswahl, Anzeige, Tests und der kontrollierten Einbindung bereits vorhandener Einheiten. Keine pauschale Neuerstellung oder stillschweigende Zusammenlegung benutzerdefinierter Einheiten.

Für die spätere Abnahme festhalten:

- Umrechnung/Summe nur innerhalb derselben Größenfamilie und desselben Artikels; Masse und Volumen nicht ohne eine gesonderte fachliche Grundlage ineinander umrechnen.
- Mengen und Teilkäufe bleiben exakt; Darstellung/Rundungsregeln vor Umsetzung festlegen, kein Mengenverlust und keine erfundene Menge für unbezifferte Posten.
- Bestehende Produkt-/Einheiten-IDs, Originalmengen und archivierte Einheitensnapshots erhalten; alte Einkäufe nicht rückwirkend umschreiben.
- Sinnvolle Einheiten in der Artikelauswahl verfügbar machen, ohne erneute manuelle Anlage für jedes Produkt.

Dieses spätere Paket wird vor seiner Umsetzung separat geschätzt und eingeplant. Die Gesamtschätzung von U01–U07 bleibt dadurch unverändert. Es benötigt jetzt weder neue Serveraktionen noch weitere Rückfragen.

## Nachweise und Abschlussgrenzen

Ein lokaler Build des begonnenen Entwurfs ist kein bestandener Migrations-, Schlüssel-, Update- oder Handynachweis. Zahlen aus bisherigen Worker-/Android-Tests behalten ihren jeweiligen Quell-/Prüfstand; sie werden nicht auf neue Queue-/Migrationstests umetikettiert. Dieses Planupdate führt keine neue Serveraktion, Gerätefreischaltung oder APK-Veröffentlichung durch. AP-11/AP-12 bleiben bis zur dokumentierten jeweiligen Abnahme offen.
