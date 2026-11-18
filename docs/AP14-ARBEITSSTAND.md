# AP14 – Bedienung und Komfort

Stand18.11.2026, [gemeinsamer PR #32](https://github.com/Bhomas86/Korbiva/pull/32).
**Codepaket umgesetzt und geprüft.** Gezielte Geräteabnahme bleibt offen.
AP13 bleibt vollständig abgeschlossen. Beta11/1011 ist vorbereitet; keine APK
gebaut, kein Merge und keine Serverumstellung durch diesen Paketabschluss.

## Umgesetzter Umfang

- Archiv-Restore verwendet den geladenen Archivsnapshot. Fehlender Trip zeigt
  einen schließbaren Hinweis; nach bestehenden Fachregeln gesperrte
  Wiederherstellung ist deaktiviert und erklärt. Worker prüft die Revision.
- Navigation Verlauf/Details leert einen geladenen Monat nicht; unveränderter
  Monat bleibt über Stop/Resume erhalten, abgebrochenes Laden wird beim
  Wiederverbinden erneut angestoßen, sichtbare Wiederholung nach Fehlern.
- Hinzufügen bleibt bei Tastatur erreichbar. Fokus/Tastatur schließen erst nach
  erfolgreicher lokaler Annahme, einschließlich Produktanlage/Zusammenlegung;
  verspäteter Callback löscht keinen inzwischen geänderten Eingabeentwurf.
- Vollständige und teilweise Kaufvormerkungen erscheinen lokal im Wagen mit
  Pending-Hinweis, exakte Restmengen bleiben offen. Dauerhafte Queue bleibt
  Grundlage; bestätigte Snapshots und immutable Aufträge werden nicht verändert.
- Suchtreffer/Vorschlagschips füllen nur die Eingabe; Verbrauch erst nach
  erfolgreichem lokalen Hinzufügen.
- Explizite metrische Vorbelegung ml/l und g/kg, kompatible Produktauswahl,
  exakte lesbare Summen auch bei intern zusammengeführten Mengen. Keine
  Umdeutung benutzerdefinierter Einheiten oder alter historischer Snapshots.
- Explizite sichere Faviconsuche/Auswahl, begrenztes PNG, revisionsgebundener
  Auftrag und verifizierte Worker-Publikation vor Katalog/Receipts.
  Konto-/Datasetcache, Kürzelfallback und keine Websiteabfragen bei App-Start.
  [Vertrag und Betrieb](AP14-LOGOS-UND-EINHEITEN.md).

## Prüfung

Quelle `fae006588fecdd336e907e1308f73152c3880ad0`:

- [Androidlauf44310043772](https://github.com/Bhomas86/Korbiva/actions/runs/44310043772):
  **250 Tests und Lint erfolgreich**, einschließlich Native Room/Compose,
  tatsächlicher Java11.0.13-Regressionskontrolle und kompiliertem
  Beta-/Stable-Modulausschluss. Keine installierbare APK.
- [Worker/Werkzeuge44310043851](https://github.com/Bhomas86/Korbiva/actions/runs/44310043851):
  **157 Worker- und333 Werkzeugtests erfolgreich**, acht optionale Auslassungen.
- [Vertrag44310043799](https://github.com/Bhomas86/Korbiva/actions/runs/44310043799): erfolgreich.
- Erster Androidlauf44307781000 hatte248 erfolgreiche und zwei fehlgeschlagene
  neue Bildtests im Legacy-Grafikmodus. Danach explizit native Android-Grafik
  verwendet; der aktualisierte Lauf prüft PNG-Konvertierung bis zum echten
  Python-Worker-Validator. Produktionsprüfung wurde nicht abgeschwächt.
- Lokal ebenfalls JVM/Lint, Worker/Werkzeuge und vollständige
  Native-Testquellenkompilierung erfolgreich. Native Ausführung war lokal durch
  den Robolectric-Runtime-Download mit HTTP403 blockiert und ist nun im Runner belegt.

**Nach dem Runnerlauf separat geprüfte kleine Lifecycle-Sicherung:**
Logo-Jobs werden beim Stop/Logout aus einer abgetrennten Liste abgebrochen,
nachdem Registry/Tokens geleert sind. Dadurch können sofort laufende
Cancellation-finally-Blöcke die Iteration nicht beschädigen oder neue
Kontozuordnungen entfernen. Diese finale Änderung umfasst LogoJobs.kt und zwei
Aufrufstellen in ConnectionModel.kt; App/Testquellen kompiliert und
**ein neuer LogoJobsTest lokal erfolgreich**. Sie gehört nicht zum
250-Test-Runnernachweis. Kein weiterer vollständiger Actions-Lauf dafür.

[Strukturierter Nachweis](test-results/ap14-package-2026-11-18.json).

## Nächste reale Prüfungen

Nach freigegebener APK und koordiniertem aktualisiertem v2-Testworker:
kleines Gerät mit Tastatur, Undo/Pending-Wagen inklusive Teilkauf,
Archivwechsel/Restore-Sperre ohne Absturz, Vorschläge ohne implizites
Hinzufügen, metrische Summen und alte Mengen, explizite Logoauswahl,
Bestätigung, Zweitkonto-Leserechte, Offlinefallback und Bildversionswechsel.
Keine alten AP12-Aktivierungspläne mit neuem Checkout wiederverwenden;
Fachdispatcher wurde für store.logo.set erweitert. Keine automatische
Installation, Ordner-/ACL-Einrichtung oder Änderung des getrennten alten Dienstes.

## Gerätenachtest Beta11 –18.11.2026

Beta11 ist laut Nutzer installiert. Erster Testblock Tastatur/Hinzufügen:
Nutzer meldet „Leider nein“ und verlangt ausdrücklich, jetzt nicht zu korrigieren.
Screenshot zeigt geöffnete Mengentastatur und einen weiterhin verdeckten unteren
Aktionsbereich; Hinzufügen ist nicht vollständig sichtbar. Ob Tastatur-OK den
Artikel einmalig annimmt und anschließend die Tastatur schließt, ist durch diese
Rückmeldung nicht getrennt nachgewiesen. Den gesamten Testblock nicht als
bestanden führen; genaue Teilfälle beim späteren Nachtest unterscheiden.
Keine Ursache allein aus dem Screenshot ableiten, keine Artikelbezeichnungen
übernehmen. Jetzt ausschließlich dokumentieren: keine Codekorrektur, neue APK
oder Actions. Übrige Gerätefälle weiter separat prüfen.

## Vorschlagstest und spätere Komfortidee –18.11.2026

Der Nutzer bestätigt den Vorschlagstest als funktionierend: Chip übernimmt nur
in die Eingabe, kein automatisches Hinzufügen; ausdrückliches Hinzufügen und
Nachfüllen funktionieren laut Rückmeldung.

Für später vorgemerkt, jetzt nicht implementieren: Einen einzelnen nicht
benötigten Vorschlag länger drücken und seitlich wegschieben, damit dieser aus
den Vorschlägen verschwindet. Das betrifft den Vorschlagschip, keine Löschung
des Produktstamms oder eines Listenpostens. Dauer/Umfang des Ausblendens
(aktuelle Planung oder dauerhaft), Wiederanzeige und Rückgängig sind noch nicht
entschieden; bei späterer Umsetzung konkretisieren. Bestehendes Wegwischen des
gesamten Vorschlagsblocks bleibt eine getrennte Funktion. Keine APK/Actions
oder Codeänderung für diesen Vermerk.

## Gerätenachtest Wagenwechsel –18.11.2026

Nutzer bestätigt den angeleiteten Test als funktionierend: zwei Artikel zügig
abhaken, nach der Undo-Frist lokaler Wechsel in den Wagen und nach Bestätigung
jeweils einmal vorhanden. Rückmeldung ist ein Gerätenachweis für diesen Ablauf,
kein separat gemessener Transport-/Zeitnachweis. Teilkauf/Restmenge bleiben
getrennt zu prüfen. Keine Codekorrektur oder neue APK/Actions.

## Gerätenachtest Teilkauf –18.11.2026

Nutzer bestätigt den angeleiteten Ablauf als funktionierend: Ausgangsmenge3,
Teilkauf1, Restmenge2 weiterhin offen; Mengen stimmen nach Synchronisation und
App-Neustart. Als Gerätefall bestanden, keine darüber hinausgehende
Transport-/Zweigeräteprüfung behaupten. Keine Codeänderung/APK/Actions.

## Neuer Nutzerwunsch: Abschluss ohne Warten auf Kaufbestätigungen –18.11.2026

Beim laufenden Test meldet der Nutzer: Sind alle Artikel lokal im Wagen, bleibt
„Einkauf abschließen“ bis zur Synchronisation deaktiviert. Screenshot bestätigt
Wagen mit zwei Artikeln, einen unbestätigten Auftrag und deaktivierten Abschluss.
Gewünscht ist sofortiger lokaler Abschluss als dauerhafte Folgeaktion; die
Synchronisierung soll anschließend ohne blockierende Warteansicht erfolgen.

Für die spätere Korrekturrunde vormerken, jetzt im laufenden Test keine Änderung.
Abschlusswunsch eindeutig als unbestätigt kennzeichnen; endgültige unveränderliche
trip.finish-Bytes/Quell- und Kaufrevisionsguards erst nach bestätigten eigenen
Vorgängern erzeugen. Fehler/fremde Änderungen dürfen nicht als erfolgreicher
Abschluss erscheinen. Offene Restposten, gemeinsamer Abschluss, Doppel-Tipp-Schutz
und Wiederaufnahme nach App-Neustart erhalten. Synchronisation weiterhin nur bei
geöffneter App; bei Schließen bleibt der Wunsch dauerhaft gespeichert und wird
beim erneuten Öffnen weiterverarbeitet. „Im Hintergrund“ beauftragt keinen neuen
Android-Hintergrunddienst. Bisheriger Abschluss-/Restore-Test ist mit dieser
Zwischenmeldung noch nicht als bestanden bestätigt.

## Gerätenachtest Restore-Altersgrenze –18.11.2026

Nutzer bestätigt: Wiederherstellung bei Einkäufen außerhalb der letzten drei
Abschlüsse ist gesperrt. Damit ist die sichtbare Alterssperre auf dem Gerät
bestätigt. Keine Bestätigung der Wiederherstellung des aktuellen Testeinkaufs,
des genauen Hinweistexts oder einer tatsächlich versuchten gesperrten Aktion
aus dieser Rückmeldung ableiten. Keine Codeänderung/APK/Actions.

## Gerätenachtest aktueller Restore –18.11.2026

Nutzer bestätigt den angeleiteten aktuellen Restore-Fall als funktionierend:
zuletzt abgeschlossenen Testeinkauf ohne Absturz wiederherstellen, gekauften
Anteil im Wagen und Restmenge offen erhalten, erneut abschließen/synchronisieren,
im Verlauf derselbe Einkauf ohne Dublette. Dieser Fall ist separat von der
bereits bestätigten Alterssperre bestanden. Keine Codeänderung/APK/Actions.

## Gerätenachtest metrische Summe und spätere Einheitenprüfung –18.11.2026

Nutzer bestätigt: Die eingegebenen Mengen werden zusammengerechnet. Damit ist
die Zusammenrechnung im angeleiteten Volumenfall bestätigt; genaue Anzeige und
Erhalt nach Neustart nicht zusätzlich aus dieser knappen Rückmeldung ableiten.

Neuer Befund, ausdrücklich später prüfen und jetzt nicht korrigieren:
Ein einmal gesetzter Haken für eine Produkteinheit lässt sich laut Nutzer
nicht mehr zurücknehmen. Bei späterer Analyse zwischen noch ungespeicherter
Auswahl und bereits bestätigter/pending gebundener Einheit unterscheiden.
Bestehende Pflicht-IDs und historische Einheitensnapshots müssen erhalten
bleiben; eine vorhandene absichtliche Schutzregel nicht ungeprüft entfernen.
Noch keine Ursache festgestellt. Keine Codeänderung, neue APK oder Actions.

## Gerätebefund bestehendes Stück-Produkt mit zusätzlichem kg –18.11.2026

Nutzer meldet: Ein bestehendes Produkt mit Stück oder ähnlicher Einheit bekommt
kg zusätzlich, kann anschließend in der Liste aber kein g bekommen/auswählen.
Bei neuen rein metrischen Produkten funktioniert es laut Nutzer. Damit den
Bestandsprodukt-Erweiterungsfall getrennt vom funktionierenden Neuanlagefall
führen. Der genaue Stand von Standardeinheit, gespeicherter Einheitenmenge und
Bestätigung wurde nicht erhoben; keine interne Ursache behaupten und keinen
Neustart-/exakten Anzeigeeinzeltest aus dieser Rückmeldung erfinden.

Wie die übrigen während des Durchlaufs gesammelten Einheitenpunkte später
prüfen, jetzt keine Codekorrektur. Bei Ergänzen einer metrischen Größenfamilie
beide passenden Auswahlmöglichkeiten ml/l beziehungsweise g/kg gezielt prüfen,
ohne bestehende Stück-IDs, vorhandene Postenmengen oder historische Snapshots
umzudeuten. Stück und Masse bleiben unterschiedliche, nicht automatisch
ineinander umrechenbare Größenfamilien. Keine APK/Actions.

## Ergänzung Bestandsprodukt-Erweiterung: Liter/ml –18.11.2026

Der Nutzer bestätigt denselben Erweiterungsbefund auch bei Liter/ml. Die spätere
Prüfung umfasst damit beide metrischen Familien g/kg und ml/l bei bestehenden
Produkten mit zuvor anderen Einheiten. Keine Ausweitung des bestätigten
Neuanlagefalls auf Bestandsprodukte; jetzt weiterhin keine Codekorrektur.
Nächster Geräteblock: Geschäftslogos, zuvor koordinierte Aktualisierung des
bisherigen AP13-v2-Testworkers für die neue Logo-Capability erforderlich; noch
keine erfolgte Workerumstellung oder bestandene Logo-Geräteprüfung behaupten.

## Gerätenachtest Logosuche fehlgeschlagen –18.11.2026

Nutzer meldet erfolglose Suche mit https://www.aldi-sued.de/ und
https://www.lidl.de. Auch eine längere Aldi-Adresse wurde versucht; deren
Werbe-/Trackingparameter werden bewusst nicht in die Dokumentation übernommen.
Screenshot mit vollständiger Lidl-HTTPS-Adresse zeigt „Kein geeignetes Logo
gefunden. Das Kürzel bleibt erhalten.“ Separater Versuch ohne HTTPS-Präfix zeigt
eine allgemeine Ladefehlermeldung. Fehlendes Präfix erklärt nicht die ebenfalls
fehlgeschlagenen vollständigen HTTPS-Adressen.

Logo-Dialog/Button ist auf dem Gerät sichtbar; daraus allein keinen separaten
Worker-Prozess-/Versionsnachweis ableiten. Kein Logo wurde als erfolgreich
gefunden/ausgewählt bestätigt; Speichern, Worker-Bildpublikation, Konto-Leserechte,
Cache-/Offline-Anzeige und Versionswechsel sind dadurch noch nicht geprüft.
Konkrete HTTP-Status-/Redirect-/Favicon-/Dekodierursache unbekannt. Später gezielt
untersuchen, keine bestimmte Ursache aus den allgemeinen Meldungen behaupten.
Gemäß laufender Testreihenfolge jetzt nur dokumentieren, keine Codekorrektur,
neue APK oder Actions. Suchfehler ist kein nachgewiesener Nextcloud-Uploadfehler.

## Gerätenachtest Mengenerhalt und Ende des ausführbaren Durchlaufs –18.11.2026

Nutzer bestätigt: Nach Synchronisation, vollständigem Schließen und erneutem
Öffnen bleiben die neuen metrischen Testmengen/-einheiten korrekt; ältere
Einkäufe behalten ihre ursprünglichen Stück-/Packungsangaben und Mengen.
Dieser Erhaltungsfall ist bestanden. Die derzeit ausführbaren angeleiteten
Gerätefälle sind damit durchlaufen; keine vollständige AP14-Abnahme ableiten.

Zur Korrekturrunde gesammelt: Tastatur/Hinzufügen weiterhin verdeckt;
Einheiten-Haken nicht zurücknehmbar; fehlende g/kg- und ml/l-Erweiterung bei
Bestandsprodukten; Logosuche bei Aldi Süd/Lidl fehlgeschlagen. Zusätzlich
vorgemerkte Wünsche: Abschluss sofort lokal hinter ausstehenden Käufen und
länger drücken/seitlich wegwischen einzelner Vorschläge (Ausblendungsdauer offen).
Logo-Speichern/-Publikation/-Leserechte/-Cache/-Offline/-Versionswechsel bleiben
wegen fehlgeschlagener Suche ungetestet. Umsetzung der Korrekturen hiermit nicht
automatisch gestartet; bisherige Nutzeranweisung „später/jetzt nicht korrigieren“
erhalten. Keine Codeänderung, neue APK oder Actions für diesen Vermerk.
