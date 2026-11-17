# Aktueller Projektstand – 17.11.2026

## Verbindliche Fortsetzung

**AP13 Umsetzung in PR #31:** Getrennte aktuelle Daten, Stammdaten und Monatsarchive, verifizierte Publikation, Android-Caches/Monatsansicht/Lerncache, eine Sekunde Workerpause und erweiterte dauerhafte Stapelannahme sind implementiert. [Umstellung und Grenzen](AP13-UMSTELLUNG.md), [Vertrag](AP13-SYNC-VERTRAG.md). Lokale Python-/Vertragsprüfungen erfolgreich; Android-Paketprüfung wegen fehlendem lokalem Kapt-Cache im GitHub-Runner vorgesehen. Noch keine neue APK, keine Serveraktivierung, kein Merge und keine echte Geräteabnahme. AP13 erst nach Paketprüfung als abgeschlossen führen. AP12 bleibt abgenommen.

**Neueste Nutzerentscheidung, 17.11.2026: AP12 ist abgenommen und abgeschlossen.** Der Nutzer bestätigt die zuletzt als offen geführten Arbeiten als soweit durchgeführt, verweist auf den letzten Massenlauf und erklärt ausdrücklich: „Damit wäre ap12 für mich fertig.“ [Abschlussvermerk](AP12-ABNAHME.md). Dieser Entscheid hat Vorrang vor den älteren offenen AP12-Statusangaben. PR #30 ist inzwischen über `f148237` in main integriert. Größen-/Wiederaufnahme-Nachtest bleibt wie vereinbart auf die nächsten Testläufe verschoben, ohne AP12 erneut offen zu halten.

