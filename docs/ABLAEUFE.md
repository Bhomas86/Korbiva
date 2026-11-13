# Korbiva – vereinbarte Benutzerabläufe
Stand: 13.11.2026. Funktionsspezifikation; technische Backend-Zielrichtung: [SYNC-API-V1.md](SYNC-API-V1.md). Das UI-Verhalten bleibt freigegeben, eine Android-App ist noch nicht fertig.

## A. Ersteinrichtung
1. App ohne vordefinierte Serveradresse/Benutzer starten.
2. HTTPS-Nextcloud-Adresse eingeben.
3. Login Flow v2 im Browser, einschließlich vorhandener 2FA.
4. Sicheren App-Token speichern; freigegebene Einkaufsdaten laden.
5. Bei Smartphonewechsel dieselben Schritte, Verlauf und Stammdaten sind serverseitig.

## B. Schnell mehrere Artikel planen
1. Ziel-Liste wählen (Allgemein oder Geschäft); Auswahl bleibt für nächste Eingaben erhalten.
2. Artikel tippen, währenddessen Teilwort-/Fuzzy-Vorschläge sehen; Antippen füllt Textfeld, noch kein Speichern.
3. Optional Menge separat eingeben; Einheit stammt aus hinterlegten Einheiten bzw. bei neuer Artikelanlage Pflicht-Auswahl.
4. Enter/Häkchen fügt hinzu, Feld wird für nächsten Artikel vorbereitet.
5. Existiert der gleiche Artikel mit kompatibler Menge bereits in derselben Liste, addieren, Veränderung anzeigen, Rückgängig ermöglichen. Ohne Menge vorhandenen Eintrag anspringen.
6. Existiert der Artikel in einer anderen Liste, eine kurze Zusammenlegefrage anbieten; getrennt behalten möglich.
7. Tippfehler werden als Treffer **vorgeschlagen**, niemals als stilles Zusammenlegen oder stilles Umbenennen behandelt.

## C. Sechs intelligente Vorschläge
1. Kompakter Block (etwa 3x2 Chips) am Beginn der Planung, ohne Kategorien.
2. Antippen übernimmt Artikel mit ggf. vorgeschlagener letzter Menge und Einheit; vor Speichern änderbar, nicht duplizieren.
3. Mindestens ein Artikel übernommen: direkt mit weiterem geeigneten Kandidaten bis zu sechs auffüllen.
4. Bereits aktive Artikel sowie während dieser Planung übernommene nicht erneut anbieten.
5. Gesamten Block wegwischen = für diese Planung ausblenden; bei Bedarf wieder aufklappen. Nächste Planung startet wieder mit Vorschlägen.
6. Ranking: passend zur aktuellen Eingabe, zur Liste/Geschäft, zur Saison und zur häufigen/zuletzt gesehenen Nutzung sowie zur **gewohnten Eingabereihenfolge**. Lernmuster erst mit ausreichender Datenbasis (ca. 10 Planungen) gewichten.

## D. Liste organisieren
- Standard: Artikel samt Menge/Einheit Allgemein ↔ Laden verschieben.
- Zusatzaktionen: Kopieren oder Teilmenge aufteilen.
- Bei Artikel bereits im Ziel: kurze Frage „zusammenlegen oder getrennt behalten?“ und gegebenenfalls Ziel bestätigen.
- Linkswisch in der Planung entfernt nur aktiven Posten mit Rückgängig, nicht Artikelstamm.
- Keine Filialverwaltung.

## E. Einkauf im Geschäft
1. Geschäft wählen (z. B. Lidl). Bereits aktive gemeinsame Einkaufssitzung wiederverwenden, ansonsten eine für dieses Geschäft beginnen. Zweites Handy tritt beim Öffnen automatisch derselben Sitzung bei. Aktive Nutzer erscheinen oben als Kürzel (nur bei dieser Einkaufsansicht im Vordergrund). Siehe [GEMEINSAME-EINKAEUFE.md](GEMEINSAME-EINKAEUFE.md).
2. **Eine** sichtbare Liste mit Lidl-spezifischen und allgemeinen offenen Artikeln; **gleiche `product_uuid` nur einmal pro sichtbarer Einkaufszeile**. Addierbare Mengen summieren, andere Mengenbestandteile klar nebeneinander darstellen; Herkunft bleibt intern. [Detailablauf](ZUSAMMENGEFASSTE-ARTIKEL.md).
3. Sortierung Alphabetisch oder Gewohnheit auswählen. Startreihenfolge stabil halten.
4. Tap markiert **sämtliche Herkunftsanteile einer zusammengefassten Artikelzeile** und zeigt sie erledigt **lokal 2 Sekunden**; erneuter Tap in dieser Zeit macht den Gruppenvorgang rückgängig.
5. Nach 2 Sekunden persistieren und an Zweitgerät synchronisieren; Artikel verlässt offene Liste und erscheint nur im eingeklappten Einkaufswagen.
6. Wagen aufklappen und Tap auf erledigte Gruppe = **alle darunterliegenden Herkunftsanteile** rückgängig. Diese `trip.undo_group`-Operation wird vom SQLite-Worker atomar verarbeitet und erst mit Receipt + Snapshot bestätigt.
7. Selten: „Teilmenge gekauft“, tatsächliche Menge erfassen; Rest bleibt offen.
8. Andere Geräte sehen nur bestätigte Abhakergebnisse, keine vorläufigen 2-Sekunden-Zustände.
9. Abhakfolge je **Geschäftskette** aufzeichnen. Nur bestätigte Einkäufe lernen, nicht Zwischenfehler. Während Einkauf keine dynamische Positionssprünge.

