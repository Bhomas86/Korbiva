# AP13 – Datenvertrag und Umstellungsregeln

Stand 18.11.2026. **AP13 als Codepaket implementiert und automatisch geprüft; noch nicht auf einem Server aktiviert.** Grundlage sind [Projektplan](PROJEKTPLAN.md), [Sync v1](SYNC-API-V1.md), [Fachvertrag](FACHVERTRAG-V1.md) und die abgeschlossene [AP12-Abnahme](AP12-ABNAHME.md). Die neue Nutzerbeauftragung startet AP13; der vorherige Hinweis „jetzt ausschließlich dokumentieren“ bezog sich auf die damalige Planung und AP15.

## Umfang und Ausgangsbefund

Aktuell veröffentlicht worker.engine.state sämtliche Stammdaten, Listenposten einschließlich entfernter Zeilen, Sitzungen, Kaufanteile und Fachhistorie gemeinsam. LearningRanking.from liest daraus sowohl persönliche Planungsereignisse als auch abgeschlossene gemeinsame Einkäufe. Contract.snapshot akzeptiert derzeit ausschließlich schema_version 1 und validiert das vollständige Fachmodell. Eine bloße Filterung des bisherigen JSON würde Lernabdeckung und Referenzprüfungen verändern.

AP13 trennt deshalb Datenübertragung, lokale Arbeitsansicht, Archivansicht und Lerncache. SQLite bleibt maßgeblich; Auslagerung ist eine Publikationsprojektion, keine Löschung oder neue Datenbank. Bestehende Outbox-IDs, Sequenzen, Bytes, Journalergebnisse, Geräte-/Benutzerzuordnung und Revisionsregeln bleiben erhalten.

## Vorgesehene Dateiaufteilung

| Datei | Inhalt und Abruf |
| --- | --- |
| state/current.json | Neues versioniertes aktuelles Format; aktive Listen/Sitzungen, letzte drei Abschlüsse, benötigte Kauf-/Quellanteile, Geräte-ACKs, Dataset und geprüfte Ressourcenverweise. Ziel und harte Publikationsgrenze: 1 MiB. |
| catalog/current.json | Produkte, Geschäfte und Einheiten. Lokaler Cache; bei unveränderter Referenz kein erneuter Vollabruf. |
| archive/index.json | Kleines Monatsverzeichnis, Referenzen auf Monatsarchive und eine Kennung der lernrelevanten Historie; reine Umbenennungen ändern diese Lernkennung nicht. |
| archive/YYYY-MM.json | Genau eine Archivdatei je Monat; alte abgeschlossene Einkäufe mit ihren Mengen-/Einheitensnapshots und die zugehörigen historischen Informationen. Abruf bei Monatsansicht oder fälliger Lernaktualisierung. |
| Bestehende Inbox/Receipts | Unveränderte individuelle Mutationsdateien und Ergebnisse; keine neue Sammelmutation. |

Monatsarchive werden während der Nutzung ihres Monats gegebenenfalls ergänzt. Ein Datum oder Dateiname allein beweist keinen unveränderten Stand. Für das Nachladen zählt die in der bestätigten aktuellen Generation erwartete Inhaltsversion. Die zusätzliche Schranke für jede Ressourcendatei beträgt zunächst 4 MiB, passend zur bestehenden Android-Bytegrenze; vorhandene Parser-, Schema- und Referenzprüfungen werden dadurch nicht ersetzt. Das schützt vor unbegrenzten Antworten und verspricht nicht, dass beliebig große aktive Listen in 1 MiB passen.

## Versionierung und geprüfte Referenzen

Der verkleinerte aktuelle Wire-Snapshot erhält **schema_version 2**. Eine App darf ihn nicht stillschweigend als vollständigen v1-Snapshot interpretieren. Der Parser und die lokale Arbeitsansicht müssen vor einer Workerumschaltung beide Formate ausdrücklich unterstützen.

