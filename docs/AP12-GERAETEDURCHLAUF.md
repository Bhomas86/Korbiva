# AP12 – konkreter Gerätedurchlauf A–F

Stand 16.11.2026. Maßgeblich ist die jüngste Betreiber-Rückmeldung für den aktuellen S10-Umfang; S25 bleibt zurückgestellt. [Protokoll](test-results/ap12-device-session-2026-11-16.json), [vollständige Abnahme](AP12-ABNAHME.md). Keine privaten Konten, Hosts, Tokens oder echten Artikellisten in Git übernehmen.

| Block | Aktueller S10-Stand laut Betreiber |
| --- | --- |
| A | Hell/Dunkel funktioniert; übrige Punkte mit bekannten Fehlern. |
| B | Sonst gut; bekannte Fehlerkorrektur und Nachtest stehen aus. |
| C | Aktuell blockiert, insbesondere Einkaufsstart; Issue #22. |
| D | Teilweise bereits getestet; vorhandene Ergebnisse den Fällen zuordnen. |
| E | Auf dem Server bereits getestet; vorhandene Servernachweise zuordnen. |
| F | Normales App-Update funktioniert und wurde bereits durchgeführt. |

Die folgenden Listen sind der vollständige Testkatalog, keine pauschale Liste ungetesteter Punkte. Bestätigte Ergebnisse erhalten; nur fehlende oder durch Änderungen betroffene Fälle nachtesten. Die aktuelle Rückmeldung benennt keine einzelne negative HTTP-Fallmatrix oder kontrollierte Updateunterbrechung; solche Detailnachweise bei Bedarf den vorhandenen Ergebnissen zuordnen.

## Einstieg und Releaseprüfung

