# Android-Abnahme auf zwei echten Geräten

**Aktuell 16.11.2026:** Die native Schreibintegration aus PR #18 ist gemergt. Die nachfolgenden read-only-/Checkout-Hinweise beschreiben die historische Ausgangslage. Aktueller ausführbarer AP12-Ablauf und offene Nachweise: [AP12-Abnahme](../AP12-ABNAHME.md). Kein bereits bestandener AP12-Handytest.

Vorbereitete Fälle T-15–17 und **V1-01–26**, Modell GPT-6.1 Sol · hoch. Nutzergeräte: S10 Android 12, S25 Android 17; tatsächliche OS-/Build-Version bei Ausführung festhalten. Kein Test ist allein durch eine lokale Compose-/JVM-Prüfung live bestanden. Die aktuelle verbundene App ist noch read-only; Schreib-/Presence-Fälle bleiben bis zur vollständigen Implementierung `blocked`.

## Ausgangslage und Nachweise

Zwei Testkonten, gleicher isolierter Modell-1-Bestand, verschiedene persistierte Geräte-IDs und private Token. APK-Hash, Kennung/Signatur, Commit und Gerät/Android pro Lauf festhalten. Keine Logs mit Tokens, realer Serveradresse oder OCS-UID weitergeben. Lokale Vorschau und verbundene App haben getrennte Kennungen; Ergebnisse nicht vermischen. Künstliche Beispielnamen verwenden, eindeutige IDs intern erhalten.

Testkatalog und vollständige Soll-Ergebnisse: [catalog.json](catalog.json), [verbindliche ursprüngliche 26 Fälle](../ABNAHMEKRITERIEN-V1.md). Für jeden Fall im Ergebnisprotokoll `observed` mit dem tatsächlichen Ergebnis füllen, nicht nur das Soll kopieren. Nach jedem Block bestätigten Server-/Appstand vergleichen. Wegen gemeinsamer Daten A und B koordiniert bedienen, keine zwei Testprogramme mit derselben Geräte-ID.

## Vorbereitung, Mengen und Listen (V1-01–07)

1. **V1-01:** Kaltstart. Hauptbereich Allgemein/Geschäft und jeweils separate Wagenaktion öffnen. Listenübersicht als Start, korrekter Zielbildschirm, freigegebene grüne/gelbe/mintfarbene Bereiche und Vektor-Wagenform vergleichen.
2. **V1-02:** Künstliche Käufe für häufig/kürzlich sowie selten/lange nicht genutzte Geschäfte erfassen; Reihenfolge anhand festgelegter Nutzungs-/Zeitformel prüfen, alle Geschäfte erreichbar lassen. Keine Deaktivierung/Ausblendung.
3. **V1-03:** Teilwort, Tippfehler, Vorschlagschip; Auswahl darf nur Eingabe füllen. Menge ändern und erst mit Enter/Häkchen speichern. Keine zusätzliche Aliasverwaltung oder graue Inline-Ergänzung erwarten.
4. **V1-04:** Allgemein zweimal Milch ohne Menge: Hinweis „Menge angeben?“, ohne Eingriff genau ein unbestimmter Posten, keine 1.
5. **V1-05:** Dieselbe Milch mit 2 l erfassen, dann ohne Menge: 2 l bleiben, jeweils Hinweis ohne Bestätigung. Null/negative Menge werden abgewiesen.
6. **V1-06:** In derselben Liste +1 l ergibt 3 l. Milch in anderer Liste getrennt anlegen; Zusammenlegefrage ausdrücklich ablehnen bzw. im zweiten Durchlauf bestätigen. Keine stille Herkunftsvermischung.
7. **V1-07:** Frischer Testzustand Allgemein 2 l, Geschäft 1 l. Einkauf eine Zeile 3 l. Weiterer Durchlauf 2 Becher und 300 g: getrennte Mengenbestandteile, keine erfundene Umrechnung. Herkunft nur nach ausdrücklichem Detailaufruf.

## Einkaufen und Rückgabe (V1-08–17)

1. **V1-08:** Haken innerhalb von zwei Sekunden rückgängig; danach Haken und sofort Ansicht verlassen/Hintergrund. Bei B kein bestätigter Kauf, kein späteres Nachsenden. Bereits gesendete unklare Vorgänge gesondert aufklären.
2. **V1-09:** 3 l planen, zweimal 1 l kaufen: eine Wagenzeile 2 l, offen 1 l.
3. **V1-10:** Offene Restmenge währenddessen von 1 auf 2 l erhöhen; gesamte Wagenzeile rückgängig: insgesamt 4 l offen, ursprüngliche Listen erhalten. Kein Überschreiben der fremden Erhöhung.
4. **V1-11:** Je 1 l Allgemein/Geschäft gekauft. Im Detaildialog nur 1 l Allgemein zurückgeben: Allgemein +1 l, Geschäftskauf bleibt; doppelte Bestätigung nicht zweimal anwenden.
5. **V1-12:** Allgemein 2 l plus Geschäft 1 l, Teilkauf 2 l: Geschäft 1 und Allgemein 1 gekauft, Allgemein 1 offen. Unbestimmte/inkompatible Anteile verlangen Auswahl statt Schätzung.
6. **V1-13:** Allgemein und ausgewähltes Geschäft leer, anderes Geschäft gefüllt: kein Start/keine neue Restore-Sperre. Ein unbestimmter relevanter Posten reicht anschließend zum Start.
7. **V1-14:** Alle relevanten Posten kaufen: leere offene Liste mit gefülltem Wagen bleibt erreichbar und abschließbar.
8. **V1-15:** Frische Sitzung ohne Käufe; alle relevanten Posten entfernen/verschieben: nach geklärter Outbox automatisch leer beenden, Hinweis ohne Bestätigung, kein Archiv/Lernevent. Eröffnungssperre für älteren Restore bleibt.
9. **V1-16:** A/B öffnen dieselbe Kette und kaufen abwechselnd: eine Sitzung und gemeinsamer Wagen. Echte Presence-Kürzel nur bei aktiver Einkaufsansicht; Hintergrund/TTL prüfen. Presence niemals als Kaufsperre werten.
10. **V1-17:** A öffnet Abschlussdialog, B hält einen lokalen ungesendeten Haken bzw. ändert einen Quellposten. Konflikt/Abbruch sichtbar, genau ein finaler Abschluss, offene Posten bleiben. Dialog zählt Gruppen, nicht Liter.

