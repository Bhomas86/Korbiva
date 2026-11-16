# Native Korbiva-App

Stand 16.11.2026: AP11 und AP12-Ergänzungen sind in main integriert. Dieses Verzeichnis enthält die native Compose-/Room-App mit WebDAV-Outbox und Einkaufsoberfläche. Es entstand aus der rekonstruierten lesenden AP10-Verbindungsbeta; es ist keine wiedergefundene frühere vollständige App.

| Build | Kennung | Signierung |
| --- | --- | --- |
| Historisches T15-Release | `de.korbiva.app.connectiontest.beta` | damalige Testsignatur; Release `t15-beta-5` unverändert |
| Aktueller Review-Build (Standard) | `de.korbiva.app.review` | temporär, kein regulärer Updatepfad |
| Permanenter Release (`-Pdistribution=release`) | `de.korbiva.app` | dauerhafter Schlüssel aus `android-release`, kein Debug-Fallback |

Veröffentlichte permanente Beta: [0.2.1-beta.1](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.1), Code `1001`, erfolgreich signiert/geprüft/veröffentlicht. Schlüssel/Sicherung/Secrets sind vom Betreiber bestätigt; S10-Zugriff und Artikelerhalt sind vom Nutzer bestätigt; vollständige Geräte-/Updateabnahme bleibt offen. `release.properties` bereitet inzwischen **0.2.1-beta.2 / Code 1002** mit Stapelübertragung und Wischkorrektur vor; diese Folgeversion ist noch nicht veröffentlicht. [Projektstatus](../docs/PROJEKTSTATUS.md), [Releaseverfahren](../docs/releases/DAUERHAFTE-BETA.md), [Gerätedurchlauf](../docs/AP12-GERAETEDURCHLAUF.md).

## Lokale Prüfung

```bash
./gradlew --no-daemon -ProomIntegrationTests=true :app:testReleaseUnitTest :app:lintRelease :app:assembleRelease
```

Ausgabe: `app/build/outputs/apk/release/app-release.apk`. JDK 21, SDK/target 35, Build Tools 35.0.0, minSdk 31. Ist der Robolectric-Mirror lokal nicht erreichbar, kennzeichnet `-ProomIntegrationTests=false` nur die JVM-Teilprüfung. AP12-CI: 75 Tests einschließlich 21 Room-Fällen, Lint und Review-APK erfolgreich. Keine neue Geräteabnahme daraus ableiten.

Permanente Releases ausschließlich manuell mit `.github/workflows/android-release.yml` auf main bauen. Der Workflow prüft Signatur, App-Kennung, Version und Prüfsumme und veröffentlicht danach ein neues Release. T15-Releasehinweise/TESTANLEITUNG bleiben historische Anleitungen; für aktuelle Handys gilt die AP12-Abnahme.
