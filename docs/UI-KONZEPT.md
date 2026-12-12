# Korbiva – Android-Oberflächenkonzept (Entwurf)

**Stand:** 11.11.2026  
**Status:** UX-Entwurf mit teilweise eingefrorenen/abgenommenen Abschnitten. **Entschieden: Die Listenübersicht ist Startbildschirm.** Der neue technische Backend-Vertrag vom 13.11.2026 steht in [SYNC-API-V1.md](SYNC-API-V1.md); die nachfolgenden technischen Tabellen-/Sperrbegriffe wurden abgelöst, ohne UI-Freigaben zu verändern.

## Visuelle Originalreferenz der freigegebenen Startseite (13.11.2026)

**Verbindlich für Codex:** [Freigegebenes Startseiten-Mockup](ui-references/korbiva-startseite-freigegeben.jpg) und [Bildbeschreibung/Umsetzungshinweise](ui-references/README.md). Es ist die letzte bevorzugte pastellfarbene Variante, **nicht** die ältere weiße Geschäftslisten-Variante mit Ladenfront-Icons.

![Korbiva-Startseite – zuletzt abgestimmte Gestaltung](ui-references/korbiva-startseite-freigegeben.jpg)

**Die Bildreferenz betrifft bisher nur die Startseite.** Details für Vorbereitung, Einkaufsmodus, Wagen, Abschluss, Historie und Einstellungen sind in diesem Dokument beschrieben; Codex soll diese auf Basis der dokumentierten Freigaben umsetzen, nicht auf noch fehlende Bilder warten. Die Referenz ist eine komprimierte Kopie des freigegebenen Mockups und dient Farb-/Layout-/Hierarchievergleich, nicht als pixelgenauer, hart kodierter Hintergrund.

## Interaktive Vorschau der vereinbarten Oberflächen (13.11.2026)

Unter [`docs/ui-references/demo/`](ui-references/demo/README.md) liegen jetzt **sieben miteinander verlinkte HTML-Beispielansichten**: Startseite, Vorbereitung, Einkaufen (einschließlich eingeklapptem Wagen und Abschlussdialog), Verlauf, Einkaufsdetails/Restore, Einstellungen und Nextcloud-Anmeldung. Gemeinsames CSS/JS, ausschließlich lokale Demo-Daten, keine Netzwerkanfragen. Der ursprüngliche ausführbare Chat-Vorschaucode steht nicht zur Verfügung; diese Ansichten wurden **aus dieser schriftlichen Spezifikation rekonstruiert**. Für bereits visuell angenommene Elemente gilt die Freigabe in diesem Dokument, für die Startseite zudem das [Originalbild](ui-references/korbiva-startseite-freigegeben.jpg). Neue Pixelwerte oder nicht abgestimmte Details aus dem HTML sind **keine eigenständige Designfreigabe**. Codex soll die Dateien als bedienbare Referenz nutzen und die Android-App nativ mit Jetpack Compose realisieren.

## Designziele

- Native Android-App (Kotlin/Jetpack Compose, Material 3 als vorgeschlagene Grundlage).
- Auf zwei unterschiedlichen Android-Handys gut bedienbar, auch auf kleineren Bildschirmen.
- Schnellerfassung in der Planung, einhändiges Abhaken im Laden. **Wenige Aktionen pro Einkaufsposten**, keine unnötigen Bestätigungsdialoge.
- **Keine Kategorien**, **keine Filialauswahl**, keine Preise/Barcodes in v1.
- Allgemeine und geschäftsspezifische Listen bleiben logisch getrennt, im Einkauf sichtbar kombiniert.
- Zurückhaltende Statusmeldungen; sichtbare Warnung bei Offline-/Synchronisationsproblemen.
- Anzeige in deutscher Sprache, ausreichend große Touch-Flächen, skalierbare Schrift, helles/dunkles Design. Farbwahl noch offen.
- Serveradresse und Zugangsdaten nie vorausgefüllt. Nextcloud-Login entsprechend [AUTHENTIFIZIERUNG.md](AUTHENTIFIZIERUNG.md).

## Vorgeschlagene Navigationsstruktur

**Bottom Navigation mit drei Hauptzielen** (Hypothese zur Abstimmung):
1. **Listen:** Übersicht aller aktiven Listen und Einstieg in **Vorbereiten**.
2. **Einkaufen:** Geschäft auswählen bzw. gemeinsame aktive Einkaufssitzung fortsetzen.
3. **Verlauf:** Abgeschlossene Einkäufe und Wiederherstellung.

**Einstellungen** über kleines Profilsymbol/Overflow oben, nicht als vierter permanenter Tab. **Listen ist als Startbildschirm beschlossen.** Nach dem regulären App-Start öffnet die Listenübersicht. Zuletzt ausgewählte Liste kann beim Planen wieder verwendet werden, die App springt aber beim Kaltstart nicht automatisch hinein. Eine später einstellbare alternative Startansicht bleibt optional.

### Bildschirm 1 – Listenübersicht

- Kopfzeile `Korbiva`, dezenter Nextcloud-Sync-Status, Einstellungen.
- Erste Zeile/Kachel **Allgemeine Liste** mit Anzahl *offener* Artikel, ein Tipp öffnet Vorbereiten.
- Darunter Geschäftsketten `Lidl`, `Rewe`, `dm`, … mit Zähler für offene Posten **dieser Liste**. Geschäftsketten hinzufügen/umbenennen über diskrete Aktion, **keine Filialverwaltung**.
- Sind offene gemeinsame Einkäufe vorhanden, eine **kleine Fortsetzen-Zeile** wie „Lidl – Einkauf läuft“, ohne die Liste zu duplizieren.
- Einstieg in Einkauf zusätzlich über dauerhaften unteren Tab. Keine Produkte auf der Startseite nach Kategorien.

Skizze (rein schematisch):

```text
Korbiva                              Profil
Zuletzt synchronisiert

ALLGEMEIN                         7 offen   >
──────────────────────────────────────────
GESCHÄFTE
Lidl                              5 offen   >
Rewe                              3 offen   >
dm                                2 offen   >
+ Geschäft hinzufügen

Listen          Einkaufen          Verlauf
```

### Bildschirm 2 – Vorbereiten (eine konkrete Liste)

- Kopf: Name (`Allgemein`, `Lidl` ...), zurück zur Übersicht; Liste wechseln, ohne Texteingabe zu verlieren.
- **Schnellerfassung** oben mit **Artikelfeld und separatem optionalem Mengenfeld**; Einheitenauswahl kontextabhängig. Suchvorschläge beim Tippen als Treffer **unter dem Feld**.
- Treffer antippen **füllt nur das Artikelfeld**; erst Enter/Häkchen fügt hinzu. Kein implizites „1 Stück“. Tastatur kann für Folgeeinträge offen bleiben.
- Darunter **kompakter Vorschlagsblock 3×2 Artikelchips** (bis zu 6), nach Übernahme nachfüllen, keine bereits vorhandenen Artikel. **Tipp auf einen Chip übernimmt den Artikel in die Eingabe, speichert ihn aber noch nicht**; Menge/Einheit können geprüft/angepasst werden. Erst Enter/Häkchen fügt hinzu. Ohne Menge keine implizite 1. Ganze Vorschlagsfläche wegwischen, um sie nur für diese Planungsrunde auszublenden; wieder aufrufbar.
- Hauptbereich: offene Artikel der gewählten Liste; Name, optional Menge/Einheit **direkt in der Zeile bearbeitbar**. Für Mengenkorrekturen kein separater Bearbeitungsbildschirm.
- Swipe auf **einzelne Listenzeile** entfernt den aktiven Posten mit kurzem Undo; unterscheidet sich von Swipe über gesamten Vorschlagsblock.
- Weitere Aktionen am Eintrag (Kontextmenü): in andere Liste **verschieben**; selten kopieren/aufteilen. Bei Doppelanlage innerhalb derselben Liste kompatible Mengen automatisch addieren und Undo anbieten; zwischen Listen vorherige Zusammenlegefrage berücksichtigen.
- Aus der Geschäftsliste lässt sich der Einkauf für dieses Geschäft direkt starten. In der allgemeinen Liste kann ein **allgemeiner Einkauf** gestartet oder ein Geschäft ausgewählt werden. Ein allgemeiner Einkauf enthält ausschließlich die Posten der allgemeinen Liste und erscheint unter diesem Namen im Verlauf.
- Online-only v1: Bei Nextcloud-Ausfall letzte Liste **schreibgeschützt**, mit klarer Warnung.

```text
< Lidl                                  ...
[ Artikel suchen/eingeben       ][ Menge ]
Suchtreffer: Milch / Vollmilch / Hafermilch

VORSCHLÄGE                  [Ausblenden]
[ Eier         ] [ Butter          ]
[ Brot         ] [ Bananen         ]
[ Joghurt      ] [ Kaffee          ]

EINKAUFSLISTE
Milch                         2 Liter   ...
Brot                          —         ...
Äpfel                         1 kg      ...

[Zum Einkauf]
```

**Speicherregel:** Treffer der Suche **und** Chips aus dem proaktiven Sechser-Vorschlagsblock füllen beim Tippen die Eingabe. **Beide werden erst mit Enter/Häkchen gespeichert**, damit vorgeschlagene Mengen/Einheiten vor dem Hinzufügen überprüft oder geändert werden können. Keine stille Speicherung und keine implizite Menge.

