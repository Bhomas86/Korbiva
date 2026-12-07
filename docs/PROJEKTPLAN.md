# Projektplanung – AP13 bis AP15

Stand 19.11.2026. **Aktualisierte und vom Nutzer bestätigte Paketplanung** nach der AP12-Abnahme. Dies ist eine Neufassung für die weitere Arbeit, keine wiedergefundene ursprüngliche AP01–14-Checkliste. [Projektstatus](PROJEKTSTATUS.md) führt Abschlüsse und Nachweise; [AP12](AP12-ABNAHME.md) bleibt abgenommen und abgeschlossen. **AP13 ist am 18.11.2026 vom Nutzer vollständig abgenommen und abgeschlossen**, einschließlich des vereinbarten realen Geräte-/Größentestdurchlaufs. [Abnahme und Nachweise](AP13-ABNAHME.md). AP14-Korrekturen sind übernommen; AP15 wird aktuell in PR35 vervollständigt. Die ausdrücklich zurückgestellten Einheiten-/Vorschlagspunkte bleiben separat dokumentiert.

## AP13 – Datenaufteilung und Synchronisierung

**Abgeschlossen.** Die nachstehenden Anforderungen beschreiben den erledigten Paketumfang. Maßgeblich sind [Abnahme, Testergebnisse und bewusst begrenzter Testumfang](AP13-ABNAHME.md). Kein weiterer AP13-Testauftrag aus älteren Planungsformulierungen.

Ziel: Der regelmäßig übertragene aktuelle Zustand wächst nicht mit der gesamten Einkaufshistorie. Die Architektur bleibt native Android-App ↔ Nextcloud Files/WebDAV ↔ zentraler SQLite-Worker.

- **Stapelverarbeitung in allen vorhandenen Fachbereichen:** Listenposten in Allgemein/Geschäft, Geschäfte, Produkte/Bezeichnungen und Einkaufsaktionen. Einzelne unveränderliche Aufträge behalten; abhängige Sitzungsaktionen erst nach bestätigter Vorgängerrevision senden. Keine neue frei benannte Listenentität aus diesem Auftrag ableiten.
- `state/current.json` auf aktive Listen/Sitzungen, letzte drei Abschlüsse und konsistente Versionsverweise ausrichten. Die Anzahl allein garantiert keine feste Bytegrenze; Größe zusätzlich prüfen.
- Produkte, Supermärkte und Einheiten in einen separat versionierten Stammdatenbestand auslagern, lokal cachen und nur bei Änderung nachladen.
- Ältere Einkäufe in **eine Archivdatei je Monat**, beispielsweise `archive/2026-11.json`, auslagern. Kleines Archivverzeichnis mit Dateinamen und Versionskennungen/ETags; unveränderte Archive nicht erneut übertragen oder fürs Lernen verarbeiten. Maßgeblich ist die Änderung gegenüber dem zuletzt bekannten Stand, nicht allein das Alter einer Datei.
- Lernaktualisierung frühestens nach sieben Tagen und nur bei neuer relevanter Historie prüfen. Fehlende/geänderte Daten während der geöffneten App laden und verarbeiten; bisherige Ergebnisse bis zur erfolgreichen Aktualisierung nutzen. Persönliche Planung, gemeinsame Abhakreihenfolge, Undo, Restore derselben Sitzung und historische Mengen-/Einheitensnapshots erhalten.
- Verifizierte Veröffentlichung mit konsistenten Katalog-/Archivverweisen sowie Wiederaufnahme offener Aufträge vor der Umstellung konkretisieren und prüfen. Keine Daten allein zur Verkleinerung des Snapshots löschen.
- **Workerstandard 1000 ms Pause nach jedem vollständigen Zyklus** umsetzen, zuzüglich HTTP-/Verarbeitungszeit. Die bisherige normale Workerbasis lässt in der Konfigurationsprüfung erst drei Sekunden zu; diese Prüfung und die Aktivierungsbindung bei der Änderung berücksichtigen.
- Bei der hierfür erforderlichen nächsten APK den Messbereich um Zeitstempel des aktuellen Schritts und Fortschritt „x/y Schritte erledigt“ ergänzen.

