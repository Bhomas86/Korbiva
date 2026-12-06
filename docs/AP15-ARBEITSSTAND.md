# AP15 – Betrieb, Installation und übernommene Korrekturen

Begonnen am18.11.2026 auf Nutzerauftrag nach dem Merge von PR34.
Gedankenstufe mittel; Änderungen als gemeinsames Paket sammeln, lokale
Prüfungen zuerst, Actions erst für den abschließend prüfbaren Stand.

## Bestätigter Plattformumfang

Der Worker wird zunächst auf demselben Linux-Server wie Nextcloud installiert.
Privilegierte Einrichtung über lokale Nextcloud-APIs/occ ist vom laufenden
eingeschränkten WebDAV-Worker zu trennen. Keine Installation auf dem echten
Server durch die Codearbeit; bestehende Dienste und Datenbestände erhalten.
Der Installer fragt Worker-Konto und App-Passwort verdeckt ab, bindet genau
einen Nextcloud-Bestand und führt vor Änderungen eine lesende Vorschau aus.
Einmalige Verwaltungsrechte dürfen nicht als dauerhafte Workerrechte enden.
Die Anforderungen aus AP15-ORDNER-UND-RECHTE.md bleiben verbindlich, insbesondere
frische Prozesse für ACL-Nachprüfung und private, wiederaufnehmbare Journale.

**Nutzerentscheidung zur Zulassung:** Der Administrator fügt den Nutzer der
für den Bestand konfigurierten Korbiva-Gruppe hinzu. Allein diese Gruppenzuweisung
ist die Freigabe. Der Administrator muss den gemeinsamen Ordner nicht vorher
separat zuweisen. Keine zusätzliche Bestätigung je
Gerät und kein Einladungscode. Der Gruppenname wird konfiguriert und als echte
Nextcloud-Gruppenkennung geprüft, nicht anhand einer vermuteten Schreibweise.

Der Nutzer meldet sich in der App mit seinem eigenen Nextcloud-Konto an und
wählt den Ordner. Die App stößt intern die Worker-Einrichtung an. Der Benutzer
braucht keine Workeradresse und kein Workerpasswort einzugeben; die App zeigt
lediglich Einrichtung, Erfolg oder einen verständlichen Fehler.

Der serverseitige Einrichter muss die authentisierte Nextcloud-UID, aktuelle
Gruppenmitgliedschaft und die konfigurierte Zuordnung der Gruppe zum tatsächlichen
Datenbestand selbst prüfen. Vorhandener persönlicher Ordnerzugriff ist keine
Voraussetzung: Die Einrichtung weist dem berechtigten Nutzer den vorgesehenen
gemeinsamen Ordner erst zu und erstellt beziehungsweise ergänzt die vollständige
erforderliche Ordnerstruktur und die Nutzer-/Geräteberechtigungen. Bereits
vorhandene Strukturen werden geprüft und erhalten; keine neue Datenkopie je Nutzer.
Beim erstmaligen Einrichten eines Bestands erstellt der Installer dessen Struktur,
bei weiteren Nutzern ergänzt er ausschließlich fehlende Zuweisungen/Ordner/Rechte. Ordnername allein oder vom Client behauptete UID/Gruppenzugehörigkeit
reichen nicht. Bindung an die verifizierte interne Ordner-/Datasetidentität;
keine Einrichtung fremder gleichnamiger Ordner. Danach Gerätekennung dauerhaft
an die geprüfte UID binden, Inbox-/Receipt-Unterordner und eng begrenzte ACLs
idempotent einrichten und mit frischen Prozessen nachprüfen. Mehrere Geräte
eines berechtigten Kontos benötigen keine weitere manuelle Freigabe.

Die administrative Einrichtung erfolgt über eine lokal begrenzte Komponente
auf dem Nextcloud-Server. Der normale SQLite-/WebDAV-Worker erhält dadurch
keine allgemeinen Verwaltungsrechte. Der konkrete authentisierte Bootstrap-
Transport wird vor Implementierung festgelegt; noch keinen vorhandenen
Worker-Endpunkt behaupten. Entzug der Gruppenmitgliedschaft muss weitere Zulassungen und zukünftige
Schreibberechtigung sperren. Ein separat entzogener Ordnerzugriff darf nicht durch
eine automatische Reparatur stillschweigend wiederhergestellt werden; diesen
Widerspruch als Verwaltungsfehler melden. Laufende/offene Aufträge nachvollziehbar
behandeln, keine Daten löschen.

## Übernommene Gerätenachweise Beta12

- Tastatur/Hinzufügen und Tastatur-OK vom Nutzer als funktionierend bestätigt.
- Android-Zurück führt zum vorherigen Menü: bestätigt.
- Sofortiger lokaler Abschluss: bestätigt; Nutzer empfindet Verarbeitung
  weiterhin als sequenziell. Innerhalb desselben Trips besteht eine echte
  Revisionsabhängigkeit; nicht durch spekulative Folgeoperationen umgehen.
- Worker mit PR34-Korrektur läuft wieder; gemeldeter Stand1459 in Leerlaufzyklen.
  Logo wird geladen/gespeichert, bleibt nach Online-Neustart, Logo-Wechsel bleibt
  erhalten und das zweite Konto lädt die Änderung: jeweils Nutzerbestätigung.
- Offline-Logos fehlen: fehlgeschlagen. Ob nur das Logo oder weitere gespeicherte
  Daten fehlen, wurde nicht beantwortet; keinen vollständigen Cacheverlust behaupten.
- Einheiten-Nachtest fehlgeschlagen, vom Nutzer ausdrücklich zurückgestellt.
  Saubere Produktivdaten sind kein Nachweis einer behobenen Einheitenänderung.
- Ähnliche Schreibweisen sollen als auswählbare Vorschläge erscheinen;
  keine automatische Produktzusammenführung. Einzelne Vorschläge per Wischgeste
  ausblenden bleibt die separate, hinsichtlich Dauer ungeklärte Komfortidee.

## Erste Korrekturen im Arbeitsbranch

Offline-Logo: StoreBadge stößt den Cacheabruf auch ohne Onlinebestätigung an.
LogoFiles prüft zuerst konten-/datasetgebundene Bytes und SHA256; ein neuer
Netzabruf ist ausschließlich bei aktiver und online bestätigter App erlaubt.

Suche: Zusätzlicher Vergleich für Umlaut-/Ersatzschreibweisen und ß/ss.
Originalname, Produktidentität und Katalog bleiben unverändert; exakte Namen
haben Vorrang. Der gemeldete Fall Apfel/Äpfel ist zusätzlich am Gerät nachzutesten;
aus einer erfolgreichen Funktionsprüfung keine bewiesene bisherige UI-Ursache ableiten.

## Noch im Paket umzusetzen und zu prüfen

Installer mit unterstützten Nextcloud-/Groupfolders-Versionen, verdeckter
Credential-Erfassung, lokalem Dienstkonto und systemd-Konfiguration; Updates und
Rollbacks ohne Datenreset oder zweiten Writer. Gruppenbasierte automatische Gerätezulassung, administrative Rechteprüfung und Wiederaufnahme nach
Teilfehlern. Monitoring und verständliche Diagnose; keine eigenen regelmäßigen Backups
entsprechend der unten bestätigten LXC-Backupstrategie. Abhängige Einkaufsfolge auf sichere Verkürzung von Pollpausen prüfen.

