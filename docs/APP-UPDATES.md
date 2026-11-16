# Korbiva: Strategie für App-Updates und den Übergang aus der Testphase

Stand 15.11.2026. **Zur Umsetzung beim nächsten Update vom Nutzer angenommen; technische Einrichtung noch offen.** Der nummerierte [Arbeitsplan für das nächste Update](AP11-NAECHSTES-UPDATE.md) enthält Aufwand, Modellzuordnung und schrittweise zu klärende Fragen. Dieser Bericht ändert weder App-Kennung/Signierung noch CI-Geheimnisse, APKs, Gerätefreigaben oder laufende Dienste. Die bereits gemeldeten drei UX-Korrekturen bleiben ein eigener Arbeitsstrang.

## Ziel für Nutzer

Ein normales Update wird **über die vorhandene App installiert**. Kein Deinstallieren, kein erneutes Anmelden und keine neue Gerätefreigabe allein wegen eines Versionswechsels. Listen, Einstellungen, Android-Keystore-Zugang, lokale Gerätekennung, Sequenzzähler und noch ungeklärte Aufträge bleiben erhalten. Bei wirklich ungültigem Nextcloud-Token kann unabhängig vom Update eine erneute Anmeldung nötig werden; die lokale Identität/Outbox darf dadurch nicht zurückgesetzt werden.

Beta und spätere stabile Version können dieselbe Installation aktualisieren. Ein Update benötigt die Zustimmung im Android-Installationsdialog. Zunächst verteilen wir geprüfte APKs kontrolliert; automatische Installation wird nicht versprochen.

## Befund im vorhandenen Quellstand

- Die derzeitige AP-11-App verwendet `de.korbiva.app.ap11.dev`, Version `0.2.0-ap11-dev`.
- `android-connection-beta/app/build.gradle.kts` signiert Release mit dem Android-Debug-Keystore des jeweiligen Build-Rechners. Der GitHub-Workflow sichert keinen dauerhaften privaten Signierschlüssel. Verschiedene Runner haben daher unterschiedliche Signaturen.
- `versionCode` stammt optional aus `BETA_VERSION_CODE`, sonst aus dem festen Wert 1. Der aktuelle AP-11-Workflow setzt diese Variable nicht. Eine verbindliche aufsteigende Release-Vergabe fehlt.
- Room speichert Geräteidentität, Sequenzen und Outbox im No-Backup-Verzeichnis; der Keystore schützt den Konto-Token. Android-Backup und Datenübertragung sind im Manifest ausgeschaltet. Eine Deinstallation ist deshalb **kein** Updateverfahren: lokale Identität und ungeklärte Aufträge könnten verlorengehen.
- Die bestehenden Test-/Signaturhinweise bleiben als historische Beschreibung der ausgelieferten APKs gültig. Die neue Strategie darf nicht als bereits implementierte Updatefähigkeit ausgegeben werden.

## 1. Eine dauerhafte App-Identität

**Empfehlung:** Die erste dauerhaft signierte Beta bereits mit der vorgesehenen endgültigen Kennung **`de.korbiva.app`** veröffentlichen. Beta ist der Versions-/Freigabestatus, keine bei jedem Arbeitspaket neue App-Kennung. Sichtbarer Name beispielsweise „Korbiva“, Beta-Hinweis im Profil/Versionsnamen.

Folgende Beta-Versionen und die spätere Version 1.0 behalten **dieselbe Kennung und denselben Signierschlüssel**. Dadurch ist der Wechsel Beta → stabil ein normales Update. Ein späterer Wechsel zurück in den Betakanal setzt einen neueren zulässigen Build voraus; keine ältere APK über neuere Daten installieren.

Die derzeitige AP-11-Test-App und die T15-Verbindungsbeta haben andere Kennungen. Sie können während des einmaligen Übergangs neben der neuen App installiert bleiben. Eine langfristig zusätzlich benötigte experimentelle Vorschau müsste ausdrücklich als getrennte Installation behandelt werden; sie ist nicht der reguläre Updatekanal.

## 2. Dauerhafte Signierung

Android prüft die App-Kennung und die Signatur. Eine fremd signierte APK kann die bestehende Installation nicht regulär aktualisieren. Eine mögliche spätere kontrollierte Android-Signierschlüsselrotation ist ein eigenes Release-Verfahren; sie ist keine Lösung für einen bereits verlorenen alten Schlüssel.

