# Aktueller Projektstand – 16.11.2026

## Implementierung und Integration

- AP10: getrennte lesende Verbindungsvorschau abgeschlossen; T15 A–H auf beiden Handys bestätigt. Historischer Release `t15-beta-5` bleibt unverändert.
- AP11: native Einkaufs-App, Worker-Fachmodell, Room-Outbox, Receipt-/Snapshot-Bestätigung, Presence, schnelle Folgeänderungen und permanente Updatebasis über PR #18 in main integriert.
- AP12: beide Wischgesten, Undo, persönliches Lernranking, gemeinsame Einkaufsreihenfolge und Lernsimulation über PR #19 in main integriert. S10-Werkzeuge und Android-Korrekturen über PR #20 integriert; Beta-3-Korrekturen über PR #21 ebenfalls integriert; Beta-3-Basis `29832423331a324141d8efbda58a820acc36e129`; aktuelles Beta-4-Korrekturpaket in PR #23 (siehe unten).
- Frühere Teil-PRs #12–16 sind im Gesamtpaket enthalten. Der Fachbranch `test/worker-domain-preview` ist ebenfalls integriert; keine erneute Übernahme erforderlich. Tables-/LOCK-/Pilotzweige bleiben historische Referenzen.

## Nachweise

| Bereich | Belegter Stand |
| --- | --- |
| Android | [89 erfolgreiche Tests, davon 22 Room- und vier Compose-Gestentests, Lint und Review-APK](https://github.com/Bhomas86/Korbiva/actions/runs/43863823657), Codecommit `52d5464`; danach nur Nachweise und Merge |
| Worker/Werkzeuge | [Erfolgreicher Paketlauf](https://github.com/Bhomas86/Korbiva/actions/runs/43863823545): 126 Worker- und 271 Werkzeugtests, acht optionale Werkzeugfälle im Runner übersprungen |
| Sync-Vertrag | [Paketprüfung](https://github.com/Bhomas86/Korbiva/actions/runs/43785991751) und [main nach Merge](https://github.com/Bhomas86/Korbiva/actions/runs/43866797608) erfolgreich |
| Signierschlüssel | Betreiber bestätigt Windows-Erzeugung, KeePassXC-Sicherung, bytegleichen Wiederherstellungstest und Übertragung der vier Secrets samt öffentlichem Zertifikatsfingerabdruck in `android-release` |
| Permanenter Release | [0.2.1-beta.5](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.5), `de.korbiva.app`, Code `1005`, main `edc13ff`; [Lauf 43952150886](https://github.com/Bhomas86/Korbiva/actions/runs/43952150886) vollständig erfolgreich. Signaturbericht identisch zu Beta 1/2/4; Release-Tag auf den geprüften Commit verifiziert |
| Release-Nachweis | [Beta-5-Bericht](test-results/ap12-beta5-permanent-release-2026-11-16.json), Runner-/Asset-/Tag-Prüfung erfolgreich. Kein unabhängiger lokaler APK-Download. Beta-5-S10-Update und Nachtest offen; Beta-4-Teilnachweise erhalten |
| Beta-3-Korrekturen | [106 Android-Tests, davon 23 Room- und sechs Gestenfälle](https://github.com/Bhomas86/Korbiva/actions/runs/43890856437), Lint und Review-APK erfolgreich; Code `7642335`, noch kein permanenter Beta-3-Release oder S10-Nachtest |
| Beta-4-Korrekturen | [124 Android-Tests](https://github.com/Bhomas86/Korbiva/actions/runs/43915082488): 32 Room, neun Compose, 83 JVM; Lint/Review-APK und Worker/Vertrag grün. Code `916558d`, PR #23; permanenter Release erfolgreich, S10-Nachtest offen |
| Geräteabnahme | Aktuelle S10-Rückmeldung: A Hell/Dunkel funktioniert, übrige bekannte Fehler offen; B sonst gut, Korrektur/Nachtest offen; C blockiert; D teilweise getestet; E serverseitig getestet; F normales Update funktioniert; [Ablauf](AP12-GERAETEDURCHLAUF.md), [Protokoll](test-results/ap12-device-session-2026-11-16.json) |

Die 63 lokalen Android-JVM-Tests sind Teil der 89 CI-Tests. Die frühere Basisprüfung mit 75 Tests bleibt ein historischer Nachweis. Künstliche HTTP-Antworten und echte Room-Datenbanken ersetzen keine Nextcloud-/Handyprüfung. Die Schlüsselerzeugung ist erledigt; die Environment-Schutzregeln sind noch nicht unabhängig verifiziert.

## Aktuelle Betreiberabnahme S10

Hell/Dunkel und normales App-Update sind bestätigt. Die Korrekturen der bekannten A/B-Fehler und des Einkaufsstarts in C liegen im aktuellen Paket; der echte S10-Nachtest bleibt offen ([Issue #22](https://github.com/Bhomas86/Korbiva/issues/22)). D ist bereits teilweise, E laut Betreiber auf dem Server getestet. Vorhandene Ergebnisse zuerst zuordnen und keine pauschale Wiederholung bereits bestätigter Tests verlangen. Die genaue negative HTTP-Fallmatrix und ein kontrolliertes Update mit ungeklärtem Auftrag wurden in dieser Rückmeldung nicht einzeln beschrieben. S25 bleibt zurückgestellt.

## Aktuelles Korrekturpaket – Nutzerauftrag ausgeführt

[PR #23 / Beta 4](releases/AP12-BETA4.md) ergänzt persistente Katalogentwürfe und auftragsspezifischen Einkaufsstart. Enthält Beta-3-Korrekturen; Zielversion 0.2.1-beta.4 / Code 1004. Room-Migration 3→4 erhält Identität, Sequenzen, Cache, Planungsentwürfe und unveränderte offene Aufträge. [Aktueller Prüfbericht](test-results/ap12-beta4-2026-11-16.json). Permanenter Release und echte S10-Rückmeldung dürfen erst nach ihrem tatsächlichen Abschluss als bestanden gelten.

## Nächste Schritte

1. [Veröffentlichte permanente Beta 5](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.5) auf dem S10 als Update installieren und den vorhandenen Einkauf fortsetzen. [Gezielter Nachtest](releases/AP12-BETA5.md): Wiedereintritt ohne blockierenden Presence-Zähler, Kauf mit Zwei-Sekunden-Undo und anschließende Bestätigung im Wagen. Vorhandenen S10-Worker für Serverbestätigungen aktiv halten.
2. Nur S10; S25 bleibt zurückgestellt. Fachtestbestand 47→48 mit vier erhaltenen alten Bindungen und einer neuen S10-Inbox eingerichtet; Rechteprüfung 18/18, Thomas liest alle zehn Fachtest-Ordner. Der getrennte alte Dienst mit Version 6 bleibt unverändert. Der S10-Vordergrund-Worker war beendet und wurde erfolgreich wiederaufgenommen: Betreiber meldet bis Version 88 insgesamt 23 angewandte/bereinigte Aufträge, keine Ablehnungen oder Lücken. Weitere S10-Befunde: ungefähr 20 Sekunden für acht schnelle Positionen, erste Bestätigung nach ungefähr neun Sekunden; entfernte Zeile erscheint nach Undo-Frist bis zur Serverbestätigung erneut. Beta 3 / Code 1003 enthält über PR #21, mit 106 Android-Tests erfolgreich geprüft und gemergt, dynamische Uploadfenster mit höchstens vier parallelen Anfragen und dauerhaft lokale Ausblendung vorgemerkter Entfernungen. Tatsächlicher Beta-3-Nachtest bleibt offen. [Einrichtung und Historie](AP12-S10-EINRICHTUNG.md), [Beta-3-Plan](releases/AP12-BETA3.md).
3. AP12 A–F gemäß aktuellem Umfang durchführen und Ergebnisse dokumentieren. Für Block F sind nun zwei permanente APK-Versionen mit gleichem Signierer und steigendem Code vorhanden; tatsächlicher Updateerhalt samt kontrolliert ungeklärtem Auftrag bleibt nachzuweisen.
4. Offene Betriebsnachweise (T10–14 soweit betroffen), externes Backup/Restore, Monitoring/Retention und konkrete Staging-Bereinigung nachführen.

AP11/AP12-Basis und Beta-2-Korrekturen sind über PR #18–20 integriert und geprüft. Beta 2 ist veröffentlicht; die weiteren S10-Korrekturen für Beta 3 sind über PR #21 ebenfalls gemergt. Vollständige AP12-Geräteabnahme und Produktivfreigabe bleiben offen. Optionale Logos und metrische Vorbelegungen sind spätere Arbeiten; keine Produktionsumschaltung, kein Boot-Autostart und keine Löschung aus einem Merge ableiten.

## Dokumentationsrangfolge

Dieser Status und die aktuellen Nachweise in [AP12-Abnahme](AP12-ABNAHME.md) beschreiben die Fortsetzung. Ältere Integrations-/Planungsberichte und Testprotokolle behalten ihren datierten Umfang. Aus historischen Formulierungen wie „noch implementieren“, „kein Merge“ oder „Schlüssel noch erzeugen“ keinen erneuten Arbeitsauftrag ableiten.

## Jüngste S10-Rückmeldung zu Beta 4

Update und Listenerhalt bestätigt; Screenshot zeigt Beta 4 und bestätigte Version 92. Ein Auftrag unbestätigt. Lesender Prozessbefund des Betreibers: nur getrennter alter Dienst, S10-Vordergrund-Worker nicht aktiv. Gebundenen Wiederanlauf angeleitet; dessen Ergebnis und A/B/C-Nachtest stehen aus. [Sitzungsprotokoll](test-results/ap12-device-session-2026-11-16.json).

**Fortsetzung:** Gebundener S10-Worker erfolgreich wiederaufgenommen: Version 93, ein Auftrag angewandt/bereinigt, keine Ablehnung/Lücke. Betreiber identifiziert diesen Auftrag als den alten Einkaufsstart; Screenshot zeigt „Synchronisiert“ und einen aktiven gemeinsamen Einkauf. Diese S10-Startblockade ist gelöst. Abhaken/Undo/Wagen/Abschluss/Restore und schnelle Folgeeingaben damit nicht automatisch nachgeprüft; Zweigerätenachweis bleibt offen.

**Neuer C-Befund:** Betreiber meldet aktiven Worker mit Version 95 (keine neuen Aufträge) und danach Version 96 (ein Auftrag angewandt/bereinigt, keine Ablehnung/Lücke). S10 zeigt weiterhin gespeicherte Version 95 und „Offline · nur ansehen“, davor einen unbestätigten Auftrag. Der Typ dieses Auftrags ist nicht ermittelt; Statusaktualisierung/Präsenz und Kauf nicht verwechseln. Kauf-/Undo-/Wagennachtest deshalb nicht bestanden. Genauen Fehlermeldungstext im Profil unterhalb der Abmeldeschaltfläche angefordert; kein weiterer Worker-Neustart oder Datenreset angeleitet.

## Folgepaket Beta 5 – Anwesenheitsbedingte Einkaufssperre

Die jüngste Rückmeldung zeigt kurz „Synchronisiert“, nach Wiedereintritt wieder einen offenen Auftrag und den generischen Bestätigungstext. Codebefund: Anwesenheitsaufträge wurden als Einkaufsänderungen gezählt und sperrten Kaufaktionen. [Beta 5 / Code 1005](releases/AP12-BETA5.md) korrigiert diese Trennung, erhält echte Auftragsbestätigung und nutzt die aktuelle Anwesenheit nie als Schreibsperre. Lokale/CI-Prüfung, permanenter Release und gezielter S10-Nachtest getrennt erfassen; Beta 4 bleibt vorerst der letzte veröffentlichte Release.

**Beta-5-Paketprüfung erfolgreich:** [PR #24](https://github.com/Bhomas86/Korbiva/pull/24), Code `1a91abd`, [Android-Lauf 43950183398](https://github.com/Bhomas86/Korbiva/actions/runs/43950183398): **133 Android-Tests**, davon 36 Room und neun Compose; Lint/Review-APK, Worker/Werkzeuge und Vertrag grün. Permanenter Beta-5-Release und echter Gerätenachtest noch offen; [Prüfbericht](test-results/ap12-beta5-2026-11-16.json).

**Permanente Beta 5 veröffentlicht:** [Release](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.5), Code 1005, main `edc13ff`, [Lauf 43952150886](https://github.com/Bhomas86/Korbiva/actions/runs/43952150886) vollständig erfolgreich. App-ID/Version/Zertifikat/höherer Code im Runner geprüft, Signaturbericht wie Beta 1/2/4 und Git-Tag auf Quelle verifiziert. S10 ist zuletzt als Beta 4 bestätigt; Beta-5-Update und neuer Kauf-/Undo-/Wagennachtest offen.

## Gesamtprüfung Einkaufen vor weiterem Build – aktueller Nutzerauftrag

Nach lokaler Undo-Bestätigung meldet der Betreiber einen erneuten Hänger nach tatsächlichem Fristablauf. Die aktuelle Prozessausgabe zeigt wieder keinen S10-Worker. [Interne Gesamtprüfung](tests/AP12-EINKAUF-GESAMTPRUEFUNG.md) schließt die bisher fehlende App-Modell-/Timer-/Worker-/Wagen-Kette sowie Teilmengen, Abschluss/Restore, zwei künstliche Sender, Ausfälle und Neustarts. Lokale vollständige 20 Fachszenarien erfolgreich; native Room-/Compose-Ausführung noch im Paketlauf nachzuweisen. Drei zusätzliche App-Kanten korrigiert. Kontrollierter Sitzungshalter mit privatem Log und acht Prozesstests vorbereitet; alter Dienst und gebundene Workerquellen unverändert. Beta 6 / Code 1006 vorbereitet, ausdrücklich noch keine neue APK oder Release gestartet.
