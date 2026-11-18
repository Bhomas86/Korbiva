# AP14 – gesammelte Gerätekorrekturen

Nutzerauftrag 18.11.2026 nach dem Beta11-Durchlauf: Fehler jetzt korrigieren,
zusätzlich Android-Zurück aus einer Liste zur Listenübersicht. Gedankenstufe
mittel. PR32 ist bereits gemergt. Frühere bestandene Gerätefälle und die
zurückgestellten Punkte bleiben im [Arbeitsstand](AP14-ARBEITSSTAND.md) erhalten.

## Änderungen

- Android-Zurück schließt den angezeigten Dialog beziehungsweise führt aus
  Vorbereitung/Einkauf/Verwaltung/Verlauf zur Übersicht; Details zurück zum Verlauf.
- Mengeneingabe bringt Hinzufügen nach der Tastaturanimation in den sichtbaren
  Scrollbereich, auch bei adjustResize ohne gemeldeten IME-Inset. Tastatur-OK
  schließt Fokus/Tastatur sofort; Fehler behalten die eingegebenen Werte.
- Unbenutzte Produkteinheiten lassen sich abwählen. Worker schützt weiterhin
  sämtliche verwendeten Einheiten aus Posten und vollständiger Kaufhistorie.
  Android erklärt sichtbare bereits verwendete Einheiten; bei nur archivierten
  Referenzen kann der Worker die Änderung weiterhin sicher ablehnen.
- Hinzufügen einer metrischen Produkteinheit ergänzt beide vorhandenen Partner
  g/kg oder ml/l, unabhängig von einer bisherigen Stück-Standardeinheit.
- Abschluss kann hinter eigenen Kaufvormerkungen dauerhaft gespeichert werden.
  Die Anzeige wechselt zur Übersicht und kennzeichnet den ausstehenden Abschluss.
  Interner Wunsch `trip.finish.request` geht niemals ins WebDAV: endgültige
  `trip.finish`-Bytes entstehen erst nach bestätigten Vorgängern, mit geprüfter
  gemeinsamer Triprevision, unveränderten offenen Quellen und aktuellen
  Kaufrevisionsguards. Doppelvormerkungen werden verhindert. Fremde Änderungen
  oder Ablehnung stoppen die Folge sichtbar als Konflikt. Kein Android-Dienst;
  Weiterverarbeitung nur bei geöffneter App und nach erneutem Öffnen.
- Logosuche liest begrenzten HTML-Anfang statt große Seiten vollständig zu
  verwerfen. Relative Iconadressen verwenden das endgültige HTTPS-Redirectziel;
  HTML-`&amp;` wird berücksichtigt. Begrenzter Decoder für PNG-in-ICO und
  unkomprimierte quadratische 24-/32-Bit-DIB-Icons; zusätzliche PNG-Fallbacks.
  `www.` wird als HTTPS ergänzt. DNS-/Redirect-/Bild-/Publikationsgrenzen bleiben.
  Abbrüche werden nicht als leere Trefferliste verschluckt.

Beta12/1012 wird vorbereitet; in diesem Paket keine installierbare APK bauen.
Workeränderung erfordert später koordiniert den aktualisierten v2-Testworker;
keine Wiederverwendung alter gebundener Aktivierungspläne.

## Prüfung und Grenzen

Lokale Workerprüfung: 158 Tests erfolgreich. JVM/Lint erfolgreich am
Zwischenstand; vollständige Native-Testquellen kompiliert. Native Ausführung
lokal durch HTTP403 beim Robolectric-Runtime-Download blockiert. Abschließende
gebündelte Paketprüfung und genaue Testzahlen werden nachgetragen.

Neue Regressionen betreffen Zurück-Navigation, Bestandsprodukt mit beiden
metrischen Familien/Abwählen, dauerhafte Abschlussfolge/Neustart und ICO/Redirects.
Einheitenhistorie wird zusätzlich im echten SQLite-Worker geprüft.

Das ist kein Gerätenachweis für die Samsung-Tastatur oder für Aldi/Lidl.
Erneut am Gerät prüfen: sichtbarer Hinzufügen-Button und Tastatur-OK, Abwahl und
beide Partner bei Bestandsprodukten, lokaler Abschluss samt Wiederaufnahme,
Zurück-Navigation. Anschließend Logosuche, Auswahl/Speichern, Zweitkonto,
Cache/Offline und Versionswechsel. Logo-Speichern bleibt bis dahin unbestätigt.

Einzelne Vorschläge per langem Druck/Wischen auszublenden bleibt eine separate
Komfortidee für später; Dauer und Wiederanzeige sind noch nicht entschieden.
