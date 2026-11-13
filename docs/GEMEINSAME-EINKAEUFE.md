# Korbiva – gemeinsame Einkaufssitzung und Anwesenheit

Stand: 13.11.2026. Status: **fachliche Festlegung**; der frühere technische Tables-/Sperrenentwurf unten ist historisch. Die gültige Umsetzung verwendet [SYNC-API-V1.md](SYNC-API-V1.md): `trip.start`, `presence.update` und `trip.finish` werden vom **zentralen SQLite-Worker** seriell und jeweils in fachlichen SQLite-Transaktionen verarbeitet. UI-/Vordergrund- und Restaurierungsregeln bleiben bestehen.

## 1. Grundregel

- **Zwei Nutzer können denselben Einkauf gleichzeitig bearbeiten.** Ein gemeinsamer Einkaufswagen, ein gemeinsamer Kaufstatus und **ein Abschluss** pro Einkauf.
- Für jede Geschäftskette wird **höchstens eine aktive Einkaufssitzung** geführt. Benutzer A und Benutzer B treten beim Öffnen des Einkaufsmodus automatisch **derselben** Sitzung bei. Eine zweite Sitzung darf trotz parallelem Öffnen nicht unbemerkt entstehen; vor Neuanlage Schreibkoordination und erneute Suche nach aktiver Sitzung.
- Im Einkaufsmodus erscheint wie festgelegt die **Vereinigung** der allgemeinen Liste mit der gewählten Geschäftsliste; identische kanonische Artikel werden zu **einer sichtbaren Zeile** zusammengefasst, interne Herkunft bleibt getrennt (siehe [ZUSAMMENGEFASSTE-ARTIKEL.md](ZUSAMMENGEFASSTE-ARTIKEL.md)).
- Die allgemeine Liste ist weiterhin ein gemeinsamer Datenbestand. Ein anderer gleichzeitiger Einkauf bei einer anderen Geschäftskette darf ihre Posten nicht doppelt kaufen; Schreibkoordination und aktuelle Zustandsprüfung bleiben global.

## 2. Teilnahme und Darstellung

- Oberhalb der Einkaufsliste, rechts neben dem Geschäftsnamen, **kompakte, kreisförmige Nutzerkürzel/Initialen** der aktuell in genau diesem Einkaufsmodus anwesenden Nutzer anzeigen (z. B. `A`, `B`). Keine große Mitgliederliste, keine Filialverwaltung und kein Live-Standort.
- Kürzel werden aus dem Nextcloud-Anzeigenamen abgeleitet oder können als **lokale/haushaltsbezogene Anzeigeeinstellung** angepasst werden; keine fest hinterlegten Namen, Initialen oder Konten im APK.
- **Anwesend** bedeutet: der Benutzer hat diese konkrete Einkaufsansicht auf einem **aktiven Smartphone im Vordergrund** geöffnet. Nur die App allgemein geöffnet, im Planungsmodus oder in einer anderen Geschäftsliste bedeutet **nicht anwesend**.
- Nach Verlassen des Einkaufsmodus möglichst sofort als abwesend melden; bei App-Hintergrund/Beenden keine Hintergrund-Synchronisierung starten. Plötzlicher Absturz oder Netzausfall wird durch zeitlichen Ablauf erkannt.
- Anzeige ist ein **annähernder Anwesenheitsstatus**, kein Beweis, dass die Person physisch im Laden ist, und **keine Schreibberechtigung**.

## 3. Anwesenheit (historisches Tables-Datenmodell; jetzt workerbasierte SQLite-Projektion)

**Aktuelle Umsetzung:** Anwesenheit ist ein eigener flüchtiger, serverzeitbasierter Zustand im Worker/SQLite-Modell; kurze `presence.update`-Events über die WebDAV-Inbox statt einer direkt von Android veränderten Tables-Zeile. Pro Gerät/Trip eine eindeutig adressierbare Teilnahme, niemals als Schreibsperre verwenden. Das nachfolgende historische Feldkonzept dient nur als fachliche Referenz.

