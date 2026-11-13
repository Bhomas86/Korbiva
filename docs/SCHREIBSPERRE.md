# Korbiva – historische kooperative Schreibsperre über Nextcloud Tables

**ARCHIV / ABGELÖST (13.11.2026):** Dies ist nur noch die Dokumentation eines verworfenen Koordinationsansatzes. **Codex darf weder die Zwei-Flag-Sperre noch den WebDAV-LOCK als Korbiva-Schreibprotokoll implementieren.** Der Live-Parallellocktest ergab **zwei HTTP-200-Sperren** und danach **UNLOCK HTTP 500** für eine Sperre. Verbindlich ist [SYNC-API-V1.md](SYNC-API-V1.md): separate WebDAV-Inbox-Dateien → zentraler SQLite-Single-Writer → bestätigte Snapshots/Receipts.

---


Stand: 11.11.2026  
**Entscheidung des Projektinhabers:** Nextcloud Tables bleibt die Datenspeicherung. Zunächst **kein eigenes Nextcloud-Backend**.  
**Status des hier beschriebenen Verfahrens:** technischer Entwurf zur Validierung; **keine nachgewiesene vollständige Transaktionssicherheit**.

## Grundidee

In **einer Steuerungstabelle** existiert eine feste Zeile mit **zwei voneinander unabhängigen Zahlenspalten**, z. B. `lock_user_a`, `lock_user_b`; Anfangswert jeweils `0`. Die tatsächliche Zuordnung zu den beiden Nextcloud-Konten wird bei Einrichtung festgelegt, **nicht** mit persönlichen Kennungen im Quellcode hinterlegt.

| A | B | Bedeutung |
| --- | --- | --- |
| 0 | 0 | Kein Schreibversuch aktiv |
| 1 | 0 | A kann nach bestätigter Prüfung schreiben |
| 0 | 1 | B kann nach bestätigter Prüfung schreiben |
| 1 | 1 | Kollision: keiner darf in den geschützten Bereich starten; Anforderung(en) zurücknehmen und erneut versuchen |

Diese Felder sind **Protokoll-Flags, keine Nextcloud-ACL-Schreibberechtigungen**. Beide Benutzer besitzen für die benötigten Tables-Daten Schreibrechte; nur vertrauenswürdige Korbiva-Clients halten sich an die Sperre. Ein alternativer Client/Tabelleneditor kann die Daten trotzdem verändern. Ggf. unnötige Web-Bearbeitung organisatorisch vermeiden.

**Geltungsbereich:** zentrale Sperre für die *gesamten* Korbiva-Schreiboperationen (Artikelstamm, Einkaufslisten, Kaufstatus, Archiv, Restore, Statistik-/Ereignisspeicherung), nicht pro einzelnem Artikel. Nur **ein** Gerät schreibt zur gleichen Zeit. Auch interne Schreibaufträge desselben Geräts werden sequenziell ausgeführt.

## Vorgeschlagene Schrittfolge je Schreibaktion

1. **Verbindung prüfen** (bei nicht erreichbarer Nextcloud nur Lesen der letzten Daten, keine neue Schreibaktion).
2. **Aktuelle Sperrzeile frisch laden.** Ist das Flag des anderen Benutzers `1`, ohne eigenes Setzen auf Freigabe warten/kurz verzögert erneut prüfen. Ist das eigene Flag noch `1`, zuerst den Status eines möglicherweise unvollständigen früheren Schreibvorgangs aufklären.
3. **Nur die eigene Spalte auf `1` setzen** über `PUT /apps/tables/api/1/rows/{rowId}` (die wirkliche Route ist abhängig vom Nextcloud-Basispfad/Rewrite). Nur diesen Zellwert übergeben, niemals eine veraltete Kopie **beider** Flags. HTTP-Antwort erfolgreich abschließen lassen.
4. **Unmittelbar danach eine neue GET-Abfrage** der Sperrzeile; **nicht** auf die normale 3–5-Sekunden-Listen-Synchronisierung warten, **nicht** den UI-Cache verwenden.
5. Schreiben **nur dann** erlauben, wenn **eigenes Flag = 1 UND anderes Flag = 0**, und beide Werte aus einem aktuellen, bestätigten Datensatz stammen.
6. Sind **beide = 1**: **keine Geschäftsdaten schreiben**. Das eigene Flag auf `0` setzen, Erfolg bestätigen, mit zufälligem kurzem Jitter (z. B. 100–500 ms, bei erneuten Kollisionen verlängern) neu versuchen. Nicht beide Handys unendlich synchron gleichzeitig wiederholen lassen.
7. Bei bestätigter Sperre **unmittelbar vor der Änderung aktuelle Geschäftsdaten laden**. Delta-Operationen (z. B. +1 Liter) auf neuesten Mengenstand anwenden, Dublettenprüfung durchführen. **Nur** die für diese Operation notwendigen Spalten ändern.
8. Geschützte Änderung senden; Serverbestätigung abwarten und das Ergebnis überprüfen. Nach eindeutigem Abschluss **eigenes Flag auf `0`** zurücksetzen, Freigabe bestätigen. Erst dann den nächsten lokalen Schreibauftrag abarbeiten.
9. **Timeout oder unklarer Schreibstatus:** Keine neue konkurrierende Aktion starten und die Sperre **nicht blind** freigeben. Ermittlung anhand einer stabilen `operationId` und ggf. gespeicherten Journal-/Statuszeile, ob die Änderung bereits angekommen ist. Danach gezielt vervollständigen oder Konflikt/Fehler anzeigen.