Noch keine AP15-Abnahme, keine neue APK und keine produktive Betriebsfreigabe.

## Rückmeldung bei Anmeldung und Einrichtung

Nutzerauftrag: drei bis vier verständliche Fortschrittsinformationen während der
Anmeldung, auch während der internen Worker-Einrichtung. Vorgesehene vier Schritte:
1. Bei Nextcloud anmelden.
2. Konto, Gruppenfreigabe und zuständigen Worker prüfen.
3. Gemeinsamen Ordner zuweisen sowie Geräteordner und Rechte einrichten.
4. Bestätigten Datenbestand laden und einsatzbereit melden.

Aktuellen Schritt als1/4 bis4/4 und Zeitpunkt der letzten Rückmeldung anzeigen.
Während aktiver Einrichtung zyklischen Status/Heartbeat abfragen; unveränderten
Status als aktualisierten Zeitstempel beziehungsweise laufende Anzeige darstellen,
nicht jedes Mal einen neuen Hinweis/Dialog ausgeben. Workerstatus muss tatsächlich
empfangen sein; lokales Polling allein nicht als Lebenszeichen des Workers melden.
Wartezustand, vorübergehende Unerreichbarkeit und terminalen Fehler unterscheiden.
Wiederholen/Abbruch ermöglichen, vorhandene Teilfortschritte idempotent erhalten.
Fertig erst nach verifizierten Rechten und erfolgreich geladenem bestätigtem Stand.
Keine technischen URLs, Tokens, Kennwörter oder rohen Antworten in den Ablauf.

## Verbindliche Angaben und Validierung bei Ersteinrichtung

Nutzerpräzisierung: Das Skript fragt die Nextcloud-Gruppe, den Worker-Benutzer
mit dessen App-Passwort sowie den Nextcloud-Administratorbenutzer ab.
Nextcloud-Benutzerkennung und lokales Linux-Dienstkonto sind verschiedene Rollen;
die Administratorrolle bezieht sich zunächst auf Nextcloud, vorhandene lokale
sudo/www-data-Verwaltung bleibt davon getrennt. Die Authentisierung des
administrativen Einrichters wird im technischen Ablauf konkretisiert; keine
zusätzliche dauerhafte Speicherung eines Adminpassworts daraus ableiten.

Vor Änderungen die tatsächlichen Nextcloud-Benutzerkennungen über die lokale
Nextcloud-Verwaltung nachschlagen, Existenz und Aktivstatus bestätigen und die
erforderliche Administratorberechtigung prüfen. Die exakte Gruppenkennung muss
existieren beziehungsweise bei vereinbarter Neuanlage ausdrücklich als neu
gekennzeichnet werden. Schreibfehler führen zu einer verständlichen Rückfrage,
nicht zur automatischen Anlage vermeintlich fehlender Benutzerkonten und nicht
zu einer stillen Auswahl ähnlich geschriebener Konten. Bei Treffern Anzeigename
und eindeutige Kennung zur Kontrolle anzeigen. Worker-App-Passwort verdeckt
abfragen und durch echte Anmeldung als genau der geprüfte Worker-Benutzer
validieren; nie in Vorschau, Argumenten, Journal oder Logs ausgeben.

Erst nach erfolgreicher Prüfung die Zuordnung Gruppe/Worker/Administrator und
Zielbestand als überprüfbare Vorschau ausgeben. Falsche oder unzureichend
berechtigte Konten verhindern die Anwendung. Erst eine bestätigte, vollständig
geprüfte Zuordnung darf Installation und Ordner-/Rechteeinrichtung auslösen.

## Verständliche Installationsausgabe

Nutzerentscheidung: Die reguläre interaktive Ausgabe ist deutschsprachiger,
verständlicher Text, kein JSON. Konten und Gruppe mit Anzeigename und eindeutiger
Kennung zeigen; Prüfergebnisse als „gefunden“, „Anmeldung erfolgreich“ oder
konkreter Handlungsbedarf formulieren. Vor Anwendung eine kompakte Zusammenfassung
mit Gruppe, Worker, Administrator, Zielordner und vorgesehenen Änderungen sowie
verständlich beschrifteter Fortsetzen-/Abbrechen-Abfrage zeigen. Passwörter bleiben
auch dort verborgen. Fortschritt mit benannten Schritten und nachvollziehbarer
Erfolgsmeldung; Fehler nennen Ursache soweit geprüft und den nächsten möglichen
Schritt, ohne Tracebacks, interne Datenstrukturen oder rohe Serverantworten.
Ein maschinenlesbarer JSON-Modus ist ausschließlich eine ausdrücklich gewählte
Diagnose-/Automatisierungsoption, niemals die normale Benutzeransicht.

## Verbindliche Betriebsentscheidungen des Nutzers

- Gemeinsamer Ordner: Das Installationsskript erstellt den gemeinsamen Datenordner
  und die erforderliche Struktur. Bei Wiederholung einen vorhandenen gebundenen
  Bestand prüfen und erhalten; keine Dublette oder Rücksetzung anlegen. Die
  spätere Nutzeranmeldung weist diesen Bestand automatisch zu.
- Dauerbetrieb: systemd startet den Worker beim Serverstart und nach einem
  unerwarteten Absturz automatisch erneut. Ein bewusstes Stoppen bleibt gestoppt;
  wiederholte Abstürze mit begrenztem Neustartintervall behandeln.
- Diagnose: Zeitpunkt mit Zeitzone, Dienst-/Codeversion, verständlicher
  bereinigter Grund beziehungsweise Fehlercode und aussagekräftige technische
  Fehlerstelle protokollieren. Keine Passwörter, Tokens, rohen HTTP-Antworten oder
  Haushaltsdaten ausgeben. Das Serverprotokoll bleibt auch nach einem Worker-
  Absturz verfügbar; Neustart darf den letzten Fehler nicht verdecken.
  Eine lesende App-Ansicht „Wartung“ für berechtigte Nutzer einplanen, mit
  letztem bekannten Workerstatus und letzten bereinigten Fehlern samt Zeitpunkt.
  Alter/fehlende Erreichbarkeit ausdrücklich zeigen; lokaler App-Poll ist kein
  Worker-Lebenszeichen. Serverseitige Berechtigungen gelten auch für Diagnose.
  Aufbewahrung/Rotation des begrenzten Diagnoseprotokolls technisch festlegen.
- Gruppenaustritt: Nach Entfernen aus der zugeordneten Nextcloud-Gruppe verliert
  der Nutzer die serverseitigen Zugriffe und die Schreibberechtigung aller
  zugehörigen Geräte. Keine weitere automatische Provisionierung. Bestehende
  gemeinsame Historie und deren Urheberangaben bleiben unverändert. Bereits
  rechtmäßig lokal geladene Daten können nicht durch bloßen Rechteentzug auf
  einem offline befindlichen Gerät rückwirkend gelöscht werden; keine solche
  Löschgarantie behaupten.
- Backups: Kein eigener regelmäßiger Korbiva-Backupdienst und keine täglichen
  App-/Worker-Backups. Laut Betreiber wird der gesamte LXC wöchentlich gesichert.
  Das ist die gewählte Betriebsstrategie, kein unabhängig geprüfter Nachweis
  der Konsistenz oder Wiederherstellbarkeit dieses Backups. Updates dürfen
  keine ungeprüften Datenbankkopien bei laufendem WAL erzeugen.
