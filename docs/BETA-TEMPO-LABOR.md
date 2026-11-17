# Beta: Tempo- und Konfliktmessung

Nutzerauftrag 17.11.2026, vorbereitet für **0.2.1-beta.8 / Code 1008**. Messbereich im Profil, ausschließlich in Beta-Versionen. [PR #28](https://github.com/Bhomas86/Korbiva/pull/28) ist vollständig geprüft. Noch keine APK, echte Servermessung oder Bereitstellung durchgeführt. Die normalen Einkaufsabläufe werden in diesem Paket nicht umgebaut.

## Was verglichen wird

| Variante | Übertragung | Erwartete Käufe | Konfliktrisiko |
| --- | --- | --- | --- |
| Einzeln | ein Auftrag bis zur fachlichen Bestätigung, ein HTTP-Aufruf gleichzeitig | vollständig | abhängige Käufe geordnet |
| Stapel | unabhängige Aufträge vorab in Room, bis vier HTTP-Aufrufe gleichzeitig | vollständig | abhängige Käufe weiterhin geordnet |
| Spekulativ | auch Kaufaufträge mit derselben ursprünglichen Einkaufsrevision vorab festgeschrieben | voraussichtlich nur erster Kauf bestätigt | übrige Käufe werden revisionsgebunden abgewiesen |

Die Varianten benutzen unveränderte v1-Mutationen, `RoomSyncStore`, `SyncEngine`, `NextcloudDavTransport` und den wirklichen SQLite-Worker. Es gibt keine gelockerten Revisionen, neue Sammelmutation oder umgangene Bestätigung. Zusätzlich setzen zwei virtuelle Installationen absichtlich dieselbe Artikelrevision auf verschiedene Mengen: genau eine Änderung muss mit `VERSION_CONFLICT` abgewiesen werden. Beide verwenden das angemeldete Konto; dies ist kein Test zweier Benutzer oder produktiver Rechteisolation.

Pro Variante: Produkte erstellen, Artikel hinzufügen, Mengen ändern, entfernen, neue Kaufposten vorbereiten und abhaken. Kontrolliert werden angenommene/abgewiesene Aufträge, Mengen, offene Posten, eindeutige Kaufquellen und Vollständigkeit. 8 oder 20 Artikel, 1 oder 3 Wiederholungen; die Variantenreihenfolge wechselt zwischen Wiederholungen. Ein neuer Vergleich erstellt neue künstliche Namen/IDs, keine automatische Bereinigung. Zunehmende Bestandsgröße kann Laufzeiten beeinflussen.

## Messwerte und Grenzen

- Je Phase: Dauer, lokale Room-Reservierung, aufsummierte PUT-Zeit, HTTP-/Steueraufrufe, P50/P95 bis zum lokalen Abschluss anhand von Receipt **und** bestätigtem Snapshot/ACK. Abschlusslatenzen enthalten auch fachlich abgewiesene Aufträge; deren Anzahl steht separat daneben. Summierte parallele PUT-Zeiten können die Wandzeit übersteigen.
- Server je Variante: CPU-Zeit des Prozesses, Wandzeit, HTTP-Zeit/-Anzahl, Zyklen, angewandt/abgelehnt/Lücken/Dubletten. Diese Gesamtwerte enthalten Vorbereitung und Laborsteuerung; sie sind keine reine Phasenmessung und keine Messung der Nextcloud-CPU.
- Daten-/Kaufvollständigkeit steht vor Tempo; der Bericht wählt keinen automatischen Sieger. Die spekulative Variante ist bewusst unvollständig. Acht bzw. 20 Stichproben sind kein belastbarer allgemeiner Leistungsgrenzwert.
- Zwei-Sekunden-Undo, menschliche Eingabe, normale Listenprojektion und Renderzeit sind ausgeschlossen. Die normale Synchronisierung pausiert während des Vergleichs. Daraus lässt sich noch keine schnellere normale Bedienung ableiten.

## Trennung und Begrenzung

Android verwendet eine eigene `beta-speed-lab.sqlite3`. Vor dem ersten Schreibzugriff werden Ordnerform, Labormarker, fremde Dataset-ID, Manifest, Einheiten und beide Gerätebindungen kontrolliert. Alle HTTP-Ziele sind auf den Laborpfad begrenzt. Das eigene App-Passwort wird nur im Speicher verwendet; Berichte enthalten keine Konten, Serveradressen, Geräte-/Operation-IDs oder Artikelinhalte.

Der neue Serverhelfer nutzt nur die vorhandene Workeridentität, erstellt einen **neuen**, zufällig benannten `Tempo-Test-<32 Hexzeichen>`-Ordner im Worker-Dateibereich und teilt diesen mit dem bestehenden Testkonto (Lesen/Ändern/Erstellen/Löschen, keine Weiterfreigabe). Die ganze wegwerfbare Testfreigabe ist beschreibbar: keine Übernahme in das produktive Rollenmodell. Eigene Datenbank, eigener privater Plan und eigener Writer-Lock; bestehender S10-Worker, alter Dienst und Haushaltsbestand bleiben unverändert. Kein Gruppenordner-ACL-Umbau. Ein vorhandener Ordner wird nur mit passendem unveränderlichem Besitzmarker weiterverwendet.

Der Testworker wartet **nach** jedem vollständigen Zyklus 3000, 1000 oder 500 ms; HTTP-/Verarbeitungszeit kommt hinzu. Das bedeutet nicht garantiert zwei Zyklen/Sekunde. Bei ausbleibendem wachsendem App-Heartbeat fällt er nach 90 Sekunden auf 3000 ms zurück. Die App sendet alle 30 Sekunden ein Lebenszeichen; Abbruch/Verlassen startet keine weiteren Anfragen, laufende HTTP-Anfragen können noch enden. Der Prozess ist auf 30 Minuten voreingestellt (höchstens 120), beendet sich danach und besitzt keinen Boot-Autostart. Stopp im Terminal mit Strg+C. Die bestehende Arbeitskopie darf während eines laufenden Testworkers nicht aktualisiert werden.

### Fehlerdiagnose des Laborworkers

Nach zwei vom Betreiber gemeldeten 1000-ms-Abbrüchen mit `SyncError` ergänzt der Laborstarter seine letzte Fehlerzeile um `diagnostics`. Die genaue Ursache der bisherigen Abbrüche ist damit noch nicht nachgewiesen. Die Diagnose enthält:

- `stage`: betroffener Schritt, etwa `read_state`, `publish_receipt` oder `delete_processed`.
- `reason`: fester bereinigter Fehlercode, etwa `dav-locked`, `snapshot-same-version-conflict` oder `receipt-content-conflict`. Unbekannte Validierungsfehler bleiben `sync-validation-failed`.
- `last_http`: Methode, feste Ressourcenrolle, HTTP-Status und Dauer der letzten Anfrage im Schritt; bei fehlender Anfrage `null`. Ein erfolgreicher HTTP-Status beweist keine erfolgreiche Inhaltsprüfung. Ein unbekannter Status bleibt `null`.
- `last_completed_cycle_version`: Version des letzten vollständig erfolgreichen Zyklus dieses Prozesses; vor dem ersten erfolgreichen Zyklus `null`. Das ist keine Aussage darüber, ob der fehlgeschlagene Zyklus bereits SQLite-Änderungen committed hat.

Beispiel einer möglichen Receipt-Sperre (synthetisch, kein Live-Nachweis):

```json
{"stage":"publish_receipt","reason":"dav-locked","last_http":{"method":"GET","resource":"receipts","status":423,"elapsed_ms":210},"last_completed_cycle_version":286}
```

Ausgegeben werden keine URLs, Geräte-/Auftrags-IDs, Dateipfade, Header, Antworttexte oder Auftragsinhalte. Bei einem endgültigen Fehler beendet sich der Starter weiterhin mit Exitcode 2. Die gebundenen Workerquellen und die Android-App bleiben unverändert. Für den nächsten Serverlauf müssen der aktualisierte Laborstarter und seine Diagnose-/Retrymodule gemeinsam verfügbar sein. Keine neue APK nötig. Nach einem Fehler die vollständige letzte JSON-Zeile sichern; offene Aufträge erhalten und nicht neu nummerieren.

Lokale Prüfung am 17.11.2026: 314 Werkzeugtests (acht optionale Auslassungen) und 126 Worker-Tests erfolgreich. Acht neue Fälle prüfen unter anderem Receipt-/Steuerdateisperren, Snapshot-Inhaltsabweichung trotz HTTP 200, bereinigte Ausnahmeverkettung, den tatsächlichen Laborlauf bis zum Fehler und die JSON-Ausgabe mit Exitcode 2. Keine Datei der bestehenden Worker-Aktivierungsbindung geändert. Noch kein neuer Serverlauf; die Ursachen der beiden gemeldeten Abbrüche bleiben offen.

### Bestätigter Workerfehler und begrenzte Wiederholung

Der anschließende Betreiberlauf mit Diagnosecode `cde85b0` belegt einen Workerabbruch bei `read_operation`: GET der Inbox lieferte HTTP 423 nach dem letzten vollständigen Zyklus mit Version 288. Dies belegt die Ursache dieses Abbruchs, nicht rückwirkend die Ursache der beiden früheren generischen Fehler. Der Nutzer hat den zugehörigen App-Lauf bewusst abgebrochen, weil kein Fortschritt erkennbar war; `app_or_profile_inactive` ist hier diese Bedienhandlung.

`tools/beta_speed_retry.py` wiederholt ausschließlich ausdrücklich mit HTTP 423 beantwortete GET-/PROPFIND-/PUT-/DELETE-Anfragen im Laborlauf. Höchstens vier Versuche mit 500/1000/2000 ms Pause, insgesamt höchstens 3500 ms geplante Pause pro Anfrage; HTTP-Zeit kommt hinzu. Pfad, Bytes und bedingte Header bleiben identisch. Andere HTTP-Status, Netzwerkfehler und inhaltliche Konflikte behalten ihr bisheriges Verhalten. Ganze Verarbeitungszyklen oder bereits committete Mutationen werden nicht blind wiederholt. Nach dem vierten Versuch geht HTTP 423 an den bisherigen Aufrufer zurück: Lesen und Publizieren brechen ab; nicht bestätigtes bedingtes Löschen lässt den Auftrag für Replay stehen. Keine neue Auftrags-ID. Signal und Prozesslaufzeitgrenze unterbrechen Retrypausen vor der nächsten Anfrage. Die Grenze bleibt 120 Minuten, `--minutes 240` ist ungültig.

Terminalereignisse `beta-speed-lab-transport` zeigen Wartebeginn/-ende, gestartete Wiederholungen, aufgehobene Sperren und ausgeschöpfte Versuche mit festen Ressourcenrollen. `lock_retry_finished` bedeutet nur, dass die letzte Antwort kein 423 mehr war; nachfolgende HTTP-/Inhaltsprüfungen können trotzdem scheitern. Serverstatistiken ergänzen `lock_responses`, `retry_attempts_started`, `scheduled_retry_wait_ms`, `actual_retry_wait_ms` und `locks_cleared`. `http_requests` zählt jeden tatsächlichen Versuch, `http_ms` nur die HTTP-Aufrufe; Wartezeiten werden separat gezählt. Die bestehende APK übernimmt die neuen Zusatzfelder nicht automatisch in ihren kopierten Bericht; die Terminalausgabe liefert die Worker-Retrydetails.

Für die bereits vorhandene Diagnose-Arbeitskopie, nachdem der Laborworker beendet ist:

```bash
cd ~/Korbiva-worker-diagnose &&
git fetch origin feature/beta-lab-audit &&
git switch --detach FETCH_HEAD &&
sudo -v &&
python3 tools/beta_speed_lab.py run --enable-writes --use-sudo --minutes 120
```

Kein erneutes `git worktree add` für denselben vorhandenen Ordner. Danach in der App mit 8 Artikeln, einer Wiederholung und 1000 ms testen; App/Messbereich offen lassen. Offene Laboraufträge werden vor neuen Aufträgen geklärt.

**Für die nächste ohnehin erforderliche APK-Anpassung vorgemerkt:** aktuellen Schritt um dessen Zeitstempel und Fortschritt „x/y Schritte erledigt“ ergänzen, damit Wartephasen erkennbar sind. Dafür jetzt ausdrücklich keine neue APK und keine Androidänderung.

Lokale Folgeprüfung am 17.11.2026: 324 Werkzeugtests (acht optionale Auslassungen) und 126 Worker-Tests erfolgreich. Zehn zusätzliche Fälle prüfen identische GET-/PROPFIND-/PUT-/DELETE-Wiederholungen, das Vier-Versuche-Limit, Signal-/Zeitlimitunterbrechung, unverändertes Verhalten anderer Fehler, tatsächliche Retryzählung im Laborlauf sowie SQLite-Replay nach ausgeschöpfter Receipt-Sperre ohne doppelte Mutation. Die gesondert erweiterte Prüfung temporärer Inbox-/bedingter DELETE-Sperren ist ebenfalls grün. Keine Datei der bestehenden Worker-Aktivierungsbindung geändert. Die Korrektur ist lokal geprüft; ein echter Servernachtest steht aus.

### Langlauf: bestätigte Snapshotgrenze und Wiederaufnahme

Der Betreiber hat nach der Retrykorrektur abgeschlossene Einzelläufe mit 1000 und 500 ms gemeldet. Im anschließenden 1000-ms-Lauf mit drei Wiederholungen sind acht der neun Profile abgeschlossen; Batch/Wiederholung 3 wartet mit acht hochgeladenen unbestätigten Aufträgen. Workerdiagnose: `publish_state`, keine DAV-Anfrage im fehlgeschlagenen Schritt. Die lesende Größenmessung bestätigt **1.052.685 Bytes** bei bisher **1.048.576 Bytes** Workergrenze, also 4109 Bytes darüber. Dies erklärt diesen Abbruch; ein fehlendes Receipt ist kein Beleg dafür, dass die Mutation noch nicht in SQLite committed wurde.

Der Laborlauf installiert nach Prüfung der isolierten Planbindung `tools/beta_speed_snapshot.py` auf genau seinem DAV-Adapter. Veröffentlichung und GET/Rückleseverifikation von `state/current.json` sind damit auf **4.194.304 Bytes** begrenzt. Das entspricht der bereits vorhandenen Bytebegrenzung von `NextcloudClient` und `StrictJson` in Beta9; weitere Parser-/Schema-Prüfungen bleiben aktiv. Andere Ressourcen und die ursprünglichen gebundenen Workerquellen behalten ihre Limits. Auch der ausschließlich lesende Laborprüfer verwendet für genau diesen Snapshot die angepasste Grenze. Keine globale Änderung von `worker.webdav.MAX_GET`, keine APK und keine Migration/Bereinigung.

Die Terminalzeile `beta-speed-lab-snapshot` enthält nur `snapshot_bytes`, `snapshot_limit_bytes` und `within_limit`. Bei Überschreitung der neuen Grenze erfolgt vor dem PUT ein `snapshot-size-limit` mit beiden Bytezahlen statt eines generischen Fehlers. Publikation bleibt bytegenau rückgelesen; HTTP423-Retry und ETag-Verhalten bleiben erhalten. Die zusätzliche Grenze behebt den aktuellen Laborabbruch, begrenzt aber nicht das fortgesetzte Wachstum des künstlichen Bestands und verspricht keinen Geschwindigkeitsgewinn. Keine automatische Löschung oder Neunummerierung offener Aufträge.

Aktualisierung/Start weiterhin mit dem oben angegebenen Befehl für die vorhandene Diagnose-Arbeitskopie und `--minutes 120`. Beim nächsten App-Messstart werden zunächst die bestehenden Aufträge mit unveränderten IDs und Sequenzen geklärt. Der bestehende Ansatz WebDAV/Worker/SQLite bleibt auf ausdrücklichen Nutzerwunsch erhalten; AppAPI wird nicht umgesetzt.

Lokaler Nachweis: 332 Werkzeugtests (acht optionale Auslassungen) und 126 Worker-Tests erfolgreich; acht zusätzliche Snapshotfälle einschließlich echter SQLite-Wiederaufnahme von acht bereits committeten Aufträgen nach der alten 1-MiB-Grenze. Exakte neue Obergrenze, Überschreitung vor HTTP, begrenztes Lesen, bytegenaue Rückleseprüfung, ETag/423-Zusammenspiel und lesender Audit geprüft. Nach abschließender Begrenzung explizit größer angeforderter Snapshotantworten sind alle acht Snapshotfälle erneut grün. Die bestehenden Worker-Aktivierungsdateien sind unverändert; der Servernachtest dieser Korrektur ist noch offen.

Offene Laboraufträge bleiben beim Abbruch unverändert in Room und werden vor neuen Aufträgen regulär geklärt. Bei verlorenen lokalen Zählern wird gestoppt; keine Sequenzen zurücksetzen oder IDs ersetzen. Neuinstallation/App-Datenlöschen kann ein neues Labor erfordern. Laborordner, DB und Receipts werden nicht automatisch gelöscht.

## Betreiberablauf nach geprüftem Merge und Beta 8-Release

Bestehenden S10-Worker nicht ersetzen oder beenden. Auf dem Nextcloud-Server in einer weiteren Shell zunächst aktuelle Quellen holen (wenn kein Laborworker läuft):

```bash
cd ~/Korbiva-s10-setup &&
git fetch origin main &&
git merge --ff-only origin/main &&
sudo -v &&
python3 tools/beta_speed_lab.py prepare --enable-writes --use-sudo
```

Standardmäßig liest der Helfer den vorhandenen S10-Plan `~/.local/state/korbiva/ap12-s10-preparation-01`; bei abweichendem Plan `--source-plan PFAD` angeben. Der neue Plan liegt getrennt in `~/.local/state/korbiva/beta-speed-lab`. Ausgabe `phone_folder` im Profil eintragen. Falls Nextcloud die Freigabe nicht automatisch annimmt, im angemeldeten Testkonto die neue Laborfreigabe annehmen und ihren exakten Namen prüfen. Falls ein Namenskonflikt zur Umbenennung führt: stoppen und zuordnen, nicht den normalen Syncordner umstellen.

Dann in dieser zusätzlichen Shell:

```bash
cd ~/Korbiva-s10-setup &&
sudo -v &&
python3 tools/beta_speed_lab.py run --enable-writes --use-sudo --minutes 30
```

Für drei Wiederholungen oder 20 Artikel gegebenenfalls `--minutes 120` wählen. Der Aufruf benötigt das vorhandene Dienst-Credential über sudo; keine Tokens in Befehle eingeben oder senden.

Beta 8 als normales Update installieren, Profil → „Beta · Geschwindigkeit und Konflikte“ → „Messbereich öffnen“. `phone_folder` eintragen; zuerst 8 Artikel, eine Wiederholung, 3000 ms. Danach mit 1000 ms und 500 ms wiederholen und jeweils **Messbericht kopieren**. Gerät/Netz gleich lassen; Reihenfolge der Intervalle bei einer Wiederholung umkehren. Falls der Test fehlschlägt: Bericht und bereinigte Fehlerklasse des Laborworkers sichern. Keine eigene Queue-Bereinigung durchführen. Kurze normale App-Verbindungsprüfung nach dem Messlauf; echte Einkaufsdaten sind nicht Bestandteil dieses Benchmarks.

## Fundstellen und Ausschluss aus stabilen Versionen

- [BetaToolsProfile.kt](../android-connection-beta/app/src/betaTools/kotlin/de/korbiva/connectionbeta/BetaToolsProfile.kt): Bedienung/Lebenszyklus; [SpeedLab.kt](../android-connection-beta/app/src/betaTools/kotlin/de/korbiva/connectionbeta/bench/SpeedLab.kt): echte Messung, strikte Laborprüfung.
- `app/src/stableTools/.../BetaToolsProfile.kt`: leere Brücke. `app/build.gradle.kts` wählt das Source-Set nach `-beta.` in der Versionsnummer; Aktivierung für stabile Versionen ist verboten. `-PbetaTools=false` prüft den Ausschluss bereits im Beta-Paket.
- `tools/beta_speed_lab.py`: isolierte Servervorbereitung/-lauf; bestehende gebundene Worker-/Provisionierungsquellen werden nicht geändert.
- `tools/verify_benchmark_exclusion.py`: Prüfung tatsächlicher Klassen-JARs und APK-Dex auf Laborklassen/Steuerzeichenfolgen. CI kompiliert zusätzlich ohne Testmodul; der permanente Release prüft die fertige APK passend zur Version.
- `src/testBeta`: künstlicher echter Worker mit normalem Transport/Queue; `src/testBetaRoom`: echte Native-Room-Wiederaufnahme und Compose-Bedienung. Künstliche schnelle Antworten belegen die Korrektheit, keine reale Netzwerkgeschwindigkeit.

Offen bleiben die getrennten UX-Korrekturen: mehrere Käufe schnell vormerken, lokaler Wagenwechsel nach Undo bei ausstehender Bestätigung, einheitliche Bearbeitung und Vorschläge erst nach wirklichem Hinzufügen ausblenden. Nach den realen Messungen kann das nächste zusammenhängende Paket begründet werden.

## Paketprüfung

Lokale Prüfung: 125 JVM-App-Tests und Lint, 126 Worker-, 291 Werkzeugtests (acht optionale Auslassungen), acht Vertragsfälle und tatsächliche Java11-Zeitregression erfolgreich. [Android-Paketlauf 44059679584](https://github.com/Bhomas86/Korbiva/actions/runs/44059679584) für Code `c891a2e` erfolgreich: **200 Android-Tests/Lint**, darunter der vollständige Native-Room-Vergleich mit Wiederaufnahme sowie zwei Compose-Start-/Abbruchfälle. Zusätzlich echte Java11-Regression und kompilierter Modulausschluss erfolgreich. [Worker/Werkzeuge](https://github.com/Bhomas86/Korbiva/actions/runs/44059679519) und [Vertrag](https://github.com/Bhomas86/Korbiva/actions/runs/44059679531) ebenfalls grün. Kompilierter Beta-Build mit drei Labor-Markern, zusätzlicher Build mit `betaTools=false` ohne diese Marker. [Strukturierter Paketnachweis](test-results/beta-speed-lab-2026-11-17.json). Keine APK, keine Serveränderung und kein gemessener Live-Tempoerfolg aus diesen künstlichen Prüfungen.

Die 21 Dateien der bestehenden S10-Aktivierungsbindung sind bytegleich zu main; SHA256 `6060791774820ec3484f36cdccf0856982fdf8051af7337cde8af157ab8b8e8e`. Nach dem geprüften Code folgen ausschließlich Status-/Nachweisdokumente.
