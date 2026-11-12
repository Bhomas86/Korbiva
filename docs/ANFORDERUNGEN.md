# Korbiva – Funktionsanforderungen
Stand: 11.11.2026. Status: abgestimmtes Funktionskonzept, noch keine implementierte App.

## Produktziel und Randbedingungen
Native Android-Einkaufslisten-App für zwei gemeinsam einkaufende Personen (aktuell Samsung S10 und S25; einfacher Gerätewechsel). Backend und Synchronisation über eine vorhandene, per HTTPS erreichbare Nextcloud. Keine voreingestellte Serveradresse, Benutzerkennung oder Zugangsdaten in APK/Quellcode. Jeder meldet sich mit eigenem Nextcloud-Konto an. Keine zusätzliche Cloud oder KI erforderlich. **Entschieden ist Nextcloud Tables als Datenspeicherung**, ohne eigenes Nextcloud-Backend. Konfliktkoordination zunächst als Zwei-Flag-Protokoll in [SCHREIBSPERRE.md](SCHREIBSPERRE.md) entworfen; noch nicht produktiv validiert. Vorhandenes Collabora/Office erfordert keine XLSX-Datei: gleichzeitiges Bearbeiten einer Office-Datei ist kein zuverlässiges API-Konfliktmodell. Keine Pflicht zur Bearbeitung per Nextcloud-Weboberfläche. Offline-Bearbeitung ist zunächst optional/später.

## Artikelstamm
- Ein zentraler, wiederverwendbarer Artikelstamm für alle Listen und Nutzer; Schreibvarianten nicht als neue Artikel anlegen (Groß-/Kleinschreibung, Leerzeichen und offensichtliche Tippfehler prüfen). Unterschiedliche Produkte wie Vollmilch und Hafermilch bleiben getrennt.
- Artikelname getrennt von Menge und Einheit speichern. Die Menge gehört zum konkreten Einkaufsposten, nicht zum Artikelstamm.
- Beim ersten Anlegen mindestens eine zulässige Einheit festlegen, mehrere Einheiten pro Artikel möglich (z. B. Joghurt: g, Becher); Standardeinheit pro Artikel. Ohne eingegebene Menge nur den Namen anzeigen, **keine implizite 1**.
- Einheitenauswahl mit Suchfeld, fünf häufigen Einheiten zuerst, danach alphabetischer Liste; neu benötigte Einheiten möglich, Schreibvarianten vermeiden.
- Keine zu pflegenden Kategorien, Bilder, Preise oder Barcodes in v1.

## Listen
- Eine **allgemeine** Einkaufsliste für geschäftsunabhängigen Bedarf; außerdem geschäftsspezifische, langfristig nutzbare Listen (Lidl, Aldi, dm etc.). Keine Filialunterteilung.
- Ein gemeinsamer Artikelstamm, aber voneinander unabhängige Einkaufsposten pro Liste. Beispielsweise Milch 2 L allgemein und Milch 1 L Lidl dürfen getrennt bleiben.
- Artikel zwischen Listen standardmäßig **verschieben**, seltene Aktionen Kopieren/Aufteilen im Zusatzmenü. Beim Zusammenlegen von identischen Artikeln aus unterschiedlichen Listen kurz fragen, ob und wohin zusammengelegt wird; getrennt behalten ist möglich.
- Dieselben Artikel + kompatible Einheiten **innerhalb derselben Liste**: Menge automatisch erhöhen; Hinweis mit altem/neuem Wert und Rückgängig. Bei nicht umrechenbaren Einheiten keine automatische Addition.
- Ist ein Artikel ohne Menge bereits in derselben Liste vorhanden, darauf hinweisen und direkt zum Eintrag springen; nicht stillschweigend Menge 1 annehmen.
- Neue Artikel werden vorzugsweise in die gerade gewählte Liste eingetragen; Listenwahl bleibt während mehrfacher Erfassung erhalten.
- Freigegebene, gemeinsam genutzte Daten; Berechtigungen werden über Nextcloud realisiert, nicht über eigene feste Benutzer in der App.

## Schnellerfassung
- Fokus auf schnelle Folgeeingaben: Artikelfeld und **separates optionales Mengenfeld**. Vorschläge während des Tippens direkt darunter. Vorschläge können als anklickbare Namen/Chips gestaltet werden; endgültiges UI später.
- Tippen auf Vorschlag füllt nur das Artikelfeld, **fügt noch nicht hinzu**. Enter/Häkchen speichert; die Tastatur kann für den nächsten Eintrag offen bleiben.
- Eindeutige Inline-Autovervollständigung optional hellgrau: erst Übernahme mit Enter, bei vollständigem Artikelname anschließendes Enter/Häkchen zum Hinzufügen.
- Teilwortsuche einschließlich Wortinnerem (`mi` -> Milch/Vollmilch/Hafermilch); tolerant gegen Tippfehler (`nilch`, `milhc`), abweichende Schreibweisen und optionale Synonyme. Kurz-Eingaben nicht zu breit fuzzy matchen. Trefferrelevanz wichtiger als Beliebtheit.
- Unbekannter Artikel: bewusste Neuanlage anbieten, inklusive mindestens einer Einheit. Keine stille Artikel-Zusammenführung.
- Einträge in Planungsansicht per Wischgeste entfernen und Rückgängig anbieten; Artikelstamm dabei erhalten.