### Bildschirm 3 – Einkaufen (gemeinsame Sitzung)

- Kopf: gewählte **Geschäftskette** (keine Filiale), **Nutzerkürzel** der genau hier im Vordergrund anwesenden Teilnehmer (etwa runde „A“ und „B“-Avatare).
- Etwas darunter kompakter Schalter `Gewohnheit | Alphabetisch`; gewünschte Ordnung beim Eintritt festlegen und **während der Sitzung nicht dynamisch umsortieren**. Anderer Teilnehmer darf eigene Anzeigepräferenz haben, alle teilen denselben Kaufstatus.
- Eine einzige sichtbare **Einkaufsliste** aus Geschäftsliste und Allgemein. Identische `product_uuid` als **eine Zeile**, addierbare Mengen zusammenrechnen; Herkunft weiterhin getrennt. Bei inkompatiblen Einheiten statt falscher Summe klaren zusammengesetzten Mengentext anzeigen.
- **Großflächiger Tap auf die Zeile** = gesamter Artikel gekauft. **2 Sekunden** lokal abgehakt, erneuter Tap oder Undo hebt auf. Erst danach als WebDAV-Mutationsauftrag an den Single-Writer senden und serverseitiges Receipt/Snapshot abwarten; zweites Gerät sieht bestätigten Status nach Sync.
- Einkaufszeile zeigt grundsätzlich **kein offenes Mengeneingabefeld**; seltene Aktion „Teilmenge gekauft“ im diskreten Kontextmenü. Tap darf nicht durch ein Detail-Öffnen konkurriert werden.
- Gekaufte Artikel verschwinden aus offenen Positionen und wandern in einen unten **eingeklappten kompakten Einkaufswagen** `Einkaufswagen · N`; dort Tap = gemeinsamen Kauf rückgängig, inklusive aller Herkunftsanteile.
- Deutlich erreichbare, aber gegen Fehltaps geschützte Aktion `Einkauf abschließen` **unterhalb des Einkaufswagens**. Vor Abschluss eine kompakte Zusammenfassung `X gekauft · Y offen (bleiben auf Listen)`; dann bewusst bestätigen. Ein berechtigter Benutzer schließt für beide ab; der andere erhält Hinweis mit abschließender Person und kann die Sitzung nicht doppelt schließen.
- Gleichzeitige Änderungen: revidierte Daten vor bestätigtem Kauf prüfen; gegebenenfalls veralteten lokalen Haken abbrechen und erneut bestätigen lassen. Anwesenheitsanzeige ≠ Sperre.
- Bei Verbindungsverlust schreibgeschützte Sicht statt scheinbar erfolgreich abgehakter Waren.

```text
Lidl                                  (A)(B)
[ Gewohnheit  |  Alphabetisch ]

[ ] Milch                             3 l
[ ] Brot                              2 Stk.
[ ] Butter                            250 g
[ ] Kaffee                            —

▾ Einkaufswagen · 4 Artikel  [zugeklappt]

[ Einkauf abschließen ]
```

### Bildschirm 4 – Verlauf / Archiv

- Nach Geschäft und Datum sortierte abgeschlossene Einkäufe.
- Zeile zeigt `Lidl · 11.11.2026 · 12 Artikel`, optional abschließender Benutzer.
- Detail: tatsächliche gekaufte Produkte samt Menge, Originaleinheit und bei Bedarf ursprüngliche Listenherkunft.
- Aktion `Einkauf wiederherstellen`, mit Konfliktprüfung. Wiederhergestellte Einkäufe dürfen Lernstatistiken **nicht doppelt** beeinflussen.
- Kein permanentes Löschen des Artikelstamms.

### Bildschirm 5 – Einstellungen / Einrichtung

- Nextcloud-Adresse manuell bei Ersteinrichtung; Login Flow v2, langfristiges gerätespezifisches App-Passwort.
- Konto/Benutzerkürzel, abmelden (lokale Daten löschen, Token nach Möglichkeit widerrufen).
- Darstellung: hell/dunkel/system; spätere Konfiguration der Sortier-Voreinstellung; Sync-Status/Fehler.
- Kein Menü zur manuellen Verwaltung von Artikelkategorien oder Filialen.

## UX-Zustände, die in Mockups zu berücksichtigen sind

1. Leere allgemeine Liste/noch keine Geschäfte; erster Artikel/erste Einheit.
2. Suchtreffer beim Tippen und manuelles Anlegen eines neuen Artikels.
3. Mengenfeld bewusst **leer** – kein `1` speichern.
4. Sechs Vorschlagschips, nach Antippen wieder auffüllen, ganzen Block ausblenden.
5. Allgemein 2 l + Lidl 1 l → im Einkauf **eine** Zeile Milch 3 l; Herkunft im Detail/Archiv sichtbar.
6. Gemischte unkonvertierbare Einheiten / unbestimmte Mengen.
7. Gerade abgehakt (2 Sekunden lokal) vs. danach im Einkaufswagen.
8. Zwei Nutzerkürzel, ein Nutzerkürzel, veraltete/geschlossene Teilnahme.
9. Gleichzeitiger Kaufabschluss, offener unbestätigter Haken, Abschlussinfo.
10. Offline/Nextcloud nicht erreichbar: deutlich schreibgeschützt, letzte Daten bleiben sichtbar.
11. Beschädigter/abgelaufener Token → erneute Anmeldung, keine unbemerkte Datenänderung.

## Mobile Bedienung und Barrierefreiheit

- Für kleinere Android-Displays zuerst entwerfen, keine breiten Tabellen im eigentlichen Einkaufsmodus.
- Touch-Ziele ca. 48 dp oder größer; hohe Kontraste, dynamische Schriftgrößen, Screenreader-Beschriftungen, nicht ausschließlich Farbcode für Status.
- Bei geöffneter Tastatur Liste und Vorschläge weiterhin zugänglich machen; keine verdeckten Hinzufügen-Aktionen.
- Offline-/Sync-Status nicht als dauerhaft störendes Banner zeigen, solange alles funktioniert.
- Keine spontanen Reihenfolgewechsel während Shopping; nur gekaufte Zeilen entfernen.
- Status von gemeinsamem Einkauf und Sperrprüfungen in klarer Alltagssprache kommunizieren.

## Offene **Designentscheidungen** (nicht stillschweigend implementieren)

1. **Startbildschirm entschieden:** Die **Listenübersicht** wird standardmäßig geöffnet, nicht automatisch die zuletzt verwendete Planungsliste.
2. Bottom Navigation (`Listen · Einkaufen · Verlauf`) gegen kompakte zweistufige Navigation ohne Bottom Bar.
3. Einkauf abschließen: eigene bestätigende Kurz-Zusammenfassung oder unauffällige Sicherheitsabfrage; Standard ist eine kompakte Abschlussbestätigung.
4. Farbe, Logo/Icon und Detailstil – erst nach Navigationsentscheidung.
5. Genaues Verhalten der Schnellerfassungszeile bei geöffnetem Keyboard auf sehr kleinen Displays.
6. Einkaufslisten bei laufenden Sitzungen: dezente „Einkauf läuft“-Markierung und bevorzugter Einstieg.
7. Einheitliche Anzeige von Mengen ohne Zahlenwert, heterogenen Einheiten und Herkunftsdetails.

## Nächster Schritt

Navigationsmodell/Startansicht abstimmen, dann die drei Hauptansichten als präzise, separat umsetzbare UI-Mockups entwerfen und für Codex auf GitHub dokumentieren. **Noch kein Android-Code und keine Änderungen an produktiven Nextcloud-Tabellen.**

Weitere Vorgaben: [ANFORDERUNGEN.md](ANFORDERUNGEN.md), [ABLAEUFE.md](ABLAEUFE.md), [GEMEINSAME-EINKAEUFE.md](GEMEINSAME-EINKAEUFE.md), [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md), [DATENMODELL.md](DATENMODELL.md).


## Detailkonzept: Startseite „Listenübersicht“ (Entwurf vom 11.11.2026)

Die **Listenübersicht als Standard-Startseite ist entschieden**. Folgende Anordnung und Interaktionsdetails sind **UX-Vorschläge**, noch keine abschließend bestätigte Gestaltung.

### A. Visuelle Hierarchie (von oben nach unten)

1. **Schmale App-Kopfzeile:** „Korbiva“, kleines Profilsymbol für Konto/Einstellungen; Synchronisierung nur dezent anzeigen, solange online. Bei Offline-/Berechtigungsfehler deutlich den letzten geladenen Stand als schreibgeschützt markieren.
2. **Optional: laufende Einkäufe** als kompakter Abschnitt **nur dann**, wenn wirklich mindestens eine gemeinsame Sitzung offen ist. Beispiel: „Lidl – Einkauf läuft · Fortsetzen“. Bei mehreren aktiven Geschäfts-Sessions jede Kette separat. Der Abschnitt soll nicht die normalen Listen verdrängen.
3. **Allgemein** als erster, besonders leicht auffindbarer Listeneintrag.
4. **Geschäfte** in einer kompakten vertikalen Zeilenliste, **keine große Kachelmatrix**. Je Zeile: Geschäftsname und Anzahl der offenen Posten in **dieser** Geschäftsliste, separate kleine, aber ausreichend große **Warenkorb-Aktion**.
5. **„Geschäft hinzufügen“** als schlichter Eintrag unter den Geschäften (kein permanenter Floating Action Button über den Listen).
6. **Untere Navigation** (vorerst vorgeschlagen): „Listen · Einkaufen · Verlauf“; aktuell „Listen“ ausgewählt. Einstellungen über das Profil oben.