## Archiv und Lernen (V1-18–22)

1. **V1-18:** Gültigen Kauf wiederherstellen: gleiche Trip-ID, gekaufte Teile im Wagen, offene unverändert. Erneut abschließen: eine Sitzung/ein final wirksamer Lernabschluss.
2. **V1-19:** Nach Archivkauf neue Sitzung derselben Kette eröffnen und normal oder leer beenden: alter Restore bleibt gesperrt, verständlicher Grund, Archiv weiter lesbar.
3. **V1-20:** Für neue Zielarchivsitzung genau zwei erste Abschlüsse anderer Ketten erzeugen: noch zulässig. Dritten ersten Abschluss erzeugen: gesperrt. Erneuter Abschluss einer bereits bekannten Sitzung zählt nicht zusätzlich.
4. **V1-21:** Produkt und Geschäft umbenennen: aktueller Name auch im Archiv, unveränderte Mengen/Einheiten/Herkünfte und IDs; Lernen bleibt erhalten. Veralteter zweiter Namensdialog nach T-08 darf nicht still überschreiben.
5. **V1-22:** A/B planen bewusst unterschiedlich. Persönliche Vorschläge getrennt, gemeinsames Abhakmodell der Kette. Sechs nachfüllbare Vorschläge, keine schon aktiven erneut; keine Umsortierung während des laufenden Einkaufs. Fehlende vollständige Historie ergibt alphabetischen Fallback, keine erfundenen Lernprofile.

## Verbindung, Ausfälle, Logos und Update (V1-23–26)

1. **V1-23/T-15:** Browser-Login v2 auf beiden Geräten, echte OCS-Zuordnung, gleicher bestätigter Bestand. Offline nur lesen. Abmelden und Konto wechseln: keine fremden Ansichten/Profilreste, keine Serverdaten gelöscht. Ausgewählten Testtoken widerrufen und 401/403 gegenüber Offline unterscheiden; unklare Outbox und Sequenz/Device erhalten.
2. **V1-24/T-16:** Gleichzeitig ändern und Abschluss/Restore auslösen; Netz nach Upload vor Antwort bzw. während Receipt-Abfrage trennen. Appprozess beenden, neu öffnen: gleiche ID/Sequenz/Bytes, keine doppelten Käufe/Archive, kein Erfolg allein aus ACK. Testharness-Unterbrechungen nur am eigenen Testclient. In Hintergrund keine neuen Poll-/Upload-/Presence-Requests; bereits laufende Anfrage darf auslaufen.
3. **V1-25:** Kein Logo, defektes Logo und zentral gespeichertes Logo auf neuem Gerät: Kürzel/Textfallback bedienbar, Version/Cache lädt korrekt, kein permanenter Fremdwebsite-Abruf. Ist der tatsächliche Logotransport noch nicht implementiert, Fall begründet blockieren.
4. **V1-26/T-17:** Folge-APK gleicher Kennung/Signatur ohne Deinstallation über Testinstallation installieren; Verbindung/Cache/Identität und unklare Outbox erhalten. Hell/Dunkel, große Systemschrift, Tastatur offen/geschlossen, kleine S10-Fläche und S25-Fläche prüfen. Touchziele, abgeschnittene Texte, Wagen/Abschluss, Zurücktaste und Einhandbedienung dokumentieren. Settings vor/nach der Prüfung gezielt wiederherstellen.

## Bereits vorbereitete technische Android-Prüfungen

Diese Befehle erst im vollständigen App-Checkout mit vorhandenem JDK/SDK und ausgewähltem Testgerät ausführen. Sie ersetzen keinen echten Login mit zwei Konten. Keine unbekannten Handys pauschal installieren/abmelden oder Daten löschen.

```bash
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:testLocalDebugUnitTest
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:connectedLocalDebugAndroidTest
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:connectedConnectedDebugAndroidTest
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:lintLocalDebug :app:lintConnectedDebug
```

IME-/große-Schrift-Sonderfälle benötigen die in [ANDROID-BUILD](../ANDROID-BUILD.md) beschriebenen Voraussetzungen. Einen erfolgreichen vollständigen Lauf nicht ohne betroffene Änderung wiederholen. Der Diagnosebranch allein enthält weder Gradle-/App-Checkout noch eine freigegebene produktive APK; keine Befehle als dort bereits ausführbar ausgeben.
