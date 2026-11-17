# Beta 9: Dateisperren und auswertbare Labormessung

Nutzerauftrag 17.11.2026: Sperren und Wiederaufnahme intern prüfen, Beta-Messmodul korrigieren und die Auswertung für nachfolgende Fehler erweitern. **0.2.1-beta.9 / Code 1009 vorbereitet, keine APK gebaut oder Geräteabnahme erfolgt.** Paket bleibt mit dem lesenden Gesamtprüfer in PR #29 zusammengefasst. Normale Listen-/Einkaufsbedienung und gebundene Workerquellen bleiben unverändert.

## Ausgangslage und Betreiberbefund

Beta8 wird laut Nutzer auf dem S10/Android12 verwendet. Messungen scheiterten mit HttpFailure bei Geräteinitialisierung und Vorbereitung des Testgeschäfts. Bereinigte Accesslogs belegen zwei GET423 auf Receipts und einen GET423 auf state/current.json, neben erfolgreichen Veröffentlichungen. Der tatsächlich ausgeführte Gesamtprüfer bestätigt die vorgesehenen nativen Rechte aller acht Laborverzeichnisse (15), vorhandener Dateien (11), das Redis-Locking-Backend als lesend erreichbar, Datenbankintegrität, Sequenzkontinuität und passenden Cloudstand 26; drei geprüfte Receipts passen zum Journal. Kein passender Laborprozess wurde gefunden. Dies ist keine Aussage über Prozessliveness; die 30-Minuten-Grenze ist eine mögliche Erklärung. Handy-HTTP und App-Wiederholung bleiben durch diesen Serverbericht unbewiesen. Keine Rechteänderung, kein Reset oder Entfernen von Locks nötig, um die App-Behandlung zu korrigieren. Warum Nextcloud diese Sperren hält und wie lange, ist weiter offen.

## Wiederholung ohne neue Aufträge

Nur der Beta-Source-Set erhält `LabAccess`/`LabTransport`:

- HTTP423 wird pro Transportoperation höchstens viermal versucht (erster Versuch + drei Wiederholungen). Standardpausen 500/1000/2000 ms; insgesamt höchstens 10000 ms **geplante Retry-Wartezeit**. HTTP-Ausführungszeit und Scheduling kommen hinzu. Eine bedingte Uploadoperation kann pro Versuch PUT und anschließenden GET-Inhaltsvergleich benötigen.
- `Retry-After` wird mindestens eingehalten, wenn die Pause noch ins Budget passt. Sonst kein verfrühter Retry: aussagekräftiger Abbruch. 401/403/429/500 und Protokoll-/Validierungsfehler werden durch diesen Mechanismus nicht automatisch wiederholt. Erwartete 404 und mittels Inhaltsvergleich aufgelöste 403/412 bleiben Teil des unveränderten DAV-Vertrags.
- Bei PUT werden genau dasselbe OutboxItem, dieselben Bytes, IDs, Sequenzen und Revisionsbedingungen verwendet. `If-None-Match:*`, Inhaltsvergleich und fachliche Receipt-/Snapshot-/ACK-Prüfung bleiben erhalten. Kein Ersetzen unsicherer Uploads oder Umdeuten einer HTTP201 zu einem Kauf.
- Wartezeiten sind suspendierend und abbrechbar. Vor neuen Requests und erneut nach dem Warten auf einen HTTP-Slot werden Coroutine-Abbruch und aktive App geprüft. Bereits laufende blockierende HTTP-Anfragen können noch bis zu ihrem Timeout enden. Kein automatischer Wiederanlauf einer verlassenen Messung.
- Innerhalb desselben App-Prozesses lässt ein Mutex einen neuen Laborlauf erst zu, wenn ein abgebrochener alter Lauf einschließlich laufender HTTP-Anfrage und Datenbankabschluss beendet ist. Schnelles Verlassen/erneutes Öffnen darf keine konkurrierenden Steuerdatei-Updates erzeugen. Das ist keine geräteübergreifende Sperre; dasselbe Labor nicht parallel auf mehreren echten Handys verwenden.
- Vorhandene Grenzen bleiben: Workerprofilbestätigung 30 s, Queuedrain 150 s, Profil 600 s. Timeout-/Abbruchberichte bleiben erhalten; offene Queue wird beim nächsten expliziten Vergleich regulär geklärt. Kein Löschen oder Zurücksetzen.