## F. Einkauf abschließen
1. „Einkauf abschließen“ nur im Einkaufsmodus eines konkreten Geschäfts. **Eine der beiden Personen schließt den gemeinsamen Einkauf für beide ab.** Das andere aktive Handy sieht beim nächsten Abgleich einen Hinweis mit der abschließenden Person. Es kann dieselbe Sitzung nicht erneut abschließen.
2. Tatsächlich gekaufte Artikel einschließlich ursprünglicher Listenherkunft und Mengen-/Einheitssnapshot ins datierte Archiv übernehmen.
3. Nicht gekaufte Posten bleiben auf Allgemein oder ihrer Geschäftsliste; Merkliste bleibt.
4. Archiv lässt Details und „Einkauf wiederherstellen“ zu.
5. **Festgelegt: „Einkauf wiederherstellen“ reaktiviert dieselbe gemeinsame Einkaufssitzung (`trip_uuid`)** mit den zuvor gekauften Artikeln weiterhin **abgehakt im gemeinsamen Einkaufswagen**. Die beim ursprünglichen Abschluss offenen Artikel bleiben auf ihren Listen offen; Kaufpositionen werden nicht pauschal zurück auf offene Posten gesetzt. Nach Reaktivierung können gekaufte Artikel einzeln wieder geöffnet, weitere Käufe hinzugefügt und der Einkauf erneut abgeschlossen werden. Die Wiederherstellung ist rückverfolgbar, idempotent, darf aktuelle Änderungen nicht still überschreiben und darf Kauf-/Lernstatistiken nicht doppelt zählen.

## G. Zusammenwirken der beiden Nutzer – kritisch zu testen
- Zwei Nutzer fügen gleichzeitig denselben Artikel/dieselbe Menge in eine Liste ein.
- Nutzer A erhöht Menge, Nutzer B hakt denselben Posten ab.
- Zwei Nutzer haken gleichzeitig denselben Posten ab.
- Nutzer A macht Abhaken innerhalb der 2 Sekunden rückgängig, Nutzer B sieht kein Ereignis.
- Nutzer A archiviert Einkauf, während Nutzer B noch etwas bearbeitet.
- Netzwerk fällt während Speichern/Archivieren aus; unbekannte Ergebnislage, erneuter Versuch darf nichts doppelt erzeugen.
- Token läuft ab / Nextcloud nicht erreichbar / Freigabe entzogen: deutliche Fehlermeldung statt Datenverlust.

## H. Noch nicht entschieden
- Exakte UX der 2-Sekunden- und Rückgängig-Aktion, Gesten und Darstellung (Design folgt).
- **Entschieden:** Identische Artikel aus Allgemein und Geschäft werden im Einkaufsmodus **visuell als eine Position mit addierbarer Menge** zusammengefasst. Intern bleiben sämtliche Herkunftsanteile getrennt; vollständige Regeln in [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md).
- **Entschieden:** Beide Nutzer können dieselbe aktive Einkaufssitzung einer Geschäftskette gleichzeitig bearbeiten, werden bei aktiver Einkaufsansicht durch Kürzel angezeigt und eine Person kann für beide abschließen. [Detailablauf](GEMEINSAME-EINKAEUFE.md).
- Technische Umsetzung der fachlichen Konfliktstrategie über serverseitige SQLite-Transaktionen, Objekt-Revisionen und Receipts nach [SYNC-API-V1.md](SYNC-API-V1.md). Ein eigener **kleiner Worker** ist entschieden, keine Nextcloud-Server-App.
- Technische Validierung der [Sync-API v1](SYNC-API-V1.md): WebDAV-Inbox/Snapshot/Receipts, 3–5 Sekunden nur bei aktiver App, keine Synchronisierung bei geschlossener App, offline nur lesbar; konkrete Integration noch zu testen.
- Detailregeln für Einheitenumrechnung und Nachfragen.
- Archiv-Restore bei parallelen Änderungen und Lernstatistik bei Undo.
- Optional später Offline-Queue, Widgets, Preis-/Barcodefunktionen.