**Paketabschluss am 17.11.2026, vorrangig vor dem historischen Verlauf unten:** Der Nutzer hat den Merge von [PR #30](https://github.com/Bhomas86/Korbiva/pull/30) ausdrücklich freigegeben. Das Labor-Codepaket ist abgeschlossen. Der reale Nachtest der Snapshot-Größenkorrektur wird auf die nächsten Testläufe verschoben und ist damit kein Abschluss-/Mergeblocker; er bleibt ausdrücklich unbestätigt. Die folgende Übersicht unterscheidet Codeintegration und echte Geräte-/Betriebsabnahme.

| Paket/Bereich | Erledigter Umfang | Verbleibender Umfang |
| --- | --- | --- |
| AP10, lesende Verbindungsvorschau | Abgeschlossen; T15 A–H auf beiden Handys bestätigt, PR #11 | Kein neuer AP10-Prüfauftrag |
| AP11, native Schreibintegration | Kern über PR #18 integriert; Room-Outbox, Receipts/Snapshot, Einkaufen; spätere Wisch-/Lernfunktionen integriert und automatisiert geprüft; anschließendes AP12 vom Nutzer abgenommen | Bisherige Nachweise mit ihrem tatsächlichen Umfang erhalten |
| AP12-Basis und Korrekturen | **Vom Nutzer am 17.11.2026 abgenommen und abgeschlossen**; PR #19 und Folgepakete integriert; Signierung/Updates und bisherige Gerätebefunde dokumentiert | Kein offenes AP12-Paket; verschobener Größen-/Wiederaufnahme-Nachtest als Folgeprüfung, S25 weiterhin zurückgestellt |
| Beta7-Zeitformat | Veröffentlicht; Installation und Behebung des Zeitformatfehlers vom Nutzer bestätigt | Kein erneuter pauschaler Zeitformat-Test |
| Beta8/9-Tempomesslabor, PR #28–30 | Echte Messläufe und Beta9/Android12 durch Betreiberberichte belegt; Workerdiagnose, begrenzter HTTP423-Retry und 4-MiB-Grenze nur im Labor lokal geprüft; Codepaket abgeschlossen und PR #30 gemergt | Auf nächsten Testlauf verschoben: Snapshot über 1 MiB mit Code `1956a2f` veröffentlichen und acht zuletzt offene Aufträge bestätigen; nicht als bestanden führen |
| AP13, Datenaufteilung und Synchronisierung | Paketplanung vom Nutzer bestätigt; [Projektplan](PROJEKTPLAN.md) | Stammdaten, Monatsarchive, ETag-Cache, Lernaktualisierung, Workerstandard eine Sekunde und Messfortschritt; noch nicht implementiert |
| AP14, Bedienung und Komfort | Paketplanung vom Nutzer bestätigt | Verbleibende Abhak-/Wagen-/Vorschlagsprobleme, optionale Logos und Einheitenvorbelegungen aus AP-11-S01; noch nicht als neues Paket umgesetzt |
| AP15, Betrieb, Installation und Freigabe | Paketplanung bestätigt; neuer Server und neue Geräte ausdrücklich ergänzt | Installationsskript und einmalige Geräte-/Ordner-/Rechteeinrichtung erst in AP15 konkretisieren; außerdem Dauerbetrieb, Monitoring, Backup/Restore, Aufbewahrung und Freigabevorbereitung |
| Optionale Geschäftslogos und weitere Betriebsabnahme | Bestehende Vorgaben/Nachweise erhalten | Weiterhin offen; kein Autostart, Produktionswechsel oder Bereinigung durch Paketmerge |

### Nachweis und verschobene Nachtests des Laborpakets

- Geprüfter Code `1956a2f`: **332 Werkzeugtests** (acht optionale Auslassungen), **126 Worker-Tests** erfolgreich; acht Snapshotfälle nach abschließender Limitpräzisierung erneut grün. Keine Änderung an den gebundenen Worker-Aktivierungsquellen und keine neue APK im PR #30. Lokale Prüfungen sind keine zusätzlichen GitHub-Runner-/Handynachweise.
- Einzelläufe mit 3000, 1000 und 500 ms sind vom Betreiber zurückgemeldet. Die Läufe endeten mit leeren Warteschlangen; spekulatives gleichzeitiges Abhaken erzeugte erwartungsgemäß sieben Versionskonflikte. Das belegt keine vollständige Erfüllung aller spekulativen Kaufabsichten und keinen Zweibenutzer-ACL-Nachweis.
- Der lange 1000-ms-Lauf mit drei Wiederholungen schloss acht von neun Profilen ab. Der Snapshot war lesend gemessen 1.052.685 Bytes groß und überschritt die damaligen 1.048.576 Bytes; acht Aufträge blieben in der App ohne Receipt. Die 4-MiB-Korrektur erhält SQLite-Journal, IDs und Sequenzen. Erfolgreiche reale Wiederaufnahme ist noch nicht zurückgemeldet.
- **Nutzerentscheidung:** diesen Größen-/Wiederaufnahme-Nachtest in die nächsten Testläufe übernehmen; PR #30 jetzt zusammenführen. Der unvollständige Dreifachlauf wird nicht in einen vollständigen Leistungsnachweis umgedeutet. Batch/1000 ms bleibt eine vorläufige Messpräferenz, keine bereits umgestellte normale App-Synchronisierung.

### Vereinbarte Folgepakete AP13–AP15, noch nicht begonnen

Der Nutzer hat die vorgeschlagene Paketaufteilung angenommen. Die vollständige neue Planung steht in [PROJEKTPLAN.md](PROJEKTPLAN.md); sie ist eine aktualisierte Planung, keine wiedergefundene ursprüngliche AP13-Beschreibung. AP13 bündelt die nachfolgende Daten-/Lernaufteilung, AP14 die verbleibende Bedienung und Komfortfunktionen, AP15 Betrieb und Freigabe.

**Zusätzlicher Nutzerpunkt für AP15:** Installation auf einem neuen Worker-Server durch ein Skript, das Workername beziehungsweise Worker-Konto und App-Passwort interaktiv abfragt. Bei neuer Geräteanmeldung gibt der Benutzer in der App den gewünschten Nextcloud-Datenbestand/Ordner an; der Worker soll erforderliche Ordner und Zugänge/Berechtigungen einmalig einrichten. Testlauf als Bedienvorbild, exakter sicherer Ablauf, benötigte Rechte, Gerätezuordnung und Wiederaufnahme erst in AP15 gemeinsam klären. Dieser Eintrag beauftragt jetzt keine Installation oder Rechteänderung.

**Künftiger Workerstandard ist verbindlich 1000 ms Pause nach jedem vollständigen Zyklus**, zuzüglich HTTP-/Verarbeitungszeit. Dies ist ab jetzt eine Nutzerentscheidung, nicht mehr nur eine Benchmarkempfehlung. Umsetzung beim nächsten Workerpaket einschließlich Konfigurationsprüfung und Aktivierungsbindung: die bisherige normale Workerbasis validiert mindestens drei Sekunden. Laufende Serverprozesse und gebundene Quellen werden durch den jetzigen Dokumentationsabschluss nicht geändert. Die früher im Text nur vorläufige 1000-ms-Messpräferenz ist damit als Entscheidung überholt.

Aktuellen Zustand mit aktiven Listen/Sitzungen und den letzten drei Abschlüssen, Stammdaten für Produkte/Geschäfte/Einheiten sowie **eine Einkaufsarchivdatei je Monat** trennen. Ein kleines Archivverzeichnis mit Versionskennungen/ETags soll unveränderte Downloads vermeiden; Katalog und Archive lokal cachen. Alter einer Datei allein genügt nicht, maßgeblich ist die Änderung gegenüber dem zuletzt bekannten Stand. Lernaktualisierung frühestens nach sieben Tagen und bei neuer relevanter Historie prüfen; Laden/Berechnen während geöffneter App, keine Hintergrundarbeit nach Schließen. Bestehende persönliche/gemeinsame Lernregeln, exakte Mengen, Einheitensnapshots, Undo und Restore derselben Sitzung müssen erhalten bleiben. Die bestehende Drei-Abschlüsse-Regel begrenzt Restore und ist noch keine implementierte Auslagerung.

Bei der hierfür erforderlichen nächsten APK den Messbereich um **Schrittzeitstempel und x/y-Fortschritt** ergänzen. Vor Implementierung gemeinsamen Worker-/Android-Vertrag, verifizierte Veröffentlichung mit konsistenten Verweisen, Lerncache und Abnahme konkretisieren. WebDAV/zentraler SQLite-Single-Writer bleibt erhalten; AppAPI wird auf Nutzerentscheidung nicht eingeführt. Keine der besprochenen Auslagerungen ist bereits implementiert oder auf dem Server ausgeführt.

### Gefundene Planungsquellen

AGENTS und README verweisen auf diese Datei als verbindliche Fortsetzung. Der [nummerierte Updateplan](AP11-NAECHSTES-UPDATE.md) enthält AP-11-U01–U06, AP-12-U07 und die spätere Einheitenaufgabe; sein älterer Status wird durch diese Übersicht ergänzt. Der [Gesamttestplan](tests/TESTPLAN.md), die [AP12-Abnahme](AP12-ABNAHME.md) und der [Gerätedurchlauf](AP12-GERAETEDURCHLAUF.md) enthalten die detaillierten offenen Nachweise. Bei der GitHub-Prüfung wurden alle 28 verfügbaren Branchspitzen und Dateibäume sowie die verschiedenen AGENTS-/README-Stände und Testplanversionen verglichen. Ältere Branches sind historische Arbeitsstände und für sich kein Beleg für ein zusätzlich offenes Paket.

## Historischer Verlauf und frühere Nachweisstände

Die folgenden datierten Abschnitte bleiben als Historie erhalten. Formulierungen wie „noch keine Beta9-APK“ beschreiben ihren damaligen Stand; die oben dokumentierten neueren Nutzerberichte haben Vorrang. Kein alter offener Einrichtungsschritt wird allein aufgrund seiner Wiederholung in einem historischen Dokument erneut beauftragt.

**Fortsetzung 17.11.:** Reale Betreiberbefunde und die ergänzte interne Wiederaufnahmeprüfung stehen im [Folgebericht](tests/AP12-EINKAUF-BESTAETIGUNG-2026-11-17.md). Der S10-Formatfehler ist trotz gestartetem Worker weiterhin offen. Das Folgepaket erhält die Fehlermeldungsursache und ergänzt zwei zusammenhängende Durchläufe nach ungültiger Bestätigungsantwort bis Abschluss/Restore. Lokal 111 JVM-Tests und Lint erfolgreich; [Runner 43985931742](https://github.com/Bhomas86/Korbiva/actions/runs/43985931742) für `1641632` bestätigt 183 Tests einschließlich der neuen Native-Room-Fälle und bestehender Compose-Bedienung, Lint und Keine-APK-Prüfung. Nachträgliche separate Helferkorrektur: kurz leere Linux-Befehlszeile beim Start nicht mehr als Prozessidentität binden; lokal zwölf Prozess-/283 Werkzeugtests grün, Werkzeug-Runnernachlauf nicht gestartet (CLI-API `Forbidden`), erster Werkzeuglauf bleibt fehlgeschlagen dokumentiert. Einzelheiten im [strukturierten Folgebericht](test-results/ap12-shopping-confirmation-followup-2026-11-17.json). Keine neue APK. Die folgenden 179 Runner-Tests gehören weiterhin zum vorherigen Code `0b91a32`.

Der Nutzer verlangt vor einer weiteren APK die **interne Gesamtprüfung des Einkaufsablaufs**. Nach bestätigtem lokalem Undo hängt ein Kauf nach Ablauf der Frist wieder. Die aktuelle lesende Prozessausgabe enthält nur den getrennten alten Dienst, keinen S10-Worker. Der Grund des wiederholten Workerendes ist nicht nachgewiesen. [PR #25](https://github.com/Bhomas86/Korbiva/pull/25) enthält die geprüfte Gesamtprüfung, drei zusätzliche App-Korrekturen und einen kontrollierten Sitzungshalter mit privatem Log. **Beta 6 / Code 1006 ist nur vorbereitet; keine neue APK und kein Release.**

[Prüfmatrix](tests/AP12-EINKAUF-GESAMTPRUEFUNG.md), [strukturierter Prüfbericht](test-results/ap12-shopping-flow-audit-2026-11-16.json), [Sitzungsprotokoll](test-results/ap12-device-session-2026-11-16.json). Lokal 109 JVM-Tests, Lint, 126 Worker- und 280 Werkzeugtests erfolgreich (acht optionale Werkzeugfälle übersprungen). Die neuen 21 Einkaufsdurchläufe laufen zusätzlich mit Native Room; drei Compose-Fälle betätigen die echten Einkaufsdialoge. [Runner-Lauf 43970548154](https://github.com/Bhomas86/Korbiva/actions/runs/43970548154) erfolgreich: 179 Android-Tests und Lint, darunter sämtliche 21 neuen Durchläufe zusätzlich mit Native Room sowie drei neue echte Compose-Bedienfälle. Keine APK erzeugt. PR-Paketprüfung erstellt ausdrücklich keine APK.

## Implementierung und Integration

- AP10: getrennte lesende Verbindungsvorschau abgeschlossen; T15 A–H auf beiden Handys bestätigt. Historischer Release `t15-beta-5` bleibt unverändert.
- AP11 und AP12-Basis über PR #18/#19 integriert: native App, SQLite-Single-Writer, Room-Outbox, Receipt/Snapshot, gemeinsame Einkäufe, Presence, Wischgesten und Lernranking. Frühere Teil-PRs #12–16 und der Fachtestbranch sind enthalten.
- PR #20/#21: Transportfenster und Wisch-/Entfernenkorrekturen. PR #23: persistente Katalogentwürfe, revisionsgebundene Folgeänderungen und auftragsspezifischer Einkaufsstart. PR #24: Anwesenheitsaufträge sperren echte Kaufaktionen nicht mehr.
- PR #25: tatsächliches App-Modell mit Timer und DAV gegen künstlichen echten SQLite-Worker prüfen; manuell weckbarer Retry, überholte Presence-Ablehnung nach Abschluss und wahrheitsgemäße Speicherfehlermeldung korrigieren. Bestehende gebundene Worker-/PHP-/Credentialquellen bleiben bytegleich.

## Letzter veröffentlichter Kandidat und Nachweise

| Bereich | Belegter Stand |
| --- | --- |
| Permanente APK | [Beta 5](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.5), `de.korbiva.app`, Code 1005, Quelle/Tag `edc13ff`; [Release-Lauf 43952150886](https://github.com/Bhomas86/Korbiva/actions/runs/43952150886) erfolgreich |
| Signatur | App-ID/Version/höherer Code im Runner geprüft; öffentlicher Signaturbericht identisch zu Beta 1/2/4. [Nachweis](test-results/ap12-beta5-permanent-release-2026-11-16.json); kein unabhängiger lokaler Download der permanenten APK |
| Beta-5-Paket | [133 Android-Tests](https://github.com/Bhomas86/Korbiva/actions/runs/43950183398): 88 JVM, 36 Room, neun Compose; Lint und damalige Review-APK grün. Worker/Werkzeuge und Vertrag grün. Code `1a91abd`, PR #24 |
| Schlüssel | Betreiber bestätigt Erzeugung, gesicherte Wiederherstellung und Hinterlegung im Release-Environment. Schutzregeln nicht unabhängig verifiziert; keinen neuen Schlüssel erzeugen |
| Fachtest S10 | Bestehender Bestand 47→48 additiv freigeschaltet, vier alte Bindungen erhalten. ACL 18/18, Admin liest alle zehn Verzeichnisse. Getrennter alter Dienst unverändert. [Einrichtung und Historie](AP12-S10-EINRICHTUNG.md) |

Frühere vollständige Paketnachweise bleiben in [Beta 3](releases/AP12-BETA3.md), [Beta 4](releases/AP12-BETA4.md) und [Beta 5](releases/AP12-BETA5.md) erhalten. Synthetische HTTP-Antworten und echte lokale Room-Datenbanken ersetzen keine Nextcloud-/Handyprüfung.

## Aktuelle Betreiberabnahme S10

A: Hell/Dunkel funktioniert, bekannte weitere Fehler/Nachtests offen. B: sonst gut, bekannte Korrekturen nachtesten. C: alter Einkaufsstart nach Worker-Wiederaufnahme bei Version 93 bestätigt; anschließend lokales Abhaken/Undo bestätigt. Kauf nach Fristablauf aktuell ohne aktiven S10-Worker blockiert. Abschluss/Restore noch nicht physisch abgenommen. D: teilweise getestet. E: laut Betreiber auf dem Server getestet, vorhandene Ergebnisse zuerst zuordnen. F: normales Update und Listenerhalt bestätigt, darunter Beta 4 mit sichtbarer Versionsnummer.

Die jüngste Undo-Rückmeldung stammt aus dem Beta-5-Nachtestkontext; die installierte Versionsnummer wurde dabei nicht unabhängig erneut beobachtet. Keine Wiederholung schon bestätigter Fälle verlangen. Genaue negative HTTP-Fallmatrix, kontrolliertes Update mit ungeklärtem Auftrag und vollständiger Zweigerätenachweis bleiben offen. **Nur S10; S25 ist zurückgestellt.** [Issue #22](https://github.com/Bhomas86/Korbiva/issues/22) bleibt offen.

## Nächste Schritte

**Neue reale S10-Rückmeldung nach PR #25:** Die Server-Arbeitskopie wurde vom Betreiber per Fast-forward auf `11837fb` aktualisiert. Der Sitzungshalter meldete zunächst laufenden Preflight, anschließend `running: true` und `worker_ready: true`. Erster Zyklus: Version 100, zwei angewandte/bereinigte Aufträge, keine Ablehnung, Wiederholung oder Lücke. Dies ist der erste zurückgemeldete reale Start des Helfers, kein Nachweis seines Fortlaufs nach SSH-Abmeldung. `first_cycle` bleibt der erste Zyklus und ist kein aktueller Fortschrittszähler.

Die anschließenden Screenshots zeigen ausdrücklich **0.2.1-beta.5**, zunächst Synchronisation laut Betreiber, dann schreibgeschützten Offlinestatus beim Einkauf/Abhaken. Im Profil zuerst gespeicherte Version 101 mit „Antwortformat ungültig oder nicht unterstützt. Der bestätigte Stand wurde nicht ersetzt.“, später Version 103 mit „Diese Aktion wartet noch auf die Bestätigung vorheriger Änderungen.“ Der Fehler tritt damit auch nach bestätigtem Workerstart auf; der zuvor fehlende Worker erklärt diesen neuen Befund nicht ausreichend. Welche Antwort/Validierung fehlschlägt, bleibt ungeklärt. Nachfolgende lesende Betreiberabfrage: Serverversion 106; ein `trip.check_group` ist bei Version 100 mit ganzzahliger Objektrevision angewandt. Die sieben weiteren gezeigten Aufträge sind angewandt, ohne Fachhistorie und mit `object_revision: null`. Null ist für Presence zulässig; die fehlende Fachhistorie beweist deren Typ nicht. Der Commit eines Kaufs ist damit belegt, die Zuordnung zum jüngsten Tippen sowie DAV-Receipt und lokale Erledigung noch nicht. Der anschließend vom Betreiber ausgeführte GET-Vergleich bestätigt für alle acht geprüften Receipts HTTP 200 und Byte-/JSON-Gleichheit zum Journal. Dies gilt für die Workeridentität, nicht als Nachweis des Handyabrufs. Die Zeitangabe des Betreibers dient laut Klarstellung nur als Übergabehinweis aus dem vorherigen Bild-/Builddurchlauf; daraus keinen neuen Zeitstempel-Prüfauftrag ableiten. Verbindlicher Auftrag bleibt die gesamte Einkaufskette. Keine neue APK, keine Geräte-/Serverkennung oder echten Artikelnamen übernommen. Abschluss/Verlauf/Restore bleiben physisch offen. Vor weiterem Kauf/Neustart zunächst jüngste Serverergebnisse lesend zuordnen; bestehende Aufträge erhalten.

1. Interne Gesamtprüfung #25 ist erfolgreich abgeschlossen und nachgewiesen. Ein weiterer APK-Build bleibt ein separater nächster Schritt; dieser Prüflauf hat keine APK erstellt.
2. S10-Testworker ist mit dem Sitzungshalter gestartet und sein erster Bereitschaftszyklus vom Betreiber bestätigt. Nun den neuen Formatfehler und die jüngsten Auftrags-/Receipt-Ergebnisse lesend untersuchen; kein erneuter Start als pauschale Fehlerbehebung. Kein zweiter Writer, kein neuer Plan, kein Datenreset.
3. Danach nur fehlende/betroffene S10-Fälle aus [AP12 A–F](AP12-GERAETEDURCHLAUF.md) begleiten: bestätigter Wagen, Abschluss/Restore, schnelle Katalog-/Mengenfolgeeingaben und erforderliche Recovery-/Updatefälle.
4. Offene Betriebsnachweise T10–14 soweit betroffen, externes Backup/Restore sowie Monitoring/Retention nachführen. Produktionsumschaltung, Boot-Autostart oder Bereinigung werden durch keinen Merge freigegeben.

Dieser Status und [AP12-Abnahme](AP12-ABNAHME.md) bestimmen die Fortsetzung. Historische Planungsberichte behalten ihren datierten Umfang; daraus keinen erneuten Implementierungs- oder Schlüsselerzeugungsauftrag ableiten.

## Profil-Diagnose (Nutzerauftrag 17.11.2026)

Im bestehenden PR #26 ergänzt: [Analyse und Synchronisierung](tests/AP12-PROFIL-DIAGNOSE.md) mit aktuellem Arbeitsschritt, letzten Fehlern, Wiederholungszeitpunkt, Auftragszuständen und bereinigtem kopierbarem Bericht. Fehler bleibt nach Wiederverbindung im aktuellen App-Prozess erhalten. Fünf neue Tests, gesamter lokaler JVM-Stand 116 erfolgreich. Der ältere 183-Test-Runnernachweis gehört zum Stand vor dieser Ergänzung. Keine neue APK, keine Behauptung einer behobenen realen S10-Formatursache.

## Aktueller Auftrag: Android12-Zeitformat und Beta 7

Beta6 ist laut Nutzer installiert. Die aktuelle Analyse reproduziert die Offset-Inkompatibilität der älteren Zeitparserbasis bei aktiver Anwesenheit. [Beta 7](releases/AP12-BETA7.md) ersetzt alle betroffenen Serverzeit-Lesestellen durch einen gemeinsamen kompatiblen Parser und ergänzt einen echten Java11-Regressionslauf. Version1007 vorbereitet, Veröffentlichung und S10-Nachtest noch offen. Die früher heruntergeladenen Dateien mit leerer Presence waren gültig; kein Mitschnitt der konkret abgelehnten Handyantwort.

**Beta 7 geprüft:** PR #27, Code a804182, [Androidlauf](https://github.com/Bhomas86/Korbiva/actions/runs/44038793171): 192 Tests/Lint und Java11-Regression grün. Worker/Werkzeuge und Vertrag ebenfalls grün. Permanente Veröffentlichung und tatsächlicher S10-Nachtest getrennt nachführen.

## Neuer Auftrag: Beta-Tempomesslabor

Beta 7 ist über [Release-Lauf 44044921040](https://github.com/Bhomas86/Korbiva/actions/runs/44044921040) dauerhaft signiert veröffentlicht; Installation und Behebung des Zeitformatfehlers sind vom Nutzer bestätigt. Keine vollständige A–F-Abnahme. Aktuelle weitere Befunde: globale Sperre beim Abhaken, kein lokaler Wagenwechsel nach zwei Sekunden vor Bestätigung, Vorschläge verschwinden vor dem tatsächlichen Hinzufügen; diese normalen Bedienabläufe sind mit diesem Messpaket noch nicht umgebaut.

Der Nutzer hat das [Beta-Tempomesslabor](BETA-TEMPO-LABOR.md) beauftragt: separate Room-/Serverdatenbank und WebDAV-Testfreigabe, drei Übertragungsvarianten, Konflikt-/Vollständigkeitskontrolle und eigener Testworker mit 3000/1000/500 ms Pause. Versionsstand Beta 8 / Code 1008 vorbereitet. Stabile Versionen kompilieren nur eine leere Profilbrücke; kompilierte Artefakte werden auf Ausschluss der Laborklassen/-steuerung geprüft. Reale Laborbereitstellung, Server-Zeitmessung und neue APK stehen aus. Bestehende gebundene Workerquellen bleiben unverändert.

**Beta-8-Paketprüfung erfolgreich:** PR #28, Code `c891a2e`, [Androidlauf 44059679584](https://github.com/Bhomas86/Korbiva/actions/runs/44059679584): 200 Tests/Lint, echte Java11-Regression, Beta-Klassen vorhanden und zusätzlich kompilierter Build ohne Labormarker. Worker 126/Werkzeuge 291 (acht optionale Auslassungen), Vertrag grün. Alle 21 gebundenen S10-Workerdateien bytegleich. Status: zum Review bereit; noch kein Merge, keine APK und keine reale Laborbereitstellung/-Zeitmessung. Details/Nachweise im Laborleitfaden.

## Gebündelte Laborprüfung nach Betreiberbefund

Beta8 laut Nutzer installiert und Labor eingerichtet. Wiederholte Messabbrüche; Zugriffsauswertung zeigt zweimal Receipt-GET423 und einmal Snapshot-GET423 sowie16 erfolgreiche Inbox-/Receipt-/Bereinigungsvorgänge. Diese Aggregation beweist weder die individuelle Fehlerzuordnung noch die Sperrdauer oder den App-Empfang. Neuer ausdrücklich beauftragter [lesender Gesamtprüfer](BETA-LABOR-PRUEFUNG.md) mit nativer Empfänger-/Eigentümersicht, Worker-DAV-/Journalabgleich, begrenzter Logauswertung und Sperrbackend-Prüfung. Handy-HTTP und korrigierte automatische Wiederaufnahme bleiben getrennt offen. Keine APK-/Worker-/Rechteänderung und keine reale Ausführung dieses Prüfers behaupten.

Prüfcodepaket PR #29 für Code `929aa0b` vollständig grün: 203 Android-Tests/Lint, PHP-Syntax, 126 Worker-/306 Werkzeugtests (acht optionale Auslassungen), Vertrag und Java11-Regression. Die serverseitige Ausführung und deren bereinigter Bericht stehen aus. Separate Prüf-Arbeitskopie laut Anleitung; keine neue APK oder Änderung aktiver Workerquellen erforderlich.

## Beta9: Sperrbehandlung und Auswertung vorbereiten

Nutzer hat nach tatsächlichem Serveraudit die interne Prüfung/Korrektur der Sperrfälle und zusätzliche Beta-Auswertung beauftragt. Betreiberbericht: native Rechte aller acht Laborverzeichnisse und vorhandener Dateien korrekt, Redis lesend erreichbar, Snapshot26 passend und drei Receipts journalgleich; kein passender Laborprozess gefunden. Begrenzt423 wiederholen, Abbrüche/Queuezustand erhalten und HTTP-/Warte-/Phasendetails ausgeben, gesammelt im bestehenden PR #29. [Umfang und Prüffälle](releases/AP12-BETA9.md). Version0.2.1-beta.9/1009 vorbereitet; kein APK-Build oder echter Folgetest erfolgt. Die normalen Einkaufs-UX-Fehler bleiben getrennt offen.

**Beta9 vollständig intern geprüft:** PR #29, Code `f79c8de`, [Androidlauf 44100463675](https://github.com/Bhomas86/Korbiva/actions/runs/44100463675) mit 226 Tests/Lint, Java11, Native Room/Compose und Modulausschluss erfolgreich; Worker/PHP/Werkzeuge/Vertrag ebenfalls grün. [Nachweise und Grenzen](releases/AP12-BETA9.md). Noch keine Beta9-APK oder tatsächliche Wiederaufnahme auf dem S10. Nach dem geprüften Code ausschließlich Nachweisdokumente ergänzt.