Eine Ressourcenreferenz besitzt genau die Felder path, bytes und sha256. Der Digest ist SHA-256 über die tatsächlich übertragenen UTF-8-Bytes. Die Ressourcenkennung ist damit unabhängig von nicht hinreichend genauen Dateiänderungszeiten. Ein ETag beschleunigt bedingte GETs; es ersetzt weder Byte-/Digestprüfung noch Dataset-/Modellvalidierung.

Zulässige Rollen sind zunächst catalog/current.json, archive/index.json und archive/YYYY-MM.json. Keine vollständigen URLs, Punktsegmente, kodierten Pfade, fremden DAV-Ziele, Inbox- oder Receiptpfade aus einem Manifest übernehmen. Der Client konstruiert URLs unter seinem bereits authentisierten Datenordner.

Dataset-ID, globale Fachversion und pro Gerät monotone ACKs gehören zur aktuellen Generation. Auch jede Ressource muss nach dem Abruf auf ihre Dataset-/Schema-Zugehörigkeit und fachlichen Referenzen geprüft werden. Ein passender Hash allein berechtigt einen fremden Datenbestand nicht zur Übernahme.

[snapshot_resources.py](../worker/snapshot_resources.py) prüft Ressourcenrollen/Bytes/Digests. [partitioned_snapshot.py](../worker/partitioned_snapshot.py) erzeugt die Projektionen, [partitioned_transport.py](../worker/partitioned_transport.py) verbindet sie mit dem unveränderten Journal-/Receipt-Prozessor. Der separat zu aktivierende [Worker-Einstieg](../worker/partitioned_service.py) erhält den vorhandenen Writer-Lock und validiert 1–300 Sekunden, ohne alte AP12-Bindungen umzuschreiben.

## Sicher veröffentlichen und lesen

1. Unter dem bestehenden Single-Writer-Lock einen konsistenten SQLite-Stand für alle Projektionen bestimmen. Eine Mutation und ihr unveränderliches Ergebnis bleiben wie bisher atomar im Journal.
2. Nur tatsächlich geänderte Ressourcendateien veröffentlichen und bytegenau zurücklesen. Keine neuen Zeitstempel in ansonsten unveränderte Ressourcen schreiben, die deren Inhalt bei jedem Poll künstlich verändern würden.
3. Das Archivverzeichnis nach den Monatsressourcen veröffentlichen und prüfen.
4. Erst anschließend current mit den dazu passenden Referenzen veröffentlichen und verifizieren.
5. Receipts publizieren; Inboxdateien erst nach verifiziertem Zustand und Receipt inhalts-/ETag-gesichert bereinigen.

Bei festen Dateinamen können Leser während einer Veröffentlichung vorübergehend eine ältere current-Generation und bereits erneuerte Ressourcendateien sehen. Der Reader muss dies anhand der erwarteten Bytes/Digests erkennen, den aktuellen Manifeststand begrenzt neu abfragen und gegebenenfalls mit der vorhandenen bestätigten Ansicht weiterarbeiten. Kein Zusammenmischen zweier Generationen. Ein fehlendes oder abweichendes Archiv wird nicht als leerer erfolgreicher Verlauf gespeichert.

Ein Abruf darf nur dann mit 304 aus dem Cache erfüllt werden, wenn die lokalen Bytes zur erwarteten Referenz passen. Ein geänderter ETag allein löst noch keine Datenübernahme aus. Die für die Arbeitsansicht erforderlichen Ressourcen und der aktuelle Snapshot werden lokal gemeinsam konsistent übernommen. Bereits verifizierte Archive dürfen separat nach Dataset, Pfad und Inhaltskennung gecacht werden.

Abbruch zwischen Ressourcen- und current-Publikation kann neue Clients bis zur Wiederaufnahme blockieren. Der Worker muss den Veröffentlichungsstand aus dem bestehenden SQLite-Journal erneut herstellen können; kein Datenreset, keine neue Geräteidentität und keine ungeprüfte Entfernung als Reparatur. Die genauen Generation-/Retrydaten werden in der Publisherimplementierung und den Crashfällen festgelegt.

## Was aktuell bleiben muss