- Updates: Worker über ein bewusst gestartetes Updateskript. Bestehende
  Konfiguration, geschützte Credentials, Datenbank und Gerätezuordnungen erhalten;
  kontrollierter Dienststopp, Kompatibilitätsprüfung und verständliches Ergebnis.
  Keine automatische Aktualisierung im Hintergrund. App wie bisher durch
  Installation einer neuen APK-Datei mit derselben Signatur und höherem Code;
  lokale Identität, offene Aufträge und Nutzdaten dabei erhalten.

Diese Festlegungen ersetzen frühere Vorschläge täglicher Backups und einer
separaten manuellen Ordnerzuweisung. Umsetzung/Tests folgen im gemeinsamen PR35;
keine produktiven Dienst-/ACL-Änderungen durch diesen Dokumentationseintrag.

## Beauftragte Abschlussphase nach AP15

Nutzerauftrag: Erst nach Abschluss und Abnahme von AP15 GitHub und den bisherigen
Korbiva-Serverbetrieb bereinigen, anschließend die finale Version auf diesem
Nextcloud-Server mit dem neuen Installationsskript aufsetzen. Jetzt keine
vorzeitige Bereinigung oder Serverumstellung ausführen.

### GitHub

Offene Issues, PRs, Aufgabenlisten und Branches vollständig inventarisieren.
Tatsächlich erledigte oder ersetzte Punkte mit nachvollziehbarem Abschlussvermerk
schließen. Noch ungelöste Befunde nicht als behoben schließen; bewusst verworfene
oder zurückgestellte Punkte entsprechend kennzeichnen. Historische Testergebnisse
und relevante Nachweise erhalten. Alte fehlerhafte/ersetzte Arbeitsbranches nach
Abgleich mit main und offenen PRs entfernen; ungemergte weiter benötigte Änderungen,
aktiven AP15-Branch und Release-/Standardbranches nicht pauschal löschen. Branches
werden technisch gelöscht, zugehörige PRs bei Bedarf als ersetzt geschlossen.
Eine konkrete Liste der vorgesehenen Abschluss-/Löschaktionen vor Ausführung erstellen.

### Aktueller Server

Zunächst Korbiva-Prozesse, systemd-Dienste/Timer, Checkouts/Worktrees, private
Konfigurationen/Credentials, Datenbanken und Test-Datenbestände ihren tatsächlich
verwendeten Zielen zuordnen. Der alte getrennte Worker-Dienst und der aktuelle
v2-Fachtestworker sind verschiedene Installationen; keinen davon ohne diese
Zuordnung nebenbei stoppen oder entfernen. Die Freigabe betrifft die spätere
gezielte Korbiva-Bereinigung, nicht andere Nextcloud-Daten oder Anwendungen.

Die zur Entfernung bestimmten Testinstallationen und nicht mehr verwendeten
Worktrees/Dateien konkret benennen; benötigte Zugangsdaten und endgültige
Bestandszuordnungen für die Neuinstallation zuvor bestimmen. Umgang mit noch
offenen Aufträgen und verbleibenden Testdaten festhalten. Kein direktes Löschen
im Nextcloud-Datenverzeichnis; Nextcloud-Verwaltungswege verwenden. Destruktive
Schritte erst anhand der konkret überprüfbaren Entfernungsliste freigeben lassen,
keine erneute pauschale Bestätigung für bereits beauftragte Inventur/Prüfungen.

Danach finale geprüfte Version über das AP15-Skript installieren: Konten prüfen,
Zielstruktur/Rechte einrichten, genau einen Writer aktivieren und Autostart,
Neustartdiagnose, Nutzer-/Gerätezulassung, Wartungsansicht und einen vollständigen
Einkaufs-/Synchronisierungsablauf gezielt prüfen. Abschlussbericht mit endgültigem
Commit/Release, Dienst-/Konfigurationsorten und verbliebenen bewussten Ausnahmen.
Keine zusätzliche regelmäßige Backupfunktion einführen; gewählte wöchentliche
LXC-Sicherung bleibt die Betriebsstrategie.

## Implementierungsfortschritt dieses Durchlaufs

Neu im Arbeitsbranch: worker/maintenance.py mit atomarem privatem Statusfile,
UTC-Zeitpunkt, begrenztem Fehlercode/Fehlerstelle ohne rohe Exceptiontexte;
letzter Absturz bleibt über Neustart, erfolgreiche Zyklen und reguläres Stoppen
sichtbar. worker/managed_runner.py verbindet diesen Status mit dem bestehenden
v2-Worker und erhält dessen bisherige Test-Konfigurationsschranken. Noch keine
produktive Workerfreigabe durch diesen Starter.

Eine systemd-Vorlage unter deploy/ap15 enthält Bootstart, Restart=on-failure,
Neustartbegrenzung und eingeschränkte Schreibpfade. Sie ist noch kein installierter
Dienst und benötigt geprüfte Pfad-/Kontosubstitution durch den künftigen Installer.

Die ausführbare lesende Vorprüfung `python3 -m tools.ap15_preflight` fragt Server,
Gruppe, Worker und Administrator ab; native Existenz-/Aktivitäts-/Adminprüfung
über einen eigenen lesenden PHP-Helfer, danach verdeckte App-Passwort-Prüfung gegen
Nextcloud mit exakter UID-Bindung. Normale Ausgabe ist deutscher Text. Noch keine
Ordner-/ACL-Anlage und keine Dienstinstallation durch dieses Vorprüfprogramm.

Lokale Nachweise:162 Worker-Tests erfolgreich;338 Werkzeugtests erfolgreich,
acht optionale Auslassungen. Davon drei vorhandene ungetrackte AP13-Testfälle
nicht Bestandteil dieses Pakets. Fünf neue Wartungs-/Vorprüfungsregressionen
zusätzlich gezielt erfolgreich, Pythonquellen kompilierbar. PHP ist in dieser
Arbeitsumgebung nicht installiert; der native PHP-Helfer ist noch nicht ausgeführt
oder mit php -l geprüft. Keine neuen Actions und keine APK für diesen Zwischenstand.

[Vorgesehener Anmeldevertrag](AP15-ANMELDEVERTRAG.md) konkretisiert den Bootstrap
vor der Ordnerzuweisung über den persönlichen Nextcloud-Dateibereich. Noch offen:
nativer Gruppen-/Ordnerprovisioner, produktive Dienstkonfiguration und Installer,
Updateskript, Widerrufsintegration, App-Anmeldestatus und App-Wartungsansicht,
getestete Verkürzung der Einkaufsfolge sowie abschließende Gesamttests.
Für den versionsgebundenen Verwaltungsadapter aktuelle Nextcloud-/Groupfolders-
Version vom Betreiber angefragt. Nicht als abgeschlossenes AP15 oder fertigen
Produktivinstaller ausgeben.

## Bestätigte Serverversionen

Betreiber meldet Nextcloud34.0.5 (interne Version34.0.5.1), installiert,
Wartungsmodus aus, kein offenes Datenbankupgrade. Groupfolders22.0.6 durch
anschließende separate Rückmeldung bestätigt. Diese Kombination ist die erste
AP15-Zielplattform und entspricht dem bisherigen versionsgebundenen
Groupfolders-Adapter. Die Versionsfrage ist damit beantwortet; keine weitere
pauschale Versionsabfrage erforderlich. Andere Kombinationen nicht ohne
Kompatibilitätsprüfung automatisch freischalten. Diese Rückmeldung ist noch
kein ausgeführter AP15-Installer-/Provisionierungsnachweis.

