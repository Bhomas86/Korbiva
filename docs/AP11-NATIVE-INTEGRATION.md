> **Aktualisierung 16.11.2026:** AP11/PR #18 und AP12/PR #19 sind gemergt. Wischgesten und Lernranking sind implementiert, die Paketprüfungen erfolgreich. Schlüssel/Sicherung/Secret-Übertragung sind vom Betreiber bestätigt. Permanenter Release 0.2.1-beta.1 ist erfolgreich signiert/geprüft/veröffentlicht. Offen bleiben echte Geräte-/Rechte-/Updateabnahme und Betriebsnachweise. [Aktueller Status](PROJEKTSTATUS.md) hat Vorrang vor den historischen Planungs-/Integrationsständen unten.

# AP-11: Native Einkaufsoberfläche und dauerhafte Synchronisierung

Stand 15.11.2026: implementierte Integrationsstufe zur Prüfung, keine produktive Freigabe und noch kein AP-11-Abschluss. Der neue Android-Zweig baut auf dem getrennten Worker-Zweig auf. Der Worker enthält den vorhandenen Fachstand `test/worker-domain-preview` sowie die dokumentierten [AP-11-Ergänzungen](AP11-WORKER-ERGAENZUNG.md).

## Implementiert

Die native Compose-App unter `android-connection-beta/` entwickelt die rekonstruierte AP-10-Basis weiter. Die frühere vollständige Android-App wurde weiterhin nicht wiedergefunden. Installation jetzt `de.korbiva.app.ap11.dev`, Version `0.2.0-ap11-dev`, eigener Entwicklungsname. Das unveränderte Release `t15-beta-5` und sein Zweigerätenachweis bleiben der AP-10-Abschlussstand.

- Listenübersicht mit freigegebenen Farbflächen, Geschäftsaktionen und Navigation; Vorbereitung mit Artikelwahl, Teilwort-/Tippfehlersuche, optionalen Mengen/Einheiten und sechs nachrückenden Vorschlägen. Mengen werden nie stillschweigend als 1 interpretiert.
- Listenposten bearbeiten, löschen, verschieben, aufteilen, kopieren; listenübergreifendes Zusammenführen ausdrücklich bestätigen. Entwurfsrevisionen bleiben erhalten; keine automatische Übernahme neuer Guards beim Speichern veralteter Eingaben.
- Gemeinsame Einkaufssitzung mit zusammengefassten Artikeln aus Geschäft und Allgemein, zwei Sekunden lokalem Undo vor der Auftragsreservierung, Teilkäufen und ausdrücklicher Quellauswahl. Herkunft ausschließlich in Details. Eingeklappter Wagen mit Rückgabe, gemeinsamer Abschluss und Verlauf/Restore derselben Sitzung mit erhaltenem Wagen.
- Katalogpflege und sichtbare Konflikthinweise. Presence-Kürzel nur im Vordergrund; Gültigkeit aus HTTP-Serverzeit plus monotoner Laufzeit, niemals aus der verstellbaren Handyzeit. Ohne bestätigte Serverzeit keine aktive Fremdanwesenheit anzeigen.
- Room speichert Geräteidentität, Sequenz, bestätigten Snapshot und die vollständigen unveränderlichen Auftragsbytes atomar im No-Backup-Verzeichnis. App-Token bleiben im bestehenden Keystore-geschützten Speicher. Ungeklärte Aufträge und Zähler bleiben auch nach Cacheverlust/Abmeldung kontogetrennt erhalten.
- WebDAV-Transport verwendet die bestätigte OCS-UID, create-only `If-None-Match: *`, unveränderte Wiederholung und keine Überschreibung. HTTP 201 bestätigt ausschließlich den Upload. Erst passendes Receipt und ausreichend neuer Snapshot mit ACK lösen die Outbox auf. Abgelehnte Operationen werden sichtbar; spätere Sequenzen werden nicht am ungeklärten Kopf vorbeigeschickt.
- Neue Requests ausschließlich bei aktiver App. Offline schreibgeschützt; Verlassen der Einkaufsansicht oder App verwirft einen noch nicht reservierten Kauf. Bereits dauerhaft reservierte Aufträge werden beim aktiven Wiederanlauf mit identischen IDs/Bytes geklärt.

## Prüfungen