### Gleichzeitig eintreffende Schreibversuche

Bei vollständig geordneten, aktuellen Reads/Writes können beide Nutzer zwar gleichzeitig ihren Wunsch durch `1` anzeigen, aber **nicht beide erfolgreich eine Bestätigung (eigene 1 / fremde 0) erhalten**. Die Anwendung **muss** Kollisionen behandeln und jedes HTTP-Ergebnis abwarten. Eine stärkere Garantie über Netz- und Prozessfehler hinweg ist damit **nicht automatisch bewiesen**.

## Wichtige Grenzen

- **Keine serverseitig erzwungene Transaktion:** Das Flag wird vom Android-Client gelesen und gesetzt, die Tables-API prüft es nicht bei jedem Geschäftsdaten-Update. Die Methode ist kooperative gegenseitige Ausschließung, **keine echte DB-Sperre**.
- **Frische Leseergebnisse erforderlich:** Die App muss verifizieren, dass jeder GET den zuletzt bestätigten Schreibstand reflektiert (keine veralteten Antworten, Caches, überlappenden Requests). Die Tables-API dokumentiert hierfür keine explizite Lock-/Linearizability-Garantie. Tests auf exakt der eingesetzten Installation sind erforderlich.
- **Crash bei Flag = 1:** Nach App-Absturz, Geräteverlust oder Netzabbruch kann die Sperre hängen bleiben. Ein einfacher automatischer Timeout mit Zurücksetzen auf 0 ist **nicht sicher**: Ein alter Client könnte verspätet weiterschreiben. Ohne serverseitiges Fencing/atomaren Lease gibt es keinen garantiert ausfallsicheren automatischen Lock-Reset. Für v1 zunächst einen **gezielten Wiederherstellungsdialog/Administrationsweg**, der offene Vorgänge prüft und erst danach das Flag zurücksetzt. Keine automatische Freigabe ohne Validierung.
- **Mehrere Geräte mit demselben Benutzerkonto:** Die beiden Spalten unterscheiden nur die zwei **Konten**. Zwei parallele Installationen desselben Kontos wären mit diesen Flags **nicht** gegenseitig geschützt. Für v1 auf eine aktive Installation je Konto begrenzen bzw. später pro Gerät/Sitzung erweitern.
- **App geschlossen:** Kein Hintergrundpolling. Vor dem regulären Verlassen möglichst laufende Schreibaktion korrekt abschließen; bei abruptem Beenden sind die Crash-/Recovery-Regeln maßgeblich.
- **Archivierung und Wiederherstellung:** Mehrere Table-Row-Updates bilden **keine atomare DB-Transaktion**, selbst wenn ein Gerät die Sperre besitzt. Ein Abbruch kann einen halbfertigen Abschluss erzeugen. Deshalb **Operationsjournal** mit eindeutiger `operationId`, expliziten Zuständen (`pending`, `applying`, `done`/ `needs-recovery`) und idempotentem **Reconcile/Resume** entwerfen. Bei Create-Timeout durch ID-Suche/deterministische Dublettenbehandlung sicherstellen, dass dieselbe Operation nicht doppelt zählt.
- **Nebenläufige absolute Änderungen:** Unter funktionierender Sperre neue Serverdaten prüfen; falls während lokaler Bearbeitung (vor Sperre) jemand den Wert geändert hat, eine Konfliktentscheidung anzeigen statt alten Wert als neuen zu überschreiben.
- **Nicht als Sicherheitssystem verstehen:** Die Nextcloud-Nutzerrechte bleiben die eigentliche Authentifizierung/Autorisierung.