Pro anwesendem Benutzer und Einkaufssitzung:
- `presence_uuid` – stabile UUID dieser Teilnahme, nicht bei jedem Heartbeat neu anlegen
- `trip_uuid` – zugehörige Sitzung in Tabelle `Einkäufe`
- `user_id` – Nextcloud-Benutzerkennung
- `display_initials` – Kürzel, ggf. aus separater Benutzer-/App-Einstellung abgeleitet
- `active` – boolescher gewünschter Status, beim Eintritt `true`, beim ordentlichen Verlassen `false`
- `last_seen_at` bzw. **bevorzugt** der serverseitige Tables-Metadatenzeitpunkt der letzten bestätigten Änderung, falls verfügbar und ausreichend verlässlich
- `updated_at` optional; nur für Diagnose, keine fachliche Bestätigung eines Kaufs

**Schreibverhalten/Last:** Unmittelbar beim Eintritt Status bestätigen; solange Einkaufsmodus im Vordergrund z. B. alle **15 Sekunden** einen sparsamen Heartbeat senden. Sichtbar anwesend nur wenn letzter Heartbeat noch frisch ist (z. B. **max. 45 Sekunden** alt); die Werte sind **Ausgangswerte und auf der konkreten Tables-API zu testen**. Die normale lesende Synchronisierung (alle 3–5 Sekunden) bleibt davon getrennt. Der Teilnehmerstatus ist im Zweifel vorübergehend ungenau, aber niemals Grundlage für Kaufberechtigungen.

Jeder Client schreibt nur **seinen eigenen** Anwesenheitsdatensatz, nicht fremde Einträge. Bei Ersatzgerät/mehreren Sessions desselben Kontos muss entweder **eine** aktive Geräteinstallation durch die App festgelegt oder eine pro Gerät/Sitzung unterscheidbare Teilnahme vorgesehen werden. Innerhalb eines Benutzerkontos gibt es keine vom Server garantierte Ein-Schreiber-Disziplin.

**Prüfbedarf:** Die Tables-API liefert Metadaten zur letzten Zeilenänderung; vor Implementierung prüfen, ob sie als serverbasierte Frischezeit taugen. Lokale Zeitstempel unterschiedlicher Handys können voneinander abweichen.

## 4. Sitzungsbeginn und Wiedereintritt

1. Nutzer wählt z. B. Lidl und öffnet „Einkaufen“.
2. Korbiva lädt die bestätigte aktive Sitzung aus dem Server-Snapshot; fehlt sie, sendet es `trip.start`. Der **Single-Writer** prüft atomar, ob bereits ein aktiver `trip_uuid` existiert, und übernimmt bzw. erzeugt die gemeinsame Sitzung ohne doppelten Trip.
3. Ein bereits anwesender Nutzer und ein neuer Nutzer teilen **denselben `trip_uuid`**.
4. Beim Wiedereintritt nach Verlassen oder App-Neustart wird eine **noch nicht abgeschlossene** gemeinsame Sitzung wieder aufgenommen. Kein automatisches Archivieren, nur weil beide die Ansicht geschlossen haben.
5. Die vom Einkauf beim ersten Öffnen festgelegte Gewohnheits-/Alphabet-Sortierung bleibt stabil. Individuelle Darstellungseinstellungen dürfen hiervon abweichen, aber es werden keine separaten Einkaufszustände erzeugt.

## 5. Gemeinsames Abarbeiten

- Beide Nutzer dürfen unabhängig voneinander Artikel (einschließlich zusammengefasster Herkunftsgruppen) abhaken, Teilmengen kaufen oder einen Kauf wieder öffnen.
- Das bekannte **2-Sekunden-Undo** gilt **nur lokal**, erst danach geht der bestätigte Kauf an Nextcloud und dann ins 3–5s-Polling anderer aktiver Geräte.
- Vor dem Schreiben stets aktuelle Einträge und Sitzungsstatus erneut laden; doppelte Käufe verhindern; gemeinsam eingeklappter Einkaufswagen.
- Die abhakende Person kann pro Ereignis erfasst werden (`checked_by` im gekauften Anteil bzw. Ereignis), ohne mehrere Archiv-Käufe zu erzeugen. Lernstatistik zählt Artikel/Kaufgruppe einmal.
- Anwesenheit und aktuelle Benutzerkürzel bleiben **Anzeigeinformationen**. Nur der SQLite-Worker schreibt, mit Revisionen und transaktionalen Fachoperationen; es wird **kein Client-Schreibschutz** verwendet.

## 6. Ein Nutzer schließt für beide ab

