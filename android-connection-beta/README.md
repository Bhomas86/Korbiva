# Korbiva Android: AP-11-Entwicklungsstand

Der aktuelle Quellstand entwickelt die geprüfte AP-10-Verbindungsbeta zur nativen Einkaufs-App weiter: **[Umfang, Prüfungen und verbleibende Arbeiten](../docs/AP11-NATIVE-INTEGRATION.md)**. Eigene Installation `de.korbiva.app.ap11.dev`; die bisherige T15-Beta wird dadurch nicht ersetzt. Der neue Workflow `ap11-android.yml` baut Entwicklungsartefakte einschließlich Room-Neustarttests, ohne automatisches Release oder Deployment.

Die folgenden Angaben dokumentieren ausschließlich den historischen T15-Release-Stand `t15-beta-5`, nicht den aktuellen AP-11-Quellstand.

# Korbiva: rekonstruierte T-15-Verbindungsbeta

Neue, begrenzte native Kotlin-/Compose-Testapp vom 15.11.2026. **Keine Wiederherstellung der ursprünglichen AP-10/AP-11-APK.** Deren vollständiger Quellcode war in keinem der zwölf vorhandenen GitHub-Branches enthalten. Referenzen: `docs/ANDROID-BUILD.md`, `docs/tests/ANDROID-ABNAHME.md` und T-15 im Testkatalog auf `test/worker-domain-preview`, Commit `5ec6e0b`.

## Umfang

- Individuelle HTTPS-Basisadresse und relativen freigegebenen Syncordner eingeben.
- Nextcloud Login Flow v2 im externen Browser; in der App kein Benutzerpasswort eingeben. Nach Autorisierung manuell zur App zurückkehren. Der kurzfristige Poll-Token bleibt nur im RAM und verfällt lokal nach zehn Minuten.
- Konto über OCS prüfen. Die verifizierte OCS-UID bestimmt den DAV-Pfad, der Loginname nur die Basic-Authentisierung.
- `state/current.json` mit ETag abrufen und Schema, vollständige Arrays, Version, ACK-Folge und Modellmarker prüfen. Bei Modell 1 Dataset, Zähler und Geschäftsnamen anzeigen; Legacy-Daten nur als Verbindungsmetadaten.
- Token, Profil und unveränderten Snapshot AES-GCM-verschlüsselt mit Android Keystore und atomarer Datei im No-Backup-Verzeichnis speichern. Kein ungeschütztes Token in Einstellungen, Logs, Build-Konfiguration oder Backups.
- Nur im Vordergrund lesen. Im Hintergrund keine neuen Requests; ein bereits laufender HTTP-Aufruf darf bis zum Timeout auslaufen. Offline bleibt der bestätigte Cache als veraltet gekennzeichnet sichtbar.
- Bei HTTP 401 lokale Kontodaten entfernen; bei 403/404 Daten-Cache entfernen. Bei Logout zuerst lokale Daten entfernen, dann den eigenen App-Token per OCS widerrufen. Nicht bestätigten Widerruf ausdrücklich anzeigen.

## Bewusste Paketgrenzen

Diese App besitzt keine Inbox-Schreibfunktion, Room-Outbox, Presence, Einkaufsaktionen, Logosynchronisation oder automatische Ordnersuche. Der relative Ordner muss bekannt sein. Sie rekonstruiert den lesenden Verbindungsnachweis und ersetzt nicht die vollständige Korbiva-Oberfläche oder AP-11/12. Der bestätigte Cache ist hier eine verschlüsselte Datei; die spätere vollständige App bleibt laut Architektur auf Room/Outbox ausgelegt.

Die neue Kennung `de.korbiva.app.connectiontest.beta` installiert **neben** `de.korbiva.app.connectiontest` und `de.korbiva.app.dev`. Keine Migration oder Updatefähigkeit der alten APK behaupten. Die rekonstruierten Oberflächen verändern keine eingefrorenen Einkaufsbildschirme.

## Build und Prüfung

Verifizierte verfügbare Werkzeugbasis für diese eigenständige Rekonstruktion: JDK 21, Gradle 8.13 mit SHA-256-gepinnter Distribution, AGP 8.9.1, Kotlin 2.1.20, SDK/target 35, Build Tools 35.0.0, minSdk 31, Compose BOM 2025.04.01. Dies ist nicht die in älteren AP-Berichten angegebene andere Werkzeugkombination. Android-12- und Android-17-Geräteabnahme ist weiterhin offen.

```bash
cd android-connection-beta
./gradlew --no-daemon :app:testReleaseUnitTest :app:lintRelease :app:assembleRelease
```

APK: `app/build/outputs/apk/release/app-release.apk`. Der Release-Build ist nicht debuggable und trägt eine **Testsignatur** aus der außerhalb des Repos liegenden Android-Debug-Keystore. Keine Schlüssel im Repo. Lokaler Build und GitHub-Runner besitzen unterschiedliche Schlüssel. CI erzeugt pro frischem Runner eine neue Testsignatur; spätere Builds sind daher **kein garantierter Updatepfad**. Diese Beta dient T-15, nicht dem T-17-Nachweis. Bei einem späteren Signaturwechsel muss diese separate Testapp nach Dokumentation der Ergebnisse abgemeldet/deinstalliert werden; eine produktive App bleibt unberührt. Dauerhafte private Betas benötigen anschließend einen geschützten stabilen Signierschlüssel.

Der Workflow `.github/workflows/connection-beta.yml` prüft die App und erstellt beim Push auf `beta/t15-connection` ein GitHub-Prerelease mit APK, SHA-256, Signaturbericht, Quellcommit und Testanleitung. Nur der separate Veröffentlichungsjob erhält `contents: write`; der Build enthält keine Nextcloud-Zugänge. Keine Produktivinstallation, kein Worker-Deployment und keine AP-Abnahme durch den Build.

Die JVM-Tests prüfen URL-/Identitätsgrenzen, JSON-Mehrdeutigkeit, Snapshot-/ACK-Rollback, Modellmarker, ETag/304, Weiterleitungen, Pollingstatus, Rate-Limit-Weitergabe und Tokenwiderruf. Sie beweisen keine echte Browseranmeldung, Keystore-Nutzung auf Samsung oder Gerätesynchronisation. Diese Nachweise werden mit [TESTANLEITUNG.md](TESTANLEITUNG.md) erhoben.