## Tests, die vor Freigabe bestehen müssen

1. Zwei getrennte Nextcloud-Testkonten, beide mit eigener Flags-Spalte, exakt gleiche Tables-Version wie Produktivserver.
2. Hunderte parallele `+1`-Änderungen auf denselben Eintrag; das Ergebnis muss die Summe aller **bestätigten** Anfragen widerspiegeln.
3. Simultaner Start bei `A=0, B=0`, inklusive `A=1, B=1`-Kollision, Wiederholung, kein Deadlock.
4. Schnelle App-Wechsel, parallele lokale Änderungen je Gerät, ausgefallene Antworten und stale GET/PUT.
5. Abbruch an **jedem** Schritt: vor/nach Flag-Setzen, nach Geschäftsdaten-Schreiben, vor Freigabe.
6. Verbindungsabbruch und erneuter App-Start: kein unbemerkter Zweitkauf, kein Doppel-Inkrement.
7. Abbruch mitten im Einkaufsabschluss/Archiv-Restore; Journal muss eindeutig erkennen, was abgeschlossen ist.
8. Account-/Berechtigungswechsel und mehrere Sessions je Konto explizit abweisen oder sicher lösen.

**Stop-Kriterium:** Wenn aktuelle Reads und korrektes Freigabe-/Retryverhalten unter realen Bedingungen nicht belastbar nachgewiesen werden können, ist dieses Client-Lock-Protokoll **noch nicht produktionsreif**. Dann zuerst einen alternativen, weiterhin Tables-basierten Konfliktansatz (z. B. append-only Operationsprotokoll mit deterministischer Deduplizierung) ausarbeiten, statt die Schutzgarantie zu behaupten.

## Quellen

- Nextcloud Tables API und Update-Implementierung (v2.4.0): https://github.com/nextcloud/tables/blob/v2.4.0/lib/Controller/Api1Controller.php
- Update-Service: https://github.com/nextcloud/tables/blob/v2.4.0/lib/Service/RowService.php
- API-Prüfung: [API-PRUEFUNG.md](API-PRUEFUNG.md)

## Status der alternativen Nextcloud-Dateisperre (Entscheidung 11.11.2026)

- Auf dem produktiven Nextcloud-34-LXC wurde mit `occ app:list --enabled` **`files_lock: 34.0.1` als aktiviert** nachgewiesen; **kein Docker**, direkte Installation im LXC.
- `occ config:app:get files_lock lock_timeout` gab keinen Wert zurück. Es ist kein expliziter App-Konfigurationswert für `lock_timeout` gesetzt; die tatsächliche Laufzeitsemantik muss bei Bedarf nochmals anhand der installierten Version geprüft werden.
- **Der praktische WebDAV-LOCK/UNLOCK-Test mit zwei Benutzern ist auf ausdrücklichen Wunsch vorerst verschoben.** Die Aktivierung beweist **noch nicht**, dass das geplante Sperrprotokoll zuverlässig funktioniert.
- Die WebDAV-Dateisperre bleibt eine **bevorzugt zu prüfende Alternative** zum Zwei-Flag-Entwurf; noch keine endgültige Wahl der Sperrmethode. Beide Ansätze dürfen nicht als bereits produktionsreif dargestellt werden.
- Vor dem ersten Einsatz: exklusiven Lock mit zwei Nextcloud-Konten testen, Sperrkonflikt, Unlock, Server-/Clientfehler, Timeout/Crash und Wiederanlauf prüfen. Die Dateisperre schützt Tables-Datensätze **nicht automatisch** und macht mehrstufige Archivoperationen nicht atomar.
- Die Tests sollen erst stattfinden, wenn die technische Implementierung der Synchronisation beginnt. Bis dahin können Datenmodell und Android-Bedienoberfläche weitergeplant werden.