## Native Ordner-/Rechtevorbereitung implementiert

Neu: tools/ap15_setup.py (interaktiv, deutscher Text, explizites --preview),
tools/ap15_provision.py (privates gesperrtes Journal, idempotente Wiederaufnahme),
tools/ap15_native.py und tools/ap15_native.php (frischer lokaler PHP-Prozess je
Verwaltungsschritt). Zielplattform exakt Nextcloud34.0.5 / Groupfolders22.0.6;
relevante Methoden am Upstream-Quellcode der Version22.0.6 abgeglichen.

Neue Teamordner entstehen zunächst unter einem im Journal gebundenen zufälligen
Zwischennamen mit standardmäßig verweigertem Zugriff. Gruppenbindung,
Stammordner-ACL, state/catalog/archive/inbox/receipts und endgültiger Mountname
werden schrittweise eingerichtet. Fremde gleichnamige Bestände werden nicht
übernommen. Ein separater dienstgebundener Zugriffskreis enthält ausschließlich
den Worker. Gruppenmitglieder lesen, der Worker schreibt nur die vorgesehenen
Bereiche. Bestehende abgeschlossene Schritte werden beim Wiederholen unabhängig
nachgeprüft; veränderte Rechte nicht stillschweigend wiederhergestellt.

Die administrative Gerätevorbereitung reserviert Inbox-/Receipt-Verzeichnisse
vor Vergabe von Schreibrechten und bindet Gerätekennung und Besitzer im privaten
Journal. Gruppe/Aktivstatus werden in jedem nativen Schritt erneut geprüft,
Eigentümerwechsel abgewiesen. Erst eine frische Rechteprüfung bestätigt die
ACL-Vorbereitung. worker_activated bleibt ausdrücklich false: Bootstrap-Scanner,
Worker-Aktivierung, Widerruf und App-Status sind noch nicht angeschlossen. Kein
öffentliches Provisionierungs-API allein aus dem lokalen Adapter ableiten.

Lokale Prüfung:162 Worker-Tests und347 Werkzeugtests erfolgreich (acht optionale
Auslassungen, drei lokale AP13-Fälle außerhalb des PR). Danach Fehlerausgabe
präzisiert und schreibfreie CLI-Vorschau ergänzt; zehn gezielte
Provisionierungs-/Adapter-/CLI-Regressionen dafür erfolgreich. Portable PHP8.4
im Entwicklungsworkspace bereitgestellt; Syntaxprüfung für neuen nativen Helfer
und Kontoprüfer erfolgreich. Kein PHP oder Dienst auf dem Betreiber-Server
installiert. Echter Nextcloud-/ACL-Test weiterhin ausstehend; lokale Tests
verwenden Fake-Adapter und beweisen keine reale native Rechtewirkung.

Lesende Integration zunächst mit `python3 -m tools.ap15_setup --preview
--journal-directory <privater Pfad>` im neuen Checkout prüfen. --preview erzeugt
keine Ordner, Rechte, Journale oder Dienste. Die eigentliche Einrichtung benötigt
bewusstes Fortsetzen in der interaktiven Zusammenfassung. Noch kein vollständiger
Produktivinstaller oder AP15-Abschluss, keine neue APK/Actions gestartet.

## Vorschaufehler und verständliche Eingabeprüfung, 19.11.2026

Betreiber bestätigt tatsächlichen Worker-Benutzernamen und die vorhandene
Gruppe. Der generische Fehler ist kein Beweis einer falschen Eingabe. Konkreter
Codefehler gefunden: OC_Util::getVersion existiert in Nextcloud34 nicht mehr;
öffentliche OCP\\Util::getVersion verwenden. Regression führt den echten
PHP-Accounts-Zweig gegen einen synthetischen NC34-Bootstrap aus, in dem die
alte Methode absichtlich fehlt. Fehlende Gruppe/Worker/Administrator getrennt prüfen.

HTTPS-Adressprüfung und lesender Statusabruf erfolgen nun vor den weiteren
Eingaben, der nativen Kontoprüfung und dem Passwort. Verständliche getrennte
Meldungen für HTTP, ungültige Adresse, Erreichbarkeit, Zertifikat, Timeout,
Weiterleitung, ungültige Nextcloud-Statusseite, Wartungsmodus und ausstehendes
Upgrade; Worker-Anmeldung unterscheidet Ablehnung und falsche zurückgemeldete
Identität. Keine rohen Antworten, Kennwörter oder URLs in Fehlermeldungen.
Unbekannter nativer Fehler ausdrücklich als interner Prüfungsfehler, nicht
pauschal als Eingabefehler. Sichtbare Eingaben heißen Benutzername.

Zehn gezielte Fehler-/Vorschau-/Kontenregressionen inklusive PHP-Ausführung und
PHP-Syntaxprüfung erfolgreich. Vollständige lokale Werkzeugprüfung:353 Tests erfolgreich, acht optionale
Auslassungen; drei lokale AP13-Fälle außerhalb des PR. Echter Server-Nachtest
der Korrektur noch offen.

## Reale lesende Vorschau bestätigt, 19.11.2026

Betreiber meldet mit aktualisiertem Prüfstand: HTTPS-Status erreichbar,
Nextcloud-Version/Gruppe/Konten geprüft, verdeckte Worker-Anmeldung erfolgreich,
Zusammenfassung angezeigt, Vorschau ohne Änderungen beendet. Die tatsächlich
vorhandene Gruppenkennung wurde anhand der Betreiberliste bestätigt; die zuvor
vermutete Schreibfehlerursache war nicht belegt. Reale Identitäten/Serveradresse
werden nicht in dieses Dokument übernommen.

Damit ist die lesende Konten-/Anmeldeintegration bestanden. Kein Nachweis der
Ordneranlage, effektiver neuer ACLs, Geräteaktivierung oder Dienstinstallation.
Die Vorschau übernahm keine vorhandenen Bestandsrechte. Für den nächsten
schreibenden Integrationstest einen neuen isolierten Test-Mount und ein eigenes
privates Journal verwenden; den laufenden Fachtest nicht als fremden vorhandenen
Ordner übernehmen. Noch keine finale Bereinigung oder Produktivinstallation.

## Reale Ordner-/Rechteeinrichtung bestätigt, 19.11.2026

Betreiber führt den schreibenden Ablauf bewusst mit neuem isoliertem AP15-Test-
Mount und eigenem Journal aus. Anmeldung und Zusammenfassung erfolgreich,
Fortsetzen ausdrücklich bestätigt. Skriptausgabe bestätigt gemeinsamen Ordner,
Unterordner und unabhängig nachgeprüfte Rechte. Damit ist die native Basisanlage
für die bestätigte Serverkombination real erfolgreich durchlaufen. Keine
privaten Konten-/Gruppenkennungen oder Serveradresse übernehmen.

