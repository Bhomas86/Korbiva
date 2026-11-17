# AP12 – Abschluss und Abnahme

## Nutzerabnahme und Paketabschluss – 17.11.2026

**AP12 ist abgenommen und abgeschlossen.** Der Nutzer bestätigt zu den zuletzt als offen genannten Arbeiten: „Dies habe ich soweit eigentlich gemacht. Aus dem Punkt ist der letzte massenlauf resultiert.“ Die ausdrückliche Abschlussentscheidung lautet: „Damit wäre ap12 für mich fertig.“ Dies wird als Betreiber-/Nutzerabnahme dokumentiert, nicht durch weitere pauschale Wiederholungen bereits durchgeführter Prüfungen ersetzt.

AP11-/AP12-Basis und die Folgekorrekturen sind integriert; [PR #30](https://github.com/Bhomas86/Korbiva/pull/30) wurde mit Mergecommit `f148237` in main übernommen. Die zurückgemeldeten Beta9-Messläufe und bisherigen Geräte-/Update-/Rechte-Teilnachweise bleiben mit ihrem tatsächlichen Umfang erhalten. Der letzte Dreifachlauf wird wegen seines dokumentierten Größenabbruchs nicht rückwirkend als vollständig erfolgreich bezeichnet.

Der reale Nachtest der 4-MiB-Laborkorrektur einschließlich Bestätigung der acht zuletzt offenen Aufträge bleibt auf ausdrücklichen Nutzerwunsch bei den nächsten Testläufen. Er ist kein AP12-Abschlussblocker. S25 bleibt zurückgestellt; eine zusätzliche tatsächliche Prüfung dieses Geräts ist mit dem Abschluss nicht behauptet. Sonstige separat geplante Betriebs-/Produktionsarbeiten bleiben eigenständige Folgearbeiten.

**Künftiger Workerstandard: eine Sekunde Pause nach jedem vollständigen Zyklus.** HTTP-/Verarbeitungszeit kommt hinzu. Diese Nutzerentscheidung ersetzt die bisher nur vorläufige Einordnung von 1000 ms als Messpräferenz. Sie wird bei den nächsten Workeranpassungen umgesetzt; dieser Abschlussvermerk ändert keinen laufenden Serverprozess oder bestehende Aktivierungsbindung. Die bisherige normale Workerbasis akzeptiert in ihrer Konfigurationsprüfung erst Werte ab drei Sekunden; das muss die nächste entsprechende Anpassung mit berücksichtigen.

Stammdaten, Monatsarchive, ETag-Verzeichnis und zeitlich begrenzte Lernaktualisierung werden als neues, noch nicht begonnenes Paket geplant. Zeitstempel und x/y-Fortschritt kommen bei der dafür nötigen nächsten APK hinzu. Eine neue APK wird nicht allein für den AP12-Abschluss gebaut.

## Historische Umsetzung und frühere Nachweisstände

Die folgenden Abschnitte behalten ihren datierten Stand. Ältere Formulierungen zu offenen AP12-Geräteblöcken werden durch die obige ausdrückliche Nutzerabnahme ersetzt; einzelne technische Ergebnisse werden dadurch nicht nachträglich erfunden.

Stand 16.11.2026: AP11/PR #18 und AP12/PR #19 sind in main integriert. [Projektstatus](PROJEKTSTATUS.md) und [konkreter Gerätedurchlauf A–F](AP12-GERAETEDURCHLAUF.md). Echte Geräte-/Release-/Betriebsnachweise bleiben getrennt von der Codeintegration. Keine Serverumstellung oder Geräteinstallation durch den Merge.

## Implementiert

- Linkswisch einer bestätigten oder ausstehenden Planungszeile: zwei Sekunden lokale Vormerkung mit Rückgängig. Erst danach wird die Entfernung dauerhaft reserviert. Navigation bricht die lokale Vormerkung ab; ohne aktive Verbindung/Schreibberechtigung entsteht kein Auftrag. Originalrevisionen werden nicht durch inzwischen eingetroffene Revisionen ersetzt. Produktstamm bleibt erhalten.
- Linkswisch des Vorschlagsblocks blendet nur diesen Block für die aktuelle Planung aus. Einblendbutton und vorhandene Entfernen-Aktionen bleiben als Alternative zur Geste.
- Persönliches Vorschlagsranking mit bestätigter Häufigkeit, Aktualität und Geschäftsbezug; persönliche Reihenfolgen ab zehn aussagekräftigen Planungen mit mindestens zwei verschiedenen Artikeln, graduell verstärkt. Übergänge erfordern mindestens drei Beobachtungen. Saisonbonus erst bei Beobachtungen desselben Monats aus mindestens zwei Jahren. Keine externe KI oder neuen privaten Netzwerkdienste.
- Sechs nachfüllbare Vorschläge, aktive/übernommene und lokal ausstehende Produkte ausgeschlossen. Angezeigte Chips bleiben beim Tippen und bei Hintergrundaktualisierung stabil; Lücken werden ergänzt. Suchtreffer behalten ihre Suchübereinstimmung als Reihenfolge.
- Gemeinsame Abhakreihenfolge je Geschäft aus mindestens zehn final geschlossenen Sitzungen und mindestens drei Beobachtungen je Produkt. Wiederherstellung zählt dieselbe Trip-ID nicht doppelt; stornierte Käufe und erneut aktive Sitzungen zählen nicht als final. Während des Einkaufs bleibt die geladene Reihenfolge stabil.

## Begrenzte Lernhistorie statt erfundener Vollständigkeit

Der vorhandene Datensatz markiert `planning_complete` und `purchases_complete` als false. Diese Aussagen bleiben unverändert. Beim nächsten ausdrücklich vom Betreiber gestarteten, aktualisierten Worker mit verifizierten Gerätebindungen wird zusätzlich `learning.cohort.v1` mit `learning_since_version` versioniert publiziert. Der Startwert bleibt bei Neustart und zusätzlichen Bindungen erhalten. Kein Deployment wird hier automatisch ausgeführt.

Android lernt nur aus Ereignissen ab dieser Grenze mit serverseitigem Actor und passender veröffentlichter Gerätebindung. Für Käufe muss auch der Sitzungsstart innerhalb dieser Historie liegen; alle berücksichtigten Käufer müssen gebunden sein. Alte/anonyme Ereignisse werden nicht Personen zugeschrieben. Ohne ausreichende Daten bleibt die alphabetische Reihenfolge. Der Start der Datenerfassung bedeutet also nicht, dass bereits zehn Planungen vorliegen.

Die Simulation verwendet **künstliche, realitätsnahe Daten**, keine behaupteten echten Haushaltseinkäufe: zwanzig Planungen/Einkäufe, getrennte Nutzer/Geschäfte, Schwelle vor zehn, Ausschlüsse, doppelte Sitzungen, zukünftige Ereignisse sowie Historiengrenze/Undo. Keine zwanzig manuellen Testeinkäufe erforderlich. Echte private Historie wurde nicht gelesen oder ins Repository kopiert.

## Automatisierte Prüfung

Die Suite `LearningRankingTest` prüft die Simulation und den Snapshot-Adapter. `UndoWindowTest` prüft den auch für Wischen genutzten Timer einschließlich Abbruch ohne Auftrag. `NativeSyncTest` ergänzt Room-Neustartprüfungen mit dem tatsächlichen `NextcloudDavTransport` und einem künstlichen Wire: verlorene HTTP-Antwort nach Annahme, Wiederanlauf ohne zweiten PUT, 401/403/429/503 mit erhaltenen Bytes/Identität/Sequenz. Dies sind keine echten Nextcloud-/ACL-Nachweise.

Lokal erfolgreich: **54 Android-JVM-Tests**, Lint/Review-APK, **126 Worker-Tests** und **203 Werkzeugtests**. [Lokales Prüfprotokoll](test-results/ap12-local-2026-11-16.json) mit Quellstand und Abgrenzungen. **GitHub erfolgreich:** [Paketlauf 43785991740](https://github.com/Bhomas86/Korbiva/actions/runs/43785991740) mit **75 Android-Tests, davon 21 echte Room-Fälle**, Lint und APK-Build. [CI-Prüfprotokoll](test-results/ap12-android-ci-2026-11-16.json). Worker-/Werkzeuglauf und Sync-Vertragsprüfung ebenfalls grün. Diese Werte gelten für die integrierte Basis. Die nachfolgenden S10-Befunde führen zu zusätzlichen Android-Korrekturen für Beta 2 in PR #20; sie sind getrennt zu prüfen. GitHub Actions nur gezielt zum Paketabschluss; keine Wiederholung je Zwischenpush.

## Vor dem nächsten Handytest – Betreiber erforderlich

1. **Schlüssel bereits eingerichtet:** Betreiber-Rückmeldung unten beachten; nicht erneut erzeugen. Environment-Schutzregeln und tatsächlichen Release prüfen. Anleitung: [Dauerhafte Beta](releases/DAUERHAFTE-BETA.md). Private Schlüssel/Passwörter nicht in Chat oder Repository senden.
2. Nach Review/Merge eine dauerhaft signierte APK bauen. Bisherige Serverdaten und ungeklärte Outbox vor dem einmaligen Wechsel der App-Kennung prüfen. Keine Deinstallation mit unklaren Aufträgen.
3. Aktualisierung des isolierten Testworkers kontrolliert vorbereiten und freigeben; genau einen Writer, Backup, richtigen Datenbestand und Geräte-/OCS-/ACL-Bindungen beibehalten. Neue App-Geräte einzeln binden. Kein Produktionswechsel/Boot-Autostart durch AP12-Codeprüfung.

## Kompakte manuelle Testblöcke (Testkatalog; aktuellen Betreiberstand unten beachten)

| Block | Auf beiden Handys prüfen | Nachweis |
| --- | --- | --- |
| A – Oberfläche/Eingabe | Dunkelmodus, große Schrift/Tastatur; fehlenden Artikelnamen und Menge übernehmen; mehrere Artikel ohne Serverwarten; ausstehende Menge ändern/entfernen | Version/Commit, tatsächliches Verhalten |
| B – Wischen | Links entfernen, rechtzeitig Rückgängig; nochmals wischen und bestätigen lassen; Navigation/Hintergrund während Frist; Vorschläge aus-/einblenden; offline keine neue Entfernung | Produkt bleibt im Katalog, kein Doppelauftrag |
| C – Zusammenarbeit | A/B planen und ändern parallel; Teilkauf, 2s-Kauf-Undo, gemeinsamer Wagen, Abschluss/Restore derselben Sitzung | Version/Bestand auf beiden Geräten, keine verlorenen Mengen/Doppelarchive |
| D – Ausfälle | Netz nach Upload vor Antwort bzw. während Receipt-Abfrage trennen, Appprozess beenden/neustarten; Hintergrund, Abmeldung/Kontowechsel | gleiche Auftrags-ID/Sequenz/Bytes; kein weiterer Hintergrundrequest; keine Kontovermischung |
| E – Rechte | Eigene Inbox darf neue Datei erstellen, aber keine bestehende überschreiben/löschen; fremde Inbox sowie Snapshot/Receipts nicht beschreibbar | gezielte negative HTTP-Proben nur im freigegebenen Testbestand; effektive ACL-Metadaten allein genügen nicht |
| F – Update | Zwei aufeinanderfolgende APKs gleicher permanenter Kennung/Signatur mit steigender Versionsnummer installieren, ohne Deinstallation | Anmeldung, Theme, Geräte-ID, Sequenz, bestätigter Cache und unklare Outbox bleiben erhalten |

Die bestehenden 26 fachlichen Fälle in [Android-Abnahme](tests/ANDROID-ABNAHME.md) bleiben referenziert; diese Blöcke bündeln die Durchführung und behaupten keine neuen bestandenen Gerätetests. Lernqualität wird simuliert; auf dem Handy genügt die Bedienung der Vorschlagsleiste. Optionale Logos und spätere Einheitenvorbelegungen sind keine stillschweigend erledigten Funktionen. Vollständige AP12-Abnahme erst mit dokumentierten echten Nachweisen.

## Betreiber-Rückmeldung zur Signierung – 16.11.2026

Der Nutzer hat die Erstellung auf Windows, die Sicherung als KeePassXC-Anhang und den Export der Sicherung durchgeführt. Der Helfer `publish-secrets` meldet `passed: true` und `published_secrets: true`. Damit sind Keystore-Prüfung, bytegleiche wiederhergestellte Sicherung sowie Übertragung der vier Environment-Secrets und des öffentlichen Zertifikatsfingerabdrucks erfolgreich zurückgemeldet. Das frühere fehlende Environment wurde im Einrichtungsablauf behoben. Private Datei, Passwort und Fingerabdruck wurden hier nicht übernommen. Die im JSON verbleibende Eigenschaft `backup_required` ist ein allgemeiner Hinweis, kein Fehler oder fehlgeschlagener Vergleich.

**Permanenter Release erfolgreich:** [0.2.1-beta.1](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.1), Code 1001, `de.korbiva.app`, Quellstand `93d90f5`. [Lauf 43821347415](https://github.com/Bhomas86/Korbiva/actions/runs/43821347415) bestätigt Tests/Lint, Signatur-, Paket-, Versions- und Zertifikatsprüfung sowie Veröffentlichung. [Nachweis und Assetdigests](test-results/ap12-permanent-release-2026-11-16.json). Private Assetdownloads liefern in dieser Umgebung 404; keine zusätzliche lokale APK-Prüfung. Handy-/Updateabnahme bleibt offen. Environment-Schutzregeln sind durch den erfolgreichen Lauf nicht unabhängig nachgewiesen.

## S10-Rückmeldung und Folgeversion – 16.11.2026

S10 ist freigeschaltet, Snapshot 48 wurde auf dem Handy beobachtet. Der Nutzer bestätigt den Erhalt hinzugefügter Artikel nach erneutem Öffnen. Schnelle Eingabe funktioniert, braucht in Beta 1 aber einen Synczyklus je Auftrag. Außerdem blieb eine teilweise gewischte Zeile bei sichtbarem Offlinezustand versetzt. A/B sind mit diesen Befunden als fehlgeschlagen und erneut zu prüfen protokolliert; die übrigen Blöcke bleiben offen.

Beta **0.2.1-beta.2 / Code 1002** enthält dafür begrenzte, geordnete Stapeluploads mit weiterhin einzelnen verifizierten Receipts und das Zurücksetzen des Gestenoffsets beim Wechsel in Undo/schreibgeschützte Ansicht. Der Worker kann bereits mehrere Dateien je Poll verarbeiten und benötigt keine Änderung. Die Folgeversion ist inzwischen permanent veröffentlicht; siehe Nachweis unten. Aktualisierte Prüfwerte werden im [Beta-2-Protokoll](test-results/ap12-beta2-fixes-2026-11-16.json) geführt.

**Folgeprüfung erfolgreich:** [Android-Lauf 43863823657](https://github.com/Bhomas86/Korbiva/actions/runs/43863823657) prüft Quellstand `52d5464`: **89 Tests**, ausdrücklich **22 Room- und vier Compose-Gestentests** ohne Fehler/Skip in diesen beiden Suiten, Lint und Review-APK erfolgreich. Zusätzlich Vertragsprüfung und 126 Worker-/271 Werkzeugtests erfolgreich; acht optionale Werkzeugfälle im Runner übersprungen. Lokal 63 JVM-Tests, Lint und Review-APK Code 1002 erfolgreich; der Downloadblocker betrifft nur die lokale Room-/Compose-Laufzeit, deren Ausführung nun im Runner nachgewiesen ist. Beta 2 bleibt bis zur permanenten Veröffentlichung und tatsächlichen Installation auf dem S10 ein vorbereiteter Prüfstand.

**Permanente Beta 2 veröffentlicht:** [Lauf 43867588720](https://github.com/Bhomas86/Korbiva/actions/runs/43867588720) für main `f8875a8` hat Tests/Lint, apksigner, App-ID `de.korbiva.app`, Version 0.2.1-beta.2 / Code 1002, Vergleich mit dem bisherigen Signierer und höherem Code sowie Veröffentlichung erfolgreich abgeschlossen. Der Hash des Signaturnachweises stimmt mit Beta 1 überein. [Releasebericht](test-results/ap12-beta2-permanent-release-2026-11-16.json). Keine unabhängige lokale APK-Prüfung und noch kein S10-Update-/Nachtestnachweis.

## Weitere S10-Befunde und Beta 3

Der beendete S10-Vordergrund-Worker wurde wiederaufgenommen; Betreiberlogs bestätigen Fortschritt bis Version 88 ohne Ablehnungen oder Lücken. Ungefähre Zeitbeobachtung: acht rasche Positionen nach etwa 20 Sekunden bestätigt, erste nach etwa neun Sekunden. Das ist keine instrumentierte Messung. Eine entfernte Zeile blieb nach Ablauf des zweisekündigen Undo-Fensters bis zur Serverbestätigung sichtbar.

Beta **0.2.1-beta.3 / Code 1003** ergänzt begrenzt parallele Upload-/Receipt-Anfragen, neue Eingaben während desselben Durchlaufs und Wiederverwendung des bereits frisch gelesenen Snapshots. Eine persistierte lokale Entfernen-Vormerkung blendet die Zeile bis zum Ergebnis aus und wird vor Netzabfragen wiederhergestellt. Ablehnungen machen vorhandene bestätigte Zeilen wieder sichtbar; fremde Restmengen bei zurückgenommenen Hinzufügungen bleiben berücksichtigt. [Plan und Nachtest](releases/AP12-BETA3.md). Keine Änderung des gebundenen Workers oder der Room-Schemaversion. Beta 3 ist noch nicht veröffentlicht oder auf dem S10 nachgeprüft.

**Beta-3-Paketprüfung erfolgreich:** [Lauf 43890856437](https://github.com/Bhomas86/Korbiva/actions/runs/43890856437) für Code `7642335` bestätigt **106 Android-Tests**, ausdrücklich **23 Room- und sechs Compose-Gestentests** ohne Fehler/Skip in diesen Suiten, Lint, Review-APK und Signaturprüfung. Worker- und Vertragsprüfung ebenfalls erfolgreich. [Prüfbericht](test-results/ap12-beta3-local-2026-11-16.json). Danach ausschließlich Nachweise ergänzt; keine neue gemessene S10-Laufzeit behauptet.

## Präzisierter Betreiberstand A–F – 16.11.2026

Die jüngste Rückmeldung ersetzt die frühere pauschale Kennzeichnung sämtlicher Geräteblöcke als ungetestet. A: Hell/Dunkel funktioniert, bekannte weitere Fehler bleiben. B: sonst gut, bekannte Korrekturen/Nachtest ausstehend. C: aktuell blockiert. D: zum Teil bereits getestet. E: auf dem Server bereits getestet. F: normales App-Update funktioniert und wurde durchgeführt. Quelle: ausdrückliche Nutzer-Rückmeldung; aktueller Umfang S10, S25 zurückgestellt.

Diese Teil- und Erfolgsnachweise erhalten. Für die nächste Bearbeitung bekannte A/B-Fehler und C-Blockade zuerst angehen (Issue #22), D nur um fehlende beziehungsweise betroffene Fälle ergänzen und vorhandene E-/F-Nachweise zuordnen. Genaue HTTP-Fälle sowie ein kontrolliert ungeklärter Auftrag beim Update sind in dieser Rückmeldung nicht einzeln beschrieben; daraus weder neue Tests noch eine vollständige Zweigeräteabnahme erfinden. [Aktualisierter Gerätedurchlauf](AP12-GERAETEDURCHLAUF.md), [Sitzungsprotokoll](test-results/ap12-device-session-2026-11-16.json).

## Aktuelles Korrekturpaket für den Nachtest

Der anschließende Nutzerauftrag beauftragt die Bearbeitung der offenen A/B-Punkte und der C-Blockade. [Beta 4 / PR #23](releases/AP12-BETA4.md) ergänzt dauerhafte Katalogentwürfe ohne globale Synchronisationssperre und einen auf den tatsächlichen Startauftrag begrenzten Einkaufs-Wartezustand; die Beta-3-Transport-/Entfernen-/Wischkorrekturen sind enthalten. Automatisierte Prüfung und tatsächlicher S10-Nachtest werden getrennt dokumentiert. Bestätigte Teilprüfungen bleiben erhalten; gezielt die geänderten Eingabe-, Wisch-, Start- und Updatefälle nachtesten.

## Anwesenheitssperre – Beta 5

Beim Beta-4-Nachtest kehrte ein ausstehender Auftrag beim Einkaufseintritt zurück. Anwesenheitsaufträge zählten im Code fälschlich als Einkaufsänderungen und sperrten Kaufaktionen. [Beta 5 / PR #24](releases/AP12-BETA5.md) trennt diese Zählung bei unverändert dauerhaftem, sequenzgebundenem Transport und erhält die Sperre echter offener Kaufänderungen. Paketprüfung: 133 Android-Tests, Lint/Review-APK, Worker/Werkzeuge und Vertrag erfolgreich. Permanenter Beta-5-Release über Lauf 43952150886 erfolgreich; gezielter S10-Kauf-/Undo-/Wagennachtest offen. Bereits bestätigte Beta-4-Teilnachweise bleiben bestehen.
