# Aktueller Projektstand – 16.11.2026

## Implementierung und Integration

- AP10: getrennte lesende Verbindungsvorschau abgeschlossen; T15 A–H auf beiden Handys bestätigt. Historischer Release `t15-beta-5` bleibt unverändert.
- AP11: native Einkaufs-App, Worker-Fachmodell, Room-Outbox, Receipt-/Snapshot-Bestätigung, Presence, schnelle Folgeänderungen und permanente Updatebasis über PR #18 in main integriert.
- AP12: beide Wischgesten, Undo, persönliches Lernranking, gemeinsame Einkaufsreihenfolge und Lernsimulation über PR #19 in main integriert. S10-Werkzeuge und Android-Korrekturen über PR #20 integriert; aktueller main-Stand `f8875a8232bc74da3ea1d6e2de5d2145a54b59f9`.
- Frühere Teil-PRs #12–16 sind im Gesamtpaket enthalten. Der Fachbranch `test/worker-domain-preview` ist ebenfalls integriert; keine erneute Übernahme erforderlich. Tables-/LOCK-/Pilotzweige bleiben historische Referenzen.

## Nachweise

| Bereich | Belegter Stand |
| --- | --- |
| Android | [89 erfolgreiche Tests, davon 22 Room- und vier Compose-Gestentests, Lint und Review-APK](https://github.com/Bhomas86/Korbiva/actions/runs/43863823657), Codecommit `52d5464`; danach nur Nachweise und Merge |
| Worker/Werkzeuge | [Erfolgreicher Paketlauf](https://github.com/Bhomas86/Korbiva/actions/runs/43863823545): 126 Worker- und 271 Werkzeugtests, acht optionale Werkzeugfälle im Runner übersprungen |
| Sync-Vertrag | [Paketprüfung](https://github.com/Bhomas86/Korbiva/actions/runs/43785991751) und [main nach Merge](https://github.com/Bhomas86/Korbiva/actions/runs/43866797608) erfolgreich |
| Signierschlüssel | Betreiber bestätigt Windows-Erzeugung, KeePassXC-Sicherung, bytegleichen Wiederherstellungstest und Übertragung der vier Secrets samt öffentlichem Zertifikatsfingerabdruck in `android-release` |
| Permanenter Release | [0.2.1-beta.1](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.1), `de.korbiva.app`, Code `1001`, gebaut aus `93d90f5`; [Lauf 43821347415](https://github.com/Bhomas86/Korbiva/actions/runs/43821347415): Tests/Lint, APK-Signatur-/Paket-/Versions-/Zertifikatsprüfung und Veröffentlichung erfolgreich |
| Beta-2-Releasefortschritt | [Lauf 43867588720](https://github.com/Bhomas86/Korbiva/actions/runs/43867588720), main `f8875a8`, Beta 0.2.1-beta.2 / Code 1002; vom Betreiber gestartet, derzeit „queued“, noch kein Job und keine bestätigte Veröffentlichung |
| Geräteabnahme | S10-Zugriff und Artikelerhalt bestätigt; A/B zeigen Beta-1-Abweichungen und benötigen Nachtest, C–F offen; [Ablauf](AP12-GERAETEDURCHLAUF.md), [Protokoll](test-results/ap12-device-session-2026-11-16.json) |

Die 63 lokalen Android-JVM-Tests sind Teil der 89 CI-Tests. Die frühere Basisprüfung mit 75 Tests bleibt ein historischer Nachweis. Künstliche HTTP-Antworten und echte Room-Datenbanken ersetzen keine Nextcloud-/Handyprüfung. Die Schlüsselerzeugung ist erledigt; die Environment-Schutzregeln sind noch nicht unabhängig verifiziert.

## Nächste Schritte

1. Erfolgreichen permanenten Kandidaten anhand des [Release-Nachweises](test-results/ap12-permanent-release-2026-11-16.json) verwenden. APK-Download auf dem angemeldeten Betreibergerät prüfen; hier liefern private Assetdownloads 404. Runnerprüfung und Release-Metadaten wurden verifiziert, keine zusätzliche lokale APK-Prüfung behaupten.
2. Aktueller Nutzerumfang: zunächst nur S10. Alte Apps ohne aktive Aufträge gemeldet; Fachtest-DB und S10 bestätigen Version 47, vier bestehende Owner. Der laufende separate Dienst bedient dagegen Version 6 ohne Fachmodell. [Einzelgeräte-Vorbereitung](AP12-S10-EINRICHTUNG.md) nutzen; alte Owner/ACKs/Journal und getrennten Dienst erhalten. Lokale S10-Sicherung/Probe vom Betreiber erfolgreich bestätigt (47→48 auf Kopie); Cloud-Abgleich vom Betreiber erfolgreich bestätigt (Version 47, null offene Inbox-Aufträge, Gruppenordner 4); Groupfolders 22.0.6 bestätigt. Erster nativer Lauf mit TypeError abgebrochen; LXC-Diagnose bestätigt fehlenden Bootstrap-Dateikontext für NC34. Korrektur lokal mit 43 Tests geprüft. Kontrollierte Wiederaufnahme erreichte die Ordner-/Rechteanlage, meldet aber native ACL-Abweichung. Unabhängiger LXC-Bericht inzwischen erfolgreich: 18/18 Rechte, Thomas liest alle zehn Fachtest-Ordner, Nachweis lokal angenommen. Fachtest-Workerstart inzwischen vom Betreiber bestätigt: Version 48, neue S10-Bindung veröffentlicht, vier bisherige Bindungen erhalten und eine aktive Handy-Inbox. Nutzer bestätigt inzwischen Zugriff auf dem S10; Screenshot zeigt bestätigte Version 48 und „Listen öffnen“. Nutzer bestätigt außerdem den Artikelerhalt nach erneutem Öffnen. Zwei Befunde aus Beta 1: fünf schnelle Eingaben benötigen fünf Synczyklen; eine teilweise gewischte Kachel bleibt bei sichtbarem Offlinezustand verschoben. Android-Korrekturen für Beta 0.2.1-beta.2 / Code 1002 sind über PR #20 in main integriert und mit 89 Android-Tests (22 Room, vier Compose-Gestentests), Lint und APK-Build auf GitHub erfolgreich geprüft; der permanente Release-Lauf wurde vom Betreiber gestartet und steht noch auf „queued“, ohne angelegten Job oder offene Environment-Freigabe. [Releasefortschritt](test-results/ap12-beta2-permanent-release-2026-11-16.json). [Prüfprotokoll](test-results/ap12-beta2-fixes-2026-11-16.json). S25 bleibt zurückgestellt. Keine neue leere DB.
3. AP12 A–F auf beiden Handys mit dem konkreten APK durchführen und Ergebnisse dokumentieren. Block F benötigt zusätzlich eine höhere, mit demselben Schlüssel signierte Folgeversion.
4. Offene Betriebsnachweise (T10–14 soweit betroffen), externes Backup/Restore, Monitoring/Retention und konkrete Staging-Bereinigung nachführen.

AP11/AP12-Basis ist integriert und automatisiert geprüft; die aus dem S10-Test folgenden Beta-2-Korrekturen sind über PR #20 ebenfalls integriert und erfolgreich geprüft. Veröffentlichung und S10-Nachtest stehen aus. Vollständige AP12-Geräteabnahme und Produktivfreigabe sind offen. Optionale Logos und metrische Vorbelegungen bleiben spätere Arbeiten. Keine automatische Produktionsumschaltung, kein Boot-Autostart und keine Löschung aus einem Merge ableiten.

## Dokumentationsrangfolge

Dieser Status und die aktuellen Nachweise in [AP12-Abnahme](AP12-ABNAHME.md) beschreiben die Fortsetzung. Ältere Integrations-/Planungsberichte und Testprotokolle behalten ihren datierten Umfang. Aus historischen Formulierungen wie „noch implementieren“, „kein Merge“ oder „Schlüssel noch erzeugen“ keinen erneuten Arbeitsauftrag ableiten.
