# Korbiva – Android-Grundgerüst bauen und prüfen

**Stand:** 13.11.2026 · AP-04
**Umfang:** Native Kotlin-/Compose-App als lokale Vorschau mit künstlichen Listenübersichten, Navigationszielen und Lade-/Fehlerzuständen. Artikelbearbeitung, Kaufaktionen, Ranking und echte Nextcloud-Anbindung folgen in den jeweiligen Paketen. Kein Zugriff auf private Server.

Aktueller Vorschlag für dauerhafte Signierung, Releaseverteilung und den Übergang aus der heutigen Test-App: [APP-UPDATES.md](APP-UPDATES.md). Die folgenden AP-04-Werkzeug-/APK-Angaben bleiben historisch.

## Fest gepinnte Werkzeugkette

| Bestandteil | Version |
| --- | --- |
| Gradle Wrapper | 8.13, Distribution mit SHA-256 im Wrapper geprüft |
| Android Gradle Plugin | 8.13.2 |
| Kotlin / Compose-Compilerplugin | 2.2.21 |
| Compose BOM | 2025.10.01 (UI 1.9.4, Material 3 1.4.0) |
| Activity / Lifecycle / Navigation | 1.11.0 / 2.9.4 / 2.9.5 |
| Coroutines | 1.10.2 |
| SDK | minSdk 31, compileSdk/targetSdk 36, Build Tools 35.0.0 |
| Java | JDK 21 für diesen Build, Bytecodeziel Java/Kotlin 17; AGP unterstützt ab JDK 17 |

