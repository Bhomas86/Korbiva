# Korbiva – interaktive HTML-Oberflächenreferenz

**Stand: 13.11.2026.** Diese Vorschau rekonstruiert die in `docs/UI-KONZEPT.md` abgestimmten Oberflächen. Es handelt sich **nicht** um unverändert wiederhergestellten Original-Chat-Code. Sie ist keine fertige Android-App und enthält keine Serveranbindung.

## Seiten

| Oberfläche | HTML | Bedienbare Demo |
| --- | --- | --- |
| Startseite | [index.html](index.html) | Grüner Kopfbereich, laufender Einkauf, gelbe Karte, Allgemeine Liste, sanfte Geschäftszeilen mit **separatem Einkaufswagen-Button**, Bottom Navigation |
| Vorbereitung | [vorbereiten.html](vorbereiten.html) | Name, optionale Menge/Einheit, Suchtreffer, 6 Vorschlagschips (3×2), Inline-Bearbeitung, Zeilen-Aktionen, Einkauf starten |
| Einkaufen, Wagen und Abschluss | [einkaufen.html](einkaufen.html) | Allgemein + Geschäft als gemeinsame Gruppenzeilen, 2-Sekunden-Undo, Sortierung, eingeklappter Einkaufswagen, Wiederöffnen, Teilmengen-Demo, Abschlussdialog |
| Verlauf | [verlauf.html](verlauf.html) | Geschäftsfilter, chronologische Karten |
| Einkaufsdetails | [einkaufsdetails.html](einkaufsdetails.html) | Kaufpositionen mit Mengen/Einheiten und Wiederherstellen **derselben** Sitzung |
| Einstellungen | [einstellungen.html](einstellungen.html) | Beispielkonto, Synchronisationsstatus, Geschäfte, Theme, Demo-Abmeldung |
| Nextcloud-Anmeldung | [anmelden.html](anmelden.html) | Manuelle HTTPS-Adresse, **simulierter** Login Flow v2; niemals echter Login |

Alle Seiten sind getrennt aufrufbar und verwenden dieselben lokalen Dateien [design.css](design.css) und [preview.js](preview.js). Ihre interaktive Navigation bleibt auf einer Browserseite und funktioniert mit Hash-Routen. Rein fiktive Änderungen werden nach Möglichkeit im browserlokalen `localStorage` gehalten; unter *Einstellungen → Beispieldaten zurücksetzen* lässt sich alles zurücksetzen. Es werden **keine HTTP-Anfragen**, keine echten Tokens und keine Nextcloud-Daten verwendet.

## Öffnen

Mit einem Browser `docs/ui-references/demo/index.html` öffnen. Falls der Browser lokale Datei-Skripte einschränkt, im Repository-Root den nur lokal erreichbaren Testserver verwenden:

```bash
python3 -m http.server 8765 --bind 127.0.0.1
```

Dann `http://127.0.0.1:8765/docs/ui-references/demo/index.html` öffnen. Für ein anderes Smartphone gegebenenfalls Dateien lokal kopieren. Keinen öffentlich erreichbaren Webserver für diese Demo aufsetzen.

## Beispiele zum Testen

1. Auf der Startseite den Namen eines Geschäfts antippen → **Vorbereitung**; getrenntes Warenkorb-Icon antippen → **Einkaufen**.
2. In der Vorbereitung einen Vorschlagschip wählen: **nur das Textfeld wird ausgefüllt**. Erst Enter/Häkchen speichert. Das Mengenfeld kann leer bleiben.
3. In der Einkaufsansicht ergibt **Milch 2 l (Allgemein) + 1 l (Lidl) = eine sichtbare Zeile mit 3 l**; Herkunft wird nicht in der normalen Zeile verraten.
4. Zeile abhaken; innerhalb von **2 Sekunden** erneut antippen → rückgängig, andernfalls erscheint der Artikel im gemeinsamen eingeklappten Wagen (hier **nur lokal simuliert**).
5. Warenkorb öffnen, Kauf zurücknehmen, mindestens einen Artikel kaufen, Abschlussdialog öffnen. Noch offene Artikel bleiben auf ihren Listen.
6. Verlauf öffnen und den abgeschlossenen Einkauf in den Details wiederherstellen; dieselbe Session wird reaktiviert, gekaufte Posten bleiben im Wagen.
7. In Einstellungen Darstellung Hell/Dunkel/System auswählen oder die Demo-Daten zurücksetzen.

## Verbindlichkeit für Codex

- **Originalreferenz der Startseite:** [korbiva-startseite-freigegeben.jpg](../korbiva-startseite-freigegeben.jpg). Sie ist für bereits eingefrorene Startseiten-Elemente maßgeblich; die CSS-Vorschau ist eine responsive **Annäherung**, keine pixelgenaue Kopie.
- Für Vorbereitung, Wagen/Abschluss, Verlauf/Details, Einstellungen und Anmeldung gilt die dokumentierte Freigabe in [UI-KONZEPT.md](../../UI-KONZEPT.md). Die ursprüngliche ausführbare Chat-Vorschau ist nicht wiederbeschafft. **Rekonstruktionsdetails** der HTML-Ansichten sind keine neue Produktfreigabe.
- Für **Einkaufen** sind einige präzise Positionierungsfragen in der UX-Dokumentation noch offen. Das HTML zeigt eine plausible Demo-Anordnung und darf nicht als verbindliche Pixelvorgabe behandelt werden.
- Kein Backend simulieren, das bereits funktionsfähig wäre: Die HTML-Demo führt kein WebDAV-`PUT`, keinen SQLite-Commit und keinen Nextcloud-Login durch. Die echte Android-App verwendet den [Sync-API-v1-Vertrag](../../SYNC-API-V1.md): unveränderliche WebDAV-Anträge, zentraler Single-Writer, bestätigtes Receipt und Snapshot.
- Die HTML-Demo darf **nicht als WebView** in die Android-App kopiert werden. In Kotlin/Jetpack Compose wiederverwendbare Komponenten implementieren, ViewModels/Room/SyncTransport getrennt halten.
- In der Vorschau vorhandene Beispielartikel, Mengen und Geschäftsbezeichnungen sind **keine** voreinzutragenden Produktionsdaten.

## Offline-Prüfung

```bash
node --check docs/ui-references/demo/preview.js
node docs/ui-references/demo/test-preview.cjs
```

Der Node-Test prüft ohne Internet wichtige HTML-Strukturen und Kerninteraktionen. Er ersetzt keine echten visuellen Android-/Browser-Screenshottests, insbesondere nicht auf kleinen Handys mit Tastatur und größerer Schrift.