### B. Gesten und Navigation

| Element | Kurze Aktion | Wirkung |
| --- | --- | --- |
| Allgemein-Zeile | Auf Name/Zeile tippen | **Vorbereitung – Allgemein** öffnen |
| Geschäfts-Zeile, linker Hauptbereich | Auf Namen/Zeile tippen | **Vorbereitung – genau dieses Geschäft** öffnen |
| Separates Einkaufswagen-Symbol rechts | Tippen | **Direkt den Einkaufsmodus dieser Geschäftskette** öffnen; vorhandene gemeinsame Sitzung wiederverwenden oder eine neue beginnen |
| „Einkauf läuft – Fortsetzen“ | Tippen | Vorhandene gemeinsame Einkaufsansicht **derselben** Geschäftskette öffnen |
| Tab „Einkaufen“ | Tippen | Geschäftsauswahl bzw. offene gemeinsame Sitzung fortsetzen; bei eindeutig gewählter Kette ggf. Direktzugriff erst als spätere UX-Verfeinerung |
| „Geschäft hinzufügen“ | Tippen | Namen einer **Geschäftskette** erfassen; keine Filialverwaltung |
| Profil | Tippen | Nextcloud-Konto, Darstellung, Abmelden und Sync-Informationen |

**Wichtig:** Eine ganze Geschäftszeile führt nicht unabsichtlich in den Einkaufsmodus. Einkauf ist immer klar als eigene Warenkorb-Aktion sichtbar, mindestens ca. 48 dp Touch-Ziel, TalkBack-Text z. B. „Bei Lidl einkaufen“. Der übrige Zeilenbereich öffnet die Planung (TalkBack „Lidl-Liste bearbeiten“).

Einträge ohne offene Posten bleiben sichtbar und aufrufbar. `0 Artikel` ist keine Aufforderung, die Liste zu verstecken.

### C. Zählweise

- **Allgemein:** Anzahl der offenen **Eintragszeilen** der allgemeinen Liste, **nicht** Summe von Stück/Liter; `quantity=null` zählt als ein vorhandener Eintrag.
- **Je Geschäft:** Anzahl der offenen Eintragszeilen **nur der Geschäftsliste**, **ohne** allgemeine Liste. Keine doppelte Zählung bzw. stillschweigende Zählweise.
- Beim Einstieg in den **Einkaufsmodus** wird die allgemeine + geschäftsspezifische Liste zusammengeführt; dort kann die Zahl sichtbarer zusammengefasster Produktgruppen **von der Summe der Startseiten-Zähler abweichen**. Das muss nicht auf der Startseite als „Gesamtzahl“ suggeriert werden.
- `checked`, `archived`, `deleted` nicht als `offen` zählen; noch lokal 2 Sekunden abgehakte Artikel bis zur Bestätigung nur auf dem betreffenden Smartphone temporär anders darstellen, keine ungeprüften globalen Zähleränderungen.
- Kleine Mengenangaben können in der eigentlichen Vorbereitung sichtbar sein, **nicht** auf der Startseite als Kennzahl.

### D. Laufende gemeinsame Sitzung

- Ein offener Einkauf wird **nicht** automatisch geschlossen, wenn beide Nutzer die App verlassen.
- Ein kompakter Hinweis **„Lidl – Einkauf läuft“** erscheint nur, wenn die Sitzung wirklich `active` und serverseitig bekannt ist; die aktuell aktive Teilnahme eines Nutzers ist dafür **nicht notwendig**.
- Die Nutzerkürzel, die die **Anwesenheit im Einkaufsmodus** anzeigen, gehören primär in die **Einkaufsansicht**, nicht zwingend in die Listenübersicht. Bei späterer Anzeige auf der Übersicht dieselben Heartbeat-/Frischeregeln beachten, niemals aus der Existenz einer offenen Sitzung Aktivität ableiten.
- „Fortsetzen“ führt ohne zusätzliche Nachfrage in genau dieselbe `trip_uuid`. Der Abschluss durch einen der Teilnehmer lässt den Hinweis beim nächsten Sync verschwinden.
- Die App darf zwei parallele Sitzungs-Neuanlagen nicht allein durch UI-Vergabe von einem „Einkauf läuft“-Banner verhindern: Der SQLite-Single-Writer muss `trip.start` atomar prüfen und dieselbe Sitzung zurückgeben.

### E. Leere Zustände, Fehler und Bedienbarkeit

- Keine Geschäfte angelegt: **Allgemein** und darunter „Geschäft hinzufügen“ mit kurzem Hilfetext. Nicht automatisch Lidl/andere Geschäfte als Produktionsdaten anlegen; Beispielnamen nur in Mockups.
- Allgemein und alle Geschäfte leer: dennoch vollständige Navigation/Listenführung, kein irritierender Vollbild-Leerzustand.
- **Offline:** letzte bekannte Liste anzeigen, ein klarer Hinweis „Offline – nur ansehen“, Planen/Einkauf mit Schreiboperationen deaktivieren; bereits geladene Zeilen einsehbar.
- **Synchronisierung fehlgeschlagen:** keine scheinbar aktuelle Zählerbestätigung; bekannte Daten und Zeitstempel kenntlich machen.
- **Keine Rechte auf Tabellen:** keine stillen leeren Listen vortäuschen, Berechtigungshinweis.
- Scrollbare Geschäftsübersicht für viele Geschäfte. Kein Suchfeld oder Kategorienfilter bei v1 nötig.
- Großzügige Trefferflächen; kompakte Zeilen können je nach Schriftgröße höher werden. Keine Filialhierarchie und keine Geschäftslogos erforderlich.
- Bottom Bar und primäre Navigation sollen mit Bildschirmtastatur/Android-Navigationsleisten gut funktionieren.

### F. Textuelles Mobile-Mockup (Nicht-Produktivansicht)

```text
Korbiva                                (Profil)
Alle Listen aktuell

EINKAUF LÄUFT [nur wenn vorhanden]
Lidl                          [Fortsetzen]

ALLGEMEIN
Allgemeine Liste                     7  ›

GESCHÄFTE
Lidl                                 5  [🛒]
Rewe                                 3  [🛒]
dm                                   2  [🛒]
+ Geschäft hinzufügen

Listen              Einkaufen           Verlauf
```

**Zähler in der Skizze sind Beispiele, keine realen Einkaufsdaten.**

### G. Akzeptanzkriterien

1. Start nach App-Öffnung landet in der **Listenübersicht**, nicht direkt in der zuletzt geöffneten Vorbereitung.
2. Auf Allgemein tippen → Vorbereitung Allgemein; auf Geschäftsname tippen → Vorbereitung Geschäft.
3. Auf Warenkorb rechts von Lidl tippen → Einkauf Lidl, inklusive Allgemein und Zusammenfassung identischer Artikel.
4. Offen laufender Einkauf → Abschnitt „Einkauf läuft“; „Fortsetzen“ öffnet **dieselbe** Sitzung, nicht einen neuen Kauf.
5. Geschäfte mit null offenen Posten bleiben sichtbar. Zähler sind Eintragszahlen der jeweiligen Liste, nicht Einkaufs-Gesamtmengen.
6. Nach Abschluss verschwindet der „Einkauf läuft“-Hinweis auf anderem Gerät beim Sync.
7. Beim Verbindungsverlust: letzte Liste sichtbar, aber keine neuen Schreibaktionen.
8. Touch-Ziele für Vorbereitung vs. Einkaufen sind eindeutig getrennt und barrierearm.

**Noch zu entscheiden:** Ob die dauerhafte Bottom Navigation für den alltäglichen Einsatz wirklich sinnvoller ist als eine noch schlankere Navigation. Die **Startseite als Listenübersicht bleibt unabhängig davon festgelegt**.

## Visuelle Stilrichtung – mehr Farbe und Lebendigkeit (Nutzerfeedback 11.11.2026)

**Bestätigte UX-Entscheidung:** Die **separate Einkaufswagen-Aktion rechts neben jeder Geschäftsliste bleibt**. Tap auf den Rest der Zeile öffnet die jeweilige **Vorbereitung**, Tap auf den Einkaufswagen direkt die **gemeinsame Einkaufsansicht** dieses Geschäfts. Beide Funktionen müssen klar voneinander unterscheidbar und jeweils gut antippbar sein.

**Gestaltungsrichtung als Entwurf, nicht endgültig genehmigte Palette:**