- **Jeder berechtigte Teilnehmer** darf „Einkauf abschließen“ auslösen. Keine Pflicht, dass der andere zuvor bestätigt: es handelt sich normalerweise um einen gemeinsamen Einkauf.
- Der Abschluss prüft nach Erwerb der gewählten Schreibkoordination **die aktuelle Sitzung und alle bestätigten Käufe**, führt das Operationsjournal/Archiv konsistent zu Ende und markiert die Sitzung als `closed`. Ein zweiter Abschluss mit derselben Sitzung darf nicht doppelt archivieren.
- Andere aktive Teilnehmer sehen beim nächsten Abgleich eine kurze Information, z. B. „Einkauf von A abgeschlossen“, und wechseln aus dem bearbeitbaren Einkauf. Kein separates „Fertig“ für Nutzer B.
- **Sonderfall: Der zweite Nutzer hat noch eine lokale 2s-Bestätigung offen.** Der Abschluss kann diese lokale Aktion nicht kennen. Nach Kenntnis des Abschlusses müssen ausstehende Aktionen **abgebrochen und als nicht gespeichert angezeigt** werden. Bereits gesendete Mutationen müssen vor bzw. während des Abschlusses eindeutig aufgelöst werden; nicht stillschweigend nach Abschluss nachtragen.
- Bei parallelem Abschluss oder Konflikt mit einem bestätigten Schreibvorgang: dieselbe Sperre, Journal und erneute Prüfung des Sitzungsstatus verwenden; keinen doppelten Einkauf erzeugen.
- **Offene Einkaufspositionen verbleiben** in Allgemein bzw. Geschäftsliste; ein zweites Handy kann sie beim nächsten Einkauf wieder sehen.

## 7. Technische Grenzen

- **Abgelöste historische Aussage:** Nextcloud Tables ist nicht mehr das Backend. Ein zentraler serverlokaler SQLite-Worker und WebDAV-Transport sind beschlossen.
- **Abgelöste historische Aussage:** Parallele native WebDAV-Sperren waren im Live-Test nicht exklusiv; die neue Architektur verwendet weder WebDAV LOCK noch Zwei-Flag-Sperren. Ein fachlicher Abschluss ist erst bei Worker-seitig atomarer SQLite-Operation bestätigt.
- `Teilnahmen` sind **nicht** die Schreibsperre. Ein veralteter Anwesenheitsstatus darf weder zu Datenverlust noch zu einer blockierten Sperre führen.
- Die Anforderung „**keine Hintergrundsynchronisierung bei geschlossener App**“ gilt auch für Heartbeats. Nach abgestürzter App verschwindet das Kürzel erst nach der Frist.
- Die gesamte fachliche Operation `trip.finish` muss vom einzigen Worker innerhalb einer SQLite-Transaktion atomar mit dem Operationsjournal und dem finalen Receipt abgeschlossen werden.

## 8. Testfälle für die spätere Implementierung

1. A und B öffnen gleichzeitig Lidl: genau ein `trip_uuid`, beide sehen denselben Einkaufswagen.
2. A im Lidl-Einkaufsmodus, B nur in allgemeiner Liste: nur A als anwesend.
3. B betritt Lidl, verlässt die Ansicht wieder: Kürzel erscheint bzw. verschwindet möglichst zeitnah.
4. B beendet die App abrupt: Kürzel verschwindet nach Ablauf des Heartbeat-Fensters, ohne Hintergrundjob.
5. Zwei Benutzer haken denselben Artikel an: höchstens ein bestätigter Gruppenkauf.
6. A schließt ab, B befindet sich noch im Einkaufsmodus: B sieht Abschlussinformation und kann nichts in die geschlossene Sitzung nachtragen.
7. A schließt während Bs lokaler 2s-Frist ab: unbestätigter Kauf wird erkennbar abgebrochen, nicht unbemerkt gekauft.
8. Zwei gleichzeitige Abschlussversuche: ein Abschluss, ein Archiv, keine Doppelstatistik.
9. A verlässt die Ansicht, Einkauf bleibt offen und B kann fortfahren; erneuter Eintritt greift dieselbe Sitzung auf.
10. Aktivitätsdaten mit leicht unterschiedlich eingestellten Handyuhren führen nicht zu falschen dauerhaften Präsenzanzeigen.
