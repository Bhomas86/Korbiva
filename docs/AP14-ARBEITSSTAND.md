# AP14 – Arbeitsstand

Begonnen am 18.11.2026 nach vollständiger Nutzerabnahme von AP13. AP13 bleibt
abgeschlossen; keine neue Servereinrichtung oder Rücksetzung.

## Übernommene Fehler – erste Umsetzung, noch nicht abgenommen

- Archiv-Restore: Dialog erhält den geladenen Archivsnapshot, statt nur im
  kleinen aktuellen Bestand nach dem alten Trip zu suchen. Fehlender Trip zeigt
  einen schließbaren Hinweis statt einer ungefangenen Ausnahme. Aktion wird
  anhand vorhandener neuerer Abschlüsse/gleichgeschäftlicher Sitzungen gesperrt;
  Worker bleibt maßgeblich für die endgültige Revision und Restore-Berechtigung.
- Wechsel Verlauf → Details löst kein erneutes Leeren/Nachladen allein wegen
  des Seitenwechsels aus. Archivgeneration und Monatswahl bleiben die Schlüssel.
- Mengenfeld-OK und Hinzufügen schließen die Tastatur nach erfolgreicher lokaler
  Annahme, auch bei Produktanlage und expliziter Zusammenlegung. Fehler lassen
  Eingabe und Tastatur stehen. Keine Serverbestätigung vorwegnehmen.
- Mengenfokus bei offener Tastatur fordert Scrollen zum Hinzufügen-Button an.
- Vollständige `trip.check_group`-Vormerkungen erscheinen nach der Undo-Frist
  lokal im Wagen mit Pending-Hinweis statt ausgegraut in der offenen Liste.
  Darstellung stammt aus der dauerhaften Queue einschließlich Folgeaktionen;
  bestätigter Snapshot, IDs und Bytes werden nicht verändert. Teilkäufe bleiben
  getrennt zu prüfen; bei Ablehnung erscheint die bestätigte offene Quelle wieder.

## Prüfung

Neue JVM-Prüfung für Restore-Verfügbarkeit (fehlend, verfügbar, drei neuere,
neuere Sitzung im selben Geschäft). Fachlogik lokal gegen vorhandene geprüfte
AP13-Kernklassen kompiliert und diese Fälle erfolgreich ausgeführt. Das ist kein
vollständiger Androidlauf.

Neue Native-Compose-Fälle: Archivdialog bei Trip außerhalb des aktuellen Stands
und lokaler Pending-Wagen vor Serverbestätigung. Noch nicht ausgeführt.
Nach erneutem Abhängigkeitsabruf: App-Code und alle Testquellen einschließlich
Native-Compose erfolgreich kompiliert. Fünf ShoppingCommands-JVM-Tests erfolgreich.
Native-Room-/Compose-Ausführung am Robolectric-Runtime-Download mit HTTP403
blockiert. Lint erfolgreich. Vollständige Paketprüfung und Gerätenachtest bleiben offen.
Keine APK, kein Actions-Lauf, keine Mergefreigabe durch diesen Arbeitsstand.

## Weitere Paketarbeit

- Die fünf übernommenen Fälle vollständig prüfen, einschließlich
  Archivgenerationwechsel, Abbruch/Neustart, Konflikt und Teilkaufdarstellung.
- Bestehende Vorschlagsbedienung gezielt prüfen; kein pauschaler Neuaufbau.
- Optionale Geschäftslogos und metrische Einheitenvorbelegungen/kompatible
  Umrechnung gemäß Projektplan und bestehenden Fachregeln bearbeiten.
- Prüfungen am Paketende bündeln; kein neuer PR pro Einzelbefund, keine
  wiederholten APK-/Actions-Läufe bei Zwischenständen.