- Korbiva soll **freundlicher, lebendiger und deutlich farbiger** wirken als der erste sehr neutrale UI-Entwurf, aber weiterhin schnell lesbar, ruhig und einhändig bedienbar sein.
- Als erste konkrete Farbkombination vorschlagen: **kräftiges Blattgrün/Smargd** als primäre Akzentfarbe (z. B. `#16866A`), **helles Mint** (`#E8F7ED`), **warmes Sonnengelb/Apricot** (`#FFBF5A`) für einen aktiven Einkauf und sehr sparsame **Korall- (`#F47F72`) oder Violett-Akzente (`#8A74D6`)** für visuelle Unterscheidung.
- Grundfläche sanft warmes Offwhite (`#FAF9F5`), Karten weiß oder dezent pastellig mit abgerundeten Ecken. In Dark Mode dieselbe semantische Farblogik, aber keine starren hellen Hintergründe.
- **Farbige Kopfzeile** mit klarem App-Namen; **Allgemeine Liste als mintfarbene hervorgehobene Karte**; **Geschäfte als einzelne kompakte weiße Karten/Zeilen** mit farbigem Symbolhintergrund oder Akzentstreifen, nicht jede große Fläche bunt.
- **„Einkauf läuft“ als warme Akzentfläche** mit sichtbarer „Fortsetzen“-Aktion; nur dann anzeigen, wenn eine offene gemeinsame Sitzung existiert.
- **Die separaten Einkaufswagen-Buttons pro Geschäft** farbig und kontrastreich gestalten, mindestens 48 dp groß, mit eindeutigem visuellen Unterschied zum Tippen auf die Zeile. **Verbindliche Korrektur:** keine bunten Einkaufswagen-Emojis: stattdessen große, klar gezeichnete einfarbig **weiße Vektor-Icons** (Material/Lucide), kräftiger dunkler oder gesättigter Button-Hintergrund, sicherer Kontrast auch auf kleinen Smartphones. Sie dürfen den Namen nicht verdrängen.
- Wiedererkennbare Icons für Allgemein/Geschäfte/Einkauf, **keine Geschäftslogos erforderlich**; Farben dürfen keine Kategorien von Produkten oder dauerhafte Filialhierarchie suggerieren.
- Kleine, sinnvolle Mikroanimationen sind optional: Karten-Tap, kurze Haken-/Undo-Rückmeldung, Teilnehmer-Kürzel erscheinen sanft. **Keine permanent pulsierenden Elemente**, keine Animationen, die eine Zeile während des Einkaufs verschieben.
- **Kontrast/Barrierefreiheit:** Farbflächen nur unterstützend; Text und Status immer auch als Worte/Icons. Material-3-Typografie und Touch-Ziele.
- Gesamtbild soll auf Samsung S10 (kleineres Gerät) und S25 funktionieren. Keine riesigen Header-Illustrationen, die die Liste verdrängen.

**Noch offen:** endgültige Farbauswahl, Grad an Pastell-/Sättigung, Material-3-Kartenstil und dunkle Variante. Erst weitere Designvarianten ansehen und abstimmen, nicht ungefragt als fertiges Marken-Design behandeln.

## Spätere Geschäftslogos aus Website-Favicons (beschlossenes Konzept, noch nicht umgesetzt)

- Geschäft erhält optional eine **Website-Adresse**. Bei Neuanlage oder einer ausdrücklich ausgelösten Aktion „Logo suchen/aktualisieren“ sucht die Android-App **einmalig** nach dem offiziellen Website-Favicon (`rel=icon`, `apple-touch-icon`, ggf. `/favicon.ico`). Wenn mehrere Bilder gefunden werden, bevorzugt sie ein ausreichend aufgelöstes quadratisches Icon; bei Unklarheit Auswahl anbieten.
- Logo nach Typ-/Größenprüfung und sicherer Dekodierung in ein kleines PNG/WebP umwandeln und **einmalig per authentifiziertem Nextcloud-WebDAV in einen gemeinsamen, für beide Benutzer freigegebenen Ordner** speichern (z. B. `Korbiva/Logos/<store_uuid>.png`). Der bereits beschlossene zentrale Single-Writer ist der einzige zuständige Backend-Dienst; keine zusätzliche Nextcloud-App und kein öffentlicher Sharing-Link. Die benötigte Freigabe/Berechtigung auf Nextcloud Files passend zu den neuen Worker-/Inbox-Schreibrechten einrichten und später testen.
- Im vom Worker verwalteten **SQLite-Fachobjekt Geschäft** nur Website, **stabile relative Dateireferenz** und Logo-Version speichern. Zweites Konto/Neugerät lädt die Datei automatisch bei erster Anzeige bzw. Versionsänderung aus Nextcloud und speichert einen lokalen Cache. **Keine Neusuche im Internet bei normalen App-Starts oder Polling**, keine background Sync bei geschlossener App.
- Solange noch kein Logo gespeichert ist, der Download fehlschlägt oder die Verbindung fehlt, weiter das bisherige **sanft-pastellfarbene Kürzel** im quadratischen Symbolfeld darstellen. Logo ist optional und darf weder Einkauf noch Planung blockieren.
- Logo wird **nur innerhalb des bisherigen Geschäfts-Iconfeldes links** statt des Buchstabens dargestellt. Kartenform, sanfte Farben, Namen, Artikelzahlen und separater Einkaufswagen rechts bleiben erhalten. Kopfteil, „Aktueller Einkauf“, „Allgemein“ und Fußzeile sind eingefroren.
- **Sicherheitsregeln:** Nur HTTPS, Redirects begrenzen, keine internen/lokalen Host-Adressen, Dateigrößen- und Auflösungslimits, keine unkontrollierte Einbettung fremder SVG/HTML-Daten. App lädt nur verifizierte Bildtypen, schreibt nicht unter vom Webserver gelieferten Dateinamen.
- **Noch zu implementieren und testen:** eindeutige Pfade und Auflösung bei geteilten WebDAV-Ordnern für zwei unterschiedliche Benutzer, Upload/Leserechte, gleichzeitiges Hochladen, Versionserkennung, Cache-Invalidierung und Folgerechte beim Gerätewechsel. Keine Behauptung einer bereits funktionierenden Serverintegration.

## Designentscheidung aus dem visuellen Review (12.11.2026)

**Verbindlich beibehalten – nicht mehr umgestalten:** Aus der zuletzt gezeigten farbigen Korbiva-Startseitenabbildung bleiben **Kopfteil** (grüner Verlauf, Korbiva-Branding, Profilsymbol, Sync-Anzeige), **„Aktueller Einkauf“** (warme gelbe Karte mit Fortsetzen), **Bereich „Allgemein“** (mintfarbene Allgemeine-Liste-Karte) und **Fußzeile / Bottom Navigation** in Layout, Farben und Stil unverändert. Bei weiteren Varianten **nur** den Bereich **„Deine Geschäfte“** bearbeiten, sofern nicht ausdrücklich eine Änderung an den festgelegten Teilen gewünscht wird.

**Zu überarbeiten – „Deine Geschäfte“:** Die aktuelle Darstellung mit knallgrünen/roten/violetten Einkaufswagen und großen bunten Ladenfront-Icons gefällt nicht. Nutzer bevorzugt den **früheren weicheren Entwurf**: kompakte einzelne weiße Karten/Zeilen, kleine sanft-pastellfarbene quadratische/abgerundete Kürzel links (z. B. Lidl: mintgrünes „L“, Rewe: pfirsichfarbenes „R“, dm: fliederfarbenes „dm“). Einkaufswagen bleibt als **separater Button rechts** erhalten, aber mit sanfter farbiger Grundfläche statt hart gesättigtem Block; Einkaufswagen selbst als **klar gezeichnetes hochkontrastierendes Vektorsymbol**, keine Emoji-Grafik. Name und Artikelzahl mit großzügiger Lesbarkeit. Der Bereich „Geschäft hinzufügen“ darf sich optisch in die ruhigere Geschäfte-Sektion einfügen; Kopfteil, Aktueller Einkauf, Allgemein und Fußzeile dürfen davon nicht betroffen sein.

Das ist eine **gezielte Korrektur einer ansonsten angenommenen Designrichtung**, nicht die Freigabe der gesamten restlichen Android-Oberfläche.

## Detailentwurf „Vorbereiten“ – Bildschirmgestaltung (12.11.2026)

**Status:** neuer UI-Vorschlag, noch keine freigegebene endgültige Gestaltung. Feststehende UX-Funktionen und Farbidentität der angenommenen Startseite bleiben erhalten; deren eingefrorene Bereiche bleiben unverändert.

1. Oben eine **kompakte grüne Kopfzeile** mit Zurück, Geschäft bzw. „Allgemein“ und Anzahl offener Posten.
2. **Schnellerfassung gut sichtbar oben**, Name breit, Menge **separat und optional**, Einheit kontextabhängig, Hinzufügen über Häkchen/Enter. Kein implizites „1“.
3. **Suchtreffer direkt unter dem Namenfeld**; Antippen vervollständigt das Feld, fügt nicht direkt hinzu. Gleiches für die sechs Chips: erst Enter/Häkchen speichert (siehe `docs/ABLAEUFE.md`). Falls ein vorgeschlagener Mengenwert übernommen wird, muss er vor Speichern editierbar bleiben.
4. **Sechs intelligente Vorschläge in einer 3×2-Anordnung** auf sanfter mintfarbener Fläche, leicht ausblendbar durch Block-Wischgeste, nach bestätigter Übernahme auffüllen, keine bestehenden Dubletten. Das Ausblenden gilt nur für die aktuelle Planungssitzung.
5. **Aktive Liste** in ruhigen, kompakten Einzelzeilen; Menge/Einheit auf Antippen direkt ändern, Kontextmenü für Verschieben, selten Kopieren/Aufteilen; Linkswisch auf **eine Zeile** entfernt Posten mit Undo, nie den Artikelstamm.
6. Bei Geschäftslisten unten gut erreichbarer **„Bei [Geschäft] einkaufen“**-Einstieg. Bei Allgemein zunächst Geschäft wählen.
7. Besonders bei kleineren Android-Handys dürfen Tastatur, Suchvorschläge und Chipbereich das Hinzufügen nicht verdecken; Inhalt scrollt, Eingabe bleibt erreichbar. Keine aufwendigen Produktkategorien, keine Logos für Artikel und keine unnötigen Dialoge.
8. Die visuelle Gestaltung darf freundlich und farbig wirken, aber die **freigegebenen Elemente der Listenübersicht** sind davon nicht betroffen.

