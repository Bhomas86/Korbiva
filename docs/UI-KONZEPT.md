# Korbiva – Android-Oberflächenkonzept (Entwurf)

**Stand:** 11.11.2026  
**Status:** Erster UX-Entwurf zur gemeinsamen Abstimmung, **nicht** als endgültiges Layout beschlossen. **Entschieden: Die Listenübersicht ist vorerst der Startbildschirm.** Keine Android-Implementierung und kein neues Backend.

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
- Darunter **kompakter Vorschlagsblock 3×2 Artikelchips** (bis zu 6), nach Nutzung auffüllen, keine bereits vorhandenen Artikel. **Wichtig: Anders als ein Suchtreffer fügt ein Tipp auf einen Artikelchip aus diesem proaktiven Block den Artikel direkt hinzu**, mit der zuletzt üblichen Menge/Einheit als nachvollziehbarem Vorschlag; ohne Mengenhistorie keine implizite 1. Kurze Undo-Möglichkeit. Ganze Vorschlagsfläche wegwischen, um sie nur für diese Planungsrunde auszublenden; wieder aufrufbar.
- Hauptbereich: offene Artikel der gewählten Liste; Name, optional Menge/Einheit **direkt in der Zeile bearbeitbar**. Für Mengenkorrekturen kein separater Bearbeitungsbildschirm.
- Swipe auf **einzelne Listenzeile** entfernt den aktiven Posten mit kurzem Undo; unterscheidet sich von Swipe über gesamten Vorschlagsblock.
- Weitere Aktionen am Eintrag (Kontextmenü): in andere Liste **verschieben**; selten kopieren/aufteilen. Bei Doppelanlage innerhalb derselben Liste kompatible Mengen automatisch addieren und Undo anbieten; zwischen Listen vorherige Zusammenlegefrage berücksichtigen.
- Ein gut erreichbarer Übergang `Einkaufen` möglich, wenn eine Geschäftsliste aktiv ist; bei `Allgemein` zunächst Geschäft wählen. Dies **ersetzt nicht** die Bottom Navigation.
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

**Unterscheidung:** Treffer der **Suche** füllen beim Tippen nur das Artikelfeld und werden erst nach Enter/Häkchen gespeichert. Chips im **separaten proaktiven Sechser-Vorschlagsblock** fügen den Artikel dagegen per Tipp sofort zur ausgewählten Liste hinzu und ermöglichen kurzes Rückgängig. Ein Artikel wird dadurch natürlich nicht als gekauft markiert.

### Bildschirm 3 – Einkaufen (gemeinsame Sitzung)

- Kopf: gewählte **Geschäftskette** (keine Filiale), **Nutzerkürzel** der genau hier im Vordergrund anwesenden Teilnehmer (etwa runde „A“ und „B“-Avatare).
- Etwas darunter kompakter Schalter `Gewohnheit | Alphabetisch`; gewünschte Ordnung beim Eintritt festlegen und **während der Sitzung nicht dynamisch umsortieren**. Anderer Teilnehmer darf eigene Anzeigepräferenz haben, alle teilen denselben Kaufstatus.
- Eine einzige sichtbare **Einkaufsliste** aus Geschäftsliste und Allgemein. Identische `product_uuid` als **eine Zeile**, addierbare Mengen zusammenrechnen; Herkunft weiterhin getrennt. Bei inkompatiblen Einheiten statt falscher Summe klaren zusammengesetzten Mengentext anzeigen.
- **Großflächiger Tap auf die Zeile** = gesamter Artikel gekauft. **2 Sekunden** lokal abgehakt, erneuter Tap oder Undo hebt auf. Erst danach prüfen/gesichert an Tables übertragen; zweites Gerät sieht bestätigten Status nach Sync.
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