## Auswertung innerhalb der Beta

Der JSON-Bericht und die kompakte Profilanzeige ergänzen:

| Feld | Aussage |
| --- | --- |
| `failure` | Terminaler HTTP-Code, Methode, feste Ressourcenklasse, Versuchszahl, Retry-After und Abbruchgrund. Keine rohe Serverantwort. |
| `transport.responses` | Antworten pro Methode/Ressourcenklasse/Status; erwartete404 sind keine Fehlerzählung. |
| `lock_responses`, `retry_attempts_started`, `recovered_transport_operations` | 423-Antworten, tatsächlich gestartete Wiederholungsversuche und anschließend erfolgreiche Transportoperationen. Keine Kauf-/Commitzählung. |
| `scheduled_retry_wait_ms`, `actual_retry_wait_ms` | Geplante und wirklich verstrichene Retry-Wartezeit; in Phasen-Wandzeit und Abschlusslatenzen enthalten. |
| `client_request_ms_by_response` | Aufsummierte Client-Aufrufdauer, einschließlich Warten auf den begrenzten HTTP-Slot; keine reine Server-/Netzwerkzeit. |
| `last_no_response_error` | Fehlerklasse/Ressource/Methode bei Fehler vor einer HTTP-Antwort; keine Exception-Nachricht. |
| `recent_events` | Höchstens 40 letzte Phasen-/Fehler-/Warte-/Wiederaufnahmeereignisse mit UTC- und monotoner relativer Zeit; ältere Aggregate bleiben erhalten. |
| `last_phase_progress` | Anzahl angefordert, lokal reserviert und fachlich erledigt/abgewiesen. `settled` enthält auch Ablehnungen, nicht nur angenommene Käufe. |
| `queue_progress` | Pro virtuellem Akteur: ausstehende Anzahl, Statusgruppen, Upload-/Receipt-/Snapshot-Wartebereich, bestätigter Cache/ACK und reservierter Sequenzstand. Keine Geräte-/Operations-UUIDs. |
| `observed_phone_http` | Tatsächlich erfolgreiche Zugriffsarten dieses Messlaufs unter dem App-Login; kein vollständiger ACL-/Negativtest aller möglichen Pfade. |
| `worker_profile_acknowledgements` | Gelesene Bestätigungen gewählter Workerprofile, keine Zusicherung eines dauerhaft laufenden Workers. `worker_running_verified` bleibt false. |

Initiale Laborprüfung steht jetzt innerhalb der berichteten Fehlerbehandlung. Auch frühe Fehler erhalten einen kopierbaren Bericht. Bei Hintergrund/Profilwechsel oder Benutzerabbruch wird ein bereinigter Checkpoint vor Schließen der Labordatenbank synchron in den privaten Profilpräferenzen gespeichert; die Coroutine bleibt abgebrochen. Der letzte Bericht wird nach Rückkehr sichtbar, ohne Netzwerkneustart. Unveränderte Room-Queue bleibt getrennt von diesem Diagnosebericht. Kein Schutz gegen Geräte-/Speicherdefekte behaupten.

Die normale Profilansicht zeigt die Version/Startzeit des gespeicherten Berichts, eine kurze Zusammenfassung und einen Fehlerhinweis; ausführliches JSON ist aufklappbar, der gesamte Bericht weiter kopierbar. Während eines laufenden Vergleichs wird ein früherer Bericht ausdrücklich als solcher markiert.

Es werden keine URLs, Header, Tokens, Konten, tatsächlichen Geräte-/Operations-IDs, Artikelinhalte oder Exception-Nachrichten gesammelt. Die Auswertung liegt ausschließlich im Beta-Modul; stabile Klassen-/APK-Prüfung bleibt verpflichtend.

## Interne Prüffälle vor einem Build

