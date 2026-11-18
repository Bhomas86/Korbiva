# AP13 – Abnahme und Abschluss

**Status: vollständig abgeschlossen und vom Nutzer am 18.11.2026 abgenommen.**

Verbindlicher Nutzerauftrag: „dass ap13 komplett fertig ist“, kein neuer PR.
Die offenen Befunde werden zu Beginn von AP14 bearbeitet; sie halten AP13 nicht
offen. AP12 bleibt abgeschlossen. Keine Produktions- oder Autostartfreigabe.

## Umsetzung und automatische Nachweise

PR #31 ist über `755a00d` in main integriert. Wire v2 mit getrenntem aktuellem
Stand, Stammdaten und Monatsarchiven; SHA-256-verifizierte Veröffentlichung,
Android-Ressourcencache, Monatsansicht, wöchentliches Vordergrundlernen,
geordnete dauerhafte Stapelannahme, Messfortschritt und eine Sekunde Workerpause.
[Prüfbericht](test-results/ap13-package-2026-11-18.json):
237 Android-Tests/Lint einschließlich Java11-/Stable-Ausschluss,
152 Worker- und 333 Werkzeugtests (acht optionale Auslassungen).
Beta10 wurde vom Nutzer installiert. Keine neue APK/Actions für diesen Abschluss.

## Zurückgemeldete reale Tests

Die folgenden Ergebnisse beruhen auf den Nutzerberichten und geposteten
Serverausgaben, nicht auf direktem Zugriff auf das Handy oder den Server.

- Native catalog/archive-Rechte für Worker und Leser geprüft, v2-Testworker mit
  derselben lokalen Datenbank aktiviert; 1000 ms Pause nach dem Zyklus.
  [Einrichtung und AP15-Übernahme](AP15-ORDNER-UND-RECHTE.md).
- Listen hinzufügen, Menge ändern, entfernen und Erhalt nach App-Neustart.
- Einkaufen, Undo, Abschluss, Mengen/Details und Wiederherstellung eines aktuellen
  Einkaufs mit erneutem Abschluss ohne doppelten Einkauf.
- Ältere Einkaufsdetails nach mehr als drei Abschlüssen und App-Neustart lesbar.
- Worker-Neustart; dauerhafter ungeklärter Auftrag über App-Neustart bleibt erhalten
  und wird nach Workerstart einmalig synchronisiert.
- Massentest im ausdrücklich freigegebenen bestehenden Fachtestbestand:
  Generator `e6161e4` auf Branch `test/ap13-size-readback`, 1123 angewandte
  Fachoperationen, 280 künstliche abgeschlossene Einkäufe. Separate synthetische
  Sequenz, keine Übernahme einer Handy-Sequenz. Nutzer verzichtet ausdrücklich
  auf zusätzliche Sicherung. Kein Reset oder Löschen.
- Lokaler vollständiger Bestand danach 1.350.912 Bytes; normaler v2-Worker
  veröffentlicht Version 1403 und bleibt anschließend ohne erneute Publikation idle.
- Separater lesender Worker-DAV-Abruf bei Version 1403 bestätigt:
  `state/current.json` 8.055 Bytes, `catalog/current.json` 3.427 Bytes,
  `archive/index.json` 804 Bytes, `archive/2026-11.json` 1.346.407 Bytes.
  SHA-256-/Bytevergleich aller referenzierten Ressourcen erfolgreich,
  Archiv tatsächlich über 1 MiB, keine Cloudschreiboperation des Prüfers.
- Normale Listenänderungen und Worker-Neustart auch nach Massendaten erfolgreich;
  neue Artikel bestätigt und ältere Details weiterhin lesbar.
- Bereits online geladenes älteres Archiv bei ausgeschaltetem Netz nach
  Navigation erneut lesbar; Rückkehr zur Synchronisation erfolgreich.

Der Größentest verwendet die normale v2-Publikation und das Handy nach lokal
erzeugter Fachhistorie. Er ist kein massenhafter Handy-Upload-/Durchsatzbenchmark
und kein nachträglich bestandener alter v1-Speedlabor-Replayfall.

## Bewusst begrenzter Testumfang

Der Nutzer verzichtet auf einen realen siebentägigen Wartetest als zu zeitaufwendig.
Die Wochenfrist bleibt automatisiert geprüft, ohne behaupteten realen
Sieben-Tage-Handynachweis. Offline-Lesbarkeit ist belegt; eine genaue Zählung
vermiedener Archiv-HTTP-Abrufe wurde nicht durchgeführt. Kein realer
Monatswechsel, Zweibenutzer-ACL-Gesamtnachweis, S25-Test oder produktiver
Dauerbetrieb durch diese Abnahme. Diese Abgrenzungen sind keine offenen
AP13-Abschlussblocker und lösen keinen weiteren Testauftrag aus.

## Verbindlicher Start von AP14

1. Absturz beim Antippen von „Wiederherstellen“ in einem älteren Archiveinkauf
   analysieren/korrigieren. Vorher mögliche persistierte/übertragene Aufträge
   prüfen; kein ungeprüftes Wiederholen. Aktueller Einkauf war separat erfolgreich.
2. Archiv-Ladeanzeige und Freigabe der Wiederherstellungsaktion prüfen;
   dauerhaftes Hängen ist bisher nicht bewiesen.
3. „Hinzufügen“ bei geöffneter Tastatur erreichbar/bedienbar machen.
4. Tastatur nach erfolgreicher lokaler Artikelannahme durch Mengenfeld-OK schließen.
5. Nach Ablauf der Zwei-Sekunden-Undo-Frist Kauf lokal sofort in den Wagen
   verschieben, mit erkennbarem unbestätigtem Zustand bis zur Serverbestätigung.

Diese Punkte sind übernommen und nicht behoben. Zuerst als zusammenhängenden
Beginn von AP14 bearbeiten und gezielt nachtesten. Weitere AP14-/AP15-Aufgaben
bleiben im [Projektplan](PROJEKTPLAN.md).