**Noch zu prüfen:** Positionierung eines dauerhaften „Einkaufen“-Buttons gegenüber Bottom Navigation, Erfassungsverhalten bei geöffneter Tastatur und die genaue Einheiten-Popover-Gestaltung. Erst nach visueller Abstimmung als endgültige UI-Vorgabe behandeln.

## Review Vorbereitungsansicht – angenommen mit zwei Icon-/Logoanpassungen (12.11.2026)

**Bestätigt:** Der zuletzt gezeigte Entwurf für „Vorbereiten“ mit grüner Kopfzeile, separater Name-/Mengen-Eingabe, darunter sechs intelligenten Vorschlagschips, kompakter Einkaufsliste und unterem Einkaufs-Button ist **grundsätzlich angenommen**. Layout und übrige Gestaltung nicht ohne ausdrücklichen Anlass ändern.

**Einheitliche Einkaufswagen-Grafik (verbindlich):**
- Das **bereits akzeptierte Einkaufswagen-Symbol der farbigen Listenübersicht** als zentrale, unveränderte **Icon-Form** wiederverwenden – nicht bei jeder Ansicht durch andere Einkaufswagen-/Einkaufstaschen-Silhouetten oder Emojis ersetzen.
- Das betrifft insbesondere den Button **„Bei [Geschäft] einkaufen“** am unteren Rand der Vorbereitung sowie alle Einkaufswagen-Aktionen und die Navigation, soweit dort ein Einkaufswagen gezeigt wird.
- Ein farbiger Hintergrund am Button ist **ausdrücklich erwünscht / akzeptiert**. Icon im Button kontrastreich und gleichförmig; Komponente/Icon-Asset zentral wiederverwenden, nicht unterschiedlich nachzeichnen.
- Andere visuelle Teile der angenommenen Startseite (Kopfteil, Aktueller Einkauf, Allgemein, Fußzeile) bleiben unverändert.

**Geschäftslogo in der Vorbereitungs-Kopfzeile (später):**
- Sobald für die Geschäftskette das einmalig importierte, in **Nextcloud Files** gespeicherte Logo zur Verfügung steht, in der **grünen Kopfzeile anstelle des ausgeschriebenen Geschäftsnamens** das Logo zeigen. Zurück-Pfeil, Layoutfunktion und optionaler Kontext „Vorbereiten“ bleiben erhalten.
- Logo mit sicherem, nicht verzerrendem `ContentScale.Fit`, ausreichendem Kontrast/ruhigem Container und begrenzten Dimensionen anzeigen. Für Screenreader bleibt die Geschäftsbezeichnung als semantisches Label vorhanden.
- Fehlt das Logo, ist es ungültig oder vorübergehend nicht geladen, bleibt **der Geschäftsname in Textform** sichtbar. Bei der allgemeinen Liste steht weiterhin „Allgemein“ bzw. „Allgemeine Liste“ als Text.
- Die **untere Schaltfläche behält ausdrücklich ihren Text** „Bei [Geschäft] einkaufen“, auch wenn oben nur das Logo steht; neben dem Text das **einheitliche Einkaufswagen-Icon der Übersicht** verwenden.
- Keine neue Logo-Serverfunktion: bereits vorgesehenes Favicon per gemeinsamem WebDAV-Files-Ordner und SQLite-Fachobjekt-Dateireferenz, geräteübergreifender Cache. Siehe Abschnitt „Spätere Geschäftslogos“.

**Nicht beschlossen:** Dass der Rest der Android-App bereits endgültig gestaltet ist. Der Nutzer hat nur die Vorbereitungsansicht mit den genannten Anpassungen bestätigt.

## Detailentwurf „Einkaufen“ – gemeinsame Einkaufsansicht (12.11.2026)

**Status: Designvorschlag zur visuellen Abstimmung, noch nicht freigegeben.** Die bereits bestätigte Designlinie (grüne Kopfzeile, weiche Mint-/Pastellflächen, einheitliche Einkaufswagen-Vektorform, übersichtliche Zeilen) dient als Basis; Kopfteil, laufender Einkauf, Allgemein-Karte und Fußzeile der **Startseite** werden nicht verändert.

### Bildschirmkomposition

- **Kopfzeile:** Grün, Zurücknavigation und kleiner Modus-Titel „EINKAUFEN“. Geschäftsname anzeigen; wenn das zuvor einmalig importierte Website-Logo in Nextcloud Files vorhanden ist, das Logo **statt des ausgeschriebenen Geschäftstexts** darstellen (Textfallback, barrierefrei beschriftet). Rechts kompakte runde **Nutzerkürzel** der aktuell in dieser Einkaufsansicht im Vordergrund anwesenden Benutzer; Anwesenheit ≠ Schreibsperre.
- **Sortierwahl:** Ruhige kompakte Umschaltung „Gewohnheit | Alphabetisch“. Der Wechsel erfolgt bewusst vom Benutzer; **keine automatische Neusortierung während des Einkaufs**.
- **Offene Artikel:** Große, kompakte, einhändig antippbare Zeilen mit Checkbox-Symbol links, Name und Menge rechts. Einheit und Menge dürfen auch bei großen Android-Schriftgrößen vollständig lesbar bleiben. Identische Produkte aus Allgemein und Geschäft **eine sichtbare Zeile**, Mengen zusammenrechnen. **Keine Listenherkunft im Einkaufsmodus anzeigen**, auch nicht als Unterzeile oder Badge; Herkunft ausschließlich in bei Bedarf geöffneten Artikeldetails. Die Ansicht konzentriert sich auf Name, Menge und Abhaken.
- **Primäraktion:** Tap auf gesamte Zeile markiert **alle Herkunftsanteile** als gekauft. **2 Sekunden lokal abhakbar/rückgängig**, erst danach `trip.check_group` als unveränderlichen WebDAV-Auftrag senden; erst nach Worker-Receipt und bestätigtem Snapshot auf dem anderen Handy anzeigen. Auf anderem Handy ausschließlich bestätigte Aktionen anzeigen.
- **Einkaufswagen:** Alle bestätigten gekauften Artikel wandern in einen **standardmäßig eingeklappten Bereich** unter der offenen Liste. Eine Zeile/Schaltfläche zeigt „Einkaufswagen · N Artikel“ mit dem **gleichen Einkaufswagen-Icon wie in der bestätigten Startseite**. Aufklappen zeigt die gekauften Artikel; Tap auf gekaufte Gruppe = ihre Quellanteile wiederherstellen. Kein gesonderter Warenkorb pro Benutzer.
- **Abschlussaktion:** Separater kräftiger, gut lesbarer Button unten „Einkauf abschließen“. Vor dem tatsächlichen Archivieren kompakte Bestätigung mit `X gekauft · Y offen`; klare Erklärung „Offene Artikel bleiben auf ihren Listen“. Ein Benutzer schließt die gemeinsame Session für beide; das andere Handy sieht danach den Abschluss durch diesen Benutzer.
- **Teilmenge:** Seltene Zusatzaktion über das Kontextmenü einer Zeile, nicht per ständig sichtbarem Mengeneditor. Die priorisierte Herkunftszuordnung entspricht [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md).
- **Offline/Fehler:** Offline vorhandene Liste nur lesbar; keine scheinbare Bestätigung eines Kaufs. Bei zwischenzeitlicher Mengenänderung von anderer Person nach dem lokalen Haken aktualisierten Stand anzeigen und explizite Neubestätigung verlangen. Abgebrochener Abschluss aus Operationsjournal wiederaufnehmen, nicht doppelt archivieren.

### Visueller Prototyp – bewusst keine Freigabe

Farbwirkung: Grün in der Kopfzeile, Creme-/Offwhite-Fläche, sehr leichte mintfarbene Hintergründe für die Liste, gelb-oranger kleiner Akzent für den eingeklappten Einkaufswagen. Kein anderer Warenkorb-Stil als der bereits bestätigte. Beispiel-Daten (nicht echt):
```text
<  EINKAUFEN  |  Lidl             (A)(B)
    Gewohnheit     Alphabetisch

[ ] Milch                 3 Liter
[ ] Brot                   2 Stück
[ ] Äpfel                  1 kg
[ ] Butter                 250 g
[ ] Kaffee

[ 🛒 Einkaufswagen · 4 Artikel   v ]

[ Einkauf abschließen ]
```

Die typografische genaue Positionierung von Status-/Sortierzeile, Einkaufswagen und Abschlussbutton ist zur Abstimmung offen; fachliches Verhalten ist in [GEMEINSAME-EINKAEUFE.md](GEMEINSAME-EINKAEUFE.md) und [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md) bereits festgelegt.

### Zu prüfen bei der UI-Abstimmung