Für die dauerhafte App wird ein eigener, langfristig gültiger Release-Schlüssel erzeugt. Sein privater Keystore bleibt außerhalb des Repositorys. Schlüssel/Passwörter dürfen nicht in Quelltext, APK, Logs, Chat, Prüfarbeitskopien oder Actions-Artefakten landen. Der öffentliche Zertifikatsfingerabdruck wird dagegen als Referenz dokumentiert und vor jedem Release geprüft.

Verwahrung – **vom Nutzer konkret festgelegt:** geschützte GitHub-Secrets für das Bauen, Passwortmanager für die dauerhafte Sicherung von Schlüsseldatei und Zugangsdaten. Einrichtung und Wiederherstellungsprobe stehen noch aus.

- Zuständiger Schlüsselinhaber/Projektbetreiber festlegen; Wiederherstellungsanleitung dokumentieren.
- Verschlüsselter Keystore plus Zugangsdaten gesichert verwahren, zusätzlich eine geprüfte Sicherung **außerhalb des Build-Rechners und des Nextcloud-LXC**. Ein einzelnes GitHub-Secret ist keine unabhängige Sicherung.
- Für den freigegebenen GitHub-Releasejob geschützte Secrets verwenden, etwa `ANDROID_SIGNING_KEYSTORE_BASE64`, `ANDROID_SIGNING_STORE_PASSWORD`, `ANDROID_SIGNING_KEY_ALIAS`, `ANDROID_SIGNING_KEY_PASSWORD`. Base64 ist nur Transportkodierung, keine Verschlüsselung; die Vertraulichkeit kommt vom Secret-Speicher und dessen Zugriffsschutz.
- Schlüssel nur in einem geschützten Releasejob eines überprüften Commits/Tags bereitstellen. Keine dauerhaften Signiergeheimnisse in PR-Jobs oder beim Ausführen ungeprüften PR-Codes verwenden. Auf dem Runner nur temporär mit engen Dateirechten entpacken, anschließend entfernen; nicht cachen oder hochladen.
- Release bei fehlendem Schlüssel oder abweichendem Zertifikat abbrechen. **Kein stiller Rückfall auf eine neue Debugsignatur.** PR-Prüfungen bleiben ohne diesen Schlüssel und erzeugen keine regulär zu installierenden Release-Updates.

Vor der Einrichtung einmalig prüfen, ob der private Schlüssel der konkret installierten alten APK noch verfügbar ist. Der Zertifikatsbericht oder die APK allein enthalten ihn nicht. Ein passendes öffentliches Zertifikat erlaubt keine Neusignierung. Ein nicht gesicherter, inzwischen beendeter GitHub-Runner ist kein verlässlicher Aufbewahrungsort. Der empfohlene Wechsel zur endgültigen App-ID benötigt diesen alten Schlüssel nicht.

## 3. Verbindliche Versionsvergabe

Zwei getrennte Angaben:

| Angabe | Beispiel | Zweck |
| --- | --- | --- |
| `versionName` | `0.2.1-beta.1`, später `1.0.0` | Für Menschen lesbare Version |
| `versionCode` | 1001, 1002, 1003 | Android-Reihenfolge, bei jeder veröffentlichten APK höher |

Für einen stabilen Updatekanal verwenden wir **streng steigende** Codes, auch für Hotfixes und Wechsel zwischen Beta/stabil. Keine nur an ein einzelnes Workflow-`run_number` gebundene Zählung, die beim Wechsel des Workflows kollidieren kann. Eine kleine versionierte Release-Metadatendatei erhält den nächsten Code; CI prüft vor Veröffentlichung gegen die bereits freigegebenen Codes. Wiederholung desselben Releases erzeugt keinen unkontrollierten zweiten Inhalt unter derselben Versionskennung. Android akzeptiert unter Umständen auch gleiche Codes; für unsere nachvollziehbaren Releases verlassen wir uns darauf nicht.

Jede Veröffentlichung dokumentiert Version, Code, App-ID, Quellcommit, öffentlichen Signaturfingerabdruck, APK-SHA-256, unterstützte Android-Versionen und unterstützten Worker-/Protokollstand. Die Zahlen 1001 ff. sind ein Vorschlag, noch keine vergebenen Releases.

## 4. Verteilung und Installation

**Erste Stufe: private GitHub-Releases.** Freigegebene Betas als Prerelease, stabile Fassungen als reguläres Release mit APK, Prüfsumme und kurzen Versionshinweisen. Actions-Artefakte dienen der Prüfung und laufen ab; sie ersetzen kein dauerhaft auffindbares Releasearchiv. Vor jedem Release Tests/Lint/Build, Signatur- und Versionsprüfung sowie passende Updateprüfungen ausführen.

