# AP14 – Bedienung und Komfort

Stand 18.11.2026, gemeinsamer PR #32. Die übernommenen Fehler und die übrigen
vereinbarten AP14-Funktionen sind im Code umgesetzt. Paketprüfung läuft noch;
keine Geräteabnahme, kein Merge, keine neue APK und keine Serverumstellung.
AP13 bleibt vollständig abgeschlossen.

## Übernommene Fehler

- Archiv-Restore verwendet den geladenen Archivsnapshot statt nur den aktuellen
  kleinen Bestand. Fehlender Trip zeigt einen schließbaren Hinweis. Bereits
  nach bestehenden Fachregeln nicht mehr wiederherstellbare Einkäufe haben eine
  deaktivierte Aktion mit Erklärung; der Worker prüft abschließend Revisionen.
- Navigation Verlauf/Details leert den geladenen Monat nicht. Ein geladener
  unveränderter Monat bleibt auch über Stop/Resume erhalten; abgebrochenes Laden
  wird beim Wiederverbinden erneut angestoßen. Sichtbare manuelle Wiederholung
  nach Ladefehlern, ohne erfundene Archivdetails.
- Mengen-OK/Hinzufügen schließen Tastatur und Fokus erst nach erfolgreicher
  lokaler Annahme, auch bei Produktanlage/Zusammenlegung. Geänderter neuer
  Eingabeentwurf wird nicht durch einen verspäteten Callback gelöscht.
  Hinzufügen wird bei geöffneter Tastatur in den sichtbaren Bereich gescrollt.
- Vollständige und teilweise Kaufvormerkungen erscheinen nach Ablauf der
  Undo-Frist lokal im Wagen mit Pending-Hinweis. Exakte Restmengen bleiben offen.
  Darstellung wird aus der dauerhaften Queue einschließlich Folgeaktionen
  berechnet; bestätigter Snapshot und immutable Auftragsbytes bleiben unverändert.
  Geänderte Quellrevisionen werden nicht lokal als gewonnen dargestellt.
- Vorschlagschips und Suchtreffer füllen nur die Eingabe. Erst erfolgreiches
  lokales Hinzufügen verbraucht den Vorschlag; kein stiller Auftrag beim Tippen.

## Weitere AP14-Funktionen

- Explizite metrische Vorbelegung ml/l und g/kg. Keine Anlage beim App-Start,
  keine Umbenennung oder automatische Vermischung benutzerdefinierter Einheiten.
  Neue metrische Produkte erhalten beide kompatiblen Vorbelegungseinheiten;
  bestehende Produkte können diese ausdrücklich ergänzen. Bestehende Pflicht-IDs,
  Mengen und historische Einheitensnapshots bleiben erhalten.
- Exakte Anzeige z.B. 500 ml + 1 l = 1.5 l und 250 g + 0.5 kg = 750 g; keine
  Rundung und keine Umrechnung zwischen Masse/Volumen oder unbekannter Menge.
- Optionale Geschäftslogos: explizite HTTPS-Faviconsuche, begrenzte Auswahl,
  Prüfung/Umwandlung in ein kleines PNG, dauerhafter revisionsgebundener Auftrag,
  Worker-Publikation vor Katalog/Receipts, verifizierter konto-/datasetgebundener
  Cache. Kürzelfallback bei Fehlern. Logo nur im bestehenden Iconfeld und in der
  Vorbereitungskopfzeile; keine neue Websiteabfrage bei normalen App-Starts.
  [Vertrag, Sicherheitsgrenzen und Betrieb](AP14-LOGOS-UND-EINHEITEN.md).

## Prüfnachweise und Grenzen

- Lokal bisher 160 JVM-Tests und Lint erfolgreich; App-/Testquellen einschließlich
  Native Room/Compose kompilieren. Die abschließenden Lifecycle-/Anzeigeänderungen
  sind ebenfalls mit sämtlichen Native-Testquellen kompiliert. Vollständige
  native Ausführung und Java11-Kontrolle bleiben dem Paketlauf vorbehalten.
- Worker 157 Tests erfolgreich, darunter fünf neue Logo-Fälle (Bildprüfung,
  Revision/Replay, Crash/Pub-Reihenfolge, idempotente Capability).
- Werkzeuge 333 Tests erfolgreich, acht optionale Auslassungen. Die drei lokalen
  AP13-Größengenerator-Tests auf dem separaten Testbranch gehören nicht zu PR32.
- Neue Pflichtsuiten: MetricUnitsTest, LogoWebTest, ShoppingPreviewTest,
  StoreLogosRoomTest und sieben ShoppingScreenAuditTest-Fälle.
- Native Testausführung lokal durch HTTP403 beim Robolectric-Runtime-Download
  blockiert. Eine gebündelte Paketprüfung über Actions ist am Paketende vorgesehen;
  keine APK dabei. Tatsächliche Java11.0.13-Regression und kompilierter
  Beta-/Stable-Modulausschluss bleiben Pflicht.
- Beta11 / Code1011 nur vorbereitet. Echte Faviconquellen, Gerätebedienung,
  Bild-/Katalogrechte unter beiden Konten sowie Datenkonflikte auf dem Server
  sind noch keine durch diese Codeprüfung bestandenen Geräte-/ACL-Fälle.

## Erster Runnerlauf und gezielte Nachbesserung

Androidlauf44307781000: 248 von250 Tests erfolgreich, zwei neue Bildtests
scheiterten im Legacy-Bitmapmodus. Diese Tests verwenden nun explizit native
Android-Grafik, statt die Produktionsprüfung aufzuweichen. Zusätzlich kontrolliert
die metrische Anzeige eine intern bereits zusammengeführte1500ml-Menge; lokal
geprüft mit Lint. Logo-Capability verändert keine relevante Lerngeneration;
157 Workerfälle erneut erfolgreich. Aktualisierte Paketprüfung noch offen.
