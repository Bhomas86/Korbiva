# AP14 – Logos und metrische Einheiten

## Metrische Vorbelegung

Explizite Aktion in Verwalten legt nur fehlende Vorbelegungseinheiten als normale
unit.create-Aufträge an. Stabile deterministische IDs, Volumenbasis Liter und
Massebasis Kilogramm, Faktor 1 beziehungsweise 0.001. Bestehende Namen mit anderer
Identität bleiben erhalten; erforderlichenfalls bekommt die neue Einheit einen
metrischen Namenszusatz. Keine automatische Neuinterpretation alter Faktoren.
Produktanlage übernimmt beide vorhandenen Einheiten der eigenen metrischen
Vorbelegungsfamilie. Ergänzung bestehender Produkte erfolgt ausdrücklich über
product.units.set und entfernt keine bestehenden Pflicht-IDs. Die AP14-Korrekturrunde
erlaubt das Abwählen unbenutzter Zuordnungen; der Worker prüft sämtliche Posten
und die vollständige Kaufhistorie einschließlich ausgelagerter Monate. Das
Hinzuwählen einer metrischen Einheit ergänzt ihre vorhandene Partner-Einheit
auch dann, wenn Stück/Packung weiterhin die Standardeinheit ist.

Quell-/Kaufmengen werden nicht zur lesbareren Anzeige umgeschrieben. Anzeige
verwendet exakte BigDecimal-Division; sonst Komponenten statt gerundeter Summe.
Bekannte Vorbelegungsfamilien zeigen ab einer Basiseinheit l/kg, darunter ml/g,
sofern die entsprechende verifizierte Vorbelegungseinheit im Katalog vorhanden ist; auch eine intern auf1500ml zusammengeführte Menge kann als1.5l erscheinen.

## Gemeinsames Logo über Worker

Neuer gewöhnlicher unveränderlicher Auftrag store.logo.set:
id, expected_revision, website (HTTPS oder null), png_base64 (oder null für
Entfernen). Maximal 8192 PNG-Bytes, damit Base64 und Envelope innerhalb der
bestehenden 16-KiB-Auftragsgrenze bleiben. Der Worker validiert Base64, PNG-
Signatur/CRC, quadratische RGB-/RGBA8-Abmessungen bis64, Filter und begrenzten
zlib-Ausgabestrom. Kein SVG/HTML und kein Websiteabruf durch den Worker.

Der Geschäftsdatensatz enthält nur website, logo-Referenz und Geschäftsrevision.
Referenz: path=catalog/logo-<sha256>.png, bytes, sha256. Der Digest ist die
Bildversion. Private interne SQLite-logo_assets-Objekte halten die Bildbytes für
dauerhafte Wiederaufnahme; die Katalogprojektion enthält keine Bildbytes.
Operationshistorie/Journal behalten den Auftrag; kein Löschen alter Bilder.
Bestehende state/catalog/archive-Verträge bleiben strukturell erhalten.

Der v2-Worker kündigt store.logo.v1 einmalig im bestehenden Datasetmarker an,
ohne Dataset-/Gerätewechsel. Der Marker wird transaktional versioniert und bleibt
bei Neustart/identischen Besitzerbindungen unverändert. Android bietet die neue
Schreibaktion nur bei dieser Capability an.

Veröffentlichung: referenzierte PNGs GET/gegebenenfalls PUT/GET-bytegleich prüfen,
danach normale Ressourcen, Index, current, Receipts und bedingte Inboxbereinigung.
Crash nach Bild-PUT wiederholt die Publikation ohne erneuten fachlichen Kauf oder
neue IDs. Fehlgeschlagene Verifikation bestätigt keine ungesicherte Veröffentlichung.

## Suche und Cache

Nur eine ausdrückliche Suchaktion besucht die öffentliche Website. Eigener
unauthentifizierter OkHttp-Client, kein Nextcloud-Token, keine Cookies/Proxy-
Umleitung, nur HTTPS443 und DNS-Ergebnisse auf öffentliche Adressen begrenzt;
DNS-Resultate werden für den Socket verwendet. Keine IP-Literal-/localhost-URLs.
Höchstens drei Redirects, je Aufruf15s, HTML/Bild höchstens256KiB. Bis zu sieben
Iconlinks plus favicon.ico; maximal vier unterschiedliche normalisierte
Vorschläge zur ausdrücklichen Auswahl. Quadratische Bilder bis1024, verifizierter
Rastertyp und Umwandlung auf32px PNG. Bei Fehler bleibt das Kürzel.

Normales Anzeigen liest ausschließlich die bestätigte relative Nextcloud-
Katalogreferenz. Authentifizierter GET ohne Redirect, Größen-/SHA-256-Prüfung,
Cache nach Server/UID/Ordner/Dataset/Pfad/Digest; keine fremden absoluten URLs
aus Metadaten. Zwei parallele optionale Logo-Lesevorgänge, getrennt vom normalen
Sync-Mutex. Kein Start neuer Aufrufe nach App-Stop; ungültige/veraltete Ergebnisse
werden verworfen. Dateicache bleibt im vorhandenen privaten noBackup-Bereich mit
dessen Gesamtbudget. Bilddekodierung zusätzlich auf64px begrenzt.

## Aktivierung und spätere Geräteprüfung

Kein neuer Ordner und keine neue ACL aus dieser Codeänderung. Benutzt wird der
bereits eingerichtete catalog-Ordner mit Worker-Schreiben und Leser-Leserechten.
Realer Bild-PUT/-GET unter beiden Konten bleibt gezielt nachzuweisen; keine
Produktionsfreigabe aus nativen ACL-Masken oder synthetischen Tests ableiten.

Neue App und aktualisierter v2-Worker müssen zusammen getestet werden. Der
Fachdispatcher in worker/domain.py wurde für die neue Operation erweitert;
alte AP12-Quellbindungen nicht überschreiben oder als unverändert behaupten,
keine alten Aktivierungspläne mit dem neuen Checkout wiederverwenden.
Der getrennte alte Dienst und dessen Bestand werden nicht automatisch geändert.
Keine autonome Serverinstallation oder Einrichtung. Neue Codebasis zunächst
lesend prüfen, dann im bestehenden freigegebenen Testbestand gezielt aktivieren.

Nach Freigabe einer APK: Tastatur auf kleinem Gerät, Undo/Pending-Wagen inklusive
Teilkauf, Archivwechsel/Restore-Ablehnung ohne Absturz, Vorschläge ohne implizites
Hinzufügen, metrische Summen und alte Mengen, dann explizite Logoauswahl,
Serverbestätigung, Zweitkonto-Cache, Offlinefallback und Bildversionswechsel.