Für private Releases benötigen Downloader berechtigten GitHub-Zugang. Alternativ kann der Betreiber die unveränderte signierte Release-APK kontrolliert als Datei an das zweite Handy weitergeben. Keine GitHub-Administrator-Tokens in der App hinterlegen und keinen öffentlichen Update-Endpunkt ungefragt einführen. APKs außerhalb des fachlichen Sync-Ordners verteilen; kein Worker-Auftrag und kein `assets/`-Logobestand für Updatepakete missbrauchen.

Nutzerablauf: Release öffnen → APK laden → auf dem Handy öffnen → Android bietet „Aktualisieren“ → App neu öffnen. Android kann zunächst eine Freigabe für Installationen aus der verwendeten Quelle verlangen. Die Quelle muss nicht dauerhaft Schreib- oder Kontorechte in Korbiva erhalten.

Später optional: Hinweis „Neue Version verfügbar“ mit Versionshinweisen und Link zum Download. Prüfungen nur im Vordergrund entsprechend der bestehenden App-Regel; kein unerwarteter Hintergrunddienst und kein stilles Installieren. Bei einem privaten GitHub-Repository muss der Zugang zu den Metadaten dafür erst sauber gelöst werden. Ein Store-Kanal ist eine spätere Verteilungsentscheidung, kein notwendiger erster Schritt. Vor Play-App-Signing muss die Weiterführung derselben App-Signatur für bereits verteilte APKs gesondert geplant werden.

## 5. Daten und Synchronisierung bei Updates

Normale Updates behalten den App-Datenbereich. Damit das praktisch funktioniert:

- Bei Room-Schemaänderungen eine explizite, getestete Migration mit exportierten Ausgangs-/Zielschemata liefern. Kein `fallbackToDestructiveMigration` für reale Konten/Outbox verwenden.
- Geräte-UUID, `nextSequence`, eingefrorene Operation-IDs/Bytes, Receipt-/Konfliktstatus und Abhängigkeiten müssen erhalten bleiben. Keine neuen IDs wegen einer App-Versionsnummer und keine doppelte Übertragung als neue Mutation.
- Keystore-Alias und Entschlüsselungsformat erhalten oder gezielt migrieren. Ein Update darf einen weiterhin gültigen Token nicht routinemäßig löschen. Sicherheitsbedingte Tokenablehnung und fehlende Rechte weiterhin korrekt behandeln.
- Nur den verifizierten Serverstand als bestätigt anzeigen; ausstehende schnelle Planung bleibt auch beim Update als ausstehend gekennzeichnet. Updatebedingter App-Neustart setzt die dauerhafte Auftragsklärung bei aktivem Vordergrund fort.
- Ändert sich der Sync-Vertrag, eine explizite Kompatibilitäts-/Capability-Prüfung vor neuen Schreibaufträgen vorsehen. Ein inkompatibler Worker muss zu einer verständlichen Meldung führen, nicht zu geratenen Payloads oder Datenverlust. Für die drei aktuellen UX-Korrekturen ist voraussichtlich kein Worker-Update nötig.

App und Worker sind getrennte Komponenten. Ein App-Update installiert oder startet keinen Serverdienst und ändert keine Nextcloud-ACLs. Reguläre App-Updates behalten dieselbe Gerätekennung, daher ist dabei keine erneute Gerätefreischaltung erforderlich.

## 6. Einmaliger Übergang von der jetzigen Test-App

Der Übergang ist **kein normales In-place-Update**, weil die aktuelle Test-App eine andere Kennung und keinen verlässlich gesicherten Release-Schlüssel hat. Empfohlen ist die neue dauerhaft signierte App unter `de.korbiva.app`, zunächst als Beta. Sie installiert neben der bisherigen `de.korbiva.app.ap11.dev`.

Geplanter Ablauf:

