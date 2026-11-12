# Korbiva – zusammengefasste Einkaufspositionen

**Stand:** 11.11.2026  
**Status:** Fachliche Festlegung: **eine sichtbare Position je identischem Artikel im Einkaufsmodus**, jedoch getrennte, unveränderte Listenherkunft in Nextcloud Tables. Die folgenden Details bilden die Standardregeln der ersten Version.

## 1. Geltungsbereich und Identität

- Nur im **Einkaufsmodus für die ausgewählte Geschäftskette** werden die **allgemeinen** und die **dieser Kette zugeordneten** offenen Einträge gemeinsam angezeigt.
- Einträge werden nach **derselben kanonischen `product_uuid`** gruppiert, nicht nach ähnlicher Schreibweise oder Suchalias. Vollmilch und Hafermilch bleiben getrennt; unterschiedliche benannte Produkte werden nicht automatisch zusammengelegt.
- Von jeder `product_uuid` erscheint **eine sichtbare Einkaufszeile**, ohne einen Hinweis auf die Listenherkunft. Die Zeile zeigt Artikelname und zusammengefasste Menge bzw. Mengenbestandteile. **Nur bei ausdrücklich geöffneten Artikeldetails** lassen sich die zugrunde liegenden Herkunftsposten ansehen. Die Quellposten bleiben als eigene Zeilen in `Einkaufsposten` mit eigener `entry_uuid`, `list_type`, `store_uuid`, Menge und Einheit.
- Diese Anzeige-Zusammenführung ist **keine Datenmigration oder Listenverschiebung**. In der Planungsansicht bleiben allgemeine und geschäftsspezifische Liste getrennt; beim aktiven Verschieben/Zusammenlegen zwischen Listen gilt weiterhin die dafür vereinbarte Nachfrage.
- Eine sortierte Einkaufsgruppe besitzt während der Einkaufssession eine stabile Gruppenzuordnung, z. B. `trip_uuid + product_uuid`, und bleibt nach Änderungen an derselben Stelle der Einkaufsliste. Keine Live-Umsortierung.

## 2. Menge und Einheiten in einer sichtbaren Zeile

| Quellen | Einkaufsansicht | Regel |
| --- | --- | --- |
| Allgemein 2 l + Lidl 1 l | **Milch – 3 l** | Identische Einheiten addieren |
| Allgemein 500 ml + Lidl 1 l | **Milch – 1,5 l** | Nur mit sicherem, hinterlegtem Umrechnungsfaktor umrechnen |
| Allgemein 2 Becher + Lidl 300 g | **Joghurt – 2 Becher + 300 g** | Keine ungesicherte Umrechnung Becher ↔ g |
| Allgemein 2 l + Lidl ohne Mengenangabe | **Milch – 2 l + Menge offen** | Unbestimmte Menge nicht als 1 zählen |
| Allgemein ohne Menge + Lidl ohne Menge | **Milch – Menge offen** | Eine sichtbare Gruppe ohne numerische Gesamtmenge |
| Allgemein 2 Stück + Lidl 1 Stück | **Brot – 3 Stück** | Gleicher kanonischer Artikel, kompatible Einheit |

- Einheitendarstellung orientiert sich an der üblichen Einheit des Artikels bzw. dem praktisch lesbareren Wert. Der Originalwert samt Originaleinheit bleibt pro Quellposten unverändert. **Dezimalarithmetik**, keine unkontrollierte Gleitkommarundung.
- Bei **nicht kompatiblen Einheiten** oder fehlender Menge bleibt es trotzdem **eine sichtbare Artikelzeile**, aber mit getrennten Mengenbestandteilen statt einer erfundenen Gesamtsumme.
- Bei Gruppen mit heterogenen Komponenten kann eine optionale kompakte Detailansicht die ursprünglichen Teilmengen zeigen; Standardansicht bleibt eine Zeile.

## 3. Normales Abhaken = gesamten sichtbaren Artikel gekauft