Noch nicht aus dieser Ausgabe ableiten: idempotente Wiederholung, Geräte-Inbox-
Isolation, automatische App-Anmeldung, Worker-Aktivierung, Gruppenentzug oder
Dienstinstallation. Dienst wurde gemäß Ausgabe nicht installiert/gestartet.
Nächster gezielter Fall: denselben Ablauf mit exakt demselben Journal und
Test-Mount wiederholen; kein zweiter Ordner und keine Rücksetzung vorhandener
Strukturen. Bestehender Fachtestbestand und bisheriger Worker bleiben getrennt.

## Reale Wiederholung bestätigt, 19.11.2026

Betreiber wiederholt den schreibenden AP15-Ordnerablauf mit demselben privaten
Journal und demselben isolierten Test-Mount. Anmeldung, Zusammenfassung,
Fortsetzen und abschließende unabhängige Rechteprüfung erneut erfolgreich.
Damit ist der erfolgreiche Wiederholungspfad auf dem echten Server bestätigt;
keine separate manuelle Ordnerzählung oder absichtlich unterbrochene Live-Anlage
aus dieser Ausgabe ableiten. Die Codeprüfung bindet vorhandene interne IDs
an das Journal und weist fremde Bestände zurück.

Nächster gezielter Integrationstest: administrative Geräte-ACL-Vorbereitung für
ein bekanntes berechtigtes Testkonto, mit künstlicher stabiler Test-Gerätekennung.
Nur im neuen AP15-Test-Mount, keine Aktivierung in der laufenden Workerbasis oder
Anmeldung der App behaupten. Eigene Inbox-/Receipt-Rechte, fehlender Fremdzugriff
und Wiederholung mit gleicher Besitzer-/Gerätebindung unabhängig prüfen.

## Reale Geräte-ACL-Vorbereitung und Wiederholung bestätigt, 19.11.2026

Betreiber führt Provisioner.enroll im isolierten neuen AP15-Test-Mount für ein
bekanntes berechtigtes Testkonto und eine künstliche stabile Gerätekennung aus.
Ausgabe bestätigt Geräteordner/Rechte und erfolgreiche Wiederholung mit derselben
Besitzer-/Gerätebindung. Der Code prüft die wirksamen Inbox-/Receipt-Rechte sowie
fehlenden Zugriff anderer Gruppenmitglieder in frischen nativen Prozessen.
Damit ist dieser native Geräte-ACL-Pfad einschließlich Wiederholung bestanden.

Ausgabe bestätigt ausdrücklich keine Worker-Aktivierung. Nicht daraus ableiten:
authentisierte automatische App-Anmeldung, tatsächliche Handy-WebDAV-Zugriffe,
Widerruf bei Gruppenaustritt, Autostart/Dienstinstallation oder vollständige AP15-
Abnahme. Diese Integrationen bleiben im gemeinsamen Paket offen. Vorhandener
Fachtestbestand und sein laufender Worker wurden durch diesen Test nicht umgestellt.

## Automatischer Anmeldepfad und Worker-Anbindung implementiert, 19.11.2026

[Technischer Ablauf und Prüfgrenzen](AP15-AUTOMATISCHE-ANMELDUNG.md). Neue
App-Anmeldungen legen eine beständige persönliche Anfrage an und zeigen vier
Statusschritte mit tatsächlichem Worker-Zeitstempel. Die native lokale Verwaltung
liest nur geprüfte persönliche Anfragen aktiver Gruppenmitglieder; geteilte
Anfragebereiche und fremde Mounts werden abgewiesen. Registry-Übergabe und
Worker-Publikation sind im Code verbunden. ready erst nach veröffentlichter
UID-/Gerätebindung; App-Schreibfreigabe weiterhin ausschließlich aus dem echten
bestätigten Snapshot. Neustart verwendet dieselbe Anfrage; App-Stop beendet
Netzwerkaktivität. Gruppensperrung hält Geräteeingänge aus der Verarbeitung heraus,
Zuordnung und Historie bleiben erhalten. Vorbereitete Geräte-ACL-Testverzeichnisse
werden lediglich als bekannte inaktive Verzeichnisse übernommen.

Zusätzliche administrative Dienstvorlage und optionaler Worker-Registrybetrieb
vorbereitet. Leere Initialisierung ausdrücklich abgesichert; Test-only-Konfiguration
nicht global für Produktion geöffnet. Beta13/1013 vorbereitet, keine APK gebaut.

Lokaler Nachweis:167 Android-JVM-Tests und Lint erfolgreich; vollständige Native-
Room-/Compose-Testquellen kompiliert.169 Worker-Tests und357 Werkzeugtests
(erfolgreich mit acht optionalen Auslassungen; drei lokale AP13-Fälle nicht im PR).
PHP-Syntax und echte PHP-Ausführung gegen synthetischen NC34-Bootstrap prüfen
private gegenüber fremden/geteilten Anfragebereichen. Diese Ergebnisse sind kein
realer neuer App-/Worker-Ende-zu-Ende-Nachweis. Keine neuen Actions gestartet.

Noch offen: ausführbarer kompletter Installer und Updateskript, produktive
Konfigurationsfreigabe, App-Wartungsansicht, sichere Verkürzung der Einkaufsfolge,
kontrollierte Diensteinrichtung und echte Tests von automatischer Anmeldung,
Gruppenentzug und Wiederaufnahme. Bisherige manuelle native Rechte-Tests bleiben
bestanden; diese neue Anmeldeintegration separat nachtesten. AP15 nicht abgeschlossen.


## Implementierung bis zu den Abschlusstests vervollständigt,19.11.2026

Auf Nutzerauftrag wurden die noch offenen Codebausteine im gemeinsamen PR35
vervollständigt. [Dienstinstallation und Update](AP15-INSTALLATION-UND-UPDATE.md)
verbinden Ordner-/Rechteeinrichtung, geschütztes App-Passwort, root-eigene Git-Releases,
eigenes Linux-Dienstkonto, automatische Geräteverwaltung und überwachten Worker.
Feste getrennte AP15-Dienstnamen erhalten vorhandene alte Dienste.1s Workerpause;
Autostart und begrenzter Neustart nach Fehler. Neue Installation überschreibt keinen
vorhandenen Cloud-/DB-Bestand. Vorbereitete Installation und unterbrochener
Versionswechsel können wiederaufgenommen werden. Updates prüfen Datenkompatibilität
und neuen vollständigen Zyklus; bei Fehler Rückkehr zum vorherigen kompatiblen Code,
kein Datenreset oder Kopieren einer laufenden SQLite-/WAL-Datei.

Lokale Fehlerhistorie und letzter Fehler bleiben datiert erhalten. Bereinigter
Wartungsstatus wird sparsam über state/maintenance.json publiziert; Profil zeigt
verständliche Meldung, Datum, letzten Durchlauf und Version, inklusive Warnung bei
veraltetem Stand. Keine Statusmeldung ersetzt die fachliche Snapshotfreigabe.
Die Einkaufsfolge behält Undo, Receipt und Revision bei; ein bereits sicher
reservierter Folgeauftrag bezahlt keine weitere künstliche Pollsekunde.