- **Entschieden:** Herkunftshinweise wie „Allgemein + Lidl“ werden **nicht** in der Einkaufszeile gezeigt. Nur bei Bedarf in Artikeldetails; sonst ausschließlich Name und Menge.
- Ob die Sortierwahl als kleine Segmentsteuerung sichtbar bleibt oder platzsparend ins Menü wandert.
- Wie der eingeklappte Einkaufswagen und der Abschlussbutton auf sehr kleinen Bildschirmen mit vielen Artikeln erreichbar bleiben, ohne viel Platz für die Liste zu verlieren.

## Detailentwurf Einkaufswagen und Abschlussdialog (12.11.2026)

**Status: UI-Vorschlag, noch nicht visuell bestätigt.** Bereits vereinbartes Verhalten aus [GEMEINSAME-EINKAEUFE.md](GEMEINSAME-EINKAEUFE.md) und [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md) ist verbindlich.

### Eingeklappter Einkaufswagen

- Gekaufte und **serverseitig bestätigte** Artikel werden in einem kompakten eingeklappten Bereich **nach der offenen Liste** gesammelt; Standardzustand beim Aufruf der Einkaufsansicht: **zugeklappt**.
- Die geschlossene Kopfleiste zeigt das **überall identisch geformte Einkaufswagen-Vektor-Icon** der Startseite sowie **„Einkaufswagen · N Artikel“**. Keine Listenherkunft, kein Preis, keine unnötigen Statistikzahlen.
- Ein Tap auf die gesamte Kopfleiste klappt die gekauften Artikel auf bzw. zu; sie blockiert keine weiteren Zeilen.
- Aufgeklappt: gleicher ruhiger Zeilenstil wie in der offenen Einkaufsliste, Haken, Artikelname und Menge. **Ein Tap auf eine gekaufte Zeile öffnet diese wieder** und stellt sämtliche zugehörigen Herkunftsanteile konfliktbewusst her; Rückgängig-Icon als eindeutiger Hinweis. Keine zweite eigene Einkaufsliste, kein eigener Wagen pro Benutzer.
- Ein kompletter Artikel, der **nur lokal** während der zweisekündigen Undo-Frist markiert wurde, soll in der lokalen Zeile zunächst als vorläufig abgehakt erscheinen. **Nicht** vor Serverbestätigung in den dauerhaft gekauften Einkaufswagen verschieben oder auf dem anderen Gerät anzeigen.
- Die Zahl im Wagen zählt **sichtbare Produktgruppen**, nicht mehrere Herkunftsposten. `Allgemein 2 l + Lidl 1 l` wird als **ein** gekaufter Artikel gezählt.
- Wagen bleibt bei vielen Artikeln über eine einklappbare Sektion zugänglich; wenn ausgeklappt, sein Inhalt darf scrollen, die offene Liste soll nicht durch eine permanent große Wagen-Fläche verdrängt werden.
- Falls `N = 0`, den Wagen dezent als **„Einkaufswagen · 0“** anzeigen; bei fehlender Verbindung nur letzte bestätigte Daten und deutliche Offline-Kennzeichnung.

### Einkaufen abschließen

- Ein separater, eindeutiger grüner Aktionsbutton **„Einkauf abschließen“**, nicht automatisch bei letzter Abhakung auslösen. Der Button darf nicht versehentlich über nahe Zeilen-Taps aktiviert werden.
- Ein Tippen öffnet eine **kompakte Bestätigung** (z. B. Bottom Sheet); zeigt Geschäft, **X gekauft · Y noch offen**, und den ausdrücklichen Hinweis **„Offene Artikel bleiben auf ihren Listen“**. Keine technischen Begrifflichkeiten wie Tables, UUID oder Listenherkunft im normalen Dialog.
- Aktionen **„Weiter einkaufen“** und **„Einkauf abschließen“**; die zweite startet tatsächlich Abschluss/Archivierung. Vor der finalen Aktion muss die App den letzten serverseitig bestätigten Stand prüfen.
- Solange auf diesem oder einem anderen Gerät bestätigte Änderungen/Archivoperationen unterwegs sind, oder der aktuelle Zustand nicht sicher bestimmbar ist, **keinen scheinbar erfolgreichen Abschluss** melden. Bereits laufende serverseitige Schreibvorgänge ausschließlich im Single-Writer sequenziell und transaktional abschließen. Lokale 2-Sekunden-Aktionen auf fremden Geräten sind nicht sichtbar; wenn die Session unterdessen geschlossen wurde, müssen sie dort deutlich als **nicht übernommen** erscheinen.
- **Ein berechtigter Teilnehmer schließt für beide**; kein zusätzliches zweites OK. Der andere erhält beim nächsten Sync einen Hinweis „Einkauf von [Anzeigename/Kürzel] abgeschlossen“ und kann keine weiteren Käufe in die geschlossene Sitzung schreiben.
- Bei 0 gekauften Artikeln zunächst nicht einfach eine leere Historie erzeugen: Rückfrage bzw. nicht abschließen, solange keine bestätigten Käufe vorhanden sind; stattdessen „Zurück zur Liste“ anbieten. **Diese letzte UX-Regel ist noch zur Abstimmung offen** und darf keine bestehende fachliche Regel stillschweigend übersteuern.
- Bei technischem Fehler oder unvollständigem Archivierungsvorgang verständlichen Fehler-/Wiederaufnahmezustand zeigen; **keine doppelte Archivierung** oder heimliche Mengenänderung. Schreibjournal wie in [DATENMODELL.md](DATENMODELL.md).

### Visueller Stil

- Wagen-Kopfleiste: zarter **warmgelber/cremefarbener Hintergrund**, klarer braungrüner Text und das **unveränderte** Einkaufswagen-Icon der akzeptierten Listenübersicht. Rundung passend zu den Pastellkarten.
- Abschlussbutton: sattes Grün, weißer gut lesbarer Text; innerhalb der bestätigten Farbpalette.
- Abschlussdialog: weiße/offwhite Fläche, grüne Geschäftsüberschrift, zwei nüchterne Zählwerte, gut lesbarer Hinweis; die Bestätigung in Grün, das Zurück als ruhige Sekundäraktion.
- **Keine Herkunftsangabe** in offener Liste, im Wagen oder Abschlussdialog; Details auf ausdrücklichen Abruf.
- Kleine Smartphones: nicht ständig zwei große untere Flächen sichtbar halten, wenn dadurch offene Artikel verdrängt werden; die genaue vertikale Positionierung ist bei den Mockups zu validieren.

### Akzeptanztests

1. 2 l allgemein + 1 l Lidl als eine gemeinsame Milchposition gekauft → **ein** Wagen-Eintrag, intern zwei Quellanteile.
2. Beim vorläufigen 2-Sekunden-Haken keine fremde Sichtbarkeit und kein dauerhaftes Wagen-Archiv.
3. Wagen auf-/zuklappen, gekaufte Gruppe antippen → sämtliche Quellanteile wieder offen.
4. 4 gekauft + 3 offen → Dialog zeigt 4 / 3, offene Artikel bleiben nach Abschluss in Herkunftslisten.
5. B schließt ab, während A die Sitzung offen hat → bei A Abschlussnachricht, keine zweite Archivierung.
6. Offline/ungeklärter Schreibzustand → Abschluss nicht als erfolgreich darstellen.
7. Viele offene und viele gekaufte Zeilen → Wagen bleibt kompakt und zugänglich.

## Freigabe Einkaufswagen und Abschlussdialog (12.11.2026)

**Vom Projektinhaber bestätigt:** Das zuletzt vorgestellte Einkaufswagen-Konzept **und** der kompakte Abschlussdialog passen und bilden die verbindliche UI-Grundlage für Korbiva.

- **Einkaufswagen unter der offenen Liste**, standardmäßig eingeklappt; schmale Leiste mit dem etablierten, einheitlichen Einkaufswagen-Icon und Anzahl bestätigter gekaufter **Artikelgruppen**.
- Tippen auf die Leiste klappt die gekauften Artikel auf; Tippen auf eine gekaufte Gruppe stellt diese einschließlich aller separat gespeicherten Herkunftsanteile wieder offen.
- **„Einkauf abschließen“ direkt unter dem Einkaufswagen** als eigenständige, eindeutig erkennbare Aktion. Wagen und Button nicht als dauerhafte übergroße schwebende Leiste über den Einkaufsartikeln anordnen.
- **Kompakter Bestätigungsdialog** mit gekauften Artikeln, weiterhin offenen Artikeln und Hinweis, dass offene Artikel auf den Listen bleiben; „Weiter einkaufen“ bzw. „Abschließen“.
- **Ein gemeinsamer Abschluss für beide aktiven Benutzer**, kein zweites Bestätigen durch andere Person; parallele Aktionen und ggf. unvollständige Archivierung sicher behandeln, wie in den bestehenden fachlichen Dokumenten beschrieben.
- **Vorläufige UX-Regel:** Abschlussbutton erst aktiv, wenn mindestens ein serverseitig bestätigter Kauf existiert. Der Nutzer bestätigte das insgesamt vorgestellte Konzept; ein gesonderter Workflow für vollständig leere Einkäufe ist nicht erforderlich, solange kein Anwendungsfall entsteht.
- Das Farb- und Iconkonzept der bereits akzeptierten Ansichten wird beibehalten. Keine Listenherkunft in normalen Einkaufszeilen oder im Abschlussdialog.

