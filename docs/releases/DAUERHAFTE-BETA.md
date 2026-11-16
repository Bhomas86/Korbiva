> **Aktualisierung 16.11.2026:** AP11/PR #18 und AP12/PR #19 sind gemergt. Wischgesten und Lernranking sind implementiert, die Paketprüfungen erfolgreich. Schlüssel/Sicherung/Secret-Übertragung sind vom Betreiber bestätigt. Permanenter Release 0.2.1-beta.2 / Code 1002 nach Merge von PR #20 ist erfolgreich signiert/geprüft/veröffentlicht; S10-Update und Nachtest bleiben offen. Offen bleiben echte Geräte-/Rechte-/Updateabnahme und Betriebsnachweise. [Aktueller Status](../PROJEKTSTATUS.md) hat Vorrang vor den historischen Planungs-/Integrationsständen unten.

# AP11-Paket: dauerhafte Beta und einmalige Einrichtung

Die Fehlerkorrekturen und Server-/Android-Ergänzungen werden gemeinsam in PR #18 gegen main geprüft. Frühere Teil-PRs sind darin aufgegangen. Kein eigener PR für jeden kleineren Folgeschritt.

## Enthalten

- Hauptmenü im Hell-/Dunkelmodus mit passenden Hintergrund-/Textfarben.
- Eingegebenen Artikelnamen übernehmen; Produkt und Listenposten mit Menge/Einheit gemeinsam dauerhaft vormerken.
- Weitere Planung ohne globale Warte-Sperre. Ausstehende Hinzufügungen und Mengenänderungen sofort weiter ändern oder entfernen. Bereits eingefrorene Auftragsbytes bleiben unverändert; Folgeänderungen werden separat und dauerhaft gespeichert, nach Bestätigung geordnet angehängt. Quantifizierte Hinzufügungen werden bei Zusammenlegung als eigene Mengenanteile geändert, damit fremde Mengen erhalten bleiben. Nicht eindeutig auflösbare unbezifferte oder gleichzeitig geänderte Posten werden sichtbar zum Konflikt; keine geratene Zusammenlegung.
- Explizite Room-Migrationen 1→2→3, keine destruktive Migration. Lokale Folgeänderungen überstehen Neustarts; Konflikte behalten die Eingabe. Bereits bestätigte Edit-Referenzen bleiben lokal für sichere Übergänge zwischen sichtbarer Vormerkung und Serverbestätigung erhalten; automatische Retention ist nicht implementiert.
- Dauerhafter Releasekanal `de.korbiva.app`, versionierte `release.properties`, Signierung mit geschützten Secrets, zertifikats-/paket-/versionsgeprüfte Releases. Review-APK separat als `de.korbiva.app.review`, niemals reguläres Release oder Update der echten App.

Metrische Vorbelegungen ml/l und g/kg bleiben wie beauftragt später. Vollständige Geräteabnahme, negative HTTP-Schreibproben und historische weitere AP11-Details (Lernranking/Wischgeste/optionale Logos) sind damit nicht automatisch abgeschlossen.

## Actions sparsam auslösen

Zwischenstände lokal prüfen. Die Paket-Workflows reagieren nur auf den bewussten Wechsel eines PR von Draft zu „Ready for review“ oder auf manuellen Start. Ein normaler Push/synchronize löst keinen erneuten vollständigen Paketlauf aus. Erst wenn die lokalen Prüfungen abgeschlossen sind, PR #18 einmal bewusst bereitstellen: Android/Room, Worker und Vertragsprüfung. Wiederholung nur nach relevantem Fehler oder neuem Prüfgrund. Historische main-/Pilot-Trigger betreffen ihren eigenen engen Umfang. Der dauerhaft signierte Release ist ausschließlich manuell von main aus mit Environment-Freigabe möglich.

## Einmalige Schlüssel-Einrichtung auf Windows

Voraussetzungen: Python 3, JDK mit `keytool`, GitHub CLI (`gh`) und lokal bestätigte Anmeldung `gh auth login`. Programme nicht auf dem Nextcloud-Server nachinstallieren, solange der Windows-PC geeignet ist. Im GitHub-Repository das Environment **android-release** anlegen, Zugriff auf main begrenzen und die Freigaberegeln für Releases einstellen. Keine Signiergeheimnisse für PR-Workflows bereitstellen.

