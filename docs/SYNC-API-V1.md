# Korbiva – Synchronisationsvertrag v1 (Android ↔ Nextcloud Files ↔ SQLite-Worker)

> AP13 ist begonnen: [Entwurf für getrennte aktuelle Daten, Stammdaten und Monatsarchive](AP13-SYNC-VERTRAG.md). Der geplante aktuelle Wire-Snapshot erhält eine eigene Version; die bestehende v1-Implementierung bleibt bis zur vollständigen Umstellung maßgeblich. Der neue Vertrag ist noch nicht aktiviert oder als vollständiges Paket geprüft.

**Stand: 13.11.2026. Status: NEUE TECHNISCHE ZIELARCHITEKTUR, fachliche Regeln weiterhin aus den bestehenden UX-Dokumenten.**

> **Codex: Hier beginnen.** Dieses Dokument ist der verbindliche Integrationsvertrag für die Entwicklung der Android-App. Bei Widersprüchen mit früheren Tabellen- oder Sperrenentwürfen hat dieses Dokument Vorrang. Der bestehende [Pilot auf Draft-PR #5](https://github.com/Bhomas86/Korbiva/blob/test/single-writer-webdav-pilot/docs/SINGLE-WRITER-PILOT.md) demonstriert das Prinzip, ist **kein vollständiges API-v1-Produktprotokoll**.

## A. Was beschlossen, bestätigt und noch zu entwickeln ist

**Beschlossen:** Native Kotlin-/Jetpack-Compose-App für zwei eigenständige Nextcloud-Konten; die maßgeblichen Fachdaten liegen in einer **serverlokalen SQLite-Datenbank**, die **nur ein** zentraler Worker schreibt. Die Android-Geräte kommunizieren ausschließlich mit Nextcloud **Files/WebDAV** über TLS: separate Änderungsdateien hochladen, bestätigte JSON-Snapshots und Operationsergebnisse lesen. **Kein direkter SQLite-/SQL-/Tables-Zugriff von Android. Kein WebDAV-LOCK, kein Zwei-Flag-Sperrprotokoll.** Der Worker benötigt keine eingehende öffentlich erreichbare Portfreigabe.

**Live bestätigt (13.11.2026):** Zwei Konten können im geteilten Pilotordner gleichzeitig **unterschiedliche** JSON-Aufträge mit HTTP 201 anlegen; der SQLite-Single-Writer hat beide verarbeitet, einen simulierten Abbruch nach COMMIT überstanden, denselben Auftrag idempotent erkannt und einen gemeinsamen 211-Byte-Snapshot (Version 2) bereitgestellt. **Noch NICHT bestätigt:** dieses erweiterte v1-Protokoll, produktiver Dauerbetrieb, sämtliche Fachoperationen, Android-Integration und Rechteisolation. Siehe [Pilot](SINGLE-WRITER-PILOT.md).

**Annahme für v1:** Online-first; bei fehlender Verbindung bleibt die zuletzt bestätigte Ansicht lesbar und als veraltet gekennzeichnet. Keine neuen Offline-Eingaben; nur bereits online gestartete, ausstehende/unklar bestätigte Operationen müssen lokal dauerhaft gehalten und sicher wiederholt werden. **Nur bei geöffneter aktiver App** wird synchronisiert (Startwert 3–5 Sekunden); keine Hintergrundarbeit nach Schließen/Verlassen der App.

## B. Systemgrenzen

\`\`\`text
Android A (eigener Nextcloud Login Flow v2)     Android B (eigener Login Flow v2)
  Room/SQLite lokaler Cache + Outbox               Room/SQLite lokaler Cache + Outbox
               | WebDAV PUT neue Datei                   |
               v                                          v
           Nextcloud Files: /Korbiva/sync/v1/inbox/<device_id>/
                                 |
                     Worker: ein Prozess, ein Writer
                                 |
                 lokale SQLite-DB außerhalb Nextcloud Files
                       BEGIN IMMEDIATE / COMMIT
                                 |
            WebDAV state/current.json + receipts/<device_id>/
                                 |
                   Beide Android-Clients GET/ETag
\`\`\`

- Die Nextcloud-Ordner dienen ausschließlich **Transport und Lesecache**, nicht als SQL-Datenbank und nicht als von mehreren Clients veränderbare gemeinsame JSON-Queue.
- Der Worker ist der einzige autorisierte Ersteller des **serverbestätigten** Snapshots und der Receipts. Auf produktivem Server **Schreibrechte trennen**: Mobilgeräte dürfen nur ihre eigene Inbox beschreiben und den State sowie eigene Receipts lesen. Nextcloud-Freigaben/ACLs sind vor Produktivsetzung nachzuweisen. **Ein gemeinsam beschreibbarer Pilotordner mit eigenen Namen a/b reicht nicht zur Authentisierung des Urhebers.**
- Der Worker verwendet ein dediziertes Nextcloud-App-Passwort in einem geschützten Dienst-Secret, niemals im Repo, Android-APK oder Log. Android verwendet *nur* das eigene Login-Flow-v2-App-Passwort im Android-Keystore.
- Ein Worker auf einem Host; für mehrere Worker wären eine DB-gebundene atomare Lease oder ein anderes Koordinationskonzept nötig. V1 unterstützt nur einen zentralen Worker.

## C. Versionierte Dateipfade (v1-Zielkonzept)

Alle Pfade sind relativ zu einem **einmalig provisionierten gemeinsamen Nextcloud-Verzeichnis** \`Korbiva/sync/v1\`; konkrete DAV-URLs hängen vom eingeloggten Nextcloud-Benutzer und dessen Mountpfad ab und werden **nicht fest einkodiert**:

| Relativer Pfad | Schreiber | Leser | Zweck |
| --- | --- | --- | --- |
| \`inbox/<device_id>/<seq12>_<operation_id>.json\` | genau dieses Gerät | Worker | **Unveränderliche** Mutation, nie überschreiben |
| \`state/current.json\` | nur Worker | alle berechtigten Geräte | Komplett bestätigter, konsistenter Zustand und Version |
| \`receipts/<device_id>/<seq12>_<operation_id>.json\` | nur Worker | betreffendes Gerät | Dauerhaftes Ergebnis **applied / rejected / duplicate**, Fehlergrund |
| \`assets/...\` | später spezifiziert | berechtigte Geräte | Optionale Geschäftslogos, getrennt vom Sync-Protokoll |

**IDs:** \`device_id\` = einmal je App-Installation generierte zufällige UUID (kanonisch ohne Trennzeichen, 32 Hexzeichen), unabhängig vom Login-Namen. \`operation_id\` = frische UUID pro **logischer** Mutation; bei Retry niemals ersetzen. \`seq12\` = pro Gerät lokal persistent aufsteigender positiver Integer, links auf 12 Stellen mit Nullen aufgefüllt, beginnend bei 1. Ein Neu-Login mit anderer Identität bekommt getrennten lokalen Namensraum; ein neues Gerät bekommt eine neue \`device_id\`. **Keinesfalls** beim App-Neustart Nummern zurücksetzen.

**Erstellung:** \`PUT\` mit \`If-None-Match: *\`; nur \`201 Created\` für neu angelegte Datei als Upload-Beleg akzeptieren. Bei \`412 Precondition Failed\`/unbestimmter Netzwerklage: den *identischen* Dateipfad und Nutzdaten per GET/ETag abgleichen; nicht eine neue Operation-ID erzeugen. Upload-201 heißt **nur transportiert, NICHT fachlich bestätigt**.

**Abruf:** \`GET state/current.json\` bzw. \`PROPFIND\`/bedingtes \`GET\` mit \`ETag\`/\`If-None-Match\`; ein eventuell zurückgegebenes \`304\` heißt „unverändert“. Nur gültige, vollständige JSON-Objekte mit unterstütztem Schema atomar in den lokalen bestätigten Cache übernehmen. \`state_version\` darf niemals rückwärts laufen; bei kleinerer Version lokale Anzeige nicht überschreiben und Konflikt melden. Datei-Zeitstempel sind keine globale Versionsordnung.

**PROPFIND-Liste:** Der Worker listet die Inbox per \`Depth: 1\`, begrenzt Anzahl und Dateigrößen, validiert Dateinamen, Schema und IDs. Keine Dateinameingaben dürfen mittels \`../\` oder URL-Decodierung aus dem Pilot-/Produktordner entkommen.

**Bereinigung:** Verarbeitete Upload-Dateien erst entfernen, wenn (1) SQLite-Ergebnis dauerhaft committed, (2) passender State veröffentlicht und verifiziert, (3) korrespondierendes Receipt veröffentlicht und verifiziert ist. Vor \`DELETE\` Inhalt und ETag erneut prüfen, bedingtes \`If-Match\`; bei Unsicherheit Datei belassen (idempotentes Replay). **Receipts** bleiben bis zur bestätigten clientseitigen Kenntnisnahme / später definierten Retention bestehen. Für v1 keine unbestätigten Receipts automatisiert löschen.

### Pilot-Unterschiede

Die bestehende Datei \`tools/korbiva_sync_pilot.py\` benutzt zum Testen \`Korbiva-Pilot/inbox/a|b\`, \`state/current.json\`, die Felder \`schema\`, \`type=add\`, \`item_id\`, \`name\` und ein \`ack\`-Objekt. Diese Pilotfelder sind **kein** verbindliches Produktformat. Der produktive Worker muss den v1-Vertrag implementieren; die Android-App soll nicht hart auf die Pilotstruktur zugreifen. Keine Änderungen an bestehender Testdatei-ID 1060270 oder Nextcloud Tables vorsehen.

## D. JSON-Vertrag: Mutation

**Beispiel (illustrierende UUIDs, keine echten IDs; Datentypen verbindlich):**

\`\`\`json
{
  "schema_version": 1,
  "operation_id": "11111111111141118111111111111111",
  "device_id": "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa",
  "sequence": 17,
  "client_created_at": "2026-11-13T07:45:00Z",
  "base_state_version": 112,
  "operation": {
    "type": "entry.quantity.adjust",
    "entry_id": "bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb",
    "delta": "2",
    "unit_id": "cccccccccccc4ccc8ccccccccccccccc"
  }
}
\`\`\`

- \`schema_version\` exakt \`1\`; Protokollversion niemals stillschweigend ändern. unbekannt ⇒ **ablehnen** mit Receipt, kein DB-Mutation.
- \`operation_id\` identifiziert genau **einen** logischen Vorgang; Backend speichert \`operation_id\`, \`device_id\`, \`sequence\`, Payload-Hash und Endergebnis dauerhaft, mit Unique-Constraints. Andere Bytes oder andere Operation unter gleicher ID/Sequenz ⇒ Konflikt, nie still übernehmen.
- \`device_id\`/ \`sequence\` müssen zum Pfad passen. Bei Sequenzlücken **nicht** nachfolgende Ereignisse desselben Geräts vorziehen; die andere Geräte-Queue darf weiterlaufen. Fehlgeschlagene Geschäftsmutationen bekommen ein **rejected-Receipt**, werden aber als **verarbeitet** markiert, damit die Queue nicht blockiert.
- \`client_created_at\` ist nur für Diagnose, **kein** maßgeblicher Konflikt-/Reihenfolgebeleg. Serverseitiger global monotoner \`state_version\`-Zähler bestimmt Reihenfolge bestätigter Mutationen.
- \`base_state_version\` dokumentiert den zuletzt bekannten Stand, ersetzt aber nicht die **fachliche Einzelobjekt-Version** (\`expected_revision\`) bei absoluten/konfliktträchtigen Operationen. Für Deltas immer Operation-ID zur Dublettenvermeidung.
- \`delta\` und Mengen als **Dezimalstrings**, nicht binäre Gleitkommazahlen; \`null\` bei fehlender Menge ist **nicht** automatisch \`1\`. Einheiten müssen kompatibel sein. Keine Kategorien oder Filial-IDs einführen.
- Fachliche \`actor_user_id\` darf der Worker **nicht allein aus dem JSON als authentifiziert betrachten**; die produktive Identitätsprüfung ist an den Nextcloud-Uploader/Schreibberechtigungen technisch nachzuweisen. Bis dahin Pilot nur im vertrauenswürdigen Testordner.

### Vorgesehene Operationstypen (Fachvertrag, Worker-Implementierung gestaffelt)

| Operation | Pflichtdaten und Konfliktregel |
| --- | --- |
| \`entry.add\` | \`entry_id\`, \`product_id\`, \`list_scope\` (general/store), optional \`store_id\`, \`quantity\`, \`unit_id\`; gleiche Artikel in **derselben** Liste nach bestätigter Zusammenlege-Regel mit kompatibler Menge atomar kombinieren; unterschiedliche Quelllisten **nicht** still mergen |
| \`entry.quantity.adjust\` | \`entry_id\`, \`delta\`, \`unit_id\`; kommutative Deltas werden unter einzelnem SQLite-COMMIT seriell angewandt |
| \`entry.quantity.set\` | \`entry_id\`, \`quantity\`, \`unit_id\`, **\`expected_revision\`**; bei alter Revision \`rejected/conflict\` |
| \`entry.move\` | \`entry_id\`, \`destination_scope\`, optional \`store_id\`, \`expected_revision\`; Zusammenlegen/Kopieren/Aufteilen nur nach ausdrücklicher fachlicher Entscheidung |
| \`entry.remove\` | \`entry_id\`, \`expected_revision\`; Tombstone statt stummes physisches Löschen, Undo ggf. eigene Gegenoperation |
| \`trip.start\` | \`trip_id\`, \`store_id\`; Worker gewährleistet höchstens eine aktive Sitzung je Geschäftskette; existierende Sitzung zurückgeben statt zweite zu erzeugen |
| \`trip.check_group\` | \`trip_id\`, \`product_id\`, erwartete beteiligte Quellposten/Revisionen; **alle** Teile der sichtbaren Gruppenzeile atomar abhaken, nach **2s lokalem Undo-Fenster** senden |
| \`trip.undo_group\` | \`trip_id\`, \`product_id\`, erwartete Gruppenrevision; gekaufte Quellanteile wieder öffnen ohne doppelte Archiv-/Statistikzählung |
| \`trip.finish\` | \`trip_id\`, \`expected_revision\`; gemeinsame Sitzung **einmal** finalisieren, gekaufte Teile archivieren, offene Teile behalten, atomare SQLite-Transaktion |
| \`trip.restore\` | \`trip_id\`, \`expected_revision\`; **dieselbe** Sitzung reaktivieren; bereits gekaufte Posten bleiben abgehakt im Einkaufswagen; Archiv-/Lernstatistik nur nach aktuell finalem Abschluss |
| \`presence.update\` | \`trip_id\`, \`active\`, Installation/Session; **nur im Vordergrund**, TTL über serverseitige Zeit; Präsenz ist keine Sperre |

**Implementierungsreihenfolge:** zuerst \`entry.add\`, \`entry.quantity.adjust\`, \`entry.quantity.set\`, \`entry.remove\`, \`trip.check_group\`; danach übrige komplexe Sitzungs- und Archivoperationen. Diese Tabelle definiert fachliche Zielsemantik, **nicht** bereits getestete HTTP-Endpunkte oder einen fertigen Worker.

## E. JSON-Vertrag: bestätigter Zustand

Der Worker veröffentlicht eine **vollständig in sich konsistente** Projektion der SQLite-Daten:

\`\`\`json
{
  "schema_version": 1,
  "state_version": 113,
  "generated_at": "2026-11-13T07:45:01Z",
  "processed_sequences": {
    "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa": 17
  },
  "data": {
    "stores": [],
    "products": [],
    "units": [],
    "entries": [],
    "trips": [],
    "purchased_entries": [],
    "history": [],
    "presence": []
  }
}
\`\`\`

- \`data\` enthält nur **bestätigte** Zustände, **keine** lokalen 2s-Undo-Vorschauen. Die genaue fachliche Entitätsabbildung und Mengen/Quellen bleiben anhand der bisherigen [Datenmodell](DATENMODELL.md)- und [Zusammenfassungs](ZUSAMMENGEFASSTE-ARTIKEL.md)-Regeln zu definieren.
- \`state_version\`: global monoton für angewandte Fachmutationen. \`processed_sequences\`: pro Device höchste **abgeschlossene** Sequenz, einschließlich **rejected**. Deshalb darf Android allein aus dieser Zahl **niemals** „gespeichert“ ableiten.
- Für einen schnellen UI-Start darf der lokal persistierte zuletzt bestätigte Snapshot sofort angezeigt werden, solange er als ggf. veraltet markiert wird. Zur Bearbeitung muss die Verbindung/Berechtigung wieder bestätigt sein.
- Snapshot-Transport ist *eine Datei*; bei Uploadfehlern publiziert Worker neu und liest bytegleich zurück. Für Produktionsreife prüfen: Version/ETag-Konsistenz, Berechtigungen, atomare Veröffentlichung oder sicheres GET-Retry, Datenbank-Sicherung.

## F. JSON-Vertrag: Receipt (Ergebnis pro Mutation)

\`\`\`json
{
  "schema_version": 1,
  "device_id": "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa",
  "sequence": 17,
  "operation_id": "11111111111141118111111111111111",
  "status": "applied",
  "state_version": 113,
  "object_revision": 6,
  "code": null,
  "message": null
}
\`\`\`

- \`status\` ist \`applied\` oder \`rejected\`. Wiederholte **identische** Operationen dürfen ein **identisches gespeichertes Receipt** zurückliefern; das Wire-Format braucht keinen gesonderten \`duplicate\`-Status.
- \`rejected\` mit maschinenlesbarem \`code\`, z. B. \`VERSION_CONFLICT\`, \`INVALID_QUANTITY\`, \`ENTITY_REMOVED\`, \`UNSUPPORTED_OPERATION\`, \`PERMISSION_DENIED\`; kein „zuletzt gewinnt“.
- Ein Upload-Erfolg/Worker-ACK reicht nicht. Erst ein **verifiziertes Receipt** *und* ein passender \`state_version\`-Snapshot oder entsprechender serverseitiger Abgleich bestätigen eine fachlich angewandte Änderung.
- Im SQLite-Journal ist das Ergebnis zusammen mit der Mutation dauerhaft gespeichert. Bei Crash zwischen COMMIT und Receipt-PUT publiziert Worker dasselbe Receipt erneut. Bei Crash zwischen Snapshot-PUT und Request-Cleanup bleibt der identische Request liegen und wird dedupliziert.
- Verarbeitete Requests erst nach persistiertem SQLite-Ergebnis **und** bestätigter Snapshot-/Receipt-Publikation entfernen. Receipts erst nach **persistiertem Empfangsnachweis** durch das Gerät und definierter Retention bereinigen (v1 konservativ behalten; spätere Begrenzung erforderlich).
- Anfragen aus ungültigem Protokoll/ohne sichere Identität werden **fail-closed** behandelt; wie nicht parsebare Dateien technisch quittiert und unter Quarantäne verschoben werden, ist noch zu entwickeln.

## G. Android-Zustandsautomat (verbindlich für Codex)

\`\`\`text
UI-Aktion
  -> (nur "Abhaken": 2s lokale Vorschau; Undo innerhalb 2s = kein Auftrag)
  -> lokale Outbox-Transaktion: eindeutige device_id/seq/op_id + Payload persistieren
  -> pending_upload
  -> WebDAV PUT If-None-Match:* oder nach unklarer Antwort exakt selbe Datei prüfen
  -> uploaded_unconfirmed       (nicht "gespeichert" anzeigen)
  -> Receipt lesen/prüfen
      rejected -> sichtbarer Konflikt/Fehler; lokale bestätigte Daten NICHT überschreiben
      applied  -> Snapshot mit ausreichend neuer Version lesen und atomar übernehmen
  -> confirmed (Outbox-Auftrag kann nach sicherem lokalen Persistieren entfernt werden)
\`\`\`

**Stapelübertragung (AP12-Korrektur 16.11.2026):** Die App darf mehrere bereits dauerhaft reservierte Aufträge desselben Geräts aus einer lückenlosen lokalen Sequenz hochladen, ohne auf das erste Receipt zu warten. Ab Beta 3 laufen höchstens vier Netzwerkanfragen gleichzeitig; Dateien können dadurch vertauscht eintreffen. Der Worker verarbeitet weiterhin ausschließlich das lückenlose Präfix. Jeder Auftrag behält seine eigenen unveränderlichen Bytes, ID, Sequenz und fachlichen Revisionsbedingungen. Neue Uploads erfolgen direkt create-only mit bestehender Byteprüfung bei HTTP 403/412; der Zustand `uploading` wird vorher dauerhaft gespeichert. Später während der Übertragung reservierte Eingaben können demselben begrenzten Durchlauf beitreten. Bereits bestätigte Uploads werden erst nachrangig über Receipt/Inbox aufgeklärt. Pro Durchlauf höchstens 20 Aufträge; Bestätigung und lokale Entnahme weiterhin einzeln und in Reihenfolge erst nach geprüftem Receipt plus ausreichendem Snapshot/ACK. Ein abgelehnter Auftrag wird als Konflikt erfasst und hält nachfolgende Sequenzen nicht dauerhaft auf. Keine neue Sammelmutation oder gemeinsame Stapeltransaktion.

**Nur eine aktive Sync-Schleife pro App/Account, Polling im Vordergrund (3–5 s Startwert), exponential begrenzter Backoff bei 429/5xx/Netzfehler; bei 401 neu anmelden, bei 403 Rechteproblem.** Geräte sehen nur bestätigte Änderungen des anderen. Serverversion/Receipt-Verifikation vor dem Entfernen lokaler unbekannter Aufträge. Bei offline (ohne Verbindung) bleibt die UI online-first schreibgeschützt; schon online gestartete Mutationen werden im Hintergrund **nicht** weitergesendet, sondern erst nach aktivem App-Resume fortgesetzt.

**Android-Architektur vorbereiten:**
- \`SyncTransport\`-Interface statt direkter Tables-API im UI. Implementierungen: \`FakeSyncTransport\` für UI/Tests; \`NextcloudDavTransport\` mit Login Flow v2, PROPFIND/GET/PUT/ETag später.
- Lokale Room-Tabellen für bestätigten Snapshot, \`outbox\` (UUID, device, sequence, Bytes, Status, Retry), Einstellungen (Nextcloud-Basis-URL, Mountpfad, ETag, Versionsstand), sichere Auth-Metadaten; **keine** SQLite-Datei via WebDAV austauschen.
- Geschäftslogik über \`Repository\`/Use Cases; UI unterscheidet \`confirmed\`, \`pending\`, \`conflict\`, \`offline_readonly\`. Die bisherigen UI-Vorgaben und Screens sind **unverändert** (Startseite, Einkaufsmodus, Vorschläge, Wagen, Historie, Restore).

## H. Fehlerfälle und notwendige Tests

| Fehler | Sollverhalten |
| --- | --- |
| Gerät A und B laden gleichzeitig unterschiedliche neue Dateien hoch | Beide Uploads 201; Worker übernimmt beide seriell; kein globaler WebDAV-Lock |
| Doppelter PUT / HTTP-Antwort verloren | Gleicher Dateiname/Body wiederfinden; genau ein SQLite-Commit, gleiches Receipt |
| Worker-Prozess stirbt **nach** SQLite-COMMIT | Journal erkennt Replay; Receipt/Snapshot nach Neustart reparieren |
| Worker-Prozess stirbt **vor** SQLite-COMMIT | Auftrag bleibt liegen und wird später einmal angewandt |
| Snapshot-PUT unklar | GET/ETag/Version prüfen; kein Request löschen bevor sichere Publikation |
| SQLite-DB fehlt, Cloud hat höhere Version | **NIEMALS** alten Snapshot überschreiben; Backup wiederherstellen |
| Anträge derselben Device-Sequenz kommen vertauscht | Pro Gerät auf fehlende Sequenz warten; andere Geräte weiter bearbeiten |
| Beide bearbeiten denselben Posten | Deltas seriell anwenden; absolute Änderungen über \`expected_revision\` ablehnen, keine stillen Überschreibungen |
| Zwei Client-Käufe und zwei Abschlüsse zugleich | Ein \`trip_uuid\` und ein Abschluss; keine doppelten Archivpositionen |
| Client pausiert/verlässt App | Keine Background-Syncs oder Presence-Heartbeats |
| Cloud-Papierkorb/Versionierung wächst | Aufträge nach Bestätigung gezielt bereinigen; Retentions-/Backupkonzept separat prüfen |
| Fremder Account schreibt in anderen Geräteordner | **Produktionsbetrieb gesperrt**, bis serverseitige Upload-Identität/ACL bewiesen ist |

## I. Aufgabenverteilung

**Codex kann JETZT Android entwickeln**, unabhängig von der späteren Worker-Implementierung: Login Flow v2, Room-State/Outbox, versionierten SyncTransport, Fake-Transport + Contract-Fixtures, UI nach bestehenden Fach-/Design-Dokumenten, 2s-Undo, Konflikt-/Syncstatus. **Keinen direkten Nextcloud-Tables-Client implementieren**; auch nicht eigenmächtig den Pilot-Protokollcode übernehmen.

**Worker (separater Entwicklungsstrang):** bestehender [Single-Writer-Pilot im separaten GitHub-Branch](https://github.com/Bhomas86/Korbiva/blob/test/single-writer-webdav-pilot/tools/korbiva_sync_pilot.py) auf dem Branch \`test/single-writer-webdav-pilot\` ist der technische Ausgangspunkt. Das vollständige v1-Format einschließlich Receipts, dynamischer Geräteordner, fachlicher Revisionen, Rechteisolation, systemd-Dauerbetrieb und tatsächlichem Prozess-Crash-Recovery muss dort als eigener prüfbarer PR entwickelt werden. Bis dahin **keine produktiven Server-/Nextcloud-Änderungen**.

## J. Historische Unterlagen

Die folgenden Dateien bleiben als fachliche Referenz und Testnachweis erhalten, **nicht** als aktive API-Architektur:
- [SCHREIBSPERRE.md](SCHREIBSPERRE.md) – früherer Zwei-Flag-Vorschlag, abgelöst;
- [DATENMODELL.md](DATENMODELL.md) – fachliche Entitäten nützlich, Tables-Row-IDs und Tables-spezifische Tabellenzahl nicht umsetzen;
- [API-PRUEFUNG.md](API-PRUEFUNG.md) – historische Nextcloud-Tables-/WebDAV-Testbefunde, insbesondere gleichzeitige LOCK-Fehler.

**Lokale Entfernen-Vorschau (Beta 3):** Nach Ablauf des zweisekündigen Undo-Fensters wird die Entfernung zunächst dauerhaft in Room vorgemerkt und die Planungszeile lokal ausgeblendet. Der bestätigte Snapshot bleibt unverändert und die Oberfläche weist weiter auf ungeklärte Aufträge hin. Die lokale Vormerkung wird beim erneuten Öffnen auch ohne Netz geladen. Bei fachlicher Ablehnung erscheint die weiterhin bestätigte Zeile mit Konflikthinweis wieder. Eine zurückgenommene eigene Hinzufügung darf fremde verbleibende Mengen eines zusammengelegten Postens nicht pauschal ausblenden. Netzwerksynchronisation läuft weiterhin ausschließlich bei aktiver App.