**Nicht mit dieser UI-Freigabe bestätigt:** produktive SQLite-Worker-Implementierung, fachlich atomarer Einkaufsabschluss und bereits fertige Android-App. Die neue WebDAV-/SQLite-Architektur ist in [SYNC-API-V1.md](SYNC-API-V1.md) spezifiziert; ein isolierter Live-Pilot war erfolgreich.

**Nächster UI-Bereich:** „Verlauf“ mit Einkaufsarchiv, Einkaufsdetails und sicherer Wiederherstellung.

## Detailentwurf „Verlauf“ – Listenansicht und Archivdetails (12.11.2026)

**Status:** UI-Vorschlag zur Abstimmung, **noch nicht freigegeben**. Farbgestaltung und Interaktionsstil orientieren sich an den angenommenen Start-, Vorbereitungs- und Einkaufsansichten. Die eingefrorenen Teile der Startseite bleiben unverändert.

### Übersichtsseite

- Grüne Kopfzeile mit „Verlauf“ und kurzer Beschreibung, darunter ein **kompakter Geschäftsfilter** („Alle Geschäfte“ als Standard).
- Abgeschlossene Einkäufe **absteigend nach Abschlusszeit**, als einzelne kompakte abgerundete Karten: **Geschäft, Datum, Anzahl tatsächlich gekaufter sichtbarer Artikelgruppen**. Keine unübersichtlichen Produktlisten in der Übersicht.
- Links das kleine **sanft pastellfarbene Geschäftskürzel**, später optional durch das **einmalig in Nextcloud Files gespeicherte und auf diesem Gerät gecachte Geschäftslogo** ersetzt. Alle Geschäfte nutzen die gleiche Kartenform.
- Eine Zeile antippen öffnet **die Details des konkreten Einkaufsvorgangs**. Bei vielen Einträgen seitenweise laden statt komplette Historie ständig mit synchronisieren; Sortierung server-/lokalseitig konsistent halten.
- Kein Preisvergleich, keine Produktkategorien, keine zusätzliche Filialhierarchie.
- Untere Navigation im bekannten Design mit aktivem Tab „Verlauf“.

### Einkaufsdetails

- Kopf mit Geschäftsname oder später Logo, Datum, optional abschließendem Benutzer.
- Status „Einkauf abgeschlossen“ und darunter **sämtliche tatsächlich gekauften Produkte mit Mengen und ursprünglicher Einheit**.
- **Keine Herkunftshinweise im Normalzustand**; einzelne Eintragsdetails dürfen bei ausdrücklicher Nachfrage die Herkunft „Allgemein“ bzw. Geschäftsliste zeigen.
- Summierte Produktgruppen können als eine Zeile erscheinen, intern müssen Quelle, Mengenanteile und gebuchter Kauf **unverändert nachverfolgbar** bleiben.
- Langfristig Daten auch bei Gerätewechsel aus dem vom SQLite-Worker publizierten bestätigten Nextcloud-Snapshot lesen; keine lokale alleinige Archivspeicherung.

### Versehentlichen Abschluss wiederherstellen

- Im Detail eine nachrangige Aktion „Einkauf wiederherstellen“, **nicht** in jeder Verlaufszeile als prominent platzierter Schnellbutton.
- Vor tatsächlicher Ausführung eine klare Bestätigung mit Hinweis auf mögliche Zwischenänderungen. App prüft aktuelle, möglicherweise anderweitig bearbeitete Posten und den Zustand der geschlossenen Sitzung.
- **Keine stillen Überschreibungen, kein blindes Wiederaufrollen**: bei Kollisionen die konkrete Änderung verständlich zeigen und eine sichere Lösung verlangen, falls die technische Konfliktlogik sie nicht eindeutig bearbeiten kann.
- Wiederherstellung muss idempotent und protokolliert sein, ohne doppelte Auswirkung auf Vorschlags-/Kaufstatistiken. Abschluss und Restore sind atomare Fachoperationen im SQLite-Worker samt idempotentem Operationsjournal, nicht viele direkte Tabellenupdates vom Android-Client.
- Kein Permanently Delete der Artikelstammdaten über diese Aktion.
- **Entschieden:** „Einkauf wiederherstellen“ **öffnet dieselbe gemeinsame Einkaufssitzung erneut** (dieselbe `trip_uuid`), die zuvor gekauften Produkte erscheinen **weiterhin abgehakt im gemeinsamen Einkaufswagen**, die bei Abschluss nicht gekauften Produkte bleiben weiterhin offen. Die Aktion ist **keine pauschale Rückbuchung** der Käufe als offene Einträge. Im wieder geöffneten Einkauf können Artikel im Wagen einzeln zurückgesetzt, weitere Artikel gekauft und später erneut abgeschlossen werden. Die Historie darf dabei keine doppelt gezählten Käufe aus dem ersten Abschluss enthalten.

### Akzeptanzfälle

1. Drei Einkäufe von Lidl, dm, Rewe → chronologisch, Geschäftsfilter zeigt nur gewählte Kette.
2. Einzelnen Einkauf öffnen → alle tatsächlichen Käufe mit korrekter Menge und Einheit, ohne ungefragte Herkunftsangaben.
3. Logo fehlt oder Netzwerk nicht erreichbar → Geschäftskürzel statt leerer/beschädigter Grafik.
4. Einkauf versehentlich abgeschlossen, inzwischen Mengen geändert → Konflikt wird erkennbar, keine stillen Doppelbuchungen.
5. Neues Smartphone → gleiche Archivdaten nach Nextcloud-Anmeldung und Logo-Dateifreigabe.

**Offen zur visuellen Abnahme:** Kartenabstände, Detailkopf, Position des Geschäftsfilters und genaue Wiederherstellungsdarstellung.

## Freigabe „Verlauf“ (12.11.2026)

**Vom Projektinhaber bestätigt:** Die vorgestellte Verlaufsübersicht und die Einkaufsdetailansicht sind in der gezeigten Form **freigegeben**: grüne Kopfzeile, sanfte Geschäftskarten mit Geschäft/Datum/Artikelanzahl, Filter nach Geschäft, chronologische Liste (neueste zuerst), Detailanzeige der tatsächlich gekauften Artikel mit Mengen sowie nachrangige Aktion „Einkauf wiederherstellen“. Herkunft der Listen nur bei ausdrücklichem Detailaufruf. Spätere gespeicherte Geschäftslogos ersetzen die Kürzel im vorhandenen Iconfeld, ohne das Design sonst zu verändern.

**Wiederherstellung verbindlich:** Dieselbe gemeinsame Sitzung wird mit ihren bereits gekauften Artikeln im Einkaufswagen wieder geöffnet; kein pauschales Zurücklegen auf allgemeine/Geschäftslisten und keine doppelte Archivierung/Statistik. Bei Konflikten sichere Prüfung und Nutzerhinweis. Die technische Implementierung/Tests stehen weiterhin aus.

Die visuelle Freigabe gilt für die Verlaufsansicht; nicht automatisch für alle noch nicht abgestimmten Einstellungen oder technischen Details.

## Detailentwurf „Einstellungen“ und „Nextcloud verbinden“ (12.11.2026)

**Status:** Gestaltungsvorschlag zur Abstimmung, **nicht vom Nutzer freigegeben**. Bestehende **Authentifizierungsregeln sind bereits fachlich entschieden** und gelten unverändert: [AUTHENTIFIZIERUNG.md](AUTHENTIFIZIERUNG.md).

### Einstieg, Navigation und Design

- Einstellungen über das **Profil-/Kontosymbol in der Kopfzeile** der Listenübersicht, kein zusätzlicher dauerhafter unterer Tab.
- Bekanntes Korbiva-Design: grüne Kopfzeile mit „Einstellungen“, weiche Offwhite-/Mint-Hintergründe, ruhige abgerundete Karten, großzügige Touch-Ziele. **Keine Änderung** an den bereits eingefrorenen Elementen von Startseite, Vorbereitung, Einkauf, Einkaufswagen oder Verlauf.
- Die Einstellungen sind nach tatsächlichen Aufgaben gegliedert und nicht nach technischen Tabellenstrukturen; fortgeschrittene Diagnoseoptionen sind nachrangig.

### A. Einstellungsseite (verbundenes Smartphone)