Aktive Sitzungen und die drei jüngsten ersten Abschlüsse bleiben unmittelbar verfügbar; dieselbe Sitzung zählt nach erneutem Abschluss nicht nochmals. Alle datierbaren abgeschlossenen Einkäufe liegen zusätzlich im jeweiligen Monatsarchiv. Die aktuelle Ansicht behält pro Benutzer/Gerät das jüngste Planungsereignis für die vorhandene Rückgängig-Aktion. Archivmonate werden nach UTC bestimmt. Für sichtbare Kaufanteile benötigte Quellposten, Einheiten und Namen müssen weiterhin auflösbar sein. Entfernte Posten dürfen nicht allein wegen ihres Flags verschwinden, wenn aktuelle Käufe/Undo sie noch benötigen.

Alte Daten müssen vollständig zuordenbar bleiben. Historische Objekte ohne verlässliches Datum dürfen beim Umstellen nicht stillschweigend dem heutigen Monat zugeordnet oder verworfen werden. Die Datumszuordnung und der Umgang mit migrierten Altobjekten sind Teil der vor Aktivierung zu prüfenden Projektion.

Die Anzahl drei ersetzt keine Restoreprüfung: maßgeblich bleiben dieselbe Sitzung, neuere Eröffnungen derselben Kette und mindestens drei neuere erste Abschlüsse. Wiederholter Abschluss zählt denselben Einkauf nicht doppelt. Der Worker entscheidet diese Regeln weiterhin auf Basis seiner vollständigen Datenbank.

## Lernaktualisierung im Vordergrund

Normaler Sync lädt keine vollständige Lernhistorie. Der Lerncache enthält den letzten erfolgreichen Berechnungszeitpunkt, die verarbeitete Historienkennung und die bereits geprüften Eingabedaten beziehungsweise Ergebnisse im zugehörigen Benutzer-/Dataset-Namensraum.

Beim Öffnen/Aktivieren der App prüfen:
- Es liegt noch kein Lerncache vor oder seit dem letzten erfolgreichen Lauf sind mindestens sieben Tage vergangen.
- Seit dem dabei verwendeten Stand sind relevante Daten hinzugekommen oder korrigiert worden.
- Die App ist weiterhin aktiv und darf die benötigten Daten lesen.

Unveränderte Monatsarchive kommen aus dem Cache. Unveränderte Generationen werden höchstens einmal pro Minute erneut auf Fälligkeit geprüft; eine neue Generation oder manuelles Aktualisieren erlaubt eine sofortige Prüfung. Bei Fehler/Abbruch weder Erfolgstimestamp noch verarbeitete Historienkennung vorsetzen. Bisherige Ergebnisse bleiben nutzbar. Wiederherstellung oder Undo darf einen jetzt ungültigen finalen Einkauf nicht noch sieben Tage als gültige Grundlage behandeln; betroffene Cacheeinträge müssen sofort gesperrt beziehungsweise gezielt invalidiert werden, ohne daraus eine unbegrenzte Vollberechnung bei jedem Poll zu machen.

Die bestehende persönliche Planungslogik und gemeinsame Abhakreihenfolge bleiben fachlich maßgeblich. Der wöchentliche Ablauf ändert nicht die Schwellen, Saisonregeln oder Benutzerzuordnung.

## Workerintervall und Messanzeige

Der neue Standard ist eine Sekunde Pause nach dem vollständigen Zyklus; Verarbeitung und HTTP kommen hinzu. Der neue Einstieg `worker.partitioned_service` validiert 1–300 Sekunden und setzt bei fehlender Angabe eine Sekunde ein. Die gebundene AP12-Basis bleibt unverändert und lässt weiterhin erst drei Sekunden zu. Es gibt keine ungeprüfte Umstellung vorhandener Serverpläne.

Die nächste hierfür erforderliche APK zeigt Schrittnamen, dessen Zeitstempel und x/y erledigte Schritte. Der Zähler muss fachliche Schritte beziehungsweise bestätigte Operationen nachvollziehbar abbilden; Wartezustand und letzter Fortschritt bleiben erkennbar. Reserviert, hochgeladen und serverbestätigt werden nicht als derselbe Fortschritt ausgegeben.