[Lokal geprüfter Stand](test-results/ap15-pre-integration-2026-11-19.json):171 Android-
JVM-Tests und Lint,171 Worker-Tests sowie360 projektgebundene Werkzeugtests erfolgreich
(acht optionale Auslassungen; im Workspace zusätzlich drei lokale AP13-Fälle).
Native Room-/Compose-Testquellen vollständig kompiliert, neue Ausführung und
Java11-Regressionsausführung bleiben dem gebündelten Abschlusstest vorbehalten.
PHP-Syntax und synthetische native Konto-/Anfrage-/Datenverzeichnisprüfung erfolgreich.
Installer/Dienst/Update wurden mit künstlichen Adaptern geprüft; systemd-analyze
konnte im schreibgeschützten Laufzeitverzeichnis dieser Umgebung keine echte
Dienstprüfung ersetzen. Keine Live-Installation daraus ableiten.

Nächste Phase ist das dokumentierte gezielte Testpaket: isolierte Diensteinrichtung,
automatische App-Anmeldung/Wiederaufnahme, zweites Konto und Gruppenentzug,
Dienst-/Serverneustart und Fehlerdiagnose, kontrolliertes Update sowie Beta13-
Gerätenachtest der übernommenen Korrekturen. Bisherige native Tests bleiben bestanden.
Keine neue APK/Actions gestartet. AP15 noch nicht abgenommen; GitHub-/Serverbereinigung
und finale Neuinstallation erst nach erfolgreichem Abschluss.


## Erster realer Dienststart: Konfigurationssicht korrigiert,20.11.2026

Konten, Plattform, Worker-Anmeldung und unabhängige Ordnerrechte wurden auf dem
Server bestätigt. Installer kam bis zur vorbereiteten Dienstinstallation; Registry
fehlte, erster Workerzyklus daher nicht bestätigt. Anmeldedienst lief mit wiederholtem
Fehler. Außerhalb des Dienstes accounts erfolgreich und drei Mitglieder gelesen;
innerhalb des Schutzkontexts beide Abfragen invalid-native-response, Registry-
Verzeichnis beschreibbar. Separater Bootstrap-Lesetest bestätigt ausdrücklich die
Nextcloud-Sperre wegen schreibgeschützter Konfiguration. Keine falsche Gruppeneingabe
als verbleibende Ursache behandeln; vorheriger Tippfehler wurde bereits korrigiert.

Korrektur im selben PR35: private Prozess-Konfigurationsansicht mit unveränderten
Originaldateien, offizieller readonly-Einstellung nur lokal und natürlicher Mergefolge;
keine kopierten Secrets. Root-Native-Aufruf mit runuser reduziert sudo-Quelltextflut.
Begrenzter datierter Dienst-Fehlercode und klare Erkennung der Null-Exit-Textmeldung.
Gezielter repair-Modus für die vorbereitete Installation erhält Ziel/DB/Kennwort und
kann einen unterbrochenen Codewechsel anhand eines privaten Journals fortsetzen.
Aktive Installationen und manuell veränderte Dienstdateien werden dafür abgewiesen.

[Lokaler Nachweis](test-results/ap15-readonly-bootstrap-2026-11-20.json):366
projektgebundene Werkzeugtests erfolgreich, acht optionale Auslassungen; drei weitere
lokale AP13-Fälle nicht im PR. PHP-Regression reproduziert den ursprünglichen
Null-Exit-Abbruch und prüft danach Kontoergebnis, Zusatzkonfiguration/__DIR__,
unveränderte Originalbytes, fehlende kopierte Secrets und temporäres Aufräumen.
Reparatur/Wiederaufnahme einschließlich unterbrochener Aktivierung künstlich geprüft.
Android-/Workerquellen unverändert; keine neue APK oder Actions. Reale Wiederaufnahme
mit korrigiertem Code und alle übrigen Dienst-/Anmeldetests bleiben offen.


## Reale Reparatur und erster vollständiger Dienstzyklus bestätigt,20.11.2026

Der Betreiber führt repair mit Code a0b8385 im bereits vorbereiteten isolierten
AP15-Testbestand aus und bestätigt die Rückfrage. Abschlussausgabe:
„Dienste aktiv, erster Workerzyklus bestätigt. Pause: eine Sekunde.“
Damit ist die Wiederaufnahme nach dem zuvor bestätigten NC-Konfigurations-
Schreibschutzabbruch samt Aktivierung beider AP15-Dienste und neuem vollständigem
Workerzyklus der erwarteten Version real nachgewiesen. Ein erfolgreicher
Neustart/Boot, eine automatische Geräteanmeldung, Gruppenentzug oder ein reguläres
Update werden daraus nicht zusätzlich abgeleitet.

Nächster gezielter Fall: Autostart-Konfiguration beider neuen Dienste lesen,
überwachten Worker regulär neu starten und anhand eines danach geschriebenen
vollständigen Zyklus seine Bereitschaft bestätigen. Bisherige getrennte alte
Dienste und Testdaten bleiben erhalten; noch keine AP15-Abnahme oder Bereinigung.


## Autostart-Konfiguration und regulärer Worker-Neustart bestätigt,20.11.2026

Der Betreiber meldet für beide AP15-Dienste enabled. Nach systemctl restart des
neuen überwachten Workers bestätigt wait_ready einen danach geschriebenen
vollständigen Zyklus der erwarteten installierten Version bei beiden aktiven
Diensten. Dieser gezielte Wiederanlauf ist bestanden. Ein tatsächlicher Serverboot
oder automatischer Wiederanlauf nach einem Absturz ist dadurch noch nicht belegt.
Nächster Fall ist ein gezielter Prozessabbruch ausschließlich des isolierten
AP15-Testworkers mit anschließender Prüfung von systemds Neustartzähler,
neuem vollständigem Zyklus und datiertem Abbruchgrund im Dienstjournal.


## Automatischer Wiederanlauf nach Prozessabbruch bestätigt,20.11.2026

Betreiber führt den gezielten SIGKILL-Test ausschließlich am überwachten
AP15-Testworker aus. Sein Prüfer bestätigt erhöhten systemd-Neustartzähler und
einen danach geschriebenen vollständigen Workerzyklus der installierten Version.
Dienstjournal belegt am20.11.2026 um13:22:55+01:00 den Hauptprozessabbruch mit
code=killed/status=9/KILL und um13:23:05+01:00 den geplanten automatischen
Neustart, Zähler1, samt Dienststart. Die konfigurierte Zehn-Sekunden-Pause und
Datierung des Abbruchgrundes sind damit real nachgewiesen.

Der SIGKILL-Grund ist im systemd-Journal belegt; keine zusätzlich beobachtete
Anzeige dieses nicht abfangbaren Signals im App-Wartungsstatus behaupten.
Tatsächlicher Serverboot, reguläres Update, App-Anmeldung/Wiederaufnahme,
Gruppenentzug und weitere Gerätenachtests bleiben separat offen. Nächster Fall:
kontrollierter regulärer Updatepfad auf den dokumentierten kompatiblen Paketstand.


## Regulärer Updatepfad real bestätigt,20.11.2026

Der Betreiber aktualisiert die bestehende isolierte AP15-Dienstinstallation mit
update von a0b8385c701d auf44c7a002899d und bestätigt die Zusammenfassung.
Ausgabe: „Aktualisierung und erster Workerzyklus bestätigt.“ Der erfolgreiche
reguläre Codewechsel und ein neuer vollständiger Zyklus der erwarteten Version
sind damit real belegt. Zielrevision enthält ergänzte Testdokumentation bei
identischem Fachcode. Keine separat beobachtete Prüfung von Nutzdatenbestand,
unklaren Aufträgen oder negativem Update-/Rollbackfall daraus ableiten.