Lokal bestanden: 125 Worker-Tests, 160 Werkzeugtests, 40 Android-JVM-Tests, Release-Lint und installierbarer APK-Build. Synthetische Vertragsfixtures stammen aus der wirklichen SQLite-Worker-Engine; keine privaten Konten, Server oder Bestände in Tests.

Der Workflow `ap11-android.yml` führt zusätzlich zwölf Tests gegen echte Room-Datenbanken unter Robolectric aus: Datenbank schließen/öffnen, atomare Reservierung, verlorene Uploadantwort, ACK ohne Receipt, Receipt ohne neuen Snapshot, fachlicher Konflikt, widersprüchliche Datei, gefälschtes Receipt, Vordergrundgrenze, Kontotrennung/Cacheverlust, unbekannte Serversequenz und Gerätebindung. Ein eigener CI-Schritt verhindert, dass diese Suite unbemerkt ausgelassen wird. **GitHub-Nachweis:** [Lauf 43734569164](https://github.com/Bhomas86/Korbiva/actions/runs/43734569164) für Quellstand `08163c0b214ae1083ef842e81d61843d5aa31ba2` bestand mit insgesamt **52 Tests, davon zwölf Room-Tests**, sowie Lint, Release-APK und Signaturprüfung. [Prüfprotokoll](test-results/ap11-native-ci-2026-11-15.json). Lokal ist der erforderliche Robolectric-Maven-Mirror durch die Netzwerkfreigabe gesperrt; `-ProomIntegrationTests=false` bezeichnet deshalb ausdrücklich nur die 40 dort ausführbaren Tests.

```bash
cd android-connection-beta
./gradlew --no-daemon -ProomIntegrationTests=true :app:testReleaseUnitTest :app:lintRelease :app:assembleRelease
```

CI stellt APK, SHA-256, Signaturbericht, Quellcommit sowie Testergebnisse als Entwicklungsartefakte bereit. Keine automatische Release-Veröffentlichung oder Installation. Nicht debuggable, aber mit temporärer Testsignatur; kein garantierter Updatepfad zwischen verschiedenen Runnern. Keine Schlüssel im Repository.

## Vor dem nächsten Handydurchlauf

1. Worker- und Android-Änderungen getrennt prüfen. Kein automatisches Merge/Deployment.
2. Einen ausdrücklich freigegebenen Testworker kontrolliert aktualisieren; bestehende Labor-Hashbindung neu prüfen, keine alten Pläne stillschweigend freigeben. Bestand sichern, bestehende IDs/ACKs beibehalten.
3. Die in der AP-11-App angezeigte eigene Device-ID dem verifizierten OCS-Konto zuordnen und eigene Inbox-/Receipt-Pfade mit wirksamen Berechtigungen provisionieren. Keine Übernahme einer fremden Testgerätekennung. Der Dataset-Marker muss diese Betreiberbindung veröffentlichen. Ohne Bindung bleibt die App lesend.
4. Auf beiden Handys Planung, Paralleländerungen, 2s-Undo, gemeinsamen Kauf, Teilkauf, Abschluss und Restore prüfen. Netzabbruch nach Upload und App-Neustart dürfen keinen doppelten Kauf erzeugen. Fremde Geräte dürfen keine Aufträge überschreiben oder Bestätigungen ändern.
5. Präsenzablauf, Kontowechsel, Schriftgrößen und tatsächliche Android-Lebenszyklen auf Geräten prüfen und mit Version/Commit dokumentieren. Frühere T15-A–H-Ergebnisse sind kein Schreib-/Recovery-Nachweis für diese neue App.

## Verbleibende Grenzen

AP-11 bleibt bis zum Review und den noch fehlenden fachlichen Details offen: vollständige lernbasierte Vorschlagsreihenfolge bei verfügbarer Historie, bisherige Löschaktion zusätzlich als freigegebene Wischgeste und abschließender visueller Abgleich auf echten Geräten. Die derzeitigen Vorschlagschips sind ein transparentes alphabetisches Fallback; es werden keine Lernergebnisse erfunden. Optionale Geschäftslogos sind nicht enthalten. Reale Zweigeräte-/HTTP-/App-Recovery-Nachweise T-10/T-16 und Android-Abnahme AP-12 bleiben getrennt ausstehend. Der lokale/CI-Erfolg allein schließt diese Punkte nicht.
