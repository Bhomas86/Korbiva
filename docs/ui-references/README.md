# Freigegebene visuelle Korbiva-Referenz

## Startseite (verbindliche visuelle Orientierung)

![Freigegebene Korbiva-Startseite](korbiva-startseite-freigegeben.jpg)

**Datei:** [korbiva-startseite-freigegeben.jpg](korbiva-startseite-freigegeben.jpg)

**Herkunft:** Komprimierte, proportional verkleinerte Kopie des zuvor in der Korbiva-UI-Abstimmung erstellten und weiterentwickelten Startseiten-Mockups. Keine neu erfundene Gestaltung. Dieses Bild ist für Codex die **bevorzugte Referenz der Startseite**; das ältere Mockup mit weißen Geschäftszeilen und Ladenfront-Icons ist **nicht** die letzte bevorzugte Variante.

### Was daran freigegeben wurde

- **Grüne Kopfzeile mit Korbiva-Branding**, dezentem Synchronisationsindikator, Profil-Icon und den dekorativen grünen Formen.
- **Warme gelbe Karte „Aktueller Einkauf“** mit laufender gemeinsamer Einkaufssitzung, Geschäft und auffälligem **„Fortsetzen“**-Button.
- **Mintfarbene „Allgemeine Liste“** mit Artikelanzahl und Navigationsaktion.
- **„Deine Geschäfte“**: einzelne sanft pastellfarbene Zeilen (z. B. grünes Lidl, apricotfarbenes Rewe, violettes dm), **Kürzel links**, Name/Artikelzahl, rechts eine **separat anklickbare Warenkorb-Aktion** mit gut erkennbarem Vektoricon. Die Geschäftszeile selbst öffnet die **Vorbereitung**, der Warenkorb direkt den **Einkaufsmodus**. Kein Ladenfront-Symbol als primäres Geschäftsicon.
- **„Geschäft hinzufügen“** als zurückhaltende grün/mintfarbene Aktion.
- **Untere Navigation**: Listen, Einkaufen, Verlauf, mit hervorgehobener aktiver Listenansicht.

**Unverändert:** Für sämtliche anderen Screens gelten die fachlichen und visuell abgestimmten Details in [UI-KONZEPT.md](../UI-KONZEPT.md), [AGENTS.md](../../AGENTS.md) und den Fachabläufen. Wenn keine originale Bilddatei für die jeweilige Seite vorhanden ist, keine exakte Pixelgleichheit behaupten; auf Basis der schriftlichen Freigaben weiterimplementieren und fehlende Referenz gezielt kennzeichnen.

### Umsetzungsregeln für Codex

1. Mockup ist eine **Design- und Hierarchiereferenz**, kein Screenshot einer schon laufenden Android-App. Beispielgeschäft, Initiale, Artikelzahlen und Status sind Platzhalter und dürfen **nicht** hardcodiert werden.
2. Native, skalierbare Jetpack-Compose-Layouts, inklusive Dark-/Light-/Systemmodus und barrierefreier Schriftgrößen; keine ganze Seite als statisches Hintergrundbild verwenden.
3. Farbklima, Abstände, Hierarchie und getrennte Warenkorb-Aktionen aus der Referenz übernehmen, aber Darstellung an Bildschirmbreiten, Touch-Ziele und Android-Systemleisten anpassen.
4. Bereits freigegebene andere Ansichten (Vorbereitung, Einkaufsmodus, kompakter Wagen, Abschlussdialog, Verlauf/Restore, Einstellungen) **nicht neu erfinden**, sondern anhand der konkreten Dokumentation umsetzen. Dort fehlende Originalbilder bei Bedarf nachreichen.
5. Die neue technische Zielarchitektur (WebDAV ↔ SQLite-Single-Writer) berührt **nicht** das freigegebene Oberflächenkonzept.

## Interaktive Referenz (rekonstruiert)

Zusätzlich zum **verbindlichen Originalbild der Startseite** liegen nun [sieben getrennte, bedienbare HTML-Ansichten](demo/README.md) im Unterordner [`demo/`](demo/index.html). Alle nutzen [`design.css`](demo/design.css) und [`preview.js`](demo/preview.js), funktionieren vollständig lokal und **führen keine Nextcloud-Anfragen aus**.

Die alten ausführbaren Chat-Vorschauen wurden **nicht** originalgetreu als Quelltext wiederbeschafft. Die HTML-Dateien sind nach `docs/UI-KONZEPT.md` und den bestätigten UX-Regeln rekonstruierte Beispiele. Codex kann sie zur visuellen/Interaktionsorientierung nutzen, aber **nicht** als neue unkontrollierte Festlegung oder als produktiven Backendcode ansehen. Für die Startseite bleibt das [Originalbild](korbiva-startseite-freigegeben.jpg) maßgeblich.

