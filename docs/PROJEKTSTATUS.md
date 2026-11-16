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
| Beta-3-Korrekturen | [106 Android-Tests, davon 23 Room- und sechs Gestenfälle](https://github.com/Bhomas86/Korbiva/actions/runs/43890856437), Lint und Review-APK erfolgreich; Code `7642335`, noch kein permanenter Beta-3-Release oder S10-Nachtest |
| Geräteabnahme | S10-Zugriff und Artikelerhalt bestätigt; A/B zeigen Beta-1-Abweichungen und benötigen Nachtest, C–F offen; [Ablauf](AP12-GERAETEDURCHLAUF.md), [Protokoll](test-results/ap12-device-session-2026-11-16.json) |

Die 63 lokalen Android-JVM-Tests sind Teil der 89 CI-Tests. Die frühere Basisprüfung mit 75 Tests bleibt ein historischer Nachweis. Künstliche HTTP-Antworten und echte Room-Datenbanken ersetzen keine Nextcloud-/Handyprüfung. Die Schlüsselerzeugung ist erledigt; die Environment-Schutzregeln sind noch nicht unabhängig verifiziert.

## Nächste Schritte

1. [Permanente Beta 2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2) auf dem S10 über Beta 1 installieren, ohne Deinstallation; Anmeldung/Gerätekennung und Daten anschließend tatsächlich prüfen. [Release-Nachweis](test-results/ap12-beta2-permanent-release-2026-11-16.json). Prüfungen im Runner und authentifizierte Release-Metadaten verifiziert; kein unabhängiger lokaler APK-Download.
2. Nur S10; S25 bleibt zurückgestellt. Fachtestbestand 47→48 mit vier erhaltenen alten Bindungen und einer neuen S10-Inbox eingerichtet; Rechteprüfung 18/18, Thomas liest alle zehn Fachtest-Ordner. Der getrennte alte Dienst mit Version 6 bleibt unverändert. Der S10-Vordergrund-Worker war beendet und wurde erfolgreich wiederaufgenommen: Betreiber meldet bis Version 88 insgesamt 23 angewandte/bereinigte Aufträge, keine Ablehnungen oder Lücken. Weitere S10-Befunde: ungefähr 20 Sekunden für acht schnelle Positionen, erste Bestätigung nach ungefähr neun Sekunden; entfernte Zeile erscheint nach Undo-Frist bis zur Serverbestätigung erneut. Beta 3 / Code 1003 bereitet in PR #21, mit 106 Android-Tests erfolgreich geprüft, dynamische Uploadfenster mit höchstens vier parallelen Anfragen und dauerhaft lokale Ausblendung vorgemerkter Entfernungen vor. Tatsächlicher Beta-3-Nachtest bleibt offen. [Einrichtung und Historie](AP12-S10-EINRICHTUNG.md), [Beta-3-Plan](releases/AP12-BETA3.md).
3. AP12 A–F gemäß aktuellem Umfang durchführen und Ergebnisse dokumentieren. Für Block F sind nun zwei permanente APK-Versionen mit gleichem Signierer und steigendem Code vorhanden; tatsächlicher Updateerhalt samt kontrolliert ungeklärtem Auftrag bleibt nachzuweisen.
4. Offene Betriebsnachweise (T10–14 soweit betroffen), externes Backup/Restore, Monitoring/Retention und konkrete Staging-Bereinigung nachführen.

AP11/AP12-Basis und Beta-2-Korrekturen sind über PR #18–20 integriert und geprüft. Beta 2 ist veröffentlicht; die weiteren S10-Korrekturen für Beta 3 liegen im Folgepaket PR #21. Vollständige AP12-Geräteabnahme und Produktivfreigabe bleiben offen. Optionale Logos und metrische Vorbelegungen sind spätere Arbeiten; keine Produktionsumschaltung, kein Boot-Autostart und keine Löschung aus einem Merge ableiten.

## Dokumentationsrangfolge

Dieser Status und die aktuellen Nachweise in [AP12-Abnahme](AP12-ABNAHME.md) beschreiben die Fortsetzung. Ältere Integrations-/Planungsberichte und Testprotokolle behalten ihren datierten Umfang. Aus historischen Formulierungen wie „noch implementieren“, „kein Merge“ oder „Schlüssel noch erzeugen“ keinen erneuten Arbeitsauftrag ableiten.