- Kurzzeitige 423 an Manifest, Geräte-Snapshot, Receipt, bestätigendem Post-COMMIT-Snapshot, Kontroll-PUT und Statistik-GET.
- Upload serverseitig bereits committed, danach simulierte 423 statt erfolgreicher Antwort: unveränderte Bytes unter demselben DAV-Pfad und keine neue logische Operation.
- Dauerhafte 423: Versuchslimit, eingehaltenes Retry-After und erschöpftes Wartebudget. Keine automatische Wiederholung anderer HTTP-/Validierungsfehler.
- Abbruch/fehlender Vordergrund/Timeout während Wartezeit und Abbruch beim Warten auf HTTP-Slot: kein nachfolgender Request.
- Fehler vor Öffnen der Queue: aussagekräftiger Bericht, keine neue Queue.
- Gespeicherter Abbruchbericht, permanente Receipt-Sperre und explizite Wiederaufnahme; zusätzlich tatsächliches Room-Schließen/-Wiederöffnen mit erhaltenen Zählern/Bytes. Dies ersetzt keinen echten Android-Prozess-Kill-Test auf dem S10.
- Compose: Zusammenfassung, Versionszuordnung, eingeklappte/aufgeklappte JSON-Details und vollständige Zwischenablage stimmen überein.
- Begrenzte, bereinigte Diagnose; normale Revisionskonflikte bleiben fachliche Ablehnungen und lösen keinen Transport-Retry aus.

Erst nach vollständiger Paketprüfung kann eine signierte Beta zum normalen Update erstellt werden. Beim echten Folgetest zuständigen Laborworker einmalig prüfen/starten; der letzte Betreiberprüfer fand keinen passenden Prozess. Keine Geräteabnahme, erfolgreiche Wiederaufnahme oder bestätigte HTTP423-Behebung aus internen Tests ableiten.

Zusätzlich geprüft: unklare PUT-Antwort gefolgt von 412 und identischem GET-Inhaltsvergleich, sowie ein neuer Laborlauf während die letzte Anfrage des abgebrochenen alten Laufs noch endet. Ein älterer unveränderter Parallelitätsnachweis fand unter gleichzeitiger lokaler Gradle-Last keine Überlappung seiner künstlich kurzen Anfrageintervalle; isolierter Nachlauf und anschließend vollständiger serieller Werkzeuglauf sind erfolgreich. Keine Lockerung der Nachweisbedingungen oder Änderung gebundener Quellen dafür.

## Lokale Paketprüfung

148 JVM-App-Tests und Lint erfolgreich; Room-/Compose-Quellen einschließlich der Wiederaufnahme- und Berichtsanzeige-/Kopierfälle kompiliert. Worker 126 und Werkzeuge 306 (acht optionale Auslassungen) erfolgreich; alle 21 gebundenen Quellen bytegleich zu main. Vollständige Native-Room-/Compose-Ausführung, Java11-Regressionslauf und Modulausschluss folgen im gemeinsamen GitHub-Paketlauf. Keine APK oder reale Beta9-Messung.

## Vollständiger Paketnachweis

Code `f79c8de` im [Androidlauf 44100463675](https://github.com/Bhomas86/Korbiva/actions/runs/44100463675) erfolgreich: **226 Tests/Lint**, einschließlich echter Native-Room-Wiederaufnahme und Compose-Berichtsanzeige/Kopieren; tatsächliche Java11-Regression ebenfalls grün. Beta-Klassen 446 mit drei Labormarkern, zusätzlicher Build ohne Beta-Modul 377 Klassen/keine Labormarker; Keine-APK-Prüfung erfolgreich. [Worker/PHP/Werkzeuge](https://github.com/Bhomas86/Korbiva/actions/runs/44100463672) und [Vertrag](https://github.com/Bhomas86/Korbiva/actions/runs/44100463799) grün. [Strukturierter Nachweis](../test-results/beta9-lock-recovery-2026-11-17.json). Nach dem Code nur Nachweisdokumente ergänzt.

Status: Beta9/1009 zum Review vorbereitet, noch kein Merge des PR #29, kein permanenter Release und kein echter Beta9-Folgetest. Der Auftrag dieses Schritts umfasst Prüfung/Vorbereitung; eine APK wurde nicht gebaut. Beim nächsten Geräteversuch den zuständigen Laborworker separat zuordnen, nicht mehrere Prozesse starten.