1. Nächster Nachtestkandidat ist [Beta 4 / Code 1004](releases/AP12-BETA4.md), einschließlich der Korrekturen aus Beta 3. Bis zum belegten erfolgreichen permanenten Release bleibt die zuletzt veröffentlichte Version [android-0.2.1-beta.2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2), Code `1002`, mit demselben Signierer erfolgreich veröffentlicht ([Nachweis](test-results/ap12-beta2-permanent-release-2026-11-16.json)). Erster permanenter Kandidat als Updatebasis: [android-0.2.1-beta.1](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.1), App `de.korbiva.app`, Code `1001`. [Lauf 43821347415](https://github.com/Bhomas86/Korbiva/actions/runs/43821347415) ist erfolgreich; nicht erneut mit demselben Versionscode starten.
2. Erst nach vollständig erfolgreichem Lauf APK und `build-info.json`, `signature.txt`, `korbiva.apk.sha256` aus demselben Release beziehen. Commit muss dem gebauten main-Stand entsprechen. APK-Hash mit Metadaten und Prüfsummendatei vergleichen; Signierzertifikat muss zur hinterlegten öffentlichen Referenz passen. Review-APK nicht für Block F verwenden.
3. Der frühere Übergang zur permanenten App ist auf dem S10 erfolgt; Zugriff, Artikelerhalt und normales Update sind bestätigt. Beta 4 als Update derselben Installation aufspielen, keine App-Daten löschen oder neue Gerätebindung anlegen. Vorher den aktuellen Stand ungeklärter Aufträge erfassen; die neue Room-Migration ist ein gezielter Update-Nachtest. Genau einen Writer für diesen Fachtestbestand betreiben.
4. Aktuellen Testworker/Bestand, veröffentlichte Gerätebindungen und nötigenfalls kontrolliertes Workerupdate prüfen. Für Schreib-/Rechteproben ausschließlich ausdrücklich freigegebenen Testbestand nutzen. Noch keine Produktionsumschaltung.
5. Gerät A/B mit Modell, Android-Version, App-Version/Code, APK-Hash und geprüftem Commit im privaten Protokoll erfassen. Öffentlich nur anonymisierte Ergebnisse weitergeben. Block A erst starten, wenn die Geräte angebunden und alte Aufträge geklärt sind.

## A – Oberfläche und schnelle Eingabe (beide Handys)

1. Hell/Dunkel sowie große Schrift und geöffnete Tastatur prüfen: Text, Eingabe und Aktionen bleiben lesbar/bedienbar.
2. Im Testgeschäft einen neuen künstlichen Produktnamen mit Menge/Einheit eingeben, im Produktdialog speichern. Name/Menge werden übernommen und genau ein Listenposten entsteht.
3. Acht weitere Testartikel rasch nacheinander eintragen und Zeit bis zur ersten sowie letzten fachlichen Bestätigung getrennt notieren. Eine noch ausstehende Menge sofort ändern, eine andere ausstehende Zeile entfernen. Keine globale Warte-Sperre; die bereits vorgemerkten Aufträge sollen gemeinsam hochgeladen werden, ohne pro Artikel auf einen eigenen Workerzyklus zu warten. Nach Bestätigung genau die erwarteten Mengen, keine verlorenen Fremdmengen.

Nachweis: A und B getrennt, konkrete Auffälligkeiten. Bei falschen Mengen abbrechen und Konflikt-/Outboxstatus erhalten.

## B – beide Wischgesten (beide Handys)

1. Testzeile nach links wischen, innerhalb 2s „Rückgängig“: Zeile bleibt, kein Entfernen-Auftrag.
2. Erneut wischen und Frist verstreichen lassen: Nach dauerhafter lokaler Vormerkung ist die Zeile auch bei noch ausstehender Serverbestätigung ausgeblendet. App erneut öffnen und Fortbestand der Vormerkung prüfen; nach Bestätigung bleibt sie entfernt. Bei gezielt geprüfter Ablehnung wird die bestätigte Zeile wieder sichtbar. Produkt bleibt im Katalog.
3. Wischen, sofort Ansicht verlassen; separat Hintergrundwechsel während der Frist: keine nachträgliche ungewollte Entfernung. Ausstehende Zeile ebenfalls prüfen.
4. Vorschlagsblock nach links ausblenden, wieder einblenden. Andere Artikel bleiben unverändert.
5. Kurzen Wisch vor der Schwelle loslassen sowie mit abgebrochener Berührung prüfen: Zeile kehrt vollständig zurück. Während einer Teilgeste zur schreibgeschützten Ansicht wechseln: kein hängen gebliebenes Offset/roter Rand. Offline eine neue Entfernung versuchen: kein neuer Auftrag. Danach Verbindung wiederherstellen und erneut wischen.

## C – Zusammenarbeit (A und B gleichzeitig)

1. Beide öffnen dasselbe Testgeschäft, fügen verschiedene Artikel hinzu und ändern kontrolliert Mengen. Endzustand vergleichen.
2. Gleiche Einkaufssitzung öffnen, Allgemein-/Geschäftsartikel zusammengefasst prüfen. Gruppe kaufen und innerhalb 2s zurücknehmen; danach kaufen und bestätigen lassen.
3. Teilkauf prüfen, gemeinsame Wagenansicht vergleichen. Einer schließt ab: beide sehen denselben Abschluss, offene Posten bleiben.
4. Diesen Einkauf wiederherstellen: gleiche Trip-ID, gekaufte Posten bleiben im Wagen. Erneut abschließen: kein Doppelarchiv.

## D – Ausfälle und Lebenszyklus

1. Einen identifizierbaren Testauftrag beginnen; Netz nach Upload vor Antwort beziehungsweise vor Receipt-Abfrage trennen. Appprozess beenden und neu starten, Netz wiederherstellen.
2. Auftrag wird genau einmal wirksam; ID/Sequenz/Bytes bleiben bei Wiederholung gleich. Für die genaue Unterbrechungsgrenze und Bytegleichheit ist zusätzlich ein kontrollierter Transport-/Worker-Nachweis nötig; bloßes Flugmodus-Tippen belegt diese Grenze nicht.
3. App in Hintergrund: keine neuen Sync-/Presence-Requests. Server-/Netzbeobachtung verwenden; reine UI-Beobachtung genügt nicht.
4. Abmeldung/Kontowechsel prüfen: keine Kontovermischung; persistente unklare Aufträge bleiben dem ursprünglichen Konto zugeordnet. Keine erneuten IDs vergeben.

## E – effektive Rechte (Betreiber, beide neuen Gerätebindungen)

1. Gezielte HTTP-Proben gegen die neuen eigenen Inboxpfade: neue unveränderliche Datei erlaubt, bestehende Datei nicht überschreibbar/löschbar.
2. Fremde Inbox, Snapshot und Receipts dürfen durch Handyidentität nicht verändert werden. Ein 412 wegen create-only-Bedingung ist kein ACL-Verweigerungsnachweis.
3. Nur freigegebene, eindeutig markierte Testartefakte verwenden. Keine echten Snapshot-/Receipt-Dateien beschädigen; konkrete Probe mit bestehender T09-/ACL-Anleitung abgleichen. Metadatenbefund und reale HTTP-Antwort getrennt festhalten.
4. Resultate/ACKs/Receipts und fachlich unveränderten Bestand prüfen. Keine pauschale Bereinigung und keine handseitige Rechteerweiterung zur Umgehung eines Fehlers.

## F – echter Updateerhalt (beide Handys)

1. Ersten permanenten Kandidaten installieren und Version/Signierer erfassen. Anmeldung, Theme, Geräte-ID, Sequenz und bestätigten Cache festhalten.
2. Einen kontrolliert ungeklärten Testauftrag dauerhaft reservieren; zweite permanente APK mit gleichem Signierer/App-ID und **höherem** Code bauen und ohne Deinstallation darüber installieren. Diese zweite Version ist ein eigener gezielter Release, kein wiederholter Build mit Code 1001.
3. Werte vergleichen, Recovery abschließen: unveränderte Identität, kein Datenverlust, keine doppelte Wirkung. Ein bloßer Wechsel von Test-App zu permanenter App erfüllt F nicht.

## Ergebnisführung

Je Block/Handy `not_run`, `partial`, `reported_tested`, `passed`, `failed` oder `blocked` samt Datum, Version/Commit, beobachtetem Ergebnis und anonymisiertem Beleg erfassen. `partial` bezeichnet bestätigte Teiltests; `reported_tested` hält gemeldete Durchführung fest, deren einzelne Fallnachweise noch nicht zugeordnet sind. `passed` kann auf einen ausdrücklich benannten Umfang wie das normale S10-Update begrenzt sein. Bloße Vorbereitung oder fehlender Fehlerbericht ist kein Erfolg. Bei Abweichung konkrete Fehlermeldung sichern und abhängige Schritte pausieren. Lernqualität ist bereits künstlich simuliert; auf dem Handy keine zwanzig Testeinkäufe verlangen.

## Aktuelles Korrekturpaket für den Nachtest

Der anschließende Nutzerauftrag beauftragt die Bearbeitung der offenen A/B-Punkte und der C-Blockade. [Beta 4 / PR #23](releases/AP12-BETA4.md) ergänzt dauerhafte Katalogentwürfe ohne globale Synchronisationssperre und einen auf den tatsächlichen Startauftrag begrenzten Einkaufs-Wartezustand; die Beta-3-Transport-/Entfernen-/Wischkorrekturen sind enthalten. Automatisierte Prüfung und tatsächlicher S10-Nachtest werden getrennt dokumentiert. Bestätigte Teilprüfungen bleiben erhalten; gezielt die geänderten Eingabe-, Wisch-, Start- und Updatefälle nachtesten.
