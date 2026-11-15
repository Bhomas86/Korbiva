# AP-11 – Katalogrevisionen und bearbeitete Eingaben

**14.11.2026 · GPT-6.1 Sol · hoch, weiterhin bestätigt.** Unabhängige Fortsetzung nach dem Nutzerhinweis auf Python-Tools/Git. Kein neuer Zugriff oder Schreibvorgang auf dem Nextcloud-LXC.

Die vorher festgestellte Kataloglücke wird lokal geschlossen: `Store` und `Product` bewahren die bestätigte Revision aus dem Fachsnapshot. Bei Neuanlage beginnt sie mit 1. Umbenennung und Einheitenzuordnung erhöhen die Revision. Befehle für diese absoluten Änderungen tragen die Revision des bearbeiteten Standes; der lokale Fachkern lehnt inzwischen überholte Befehle vor Änderungen ab.

Die Namenformulare bewahren einen eigenen Entwurf samt Ausgangsname und Revision. Ein unverändertes Formular folgt dem bestätigten Stand. Während einer Eingabe überschreibt ein fremder Abgleich weder den Text noch den Versionsbezug. Speichern bleibt gesperrt, bis der Nutzer den aktuellen Namen übernimmt oder ausdrücklich seinen eingegebenen Namen für den aktuellen Stand beibehält. Eine weitere Änderung nach dieser Entscheidung wird erneut erkannt. Die Bestätigung der eigenen, normalisierten Eingabe wird ohne falsche Konfliktwarnung übernommen.

Auch Einheit/Standard-Eingaben behalten den beim Beginn der Auswahl vorhandenen Artikelstand; ein neuerer Stand erfordert eine bewusste Auswahlentscheidung. Dem Befehl wird keine heimlich nachgeladene Revision untergeschoben. Der Server bleibt für die echte Schreibintegration letztlich maßgeblich. Die neuen Formulare verwenden weiterhin den bestehenden lokalen Port; die Nextcloud-Verbindungsvorschau wird damit nicht schreibend freigegeben.

## Prüfung

Neue gezielte Fälle prüfen Entwurferhaltung, unveränderte Formulare, ausdrückliche Übernahme, eigene normalisierte Bestätigung, zwei Nutzer mit derselben alten Artikelrevision, Geschäftsrevision/Einheiten-Stand sowie den Erhalt von Serverrevisionen beim Dekodieren. **207 JVM-Tests erfolgreich**, 0 Fehler. **Drei Android-Fälle bestanden:** bearbeiteter Name bei fremder Aktualisierung mit bewusster Konfliktentscheidung, unveränderter Name mit korrekter neuer Revision sowie bestehende Einheitenanlage/Standardzuordnung bei unverändert erhaltenen Postenmengen. Kein Fall übersprungen. Beide App-Varianten gebaut; Lint für beide Varianten erfolgreich: 0 Fehler, lokal 10 Warnungen/1 Hinweis, verbunden 6 Warnungen/1 Hinweis. Beide APK-v2-Signaturen verifiziert.

Die Prüfung des Zugangswegs ist getrennt dokumentiert: [Zugangsabgleich](ZUGANGSABGLEICH-2026-11-14.md). Nutzer sind bekannt; ein hier verwendbarer authentisierter Zugang wurde nicht gefunden. Weitere UI-/Repository-/Presence-Integration und echte Staging-/Gerätenachweise bleiben AP-11/AP-12, keine Paketabnahme aus diesen Änderungen ableiten.


Der bekannte System-UI-ANR des Software-Emulator-Kaltstarts wurde vor den UI-Tests per „Wait“ geschlossen. Keine globale Darstellungsabstimmung oder Samsung-/Android-17-Abnahme durchgeführt. Emulator nach erfolgreichem Testlauf beendet. Keine GitHub Actions, keine tatsächlichen Nextcloud-/LXC-Aktionen.

```bash
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:testLocalDebugUnitTest :app:assembleLocalDebugAndroidTest :app:assembleConnectedDebug
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:connectedLocalDebugAndroidTest \
  '-Pandroid.testInstrumentationRunnerArguments.class=de.korbiva.app.CatalogRevisionInteractionTest,de.korbiva.app.ManagementInteractionTest#catalogCreatesIndependentUnitAndAssignsDefaultWithoutChangingOpenQuantity'
./gradlew --offline --no-daemon --console=plain --max-workers=1 :app:lintLocalDebug :app:lintConnectedDebug
```


Aktuelle APK-SHA-256: lokal `ef2f428875214705c4c73d53ed01b8e3029a07b01acd0a02df1bf5c07894d45b`, verbunden `32bdf1e7942e2f982fc361e78096a04a1a2d30350d947fb282cf90f3c9e91bae`. Keine echte Schreibanbindung durch diese APK freigegeben.