## Vorschlagsblock und Lernlogik
- Kompakter **gesamter Block** mit zunächst sechs Artikeln, z. B. drei Reihen zu je zwei Chips. Ein Tipp übernimmt einen Vorschlag; danach auf sechs passende, noch nicht gewählte Vorschläge auffüllen.
- Eine Wischgeste blendet den **ganzen Vorschlagsblock** für die aktuelle Listenerstellung aus, nicht einzelne Chips; bei Bedarf wieder einblendbar. Keine dauerhafte Sperre.
- Bereits auf der relevanten aktuellen Liste vorhandene Artikel nicht erneut vorschlagen. Übernommene Vorschläge während derselben Planung nicht erneut anbieten.
- Sortierung nach Suchübereinstimmung, Häufigkeit, zeitlicher Aktualität, passendem Geschäft, Saison und typischer Eingabereihenfolge. Kein Kategoriensystem.
- Historie erfasst Ereignisse mit Artikel, Zeitpunkt, Liste/Geschäft, Benutzer und Reihenfolge. Globale und geschäftsbezogene Nutzungshäufigkeit getrennt möglich.
- Individuelles Reihenfolge-Lernen **erst nach ungefähr zehn aussagekräftigen Einkaufsplanungen**; danach sanft und mit mehr Daten stärker gewichten. Wiederholt bestätigte Muster statt Einzelbeobachtungen, saisonale Muster nur bei ausreichender Historie.
- Ranking ressourcenschonend lokal auf den Android-Geräten möglich; Verlauf zentral in Nextcloud. Kein externer KI-Dienst. Vorschlagsblock nicht mitten im Antippen spontan neu sortieren; aktualisieren nach Übernahme.

## Zwei Modi
**Vorbereiten:** schnell hinzufügen, Mengen/Einheiten unmittelbar ändern, zwischen Listen verschieben, häufige Artikel übernehmen. Mengenänderung ohne Aufruf einer vollständigen Bearbeitungsseite (direkte Eingabe, bei Stückzahlen ggf. +/-).
**Einkaufen:** Geschäft auswählen, dessen Liste **mit der allgemeinen Liste zu einer sichtbaren Liste verschmelzen** (intern Herkunft merken). **Identische kanonische Artikel aus Allgemein und der gewählten Geschäftsliste erscheinen genau einmal**, Mengen werden bei kompatiblen Einheiten addiert, Quellposten bleiben getrennt. **Die Einkaufsansicht zeigt keine Listenherkunft wie „Allgemein + Lidl“**, auch nicht in einer Zusatzzeile; nur auf Wunsch in Artikeldetails. Ein Tap hakt alle Herkunftsanteile der Gruppe ab, mit den bereits beschlossenen 2 Sekunden lokalem Undo; danach nach Sperrkoordination und erneuter Snapshot-Prüfung synchronisieren. Im Einkaufswagen ebenfalls eine Zeile; gemeinsames Wiederöffnen stellt alle Anteile her. Bei Teilkäufen Herkunftsanteile korrekt aufteilen. [Detailregeln](ZUSAMMENGEFASSTE-ARTIKEL.md). Kein Mengeneditor im Vordergrund; Teilmenge als seltene Zusatzaktion. Nach bestätigtem Abhaken aus offener Liste entfernen, in **standardmäßig zugeklappten kompakten Einkaufswagen** verschieben.

## Gemeinsame Einkaufssitzung und aktive Nutzer
- **Eine gemeinsame aktive Einkaufssitzung je Geschäftskette**, beide Benutzer können dieselbe offene Einkaufsliste gleichzeitig abarbeiten.
- Oben im Einkaufsmodus **kompakte Nutzerkürzel** für diejenigen anzeigen, die **genau diese Einkaufsansicht aktiv im Vordergrund** geöffnet haben. Nur normale App-Nutzung oder Planungsmodus zählt nicht. Ohne Hintergrundsynchronisierung werden abgestürzte Clients nach einer kurzen Frist als abwesend angezeigt.
- Eine beliebige berechtigte Person darf den Einkauf **für beide abschließen**. Der andere Nutzer erhält im laufenden Einkaufsmodus beim nächsten Abgleich einen Hinweis, dass der Einkauf abgeschlossen wurde und von wem. Keine zusätzliche Bestätigung erforderlich; kein doppelter Einkaufsabschluss.
- Bereits bestätigte Käufe müssen vor Abschluss konsistent geprüft werden; lokale 2-Sekunden-Aktionen dürfen nicht unbemerkt nachträglich in eine geschlossene Sitzung schreiben. Details: [Gemeinsame Einkäufe](GEMEINSAME-EINKAEUFE.md).