1. **Konto:** Avatar/Kürzel und tatsächlicher Nextcloud-Anzeigename, darunter Serveradresse (ggf. gekürzt). „Angemeldet“ nur wenn der Serverzugriff bestätigt wurde; reine lokale Tokenpräsenz reicht nicht aus.
2. **Nextcloud & gemeinsame Daten:** Kleine Statuszeilen für Verbindung, **gemeinsame Nextcloud-WebDAV-Syncdaten** und – falls Logos aktiviert sind – **gemeinsamen Nextcloud-Files-Logoordner**. Pro Teilprüfung verständlicher Fehlerhinweis mit möglicher Aktion „Erneut prüfen“ oder „Freigabe prüfen“; nicht einfach leere Listen zeigen, wenn Rechte fehlen.
3. **Synchronisierung:** Letzte **erfolgreiche** Datenabfrage mit Zeit; Klartext „Automatisch nur bei geöffneter App“ und „Offline nur ansehen“. Bei aktiver Ansicht übliches 3–5-Sekunden-Polling (technische Optimierung/Last später prüfen). Keine Hintergrund-Synchronisierung versprechen.
4. **Geschäfte:** Nur ein **„Geschäfte verwalten“**-Einstieg, der zur bereits vorhandenen Verwaltung in der Listenübersicht bzw. zu den Geschäftseinstellungen führt. Website-Eingabe und **einmaliger Favicon-Import** als Unterfunktion je Geschäft; kein Duplikat der ganzen Geschäfte-UI in Einstellungen.
5. **Darstellung:** „System“, „Hell“, „Dunkel“ als einfache Auswahl. Persönliche Präferenz lokal pro Smartphone, ändert keine gemeinsamen Nextcloud-Daten; dieselbe semantische Farbpalette im jeweiligen Modus.
6. **Kontoaktionen:** „Verbindung erneut prüfen“, bei ungültigem Token „Erneut anmelden“, „Abmelden“ mit klarer Bestätigung. Abmelden nur **dieses Geräts** und dessen App-Token; serverseitige gemeinsamen Listen/Archivdaten **nicht löschen**, lokalen geschützten Token und persönlichen Cache aber entfernen. Bei Benutzerwechsel vorher lokalen Cache sicher leeren.
7. **Appinfo/Diagnose** nachrangig: Versionsnummer und knappe Support-Diagnose (ohne Zugangsdaten).

### B. Erstanmeldung / zweites Smartphone

1. **Willkommensbildschirm** mit Korbiva-Identität und kurzem Satz „Mit deiner Nextcloud verbinden“.
2. **HTTPS-Serveradresse manuell eingeben** (leeres Feld mit Beispiel-Platzhalter, z. B. `https://cloud.beispiel.de`; weder öffentliche noch private echte Adresse voreingestellt). Format prüfen und TLS-Zertifikat korrekt validieren; keine unsicheren Zertifikatsausnahmen.
3. Button **„Mit Nextcloud anmelden“** startet den offiziellen **Login Flow v2** im Standardbrowser. Dort führt Nextcloud den Login samt optionaler 2FA durch; die App selbst fragt **kein Benutzerpasswort** ab.
4. Nach autorisiertem Rückweg erhält die App ihr eigenes **gerätespezifisches App-Passwort**, speichert es Android-Keystore-geschützt und stellt in einem übersichtlichen Schritt den Datenzugriff fest.
5. **Gemeinsame Einkaufsdaten finden/auswählen**: App prüft für das angemeldete Nextcloud-Konto die freigegebenen Korbiva-WebDAV-Syncordner und bestätigten Snapshot. Sind mehrere passende Datensätze vorhanden, eine eindeutige Auswahl anbieten. Gibt es **keine gültigen Freigaben**, spezifisch auf fehlende WebDAV-Lese-/Uploadrechte oder nicht eingerichteten gemeinsamen Bereich hinweisen; **keine stillen leeren Beispiel-Datenbestände** oder neue private Datenbestände anlegen.
6. **Logoordner/Freigabe separat** prüfen, sofern bereits vorhanden. Fehlende Logos sollen die fachliche Nutzung der Listen nicht verhindern: Kürzel-Fallback und Hinweis, falls die einmalige Logosynchronisation nicht verfügbar ist. Keine öffentlichen Share-Links.
7. Nach bestandener Tabellenprüfung: **„Fertig – Listen öffnen“**; die **Listenübersicht** ist der Startbildschirm.
8. **Zweitgerät/Handywechsel:** dieselbe Nextcloud-Adresse eingeben, **mit eigenem Nextcloud-Konto** anmelden und auf den bereits freigegebenen **gemeinsamen Datenbestand** zugreifen; aktiven Stand, Verlauf und optional Logos automatisch nachladen. Kein Datenexport/import und **keine gemeinsame Kennwortweitergabe**. Bei Geräteverlust/wenn altes Handy ausgemustert wird, den alten App-Token über Nextcloud widerrufen.
9. Die **Freigabe/Verzeichnispfade** und deren Discovery auf der konkreten Nextcloud-Version müssen noch verifiziert werden; nicht von einer durch die öffentliche API garantierten vollautomatischen Erkennung ausgehen. Ein erst später einrichtbarer „Gemeinsamen Bereich verbinden“-Schritt ist dem Nutzer transparent zu zeigen, falls erforderlich; eine manuelle technische ID-Eingabe wird möglichst vermieden.

### C. Fehler- und Sicherungsfälle

- **Offline und gespeicherter Token:** Cache nur lesen; keine wiederholte Browseranmeldung und kein irreführendes „Verbindung okay“.
- **Token ungültig / 401:** gezielte Reautorisierung des betroffenen Geräts ohne Löschen des Nextcloud-Datenbestands; lokale geschützte Anmeldedaten erneuern.
- **Freigabe entzogen / 403:** nicht mit Passwortfehler verwechseln; persönliche lokal zwischengespeicherte, nicht mehr berechtigte Daten sicher entfernen.
- **Manuelle Abmeldung:** Bestätigung „Nur dieses Gerät abmelden; gemeinsame Einkäufe bleiben auf Nextcloud“. Lokale Tokens/Caches entfernen, wenn möglich Gerätetoken serverseitig widerrufen; eventuelles Fehlschlagen der Remote-Widerrufsaktion kenntlich machen.
- Keine Hintergrundarbeit bei geschlossener App, kein eigener Nextcloud-Serverdienst und keine separate Datenbank.
- **Sicherheitsprüfung/Tests** vor Implementierungsfreigabe: zwei reale Nextcloud-Konten, 2FA, zweites Gerät, geteilte WebDAV-Datei-/Ordner-IDs und differenzierte Schreib-/Leserechte, Browser-Rückweg, abgelaufener Token, Netzunterbrechung, Abmeldung.

### D. Vereinfachter Mobildesign-Entwurf

```text
<       EINSTELLUNGEN                   ...
        Konto und App verwalten

[ A ] Angemeldet als Beispielnutzer
      Nextcloud verbunden

NEXTCLOUD
[✓] Verbindung             [Prüfen]
[✓] Gemeinsame Listen
[✓] Logo-Ordner             (optional)
    Letzter Abgleich: 15:32 Uhr
    Nur bei geöffneter App

EINKAUFSLISTEN
[Geschäfte verwalten                    >]

DARSTELLUNG
[System]  [Hell]  [Dunkel]

KONTO
[Abmelden]
```

```text
Korbiva

Mit deiner Nextcloud verbinden
[ https://cloud.beispiel.de               ]  <- Platzhalter, nicht vorbelegt
[ Mit Nextcloud anmelden                   ]
    Anmeldung und 2FA im sicheren Browser

... nach Freigabe ...
[✓] Nextcloud-Konto verbunden
[✓] Gemeinsame Tabellen erreichbar
[ ? ] Gemeinsame Logos (optional)
[ Fertig – Listen öffnen                   ]
```

**Noch zur Freigabe:** Kartenreihenfolge, Beschriftungen und visuelle Abstände; insbesondere ob ein optionaler späterer „Gerät verbinden“-/QR-Komfortschritt nötig ist. QR darf **niemals Token oder Passwort** übertragen, höchstens die Serveradresse und eine nicht vertrauliche Zuordnung.

## Freigabe Einstellungen und Nextcloud-Anmeldung (12.11.2026)

**Vom Nutzer bestätigt:** Die zuletzt vorgestellten Einstellungen und der schlanke Nextcloud-Anmeldeablauf sind visuell und konzeptionell freigegeben.

- Einstellungen über das Profil-Icon, kein vierter Tab; grüne Kopfzeile, weiche Farben und klare Karten.
- Konto/Kürzel, Nextcloud-Verbindung, gemeinsamen WebDAV-Synczustand und optionaler gemeinsamer Logoordner; unterschiedliche Fehlerzustände verständlich anzeigen.
- Synchronisierung nur bei geöffneter App, offline nur lesen; letzter erfolgreicher Abgleich nachvollziehbar.
- Geschäft verwalten als Einstieg; Logo-Suche später je Geschäft mit Speicherung in gemeinsamen Nextcloud-Dateien.
- Darstellung lokal pro Smartphone: System, Hell, Dunkel.
- Abmelden betrifft nur dieses Gerät: lokale App-Tokens/Caches löschen und bei Möglichkeit gerätespezifischen Token serverseitig widerrufen; gemeinsame Einkaufsdaten bleiben.
- Erstanmeldung über manuell eingegebene HTTPS-Nextcloud-Adresse und offiziellen Login Flow v2 im Systembrowser, ggf. mit 2FA. Token gerätespezifisch sicher speichern, Tabellenfreigaben prüfen, dann Listenübersicht starten.
- Zweites oder neues Smartphone mit eigenem Nextcloud-Konto anmelden und denselben freigegebenen Datenbestand laden. Keine Übergabe gemeinsamer Passwörter oder Tokens.
- Visuelle Freigabe ist kein technischer Nachweis: automatische Datenbestandserkennung, Freigaben, Login-Rücksprung und der Logoordner sind noch real zu prüfen.

**Stand:** Die Hauptansichten Listenübersicht, Vorbereitung, Einkauf, Einkaufswagen und Abschluss, Verlauf/Wiederherstellung sowie Einstellungen/Anmeldung sind konzeptionell abgestimmt. Vor Produktivbetrieb müssen die Sync-API-v1-Implementierung, eindeutige Berechtigungen und der zentrale Worker geprüft werden.