1. Dauerhaften Schlüssel, Release-Konfiguration und Wiederherstellung einrichten; eine erste geprüfte APK und einen konkreten Übergabeplan bereitstellen.
2. In der bisherigen App alle gestarteten Aufträge fachlich klären: Outbox leer, keine ungeklärten Uploads/Receipts, Konflikte geprüft. Eine bestätigte Serverliste allein beweist nicht, dass die lokale Warteschlange leer ist. Ohne verlässlichen Nachweis nicht deinstallieren.
3. Bestehenden Serverbestand, Geräte-/UID-Zuordnungen und Journal sichern. Die aktuelle Worker-Instanz und der fachliche Dataset bleiben erhalten. Keine neue leere Datenbank und keinen neuen Einkaufsbestand anlegen.
4. Neue dauerhaft signierte Beta parallel installieren, mit dem jeweils eigenen Nextcloud-Konto am bestehenden Bestand anmelden. Wegen der neuen App-Installation entstehen **einmalig neue Gerätekennungen**. Diese gezielt provisionieren, zuordnen und deren effektive Rechte prüfen. Keine alten Geräte-UUIDs/Sequenzzähler manuell in der neuen App nachbauen.
5. Bestätigten Dataset/Serverstand auf beiden Handys vergleichen und die neue App prüfen. Alte Installation währenddessen aufbewahren, aber keine gleichzeitige weitere Planung im auslaufenden Client beginnen. Die alte lokale Outbox wird ohne ausdrücklich implementierte Migration **nicht** automatisch in das andere App-Paket übernommen.
6. Erst nach erfolgreicher Übergabe die alte Test-App gerätespezifisch abmelden und bei Bedarf entfernen. Ihre alten Server-ACKs/Journal-/Receipt-Daten nicht als Teil einer App-Deinstallation löschen. Keine pauschale Testordnerbereinigung.
7. Ab dann dieselbe dauerhafte App mit demselben Schlüssel aktualisieren. Kein erneutes Provisionieren pro Beta oder Bugfix. Der spätere Wechsel von Beta zur fertigen Version benötigt ebenfalls keine neue App-ID.

Eine sichere lokale Export-/Importfunktion für offene Aufträge wäre eine zusätzliche Implementierung mit eigenen Schutz- und Recoverytests. Sie ist nicht vorhanden und wird hier nicht vorausgesetzt. Der bestätigte gemeinsame Bestand wird über Nextcloud wieder geladen; Zugang und lokale Identität müssen beim einmaligen Paketwechsel bewusst neu eingerichtet werden.

## 7. Abnahme und Fehlerbehebung

Vor dem ersten regulären Update zwei tatsächlich veröffentlichbare Fassungen bauen: ältere dauerhaft signierte APK installieren, anmelden und Geräte-ID festhalten; danach neuere APK **darüber installieren**. Auf beiden Zielhandys prüfen:

- Android bietet Update statt zweiter Installation/Signaturfehler.
- Konto/Keystore, Geräte-ID und Sequenzzähler bleiben erhalten; keine neue Serverfreigabe.
- Listen, Darstellungseinstellung und bestätigter Bestand bleiben erhalten.
- Offener/unklarer Auftrag übersteht Update und Neustart mit exakt derselben ID/Bytes, ohne Doppelkauf. Ablehnungen und Abhängigkeiten bleiben sichtbar.
- Alle unterstützten Room-Ausgangsversionen migrieren; unerwartetes Schema bricht ohne Datenlöschung ab.
- App-Unterbrechung, Offline-Start und inkompatibler Worker werden sicher behandelt.

Bei einem fehlerhaften Release Auslieferung stoppen und einen korrigierten Build mit **höherem Code** bereitstellen. Keine Standardanweisung „alte APK darüber installieren“, „App-Daten löschen“ oder „deinstallieren und neu anmelden“. Room-Downgrade und Server-Restore sind keine normale Rückrollstrategie; fachlich vorwärts korrigieren und ungeklärte Aufträge bewahren.

## 8. Konkrete Umsetzungspakete

| Paket | Ergebnis | Abhängigkeit |
| --- | --- | --- |
| Dauerhafte Identität/Signierung | Endgültige App-ID, Schlüsselinhaber, Keystore-Sicherung, Zertifikatsreferenz, geschützte Secrets | Betreiberentscheid über Vorschlag und Schlüsselverwahrung |
| Release-Pipeline | Aufsteigende Codes, geprüfte signierte APK, Releasearchiv, Metadaten und kein Debug-Fallback | Dauerhafter Schlüssel |
| Daten-/Updateprüfung | Room-Migrationen und echte Installations-Updates mit Identitäts-/Outbox-Nachweis | Zwei dauerhaft gleich signierte Builds |
| Einmaliger Geräteübergang | Neue Installation neben der Test-App, klärbare alte Outbox, neue Geräteprovisionierung | Erste geprüfte dauerhafte Beta |
| Komfort später | Optionaler Updatehinweis, Downloadzugang, gegebenenfalls Store | Nutzbarer stabiler Updatekanal |

Diese Strategie ist unabhängig davon nötig, ob die aktuelle UI-Korrektur klein oder die Planungsschlange größer wird. Die Schlüssel-/Releasebasis sollte **vor der nächsten regulär weiterzuverwendenden Beta** umgesetzt werden, damit nicht mit jedem Zwischenbuild eine neue Testidentität entsteht. Bisher weder Keystore erzeugt/übertragen noch neue App-Kennung oder Veröffentlichungsworkflow aktiviert.