## Sortierung im Einkauf
- Umschalter **Alphabetisch / Gewohnheit**, ohne Kategorien.
- Gewohnheit aus der bestätigten Abhakreihenfolge abgeschlossener Einkäufe pro Geschäftskette (nicht Filiale) ableiten. Erst nach etwa zehn aussagekräftigen Einkäufen vorsichtig nutzen; Ausreißer wenig gewichten, neuere stabile Muster etwas stärker.
- Sortierreihenfolge beim Start des Einkaufs festlegen; **keine spontane Umordnung während des laufenden Einkaufs**. Unbekannte Positionen sinnvoll alphabetisch einordnen. Bei wenig Daten alphabetisch.
- Ein gelegentlicher Einkauf in anderer Filiale derselben Kette soll das Modell nicht stark verschieben; **keine Filialverwaltung**.

## Abschluss und Archiv
- Einkauf wird **pro Geschäft** abgeschlossen. Gekaufte Artikel aus Geschäfts- und allgemeiner Liste mit tatsächlicher Menge, Einheit, Geschäft und Datum/Zeit archivieren; offene Posten in ihren ursprünglichen Listen behalten; zurückgestellte bleiben erhalten.
- Seltene Teilmengenkäufe: tatsächlich gekaufte Menge je Herkunftsanteil archivieren und Rest offen lassen; normaler Haken bedeutet alle Anteile vollständig gekauft. Bei kompatiblen Mengen wird beim Teilkauf zunächst die geschäftsspezifische, dann die allgemeine Liste bedient (mit Möglichkeit zur manuellen Herkunftsauswahl); bei inkompatiblen/unbestimmten Anteilen explizite Auswahl. [Detailregeln](ZUSAMMENGEFASSTE-ARTIKEL.md).
- „Einkauf abschließen“ leert die aktiven erledigten Einträge, aber **löscht nicht** Artikelstamm oder offene Posten.
- Archivierte Einkäufe einsehen und **versehentlichen Abschluss wiederherstellen**, ohne zwischenzeitlich veränderte Listen zu überschreiben oder Kaufstatistik doppelt zu zählen. Bei Kollisionen Rückfrage/konfliktsichere Wiederherstellung.
- Merkliste/zurückgestellte Artikel bleiben getrennt von aktiven offenen Posten; Erledigungsstatus ist nicht dasselbe wie Archivierung.

## Nichtfunktionale Anforderungen
- Private-by-default, keine Zugangsdaten oder Serveradressen in Git, APK-Defaults, Beispieldaten oder Logs.
- Benutzeranmeldung via offiziellem Nextcloud Login Flow v2, **langfristiges gerätespezifisches App-Passwort**, automatische Anmeldung bei erneutem Start, Token geschützt speichern, TLS/HTTPS, Rechte aller API-Aufrufe serverseitig prüfen. Kein DB-Zugriff direkt vom Smartphone. Bei ungültigem Token erneute Anmeldung anbieten; bei entzogenem Zugriff lokale Daten entfernen; beim Abmelden lokalen Cache leeren und möglichst serverseitig Token widerrufen. Details: [Authentifizierung und Rechte](AUTHENTIFIZIERUNG.md).
- Zwei Nutzer dürfen gleichzeitig arbeiten. Änderungen müssen konsistent, möglichst zeitnah und konfliktbewusst synchronisieren; kein stilles Überschreiben. **Beschlossene Detailregeln:** [Synchronisierung und Fehlerbehandlung](SYNCHRONISIERUNG.md). Bei geöffneter aktiver App alle 3–5 Sekunden abgleichen (vorbehaltlich besserer Nextcloud-API), bei geschlossener App keine Hintergrund-Synchronisierung. Offline v1 nur Lesen der zuletzt geladenen Liste, Bearbeitung gesperrt. Schreibqueue erst später.
- Einfache Geräte-Neueinrichtung: Adresse selbst eingeben, anmelden, Daten aus Nextcloud laden.
- Android mit Kotlin/Jetpack Compose geplant. Funktionsregeln von UI und Server-API entkoppeln; testbar und erweiterbar.
- Zuerst Funktionskonzept und Sync-/Fehlerfälle, anschließend UI-Design, danach Implementierung.