1. Tippen auf die **eine sichtbare Zeile** bedeutet: **alle zugehörigen offenen Quellposten** dieses Artikels sollen als gekauft markiert werden, einschließlich der Anteile ohne numerische Mengenangabe.
2. Der gesamte Eintrag bleibt **2 Sekunden nur auf diesem Smartphone** als vorläufig abgehakt sichtbar. Erneutes Tippen währenddessen macht den gesamten Vorgang rückgängig; **keine** Serveränderung.
3. Nach 2 Sekunden: Schreibkoordination abwarten (bevorzugt später zu testende Nextcloud-WebDAV-Dateisperre; alternativ Zwei-Flag-Verfahren), **neueste Quellposten und Mengen laden**, mit dem bei Tipp erfassten Snapshot vergleichen.
4. Sind Anzahl, Status oder Menge der Quellposten zwischenzeitlich verändert worden, **nicht blind** den neuen Stand kaufen: vorläufigen Haken abbrechen, aktualisieren und bei Bedarf einen klaren Hinweis zur erneuten Bestätigung anbieten.
5. Bei unverändertem Stand eine **logische Kaufoperation mit eindeutiger `operation_uuid`** für alle zugehörigen Quellposten ausführen. Mehrere zugrundeliegende Tables-Änderungen können bei Absturz teilweise durchgeführt werden; daher `Operationen`-Journal mit Status und überprüfbarer Wiederaufnahme verwenden. Erst nach bestätigter Konsistenz als abgeschlossen anzeigen.
6. Die Gruppe verlässt die offene Ansicht und erscheint **als eine Zeile im standardmäßig eingeklappten Einkaufswagen**. Auf dem anderen Smartphone erst nach bestätigter Speicherung, nie während der lokalen 2-Sekunden-Frist.
7. Falls ein anderer Client die Gruppe bereits gekauft hat: keine doppelte Position oder Menge archivieren. Aktualisieren und den bereits abgeschlossenen Zustand anzeigen.

**Achtung:** Clientseitige Sperrverfahren sind bislang **nicht mit zwei Konten getestet**. Sie ersetzen keine serverseitigen Mehrzeilentransaktionen. Bis zum erfolgreichen Test ist diese Schreiblogik als technische Vorgabe, nicht als nachgewiesene Garantie, zu behandeln.

## 4. Rückgängig

- **Innerhalb der 2 Sekunden:** Kompletten lokalen Gruppenkauf abbrechen; keine Tables-Mutation, kein Kaufevent, kein Lerneinfluss.
- **Nach bestätigter Synchronisierung, vor Einkaufsabschluss:** Eine **einzige** Aktion auf der Gruppenzeile im Einkaufswagen stellt **alle zu diesem Gruppenkauf gehörenden** Quellposten mit ihren ursprünglichen Mengen, Einheiten und Listenherkünften wieder offen. Unter Sperre revalidieren, idempotent protokollieren.
- **Nach dem Einkaufsabschluss:** Wiederherstellung über den bestehenden Workflow „Einkauf wiederherstellen“. Bei zwischenzeitlich bestehenden gleichen Artikeln/Änderungen Konflikte klären statt blind überschreiben oder doppelt zählen.

## 5. Teilmenge gekauft (seltene Zusatzaktion)

- Kein Mengeneditor beim normalen Abhaken. Über **Zusatzmenü → Teilmenge gekauft** kann die tatsächlich gekaufte Teilmenge eingegeben werden.
- Bei kompatiblen Einheiten und bezifferten Anteilen wird die Teilmenge standardmäßig **zuerst auf die geschäftsspezifische Liste**, danach auf die **allgemeine Liste** angerechnet. Dadurch wird bevorzugt der explizit für dieses Geschäft geplante Bedarf gedeckt. Dieses Herkunftszuordnungsprinzip ist eine fachliche Standardregel, die bei Bedarf in der Teilmengen-Detailansicht überschrieben werden kann.
- Beispiel Allgemein 2 l, Lidl 1 l, gekauft 2 l: Im Archiv entstehen **Lidl 1 l** und **Allgemein 1 l** als zwei Herkunftsanteile; **Allgemein 1 l** bleibt offen. Die Einkaufsansicht zeigt danach **Milch – 1 l** als noch offen.
- Bei gemischten **nicht umrechenbaren Einheiten** oder `Menge offen` kann keine eindeutige Teilmenge berechnet werden: im Zusatzdialog **konkreten Quellanteil und Einheit** wählen bzw. Menge erst festlegen; **keine automatische Verteilung** über unbestimmte Anteile.
- Eine Teilmengen-Aktion erzeugt ausschließlich bestätigte Kaufanteile, nicht vorzeitig eine Vollerledigung aller Quellposten. Die zwei Sekunden lokale Undo-Frist gelten auch hier; danach Journal/Sperrkoordination.
- Die Restmenge muss **nichtnegativ** bleiben; bei Teilkauf 0 oder mehr als der bekannte Gesamtbedarf nicht stillschweigend rechnen, sondern Eingabe korrigieren/klären.

## 6. Einkaufsabschluss und Archiv