Der vereinbarte reale AP13-Größen-/Wiederaufnahmedurchlauf ist abgeschlossen; kein erneuter pauschaler AP12-Abnahmedurchlauf.

## AP14 – Bedienung und verbleibende Komfortfunktionen

**Codeumsetzung 18.11.2026 in [PR #32](https://github.com/Bhomas86/Korbiva/pull/32):** Übernommene Fehler, Vorschlagsannahme, metrische Vorbelegungen/exakte Anzeige sowie optionale Faviconlogos sind gesammelt umgesetzt. [Prüfstand](AP14-ARBEITSSTAND.md), [Vertrag und Aktivierungsgrenzen](AP14-LOGOS-UND-EINHEITEN.md). Codepaket geprüft:250 Android-/157 Worker-/333 Werkzeugtests sowie Java11/Modulausschluss/Vertrag erfolgreich; kleine finale Logo-Abbruchsicherung zusätzlich lokal geprüft. Gezielte Geräteabnahme bleibt offen; keine neue APK oder vollständige AP14-Nutzerabnahme. Nachfolgende „nur vorgemerkt“-Hinweise sind die historischen Ausgangsbefunde, nicht der aktuelle Implementierungsstand.

### Verbindlich zuerst bearbeiten – Übernahme aus abgeschlossenem AP13

Nutzerentscheidung 18.11.2026: AP13 vollständig abschließen; die offenen Punkte zu Beginn des neuen AP bearbeiten. Reihenfolge: Archiv-Restore-Absturz, Archiv-Lade-/Aktionszustand, Erreichbarkeit von „Hinzufügen“ bei Tastatur, Tastatur nach Mengen-OK schließen, lokaler Wagenwechsel nach zwei Sekunden mit Pending-Kennzeichnung. [Übergabe und Nachweise](AP13-ABNAHME.md). Noch keine dieser Korrekturen implementiert. Die nachfolgenden Rückmeldungen sind historische Befunde; ihre frühere Wartebedingung „erst alle Tests abschließen“ ist durch den jetzigen Testabschluss erfüllt. Umsetzung beginnt im neuen AP14, nicht in diesem Dokumentationsabschluss.

**Ergänzter Fehlerbefund 18.11.2026 – Archiv-Wiederherstellung:** Der Nutzer bestätigt im gerade beschriebenen älteren, durch Herunterscrollen geöffneten Einkauf: Antippen von „Wiederherstellen“ führt zum App-Absturz. Damit ist dieser konkrete Wiederherstellungsfall fehlgeschlagen; eine zuvor sichtbare Aktion belegt keine funktionierende Wiederherstellung. Die früher erfolgreich geprüfte Wiederherstellung eines aktuellen Einkaufs bleibt ein getrennter Nachweis. Absturzursache/Stacktrace und möglicher bereits angelegter oder gesendeter Auftrag sind noch ungeklärt; aus dem Absturz weder eine erfolgreiche noch eine ausgebliebene Serveränderung ableiten. Später gezielt Archivdetails/Ladezustand, Aktionsfreigabe, dauerhafte Queue und Verhalten nach App-Neustart kontrollieren. Gemäß Nutzerreihenfolge jetzt nur dokumentieren; Korrektur erst nach Abschluss der laufenden Tests, keine neue APK oder Actions.

**Nutzerrückmeldung zum Archiv-Größentest, 18.11.2026 – nur vormerken:** Nach Veröffentlichung von Version 1403 hat der Nutzer ausdrücklich weiter nach unten gescrollt und einen älteren Einkauf außerhalb der neuesten drei geöffnet. Er meldet „Wird geladen“ und eine vorhandene Wiederherstellungsoption; sonst funktioniert es wie beschrieben. Ladeanzeige, Abschluss des Ladens und Verfügbarkeit der Wiederherstellung später gemeinsam mit den übrigen vorgemerkten UI-Punkten kontrollieren. Noch keine intern reproduzierte Ursache und kein Nachweis, dass die Ladeanzeige dauerhaft hängt; bloß sichtbare Wiederherstellung nicht als ausgeführte Wiederherstellung dieses alten Einkaufs werten. Jetzt keine Korrektur oder neue APK. Der Worker hat die v2-Publikation bei Version 1403 bestätigt; lokale Projektion zuvor: Gesamtbestand 1.350.912 Bytes, Novemberarchiv 1.346.407 Bytes, current 8.055 Bytes. Diese Projektionsgrößen nicht als getrennt gemessene Cloud-GET-Bytezahlen ausgeben.

**Weitere Nutzerrückmeldung 18.11.2026 – erst nach Abschluss der laufenden Tests bearbeiten:** In der Vorbereitung ist „Hinzufügen“ nach der Eingabe bei geöffneter Bildschirmtastatur nicht erreichbar/bedienbar; Screenshots zeigen den unteren Aktionsbereich durch die Tastatur verdeckt. Sicherstellen, dass die Aktion mit geöffneter Tastatur erreichbar und bedienbar bleibt; genaue Ursache noch nicht intern reproduziert. Bestätigung des Mengenfelds mit Tastatur-OK fügt laut Nutzer den Artikel bereits hinzu, lässt aber die Tastatur sichtbar. Nach erfolgreicher lokaler Annahme der Eingabe soll die Tastatur geschlossen werden. Das bedeutet noch keine Serverbestätigung. Beide Punkte nur vormerken, jetzt keine UI-Korrektur oder neue APK. Keine Artikelbezeichnungen aus den Screenshots übernehmen.

**Nutzerbefund 18.11.2026 – Wagenwechsel nach der Undo-Frist, nur vorgemerkt:** In der installierten App bleiben zum Kauf vorgemerkte Artikel nach Ablauf der zwei Sekunden ausgegraut in der offenen Einkaufsliste stehen, während die Synchronisierung aussteht. Gewünscht: Nach Ablauf der Undo-Frist sofort lokal aus der offenen Liste in den Einkaufswagen verschieben; dort auf die Serverbestätigung warten und den unbestätigten Zustand erkennbar halten. Der lokale Wagenwechsel darf noch keine fachliche Serverbestätigung behaupten; dauerhafte Auftragsdaten und sichtbare Konflikt-/Fehlerbehandlung erhalten. **Ausdrückliche Reihenfolge: zuerst alle laufenden Tests durchführen, diese Korrektur noch nicht implementieren.** Screenshot bestätigt den Wartezustand; Artikelbezeichnungen werden hier nicht übernommen.

- AP13 enthält bereits die geordnete Stapelannahme und mehrere getrennte Undo-Fenster für schnelle Käufe. Noch offene Fragen zum lokalen Wagenwechsel nach der Undo-Frist und zu Vorschlägen gezielt in AP14 bearbeiten; die neue Folgequeue erhalten.
- Optionale Geschäftslogos entsprechend der bestehenden UI-Vorgaben einplanen; zentrale Dateiablage, lokaler Cache und Kürzelfallback erhalten.
- Metrische Einheitenvorbelegungen und kompatible Umrechnung aus dem früher vorgemerkten AP-11-S01 einplanen. Bestehende Einheiten-/Produkt-IDs, exakte Mengen und historische Einheitensnapshots erhalten.
- Nur neue oder betroffene Bedienabläufe prüfen; die AP12-Abnahme bleibt bestehen.

## AP15 – Betrieb, Installation und Freigabe

Aktualisiert19.11.2026 nach den verbindlichen Nutzerentscheidungen.
[Arbeitsstand](AP15-ARBEITSSTAND.md), [Dienstinstallation/Update und Testpaket](AP15-INSTALLATION-UND-UPDATE.md).

- Worker auf demselben Nextcloud-Linux-Server; interaktive Prüfung von HTTPS-Adresse,
  Gruppe, Worker-Benutzername/App-Passwort, Administrator-Benutzername und gemeinsamem Ordner.
- Installer erstellt den gemeinsamen Ordner samt Unterordnern und eingeschränkten Rechten.
  Die [AP13-Erfahrungen mit catalog/archive](AP15-ORDNER-UND-RECHTE.md) sind verbindlich
  übernommen: administrative Einrichtung getrennt vom Worker, frische ACL-Nachprüfung,
  privates an Ziel/IDs gebundenes Journal und Wiederaufnahme ohne Fremdübernahme.
- Administrator fügt Nutzer nur der konfigurierten Nextcloud-Gruppe hinzu. App nutzt
  eigenes Login Flow v2 und Ordnernamen; lokale Verwaltung weist den Ordner/Gerätezugang
  automatisch zu. Kein Einladungscode oder zusätzlicher manueller Freigabeschritt.
- Vier verständliche Anmeldeschritte mit echtem Worker-Zeitstempel. Schreibfreigabe
  ausschließlich aus veröffentlichtem bestätigtem Datenstand, nicht Statusmeldungen.
- Start mit Server, automatischer Neustart, bleibende datierte Fehlerdiagnose und
  lesende App-Wartungsanzeige. Normale Zykluspause eine Sekunde plus Verarbeitung.
- Gruppenentzug sperrt Zugriff/Verarbeitung, Historie unverändert. Kein Versprechen,
  bereits lokal gelesene Daten nachträglich fernzulöschen.
- Keine zusätzliche eigene periodische Sicherung; wöchentliches LXC-Backup vorhanden.
  Updates des Workers per explizitem Skript; App weiterhin per neuer signierter APK.
- Offline-Logocache, ähnliche Produktschreibweisen und unnötige Einkaufswartepausen
  im gemeinsamen Paket korrigieren; sichere Receipt-/Revisionsreihenfolge beibehalten.

Code wird in PR35 gesammelt; bereits bestandene native Ordner-/Geräte-ACL-Tests
bleiben erhalten. Vollständige Dienst-/Anmelde-/Entzug-/Update-/Geräteprüfungen folgen.
Keine vorzeitige AP15-Abnahme oder produktive Umstellung behaupten.

Nach erfolgreichem AP15-Abschluss: offene GitHub-Vorgänge und Branches inventarisieren,
wirklich erledigte/überholte schließen und ungenutzte Branches bereinigen; dann alte
Korbiva-Dienste/Worktrees/Testbestände auf dem Server inventarisieren und die konkrete
Entfernungsliste vorlegen. Erst danach finale Neuinstallation mit neuem Skript.
Andere Nextcloud-Daten/Anwendungen bleiben außerhalb dieser Bereinigung.

## Folgepaket – Native Nextcloud-App

Am 06.12.2026 hat der Betreiber den Beginn einer nativen Korbiva-App bestätigt.
Der Betreiber testet auf seiner bestehenden Nextcloud mit getrennten
Pilotdaten und einem separaten Zugriffsbereich. Zuerst werden zwei Konten,
Gruppenentzug, gebündelte Bestätigung, Wiederholung und Konflikte geprüft.
Danach folgen Android-Anbindung, Datenübernahme und ein eigener Test des
Updatepfads. Die Veröffentlichung im Store ist ein späterer Schritt.
[Installations- und Testanleitung](KORBIVA-NEXTCLOUD-PILOT.md).

Am 07.12.2026 hat der Betreiber den Test des sichtbaren Abgleichs zwischen
zwei Handys zurückgestellt. Der erfolgreiche Android-Stapel und die
Kontrollabfrage mit einem zweiten Konto erlauben den nächsten Schritt
zur Datenübernahme. Zuerst den bisherigen SQLite-Bestand lesend prüfen.
[Bestandsaufnahme und Übernahmeprobe](KORBIVA-NEXTCLOUD-MIGRATION.md).