Bewusst ein stabiler, festgelegter kompatibler Satz; keine dynamischen Versionsangaben. Die [AGP-8.13-Kompatibilität](https://developer.android.com/build/releases/agp-8-13-0-release-notes) nennt Gradle 8.13, JDK ab 17 und maximal API 36.1. Kotlin 2.2.21 liegt innerhalb der unterstützten Compilerfamilie. Compose-Abhängigkeiten über die [offizielle BOM](https://developer.android.com/develop/ui/compose/bom) abgestimmt; konkrete Artefaktversionen im offiziellen Maven-Repository geprüft.

Android 17 ist [offiziell API 37](https://developer.android.com/about/versions/17/setup-sdk). Das ist die S25-Zielgerätversion, **kein bereits bestandener Kompatibilitätstest**. Das Grundgerüst kompiliert bewusst gegen das von AGP 8.13 unterstützte API 36, benötigt keine Android-17-exklusiven APIs und muss vor Auslieferung zusätzlich auf Android 17 geprüft werden. Eine spätere Anhebung von targetSdk ist eine bewusste Werkzeug-/Verhaltensänderung.

## Lokaler Build

Voraussetzungen: JDK 21, Android Command-line Tools, SDK-Plattform `platforms;android-36`, `build-tools;35.0.0`, Platform Tools und akzeptierte Android-SDK-Lizenzen. SDK-Verzeichnis ausschließlich lokal über `ANDROID_HOME` oder ignorierte `local.properties` mit `sdk.dir` zuordnen.

```bash
./gradlew :app:assembleLocalDebug :app:testLocalDebugUnitTest :app:lintLocalDebug
```

Ergebnis: `app/build/outputs/apk/local/debug/app-local-debug.apk`.

Nur Datenquellenvariante `local` ist bisher angelegt. App-ID `de.korbiva.app.dev`, Name „Korbiva Vorschau“, Debugsignatur. Lokale Release-Varianten sind deaktiviert. Diese Vorschau ist eine separate Installation; eine spätere produktive APK nutzt `de.korbiva.app` und einen außerhalb des Repositorys verwahrten, dauerhaft gesicherten Release-Schlüssel. Keine Behauptung, dass die Debugsignatur spätere Release-Updates erlaubt.

Die Vorschau fordert **keine INTERNET-Berechtigung** an und registriert keine Hintergrunddienste. Android-Backup ist deaktiviert. Nur die nicht geheime Darstellungseinstellung System/Hell/Dunkel wird lokal gespeichert. Keine Konten, Serveradressen oder Tokens konfigurieren.

## Start- und Navigationstest

Mit gestartetem Emulator oder ausdrücklich verbundenem Testgerät:

```bash
./gradlew :app:installLocalDebug
adb shell am start -W -n de.korbiva.app.dev/de.korbiva.app.MainActivity
./gradlew :app:connectedLocalDebugAndroidTest
```

Tests prüfen den echten Activity-Start, die getrennten Wege Vorbereitung/Einkaufen, Darstellung nach Activity-Neuerstellung und das Fehlen der Netzwerkberechtigung. Unit-Tests prüfen Fehler → erneuter Abruf und verhindern überlappende Ladeaufrufe. Das sind keine Tests der späteren Einkaufs-/API-Fachlogik.

## Gestaltung und Paketgrenzen

Das Grundgerüst nutzt die dokumentierten Grün-/Mint-Grundfarben, skalierende Material-Typografie und eine zentrale Wagen-Vektorgrafik. Es ist **keine neue visuelle Freigabe** oder exakte Rekonstruktion des akzeptierten Mockups. Die Original-Startseite und sieben rekonstruierte HTML-Ansichten liegen inzwischen unter [ui-references](ui-references/README.md); vor AP-06 ansehen. AP-04 führt kein ungefragtes Redesign eingefrorener Bereiche durch, sondern stellt Navigations- und Themenkomponenten bereit.

Künstliche Listenprojektion und `PreviewRepository` dienen nur der Hülle. Vollständige Fachtypen, Mutationen und simulierte Konflikte kommen in AP-05; Screens in AP-06 bis AP-08. Der Datenquellenadapter ist getrennt von ViewModel/Compose, und die UI enthält keine Tables-Endpunkte.

## Prüfstand dieses Pakets

**Abgeschlossen am 13.11.2026:** APK-Build, zwei Unit-Tests und drei instrumentierte Tests auf Android 12 erfolgreich; Lint ohne Fehler mit sechs Hinweisen. APK-Signatur verifiziert. Vollständiger Umfang und Grenzen: [Prüfbericht AP-04](PRUEFBERICHT-AP04.md). Android 17 und Samsung-Geräte noch nicht geprüft; Original-Designreferenz weiterhin vor genauer visueller Umsetzung zuzuordnen. Keine Actions gestartet.

In dieser Cloud-Umgebung das vollständige vorbereitete JDK unter `/workspace/.korbiva/jdk-21.0.13` verwenden; die systemweite Java-Laufzeit enthält keinen `javac`. SDK und Gradle-Cache liegen unter `/workspace/.korbiva/android-sdk` bzw. `/workspace/.korbiva/gradle-home`. `JAVA_HOME`, `ANDROID_HOME` und `GRADLE_USER_HOME` lokal setzen. Proxy-/CA-Einstellungen der Umgebung für Java/Gradle beibehalten und bei Bedarf lokal konfigurieren, nicht als App-Serverwerte oder Secrets in Git aufnehmen.

Der Gradle-Test-Runner kann die Vorschau nach Testende entfernen. Zum manuellen Betrachten danach `:app:installLocalDebug` und den Startbefehl erneut ausführen.

**Fortschreibung nach AP-05 / Designabgleich:** 40 Unit-Tests im [AP-05-Bericht](PRUEFBERICHT-AP05.md) nachgewiesen. Die früher hier noch als fehlend genannte Designreferenz ist nun vorhanden. Sync-API v1 ersetzt die frühere Tables-Adapterplanung; Room/FakeSyncTransport folgen in AP-05a. Die AP-04-Prüfungen oben bleiben historische Nachweise.

## Lokale Sync-Grundlage AP-05a

Room 2.8.3 und Gson 2.13.2 sind gepinnt; Kotlin kapt verwendet denselben Kotlin-Stand 2.2.21. Room-Schema v1 unter `app/schemas/` versioniert. Zusätzliche Vertrags-/Koordinatortests laufen mit der bestehenden Unit-Suite, die echten Datei-/Transaktionsprüfungen mit `connectedLocalDebugAndroidTest`. Die Zwei-Prozess-Prüfung ist separat im [AP-05a-Bericht](PRUEFBERICHT-AP05A.md) beschrieben.

Die lokale Variante enthält ausschließlich künstliche `contracts/sync-v1`-Fixtures. `MainActivity` aktiviert den Fake-Transport nur während ihres Vordergrund-Lebenszyklus. Die Room-Datenbank ist kein Worker und die bisherige Domain-Vorschau bleibt bis zur abgestimmten Entitätsprojektion getrennt. [Übergabe und Vertragslücken](SYNC-V1-UEBERGABE-AP05A.md).

## Listenübersicht und Vorbereitung AP-06

Reaktive native Oberfläche auf der künstlichen Fachquelle; der eigene v1-Cache bleibt getrennt. [Prüfbericht mit Screenshots, Testbefehlen und Grenzen](PRUEFBERICHT-AP06.md). Acht reguläre Android-UI-Fälle und ein ausdrücklicher Plattform-IME-Einzellauf auf vorab eingestelltem Testemulator (font_scale 1.3) nachgewiesen. Der IME-Sonderfall läuft im Standardlauf nicht ungefragt; keine globale Gerätekonfiguration während eines laufenden UI-Tests ändern. Room-Sonderfälle aus AP-05a behalten ihre eigenen Voraussetzungen.

Falls Lint beim gleichzeitigen Auflösen von Kotlin-Testquellen intern abstürzt, Testkompilierung abschließen und `./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:lintLocalDebug` separat ausführen. Prüfungen nicht deaktivieren. In AP-06 bestand dieser separate Lauf vollständig.

## AP-10: getrennte Verbindungsvorschau

`localDebug` (`de.korbiva.app.dev`) bleibt die künstliche Einkaufsvorschau ohne INTERNET-Berechtigung. `connectedDebug` (`de.korbiva.app.connectiontest`, Anzeigename „Korbiva Verbindungstest“) ist separat installierbar, besitzt INTERNET und startet mit leeren HTTPS-/Syncordner-Feldern. Keine echten Hosts, Konten oder Passwörter vorbelegt. Nur Browseranmeldung, OCS-Kontoabfrage und Snapshot-GET; Einkaufsansicht bis zum vollständigen Fachvertrag gesperrt. Kein Produktionsbuild.

```bash
./gradlew :app:assembleConnectedDebug :app:installConnectedDebug
adb shell am start -W -n de.korbiva.app.connectiontest/de.korbiva.app.MainActivity
./gradlew :app:connectedConnectedDebugAndroidTest
```

APK: `app/build/outputs/apk/connected/debug/app-connected-debug.apk`. Gemeinsame AP-10-Gerätetests liegen in `androidTest`, bisherige lokale UI-/Room-Tests in `androidTestLocal`, der reale Verbindungsstart in `androidTestConnected`. Vertragsfixtures sind Testassets; die verbundene App enthält keine Fake-Snapshot-Assets. Testzugänge der Gerätetests sind rein künstlich und kontaktieren keinen Server.

Anmeldung öffnet den Systembrowser. Nach Rückkehr wird ausschließlich im Vordergrund weitergeprüft. App-Passwort verschlüsselt im Android-Keystore/No-Backup-Verzeichnis; Poll-Token nur im RAM. Zur Abmeldung wird zuerst der eigene lokale Verbindungsbestand entfernt und anschließend der gerätespezifische Tokenwiderruf versucht. Nicht bestätigten Widerruf zeigt die App an. Weitere Grenzen und Prüfstand: [AP-10-Bericht](PRUEFBERICHT-AP10.md).

Nach dem erstmaligen Umzug der Gerätetests in die Flavor-Quellen lieferte der bestehende Kotlin-Build-Cache einen unvollständigen alten Testbestand zurück. Quellenliste war korrekt; falls der Runner eine vorhandene Testklasse nicht findet, die betroffene Kompilierung einmal vollständig erneuern und anschließend mit derselben Inkremental-Einstellung testen:

```bash
./gradlew --offline --no-daemon --max-workers=1 --no-build-cache --rerun-tasks \
  -Pkotlin.incremental=false :app:compileLocalDebugAndroidTestKotlin
./gradlew --offline --no-daemon --max-workers=1 -Pkotlin.incremental=false \
  :app:connectedLocalDebugAndroidTest \
  -Pandroid.testInstrumentationRunnerArguments.class=de.korbiva.app.AppStartupTest
```

Keinen erfolgreichen Lauf ohne betroffene Änderung wiederholen. Der allgemeine Build-Cache bleibt aktiviert; diese Befehle sind eine gezielte Reparatur des lokalen Testbestands, keine neue CI-Pflicht.
