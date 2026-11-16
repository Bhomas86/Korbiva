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
| Permanenter Release | [0.2.1-beta.2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2), `de.korbiva.app`, Code `1002`, main `f8875a8`; [Lauf 43867588720](https://github.com/Bhomas86/Korbiva/actions/runs/43867588720): Tests/Lint, APK-Signatur-/Paket-/Versions-/Zertifikatsprüfung und Veröffentlichung erfolgreich; Signierer und höherer Code gegenüber Beta 1 geprüft |
| Release-Nachweis | [Beta-2-Bericht](test-results/ap12-beta2-permanent-release-2026-11-16.json); anfängliche Warteschlange und fehlgeschlagener Betreiber-Abbruch dokumentiert, Lauf anschließend erfolgreich abgeschlossen. Keine unabhängige lokale APK-Prüfung |
| Geräteabnahme | S10-Zugriff und Artikelerhalt bestätigt; A/B zeigen Beta-1-Abweichungen und benötigen Nachtest, C–F offen; [Ablauf](AP12-GERAETEDURCHLAUF.md), [Protokoll](test-results/ap12-device-session-2026-11-16.json) |

Die 63 lokalen Android-JVM-Tests sind Teil der 89 CI-Tests. Die frühere Basisprüfung mit 75 Tests bleibt ein historischer Nachweis. Künstliche HTTP-Antworten und echte Room-Datenbanken ersetzen keine Nextcloud-/Handyprüfung. Die Schlüsselerzeugung ist erledigt; die Environment-Schutzregeln sind noch nicht unabhängig verifiziert.

## Nächste Schritte

1. [Permanente Beta 2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2) auf dem S10 über Beta 1 installieren, ohne Deinstallation; Anmeldung/Gerätekennung und Daten anschließend tatsächlich prüfen. [Release-Nachweis](test-results/ap12-beta2-permanent-release-2026-11-16.json). Prüfungen im Runner und authentifizierte Release-Metadaten verifiziert; kein unabhängiger lokaler APK-Download.
2. Aktueller Nutzerumfang: nur S10; S25 bleibt zurückgestellt. Vorhandener Fachtestbestand 47→48 mit vier erhaltenen alten Bindungen und einer neuen S10-Inbox eingerichtet. Unabhängige Rechteprüfung 18/18, Thomas liest alle zehn Fachtest-Ordner. Der getrennte alte Dienst mit Version 6 bleibt unverändert. Nutzer bestätigt Zugriff und Artikelerhalt unter Beta 1. Zwei Befunde: ein Synczyklus je schnellem Auftrag und hängen gebliebene Teilwischkachel bei sichtbarem Offlinezustand. Korrekturen über PR #20 gemergt, automatisiert mit 89 Android-Tests geprüft und als Beta 2 veröffentlicht; S10-Nachtest begonnen: Nutzer meldet danach fünf dauerhaft unbestätigte Aufträge. Der Screenshot zeigt keine Versionsnummer; laufender Worker, Upload und Bestätigungsübernahme sind noch zu unterscheiden. Prozessabfrage bestätigt inzwischen ausschließlich den getrennten alten Dienst; der S10-Vordergrund-Worker läuft nicht. Gebundener Wiederanlauf mit bestehendem Plan ist der nächste Schritt; Grund seines Endes und tatsächliche Auftragsbestätigung bleiben offen. [Einrichtung und Historie](AP12-S10-EINRICHTUNG.md), [Prüfprotokoll](test-results/ap12-beta2-fixes-2026-11-16.json).
3. AP12 A–F gemäß aktuellem Umfang durchführen und Ergebnisse dokumentieren. Für Block F sind nun zwei permanente APK-Versionen mit gleichem Signierer und steigendem Code vorhanden; tatsächlicher Updateerhalt samt kontrolliert ungeklärtem Auftrag bleibt nachzuweisen.
4. Offene Betriebsnachweise (T10–14 soweit betroffen), externes Backup/Restore, Monitoring/Retention und konkrete Staging-Bereinigung nachführen.

AP11/AP12-Basis ist integriert und automatisiert geprüft; die aus dem S10-Test folgenden Beta-2-Korrekturen sind über PR #20 ebenfalls integriert und erfolgreich geprüft. Beta 2 ist veröffentlicht; S10-Nachtest mit fünf unbestätigten Aufträgen in Diagnose, Versionsanzeige und Updateerhalt noch zu prüfen. Vollständige AP12-Geräteabnahme und Produktivfreigabe sind offen. Optionale Logos und metrische Vorbelegungen bleiben spätere Arbeiten. Keine automatische Produktionsumschaltung, kein Boot-Autostart und keine Löschung aus einem Merge ableiten.

## Dokumentationsrangfolge

Dieser Status und die aktuellen Nachweise in [AP12-Abnahme](AP12-ABNAHME.md) beschreiben die Fortsetzung. Ältere Integrations-/Planungsberichte und Testprotokolle behalten ihren datierten Umfang. Aus historischen Formulierungen wie „noch implementieren“, „kein Merge“ oder „Schlüssel noch erzeugen“ keinen erneuten Arbeitsauftrag ableiten.