## Umsetzung und Nachweise im gemeinsamen AP13-PR

- Wire v2 und Prüfreferenzen sind implementiert. Generierte synthetische Python-/Android-Vertragsdatei: `contracts/sync-v2/partitioned-worker-scenarios.json`.
- Ressourcen werden vor dem ersten PUT vollständig auf Größen geprüft. Katalog/Monate bleiben bei unveränderten Bytes unverändert; Index folgt, current zuletzt. Erst danach originale Receipts und bedingtes Cleanup. Bei der ersten Publikation nach einem Neustart werden bestehende Ressourcen erneut geprüft.
- Monatsdaten enthalten ihre Sitzungen, Kaufanteile, benötigte Quellposten und datierte Fachhistorie. Nicht mehr benötigte entfernte Posten erhalten ihren Monat aus dem letzten nachweisbaren Fachereignis. Fehlende Datumszuordnung blockiert die Umstellung ausdrücklich.
- Android hält die bestätigte zusammengesetzte Arbeitsansicht weiterhin in Room. Ressourcen und Lernergebnisse liegen im appprivaten No-Backup-Dateicache (atomare Ersetzung, pro Datei 4 MiB, Gesamtrahmen 128 MiB). Verifizierte Inhaltskennungen vermeiden erneuten Netzabruf; älteste Cachedateien dürfen verdrängt werden, niemals Outbox oder Geräteidentität.
- Verlauf lädt gezielt einen Monat. Die Lernaktualisierung liest nur geänderte Monatsdateien aus dem Netz, frühestens nach sieben Tagen seit dem letzten Erfolg und bei geänderter Historienkennung. Ein erster Lauf ohne Ergebnis ist sofort möglich. Obergrenze 1200 Monate beziehungsweise 64 MiB Eingaben je Lernlauf; Überschreitung wird nicht als Erfolg gespeichert.
- Restore/Undo erhöht eine Invalidierungskennung. Bei einer neueren Korrektur wird das bisherige Ranking vorsorglich gesperrt, bis wieder eine zulässige erfolgreiche Aktualisierung vorliegt. Während einer fehlgeschlagenen Aktualisierung bleiben weiterhin gültige Ergebnisse erhalten; kein vorgezogener Erfolgstimestamp.
- Stapelannahme unterstützt bis 100 vorgemerkte Aktionen, Übertragung weiterhin vierfach begrenzt und in Fenstern von 20. Gleichzeitige Eingaben zu verschiedenen Listen, Geschäften und Bezeichnungen sind möglich. Für dieselbe Einkaufssitzung hält Room Folgeaktionen separat bis zum Receipt des Vorgängers. Nur die bestätigte Sitzungsrevision wird fortgeschrieben, unveränderte Quellen-/Kaufguards werden nochmals geprüft. Ablehnung oder fremde Zwischenrevision erzeugt sichtbare Abhängigkeitskonflikte; keine stillschweigende automatische Siegerwahl.
- Zwei-Sekunden-Rückgängigfenster sind je Artikel getrennt. Sie sind noch keine Outbox-Reservierung. Nach Ablauf bleiben einmal erzeugte IDs, Sequenzen und Bytes unverändert.
- Messanzeige: Schrittbeginn mit lokalem Datum/Uhrzeit, tatsächlich ausgeführte Messschritte x/y (geordnete Einzelkäufe zählen einzeln; bei acht Artikeln insgesamt 29 je Vergleich) und geklärte Aktionen innerhalb der Phase. Abgewiesene Aktionen zählen als geklärt, nicht als angewandte Käufe; der Bericht unterscheidet beides weiterhin.

Prüfung und koordinierte Aktivierung: [AP13-UMSTELLUNG.md](AP13-UMSTELLUNG.md). Der frühere Umgebungsfehler ist behoben; der historische Startbericht bleibt als damaliger Nachweis erhalten. Keine Server- oder Geräteabnahme aus synthetischen Tests ableiten.