1. Ein langes eigenes Passwort im Passwortmanager erzeugen und speichern.
2. In PowerShell aus dem geprüften Projektverzeichnis ausführen:

```powershell
python tools/android_signing_setup.py create --directory "$env:USERPROFILE\.korbiva-signing"
```

Die verdeckte Abfrage benötigt das gerade gespeicherte Passwort. Der Helfer erzeugt einmalig einen verschlüsselten PKCS12-Keystore und einen öffentlichen Zertifikatsbericht. Existierende Zielordner/Schlüssel werden nie überschrieben.

3. `korbiva-release.p12` zusätzlich im Passwortmanager als Datei sichern. Das Passwort ebenfalls dort sichern. Unterstützt der Passwortmanager keine Dateien, die technische Sicherungsmethode vor Veröffentlichung klären; nicht ungeschützt in den Syncordner kopieren.
4. Die Datei testweise aus dem Passwortmanager in einen anderen privaten lokalen Ordner wiederherstellen, etwa `$env:USERPROFILE\korbiva-key-restored\korbiva-release.p12`. Danach:

```powershell
python tools/android_signing_setup.py publish-secrets --directory "$env:USERPROFILE\.korbiva-signing" --backup-file "$env:USERPROFILE\korbiva-key-restored\korbiva-release.p12"
```

Der Helfer prüft den Keystore, identische wiederhergestellte Sicherung und das verdeckt bestätigte Passwort. Er übergibt die vier Signiergeheimnisse über die Standardeingabe von `gh` an das Environment, nicht in Befehlszeilen/Logs. Der öffentliche Zertifikatsfingerabdruck wird als Environment-Variable gespeichert. Ein bereits hinterlegter anderer Signierer wird nicht überschrieben. Private Schlüssel und Passwortwerte niemals in Chat/Git/Actions-Artefakte übernehmen. Lokale Zwischenkopien erst nach erfolgreicher Sicherungs-/Wiederherstellungsprobe verwalten; der Passwortmanager ist die dauerhafte Sicherung.

Die Bedienung dieses Helfers und das Eintragen in den persönlichen Passwortmanager benötigen den Betreiber. Im Rahmen der Implementierung wurden **keine echten Schlüssel erzeugt oder Secrets hinterlegt**.

## Release und Übergang

Nach Review/Merge des gesamten Pakets nach main: den Workflow „Korbiva permanent signed release“ manuell starten und im geschützten Environment freigeben. Er führt Tests vor dem Signieren aus, prüft `versionName`/`versionCode`, die endgültige Paketkennung und den erwarteten Signierer sowie einen höheren Code als alle bisherigen android-Releases. Kein Debug-Fallback, kein Ersetzen vorhandener Releases. Temporäre Keystore-Dateien werden auch bei Fehlern entfernt. Nur APK, Signaturbericht und öffentliche Build-Metadaten werden veröffentlicht.

Die bisherige AP11-Test-App bleibt zunächst installiert. Vor dem Wechsel offene Aufträge/Änderungen vollständig klären und den Serverbestand sichern. Die neue dauerhafte Beta daneben installieren und ihre einmalig neuen Gerätekennungen provisionieren; keine alte UUID/Sequenz manuell kopieren. Dieselbe bestehende Datenbank und derselbe Dataset bleiben erhalten. Effektive Rechte und gemeinsame Sicht prüfen; erst danach alte App abmelden/ablösen. Danach erfolgen Updates derselben App-ID und desselben Signierers ohne neue Gerätefreigabe.

Ein tatsächlich signierter Release und das Übereinanderinstallieren zweier dauerhaft gleich signierter Versionen können erst nach Schlüssel-Einrichtung und Gerätezugriff nachgewiesen werden. Ein Review-Build ist dafür kein Ersatz. Ein realer Schlüsselsatz und Geräteabnahme bleiben klare Betriebsabhängigkeiten, keine bereits bestandenen Tests.
