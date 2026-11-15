# AP-10 – Abschluss der getrennten Android-Verbindungsvorschau

**Status: abgeschlossen für den nachfolgend abgegrenzten Funktionsumfang.**
**Abnahmedatum: 15.11.2026.** Der Nutzer hat alle acht T-15-Prüfschritte A–H mit beiden Handys ausdrücklich als bestanden bestätigt und anschließend den AP-10-Abschluss beauftragt. Integration über [PR #11](https://github.com/Bhomas86/Korbiva/pull/11).

## Verbindliche neue Basis und Herkunft

AP-10 bezeichnet hier die **getrennte, lesende Verbindungsvorschau**: Browseranmeldung, OCS-Kontoidentität, geschützter Gerätetoken und bestätigter WebDAV-Snapshot. Dieser Umfang ist im [früheren Abschnitt AP-10 von ANDROID-BUILD.md](https://github.com/Bhomas86/Korbiva/blob/5ec6e0b649b1f825d1335423e491b6479698ea46/docs/ANDROID-BUILD.md#ap-10-getrennte-verbindungsvorschau) und im [Testkatalog T-15](https://github.com/Bhomas86/Korbiva/blob/5ec6e0b649b1f825d1335423e491b6479698ea46/docs/tests/catalog.json) beschrieben. Die frühere vollständige Paketcheckliste und der ursprüngliche native Quellstand waren in den verfügbaren Branches nicht vorhanden. Diese historische Lücke wird nicht als wiedergefundener Code ausgegeben.

Die für den Abschluss angenommene neue Implementierungsbasis ist deshalb die [rekonstruierte native Kotlin-/Compose-App](../android-connection-beta/README.md). Die vorherige offene Einordnung der Paketabnahme im T-15-Bericht wird mit diesem Umfangsabgleich und dem ausdrücklichen Nutzerauftrag fortgeschrieben. Die historische App-Kennung, frühere APKs und frühere Prüfberichte werden damit nicht nachträglich abgenommen.

## Abgeschlossener Umfang

| Kriterium | Umsetzung und Nachweis |
| --- | --- |
| Separate Verbindungsvorschau, leere HTTPS-/Syncordner-Felder | Eigene Kennung `de.korbiva.app.connectiontest.beta`; keine privaten Defaults oder Fake-Snapshot-Assets im Release. |
| Browseranmeldung mit eigenem Nextcloud-Konto | Login Flow v2, Rückkehr zur App und OCS-Identitätsprüfung; A/B auf beiden Handys bestanden. |
| Gerätetoken geschützt speichern und Anmeldung erhalten | Android Keystore/AES-GCM, atomare Datei im No-Backup-Verzeichnis, Poll-Token nur im RAM; Neustartprüfung C bestanden. |
| Bestätigten Datenstand lesen | HTTPS-WebDAV-GET, ETag/304, Schema-/Modellprüfung, Version-/ACK-Schutz; Kontoidentität bestimmt den DAV-Pfad. Vergleich beider Geräte in B bestanden. |
| Offline-Verhalten und Wiederverbindung | Bestätigten lokalen Cache nur lesend als veraltet anzeigen; D/E bestanden. Vordergrundgrenze ist implementiert und auf Request-Start geprüft. Ein zusätzlicher vollständiger Netzwerk-Mitschnitt wurde nicht vorgelegt. |
| Abmelden und Kontowechsel | Lokalen Bestand zuerst entfernen, eigenen Gerätetoken widerrufen bzw. unbestätigten Widerruf anzeigen; F/G bestanden. |
| Ungültiger Token/Rechtefehler | 401 und 403/404 unterscheiden; lokale Kontodaten bzw. nicht mehr lesbaren Snapshot entfernen; H bestanden. |

Der verschlüsselte Datei-Cache gehört zu dieser abgegrenzten Verbindungsvorschau. Er ersetzt nicht die geplante Room-/Outbox-Architektur der vollständigen Einkaufs-App.

## Prüfstand und auslieferbare APK

- **Release:** [t15-beta-5](https://github.com/Bhomas86/Korbiva/releases/tag/t15-beta-5), Version `0.1.0-t15-beta`, versionCode 5.
- **Geprüfter Quellcommit:** `696d739dbdc311acc90e568530f2031556cb0198`. Nachfolgende Änderungen ergänzen nur Nachweise und Abschlussdokumentation.
- **APK-SHA-256:** `a69de70607bce7f7fa4b4fb59215d09fa105e009d6eeef800ffaed6d25d0fb3d`.
- **Automatisiert:** 21 JVM-Tests bestanden, Android Lint ohne Fehler/Warnungen, Release-APK gebaut, APK-v2-Signatur verifiziert. [Erfolgreicher GitHub-Build und Veröffentlichung](https://github.com/Bhomas86/Korbiva/actions/runs/43716039215).
- **Reale Geräte:** [T-15-Protokoll A–H](test-results/t15-beta-device-passed-2026-11-15.json), ausdrücklich als erfolgreich mit beiden Handys bestätigt. Der Screenshot bestätigt zusätzlich Version 36, fünf Geschäfte, drei Produkte und zwei offene Posten auf einem Gerät. Private Verbindungsdaten und das Originalbild werden nicht veröffentlicht.
- **Nachweisart:** Nutzerrückmeldung, keine durch Codex selbst beobachtete komplette Geräteausführung. Zielgeräte laut Plan S10/Android 12 und S25/Android 17; tatsächlich installierte OS-/Build-Versionen wurden im Ergebnisbericht nicht separat benannt.

Die vorhandene, tatsächlich getestete APK bleibt unverändert die Abnahmebasis. Ein erneuter APK-Build oder erneuter Handytest ist für reine Abschlussdokumentation nicht erforderlich. Die Beta besitzt eine Testsignatur; Updatekontinuität früherer oder künftiger APKs ist nicht Teil dieser Abnahme.

## Abgrenzung und Übergabe an AP-11

Folgende Arbeiten gehören weiterhin zur nachfolgenden Integration und sind durch AP-10 nicht erledigt:

1. Login-, Identitäts- und Transportbausteine aus dieser geprüften Basis in das vollständige native Repository und die freigegebenen Einkaufsoberflächen integrieren.
2. Room-Projektion, persistente Geräte-/Operations-IDs und Sequenzen sowie unveränderliche Outbox durchgängig anbinden; Upload, fachliches Receipt und ausreichend neuen Snapshot getrennt bestätigen.
3. Nativen Schreibpfad und Einkaufsoperationen mit dem neueren Fachmodell auf `test/worker-domain-preview` abstimmen. Diesen Backend-Branch nicht allein wegen des AP-10-Abschlusses produktiv deployen oder ungeprüft mitmergen.
4. Presence/TTL und bestätigte Lernakteure vervollständigen; T-10-Netz-/HTTP-Ausfälle und T-16-App-Recovery sowie vollständige AP-12-Abnahme separat nachweisen.
5. Stabile, geschützte Signierstrategie und Update-/Bedienbarkeitsnachweis T-17 vor längerfristiger Auslieferung behandeln.

Das Sammel-[Issue #10](https://github.com/Bhomas86/Korbiva/issues/10) bleibt für diese Folgearbeiten offen. AP-10-Abschluss und PR-Merge erlauben weder Produktionsumschaltung, Boot-Autostart noch Löschung von Staging-Daten. Bestehende erfolgreiche Backend-/Handytests nicht ohne betroffene Änderungen erneut ausführen.
