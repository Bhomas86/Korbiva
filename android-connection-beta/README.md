# Native Korbiva-App

Stand 16.11.2026: AP11 und AP12-Ergänzungen sind in main integriert. Dieses Verzeichnis enthält die native Compose-/Room-App mit WebDAV-Outbox und Einkaufsoberfläche. Es entstand aus der rekonstruierten lesenden AP10-Verbindungsbeta; es ist keine wiedergefundene frühere vollständige App.

| Build | Kennung | Signierung |
| --- | --- | --- |
| Historisches T15-Release | `de.korbiva.app.connectiontest.beta` | damalige Testsignatur; Release `t15-beta-5` unverändert |
| Aktueller Review-Build (Standard) | `de.korbiva.app.review` | temporär, kein regulärer Updatepfad |
| Permanenter Release (`-Pdistribution=release`) | `de.korbiva.app` | dauerhafter Schlüssel aus `android-release`, kein Debug-Fallback |

Veröffentlichte permanente Beta: [0.2.1-beta.2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2), Code `1002`, erfolgreich signiert/geprüft/veröffentlicht. Schlüssel/Sicherung/Secrets sind vom Betreiber bestätigt; S10-Zugriff und Artikelerhalt sind vom Nutzer bestätigt; vollständige Geräte-/Updateabnahme bleibt offen. Diese Folgeversion enthält Stapelübertragung und Wischkorrektur aus PR #20. Der laufende S10-Nachtest meldet noch hohe Bestätigungsdauer und sichtbare entfernte Zeilen bis zur Bestätigung. `release.properties` bereitet nun Beta 0.2.1-beta.3 / Code 1003 für diese Korrekturen vor; diese Version ist noch nicht veröffentlicht. [Projektstatus](../docs/PROJEKTSTATUS.md), [Releaseverfahren](../docs/releases/DAUERHAFTE-BETA.md), [Gerätedurchlauf](../docs/AP12-GERAETEDURCHLAUF.md).

## Lokale Prüfung

```bash
./gradlew --no-daemon -ProomIntegrationTests=true :app:testReleaseUnitTest :app:lintRelease :app:assembleRelease
```

Ausgabe: `app/build/outputs/apk/release/app-release.apk`. JDK 21, SDK/target 35, Build Tools 35.0.0, minSdk 31. Ist der Robolectric-Mirror lokal nicht erreichbar, kennzeichnet `-ProomIntegrationTests=false` nur die JVM-Teilprüfung. Aktuelle AP12-CI: 89 Tests einschließlich 22 Room- und vier Compose-Gestentests, Lint und Review-APK erfolgreich. Keine neue Geräteabnahme daraus ableiten.

Permanente Releases ausschließlich manuell mit `.github/workflows/android-release.yml` auf main bauen. Der Workflow prüft Signatur, App-Kennung, Version und Prüfsumme und veröffentlicht danach ein neues Release. T15-Releasehinweise/TESTANLEITUNG bleiben historische Anleitungen; für aktuelle Handys gilt die AP12-Abnahme.