- Eine **sichtbare Einkaufszeile** bildet **einen logisch gekauften Artikel pro Einkauf**. Für die Archivierung werden **je tatsächlich betroffenem Quellposten** Herkunftsanteile als eigene `Einkaufspositionen` mit `source_entry_uuid`, `source_list_type`, `source_store_uuid`, Originaleinheit und tatsächlich gekaufter Menge geführt.
- Alle Herkunftsanteile desselben gemeinsamen Haken-Vorgangs bekommen dieselbe `purchase_group_uuid` (neues Feld in `Einkaufspositionen`) und dieselbe **sichtbare Abhakreihenfolge**. So lässt sich der Gruppenkauf im Einkaufswagen zusammen anzeigen und gemeinsam rückgängig machen.
- Für Einkaufsstatistik/Lernlogik den **kanonischen Artikel je `trip_uuid` nur einmal** als gekauft zählen, auch wenn mehrere Herkunftsanteile archiviert sind. Mengen korrekt summieren, wenn kompatibel. Tatsächliche Reihenfolge je Produktgruppe einmal auswerten; Originalquelle bleibt für Archivierung nachvollziehbar.
- Offene Restposten in ihren **ursprünglichen Listen** belassen; archivierte Anteile nicht durch eine vermeintliche einzige Gesamtposition ersetzen.
- Wenn später der Einkauf wiederhergestellt wird, alle Herkunftsanteile prüfen; geänderte/neu erfasste Posten nicht überschreiben und Learning-/Kaufstatistik nicht doppelt zählen.
- Die Erstellung/Änderung mehrerer Tables-Zeilen erfolgt **nicht automatisch als DB-Transaktion**. Abschluss, Partialkauf und Restore benötigen ein überprüfbares Operationsjournal; offene Fehler als `needs_recovery` darstellen.

## 7. Parallelnutzung und laufender Einkauf

- Zwei aktive Android-Clients sehen denselben bestätigten Zustand; **3–5 Sekunden Polling nur im Vordergrund**.
- Bei einem lokalen, noch nicht gesendeten 2-Sekunden-Abhaken und einer konkurrierenden Änderung des zweiten Geräts wird **nicht** automatisch eine inzwischen geänderte zusätzliche Menge mitgekauft: nach Sperrerhalt mit Snapshot vergleichen, ggf. neu bestätigen.
- Gemeinsame Gruppe ist eine **temporäre Darstellung**. Ihre Mitgliedschaft wird aus den Quellposten beim Lesen berechnet; kein zusätzlicher permanenter Gruppendatensatz nötig.
- Ein Einkauf nutzt genau die aktuelle gewählte Geschäftskette; ein Artikel aus einer anderen Geschäftsliste ist nicht Teil dieser Anzeige.
- **Entschieden:** Für eine Geschäftskette gilt eine **gemeinsame aktive Einkaufssitzung**, an der beide Nutzer gleichzeitig teilnehmen. Ein Benutzer schließt für beide ab, der andere wird beim nächsten Abgleich informiert. Details: [GEMEINSAME-EINKAEUFE.md](GEMEINSAME-EINKAEUFE.md).

## 8. Testfälle vor produktivem Einsatz

1. Milch 2 l allgemein + 1 l Lidl = **3 l** in genau einer Zeile.
2. Unterschiedliche kompatible Einheiten, inkompatible Einheiten, teilweise und vollständig leere Mengen.
3. Gleiche Suchbegriffe bei **verschiedenen kanonischen Artikeln** bleiben separate Zeilen.
4. Normaler Haken kauft sämtliche Herkunftsanteile; vor 2 Sekunden Undo erzeugt keine Serverereignisse.
5. Nach 2 Sekunden wieder öffnen stellt sämtliche Ursprungszeilen wieder her.
6. Teilkauf 2 von 3 l verteilt zuerst auf Lidl (1 l), dann Allgemein (1 l); Allgemein 1 l bleibt offen.
7. App-Abbruch nach dem ersten von zwei Herkunfts-Updates: Journal ermöglicht vollständige Wiederaufnahme, nicht doppelte Käufe.
8. Zwei Handys ändern parallel Mengen bzw. eines hakt ab: Snapshot-Prüfung verhindert unbemerkte Vollerledigung geänderter Mengen.
9. Im Archiv zwei Herkunftsanteile, aber ein Produktkauf und eine Abhakposition für Lernstatistik.
10. Restore eines gemeinsamen Kaufs nach neuem Eintrag desselben Artikels: Konflikt statt Datenverlust.

**Anwendungsstatus:** Diese Regeln dokumentieren das gewünschte Verhalten; sie sind noch **nicht implementiert oder mit einer realen Tables-Installation getestet**.