Im Anschluss einmalige gebündelte Paketprüfung von PR35 über ready_for_review
vorbereitet: Android einschließlich Native Room/Compose, echte Java11-Regression
und Modulausschluss; Worker/Werkzeuge und Vertrag. Keine APK in diesem Lauf.
Ergebnis erst nach tatsächlichem Runnerabschluss eintragen. Danach gezielte
App-Anmeldung, Wartungsanzeige, zweites Konto/Gruppenentzug und übernommene
Gerätekorrekturen; AP15 bleibt bis zur Abnahme offen.


## Gebündelte Paketprüfung erfolgreich,20.11.2026

Geprüfter Feature-Head b61d58150a3eff4ad4a4e533f676c184cbef7981,
PR-Mergebaum95efa96bffb3cea2b09140df3d6d57f1c2be2f46.
[Strukturierter Bericht](test-results/ap15-package-2026-11-20.json).

- [Androidlauf44736713578](https://github.com/Bhomas86/Korbiva/actions/runs/44736713578),
  Versuch2:268 Tests einschließlich tatsächlicher Native Room-/Compose-Ausführung,
  Lint, Java11.0.13-Zeitregression und kompilierter Beta-/Stable-Modulausschluss erfolgreich.
  Kontrollschritte bestätigen23 NativeSync- und sechs Compose-Gestenfälle; weitere
  Room-/Compose-Suiten sind im Gesamtumfang enthalten. Kein APK-Build.
- [Workerlauf44736713667](https://github.com/Bhomas86/Korbiva/actions/runs/44736713667):
  171 Worker-Tests,366 projektgebundene Werkzeugtests erfolgreich; acht optionale Auslassungen.
- [Vertragslauf44736713559](https://github.com/Bhomas86/Korbiva/actions/runs/44736713559): erfolgreich.

Erster Androidversuch scheiterte vor Testausführung beim Abruf bekannter
Maven-Abhängigkeiten. Zwei bemängelte originale POM-Adressen wurden danach mit
HTTP200/XML geprüft. Ausschließlich der fehlgeschlagene Androidjob wurde ohne
Quelländerung wiederholt; Worker und Vertrag nicht erneut gestartet. Folgeversuch
vollständig erfolgreich. Erst danach reine Dokumentations-/Nachweisanpassungen.

PR35 ist prüfbereit. Native Ordner-/Geräte-ACL-Schritte sowie Reparatur,
Autostart-Konfiguration, regulärer Neustart, automatischer Wiederanlauf und
reguläres Update bleiben durch die Betreiberberichte bestätigt. Tatsächlicher
Serverboot, neue App-Anmeldung/Wiederaufnahme, Gruppenentzug, App-Wartung und
übernommene Gerätefehler sind noch getrennt zu testen. Negativer Updatefall und
Erhalt unklarer fachlicher Aufträge sind real noch nicht zusätzlich belegt.
Beta13/1013 vorbereitet; keine neue APK, kein Merge, keine AP15-Abnahme oder
Server-/GitHub-Bereinigung. Der dauerhaft signierte Releaseworkflow läuft nur
auf main; vor dem App-Release ist deshalb die Nutzerfreigabe zum Merge von PR35 nötig.


## Beta13-Anmeldetest und vorgemerkte Wartungsbedienung,20.11.2026

Betreiber bestätigt Installation und laufende Beta13. Eigene Nextcloud-Anmeldung
zeigt Konto und den neuen AP15-Testordner. Der erste bestätigte Datenstand wird
in der App nicht geladen; Diagnose meldet in Phase „Bestätigten Serverstand lesen“
einen als Netzwerk/TLS eingeordneten Fehler, Anmeldeanzeige bleibt auf Schritt1/4.
Das ist ein offener Fehler, keine erfolgreiche automatische Geräteanmeldung.

Gezielter Wartungsabruf auf demselben Handy erfolgreich: aktueller Workerstatus
„arbeitet“, installierte Revision44c7a002899d, Datenstand2, letzter vollständiger
Zyklus mit Zeitstempel, kein gespeicherter Workerfehler. Damit sind App-Zugriff
auf die Wartungsdatei und deren verständliche Anzeige real bestätigt; der
fehlschlagende Snapshot-/Katalog-/lokale Cachepfad ist dadurch nicht geprüft.
Aus der Sammelmeldung keine bestätigte TLS-Ursache ableiten.

**Für den nächsten App-Änderungsdurchlauf ausdrücklich vormerken:** Wartungsstand
kopierbar machen (Kopieraktion beziehungsweise auswählbarer Text). Nutzer kann
aktuell nur Screenshot senden. Jetzt ausschließlich dokumentieren, keine APK oder
UI-Korrektur allein dafür starten. Anmeldefehler weiter gezielt lesend eingrenzen.


## Beta14: Anmeldeanalyse und Lesecache,20.11.2026

Betreiber-Lesetest: state/current.json HTTP200/676 Bytes, catalog/current.json
HTTP200/242 Bytes, archive/index.json HTTP200/372 Bytes. Auch der persönliche
Nutzer kann State und Katalog in Nextcloud öffnen. Wartungsabruf auf demselben
Handy funktioniert. Das belegt die jeweiligen Zugriffe, noch keinen erfolgreichen
App-Snapshot-/Katalog-/Speicherpfad oder eine abgeschlossene Geräteanmeldung.

Lokal reproduziert: Eine IOException beim optionalen Ressourcen-Lesecache
unterbricht einen ansonsten gültigen Snapshotabruf. Sowohl künstlich verweigerter
Cachezugriff als auch ein echter Dateisystemfehler (Datei statt Cacheverzeichnis)
scheitern vor der Korrektur. Die App ordnete jede IOException pauschal Netzwerk/TLS
zu. Damit ist ein passender Codefehler nachgewiesen, die konkrete Ursache auf dem
Handy bleibt bis zum Nachtest offen.

Korrektur als gemeinsames App-Folgepaket:

- Ausschließlich der optionale Ressourcen-Lesecache darf bei IOException ausfallen.
  Die App lädt die Ressource erneut vom Server und prüft Hash/Schema wie bisher.
  Sitzungsdatei und Room bleiben zwingend; Fehler dort erlauben keine Bearbeitung.
- Netzwerkfehler erhalten eine feste Ressourcenrolle und Fehlerklasse; lokale
  Ein-/Ausgabe wird getrennt angezeigt. Keine rohen Fehlermeldungen, URLs, Pfade,
  Zugangsdaten oder Nutzinhalte in der Diagnose. Cachewarnung nur im Prozess,
  beim Abmelden gelöscht.
- Nach bestätigter Kontoidentität zeigt die Anmeldung Schritt2/4 statt weiter
  Schritt1/4. Workerstatus allein erlaubt weiterhin keine fachlichen Schreibaktionen;
  die geprüfte Geräte-/UID-Bindung im bestätigten Snapshot bleibt Voraussetzung.
- Die ausdrücklich vorgemerkte Wartungskopie kommt in diese ohnehin nötige
  App-Anpassung: auswählbarer Text und „Workerstatus kopieren“.

Beta14/1014 vorbereitet. Kein Workerwechsel, keine Datenmigration und keine APK
allein aus diesen lokalen Korrekturen. [Lokaler Nachweis](test-results/ap15-app-enrollment-2026-11-20.json).
Vor Geräteabnahme noch gezielt prüfen: Anmeldung im bestehenden AP15-Testordner,
Fortschritt und Synchronisierung, Kopieren der Wartung; bei weiterem Fehler die
neue bereinigte Diagnose auswerten. Die bisherigen offenen AP15-Geräte-/Gruppen-
und Betriebsprüfungen bleiben bestehen; keine Endbereinigung vor Abnahme.

Lokale Paketprüfung:180 JVM-Tests ohne Fehler/Auslassungen und Android Lint
erfolgreich. Native Room-/Compose-Testquellen erfolgreich kompiliert; deren
Ausführung und die tatsächliche Java11-Regression sind damit nicht neu belegt.
Die abschließende gebündelte Runnerprüfung erfolgt einmal am vollständigen
Folgepaket, ohne APK.


### App-Folgepaket vollständig geprüft,20.11.2026

[PR36](https://github.com/Bhomas86/Korbiva/pull/36), geprüfter Head
9b8f3a922b804e44a343e7e0276803fe9f9937d6: einmaliger gebündelter Lauf erfolgreich.
[Android44756077569](https://github.com/Bhomas86/Korbiva/actions/runs/44756077569):
277 Tests einschließlich tatsächlicher Native Room-/Compose-Ausführung, Lint,
Java11.0.13+8 und kompilierter Beta-/Stable-Ausschluss. Kontrollschritt bestätigt
23 NativeSync- und sechs Compose-Gestenfälle, weitere native Suiten enthalten.
[Worker44756077459](https://github.com/Bhomas86/Korbiva/actions/runs/44756077459):
171 Worker-/366 Werkzeugtests, acht optionale Auslassungen.
[Vertrag44756077532](https://github.com/Bhomas86/Korbiva/actions/runs/44756077532):
erfolgreich. Keine APK erzeugt; nach dem geprüften Code ausschließlich Nachweise
aktualisiert. PR36 prüfbereit, noch nicht gemergt. Beta14-Gerätenachtest und
verbleibende AP15-Abnahme bleiben offen; bestehender Worker unverändert.


## Beta14-Gerätenachtest: WebDAV-Ordneranlage,20.11.2026

Betreiber bestätigt erfolgreiche Kopie des aktuellen Workerstatus; laufender
Worker44c7a002899d/Datenstand2 ohne gespeicherten Fehler. Beta14 meldet nun
„Geräteanmeldung · Ein-/Ausgabe“. Persönlicher Anmeldeordner fehlt laut Betreiber.
Damit ist die Anmeldung weiterhin offen. Der optionale Cachefehler ist nicht als
bewiesene Ursache auf dem Handy zu führen.

Konkreter Transportfehler: HttpsWire verwendete HttpURLConnection.setRequestMethod
mit MKCOL. Die Plattformverbindung weist diese WebDAV-Methode lokal mit
ProtocolException ab. Die bisherigen Enrollment-Fakes umgingen diesen Transport.
Korrektur nutzt die bereits vorhandene OkHttp-Abhängigkeit für echte WebDAV-
Methoden. HTTPS-Prüfung, deaktivierte Weiterleitungen und automatische
Verbindungswiederholungen,12s Verbindungs-/Lesegrenze,4MiB/UTF8-Prüfung,
Antwortstatus,Retry-After und unveränderte bedingte Uploadbytes bleiben erhalten.
Auch Schreibtimeout12s. Fachliche Wiederaufnahme/UID-Freigabe unverändert.

Neue Transporttests vergleichen die alte Methodenabweisung mit der tatsächlichen
OkHttp-Requestpipeline (synthetischer Interceptor, kein echter Nextcloud-/TLS-
Nachweis), prüfen MKCOL,exakte UTF8-PUT-Bytes/If-None-Match,423/Retry-After,
Fehlerkörperunterdrückung,ETag,HTTPS und Vordergrundsperre. Beta15/1015 vorbereitet;
kein Workerwechsel. Echte Geräteanmeldung bleibt separat nachzuweisen.

Lokale Prüfung:185 JVM-Tests ohne Fehler/Auslassungen und Android Lint erfolgreich.
Vollständige Room-/Compose-/Java11-Paketprüfung noch offen. Keine APK.

Abschließende Paketprüfung von Code25047aa erfolgreich, einmaliger Lauf ohne APK:
[Android44768297478](https://github.com/Bhomas86/Korbiva/actions/runs/44768297478):
282 Tests einschließlich tatsächlicher Native Room/Compose, Lint, Java11.0.13+8
und kompiliertem Beta-/Stable-Ausschluss.
[Worker44768297541](https://github.com/Bhomas86/Korbiva/actions/runs/44768297541):
171 Worker-/366 Werkzeugtests, acht optionale Auslassungen;
[Vertrag44768297621](https://github.com/Bhomas86/Korbiva/actions/runs/44768297621) erfolgreich.
Danach nur Nachweise ergänzt. PR37 prüfbereit, noch kein Merge oder APK.
Echter Beta15-Anmeldenachtest bleibt offen; Worker unverändert.

## Betreiberprüfung der Geräte und Dienstlast

Der Betreiber bestätigt mit Beta15 automatische Anmeldung, Hinzufügen,
Mengenänderung und Entfernen, App-Neustart, Abgleich mit einem zweiten Konto
sowie Gruppenentzug und Wiederaufnahme bei erhaltenem gemeinsamen Datenbestand.
Im anschließenden Betriebsnachtest meldet der Betreiber Fehler im Zusammenhang
mit einem Update und hohe Rechenlast beider Dienste. Installierte
Nextcloud-/Team-Folders-Versionen, genauer Fehlergrund und CPU-Messwerte für
den Nachtest sind noch ausstehend.

Das Betriebsfolgepaket reduziert wiederholte Arbeit an fertigen Anmeldungen,
DAV-Ordnerprüfungen, Snapshot-Projektionen und lokalen Wartungsschreibvorgängen.
Vorübergehende Startprobleme lassen den Worker mit begrenzter Wartezeit
weiterlaufen. Die Versions- und Freigabeprüfungen gelten weiterhin.
[Wartung und Lastmessung](AP15-INSTALLATION-UND-UPDATE.md).

## Betrieb nach dem Ubuntu-Release-Upgrade, 06.12.2026

Der Betreiber meldet PHP 8.5.4, Nextcloud 35.0.3 und Team Folders 23.0.2.
Nextcloud meldet weder Wartungsmodus noch ausstehendes DB-Upgrade. Der gemeinsame
Testordner wird weiterhin gelistet. Die Geräteanmeldung meldet
`unsupported-nextcloud-version`, die zuletzt am 22.11. geschriebene Registry ist
abgelaufen und der Worker erreicht nach Startfehlern die systemd-Startgrenze.

Die PHP- und Python-Prüfungen berücksichtigen beide konkreten Versionspaare.
Die verwendeten Mount- und ACL-Schnittstellen wurden in den Upstream-Quellen
verglichen. PHP-Syntax und 30 gezielte Python-/PHP-Tests (PHP 8.4) erfolgreich,
einschließlich der Ablehnung versionsfremder und geteilter Anmeldeanfragen in
synthetischen Tests. Die reale Prüfung der Ordner- und Geräterechtbindungen mit
PHP 8.5 folgt vor dem Dienstupdate. Serverwiederanlauf und CPU-Vergleich bleiben
Betreiberprüfungen.
