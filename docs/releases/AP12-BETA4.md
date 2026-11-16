# AP12 – Beta 4: offene S10-Punkte für den Nachtest

Stand: 16.11.2026. Nutzerauftrag: bekannte A/B-Fehler und Einkaufsblockade bearbeiten. Paket: [PR #23](https://github.com/Bhomas86/Korbiva/pull/23), `0.2.1-beta.4`, Code **1004**. Enthält die bereits geprüften Beta-3-Korrekturen; Beta 3 wurde bislang nicht als permanente APK veröffentlicht. Beta 4 ist inzwischen dauerhaft signiert und veröffentlicht.

## Verhalten

- Produkte, Geschäfte und Einheiten hintereinander anlegen sowie Produkte/Geschäfte umbenennen und Produkteinheiten ändern, während frühere Aufträge unbestätigt sind. Katalogansicht zeigt den letzten lokalen Wunsch als „Änderung vorgemerkt“.
- Weitere Wünsche am selben Objekt bleiben in Room erhalten. Bereits reservierte Auftragsbytes, IDs und Sequenzen werden nie geändert. Folgeaufträge entstehen erst anhand der eigenen Receipt-Revision. Fremde Änderungen führen zu einem sichtbaren Konflikt; ungesendete Wünsche bleiben erhalten.
- Einkaufsstart darf hinter anderen ausstehenden Planungs-/Katalogaufträgen eingereiht werden. Vorbereitungstext und Startsperre gelten nur für einen tatsächlich ausstehenden `trip.start` dieses Geschäfts. Doppelte Starts desselben Geschäfts werden lokal nicht erneut reserviert. Die tatsächliche gemeinsame Trip-ID stammt weiterhin aus dem bestätigten Snapshot.
- Mengenänderungen und Entfernen nutzen weiterhin die vorhandenen dauerhaften Planungsentwürfe. Beta-3-Transportfenster (höchstens vier parallele Anfragen) sowie Ausblendung nach der zweisekündigen Undo-Frist sind enthalten.

Room wird von Schema **3 auf 4** erweitert. Die Migration ergänzt ausschließlich die Katalogentwürfe und übernimmt vorhandene unklare Katalogaufträge, ohne deren Bytes, Gerätekennung oder Sequenz zu ändern. Die bisherigen Migrationen bleiben unterstützt. Abhaken/Abschluss/Restore behalten ihre Revisionssperren. Ein beendeter Worker wird durch diese App-Korrektur nicht gestartet.

## Prüfung

[Prüfbericht](../test-results/ap12-beta4-2026-11-16.json). Lokal **83 JVM-Tests**, Lint, Review-APK samt Signatur-/Paket-/Versionsprüfung und drei Release-Werkzeugtests erfolgreich. Alle Room-/Compose-Testquellen kompilieren. Neue Regressionen prüfen unabhängige Anlagen, wiederholte Umbenennungen, echte Einheitenfolgeänderungen, Neustart, Ablehnung, fremde Revisionen, Migration mit ungeklärtem Auftrag und die tatsächliche Compose-Startanzeige. Vollständiger [Paketlauf 43915082488](https://github.com/Bhomas86/Korbiva/actions/runs/43915082488) für Code `916558d` erfolgreich: **124 Android-Tests** = 83 JVM + 23 NativeSync + neun CatalogQueue + sechs PlanningSwipe + drei ShoppingStart; neue Room-/Compose-Suiten ohne Fehler/Skip, Lint und Review-APK samt Signaturprüfung erfolgreich. Worker-/Werkzeuglauf: 126 Worker-Tests, 271 Werkzeugfälle mit acht optionalen Skips. Sync-Vertrag ebenfalls grün. Lokal kompilieren sämtliche Tests; die tatsächliche Room-/Compose-Ausführung ist im Runner belegt. Danach nur Nachweise/Status korrigiert.

## Permanenter Release erfolgreich

[Lauf 43935313460](https://github.com/Bhomas86/Korbiva/actions/runs/43935313460) für main `a88c141` erfolgreich: vollständige Tests/Lint, permanente APK-Signatur, App-ID `de.korbiva.app`, Version/Code und Zertifikat gegen die hinterlegte Referenz sowie höheren Code gegenüber allen vorherigen permanenten Releases geprüft. [Beta 4 herunterladen](https://github.com/Bhomas86/Korbiva/releases/download/android-0.2.1-beta.4/korbiva.apk). Der SHA-256 des Signaturberichts stimmt mit Beta 1 und 2 überein. [Nachweis](../test-results/ap12-beta4-permanent-release-2026-11-16.json) anhand Runner und authentifizierter Asset-Metadaten; kein unabhängiger lokaler APK-Download. S10-Update und Listenerhalt sind inzwischen vom Betreiber bestätigt; Screenshot zeigt Beta 4 und Serverversion 92. Ein Auftrag ist noch unbestätigt. Erneute lesende Prozessprüfung zeigt nur den getrennten alten Dienst, keinen S10-Worker. Gebundenen Vordergrund-Worker wiederaufnehmen und tatsächliche Bestätigung nachweisen; Grund des Prozessendes unbekannt. Fachlicher Beta-4-Nachtest bleibt offen.

## Gezielter S10-Nachtest

1. Beta 4 als Update derselben Installation aufspielen. Keine Deinstallation oder Löschung lokaler App-Daten. Bestehende Anmeldung, Darstellung und Artikel erhalten.
2. Mehrere Produkte/Geschäfte hintereinander anlegen und umbenennen. Denselben Eintrag vor Bestätigung nochmals ändern; Mengen verschiedener und derselben Position nacheinander ändern. Letzter Wunsch muss nach Bestätigung erhalten bleiben; keine globale Serverwarte-Sperre.
3. Acht Artikel rasch eintragen. Zeit bis zur ersten/letzten Bestätigung getrennt notieren. Nicht pro Artikel einen Serverzyklus abwarten; konkrete Laufzeit bleibt von Verbindung und Worker abhängig.
4. Entfernen nach Undo-Frist: Zeile bleibt auch vor Receipt ausgeblendet, Rückgängig innerhalb der Frist erhält sie. Kurzes/abgebrochenes Wischen zentriert die Kachel wieder. Nach Ablehnung erscheint die bestätigte Zeile mit Konflikthinweis wieder.
5. Mit noch ausstehender anderer Änderung den Einkaufswagen öffnen. Ein tatsächlicher Startauftrag wird angezeigt und später durch die bestätigte gemeinsame Sitzung ersetzt. Bei dauerhaft ausstehendem Auftrag aktuellen S10-Workerprozess und KORBIVA-/Fehlerzeile erfassen; der alte getrennte Dienst allein bestätigt den Fachtestbetrieb nicht.

Bereits bestätigtes Hell/Dunkel, übrige gute B-Punkte, teilweise D-Tests, serverseitige E-Tests und das normale Update F bleiben als Betreiberergebnisse bestehen. Wegen der neuen Migration ist der Updateerhalt diesmal betroffen. S25/Zweigerätenachweis bleibt zurückgestellt. Kein vollständiger AP12-Abschluss, keine Produktions-/Autostartfreigabe.
