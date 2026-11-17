# AP12 – interne Gesamtprüfung Einkaufen

Stand: 16.11.2026. Ausdrücklicher Nutzerauftrag nach erneut hängendem Kauf nach der Undo-Frist: vor einem weiteren APK-Build den gesamten Einkaufsablauf intern prüfen. **Kein neuer APK-Build oder Release wird durch diese Prüfung ausgelöst.** Vorbereitete nächste Version: Beta 6 / Code 1006; zuletzt veröffentlichte permanente APK bleibt Beta 5.

**Fortsetzung am 17.11.:** [Neue reale Server-/S10-Befunde und ergänzte Wiederaufnahmeprüfung](AP12-EINKAUF-BESTAETIGUNG-2026-11-17.md). Dieser Bericht behält seinen damaligen Quell- und Prüfumfang; seine erfolgreichen internen Tests belegen keine Behebung des weiterhin beobachteten realen Formatfehlers.

## Konkreter Betriebsbefund

Die neue lesende Prozessausgabe zeigt erneut ausschließlich den getrennten alten Dienst und keinen S10-Worker. Ohne den zuständigen Writer erhält ein Kauf keine fachliche Serverbestätigung. Der Grund des Prozessendes ist nicht nachgewiesen. Ein erneuter bloßer Vordergrundstart wäre kein ausreichender Abschluss dieses Befunds.

## Vollständiger Testaufbau

Die neue Suite verwendet die **tatsächliche `ConnectionModel`-Orchestrierung**, ihren Zwei-Sekunden-Timer, `SyncEngine`, `NextcloudClient` und `NextcloudDavTransport`. Ein über `Wire` angeschlossener rein künstlicher Testpeer führt die **echte SQLite-Engine und `processor.run_once`** aus. Er verwaltet Inbox, Snapshot, Receipt und Bereinigung und kann Publikationsfehler beziehungsweise einen gestoppten Worker darstellen. Keine privaten Pläne, Konten oder Serverdaten werden eingelesen; keine echten HTTP-Anfragen.

Jeder der 21 fachlichen Durchläufe wird lokal mit einem nachvollziehbaren Speicheradapter sowie im Runner zusätzlich mit **echtem Room und nativer SQLite-Laufzeit** geprüft. Ein weiterer Room-Fall prüft den unveränderten produktiven `ViewModelProvider`-Konstruktor. Drei Compose-Fälle betätigen die echten Einkaufs- und Dialogschaltflächen mit Modell, Room und Worker dahinter. Sitzungsablage ist im Test injiziert; dies ist kein neuer Android-Keystore-/TLS-/Nextcloud-ACL-Nachweis.

| Durchlauf | Nachweisziel |
| --- | --- |
| Unbezifferter Kauf | Timerablauf bis zum bestätigten Wagen; null bleibt offene Menge, keine erfundene Eins |
| Rechtzeitiges Undo | Kein Kaufauftrag wird erzeugt, Mengen bleiben erhalten |
| Gesamter Fachzyklus | Teilkauf, Teilrückgabe, Vollkauf, unbezifferter Kauf, Abschluss, Restore derselben Sitzung, Kauf-Rücknahme, erneuter Abschluss |
| Gruppenrücknahme und veralteter Auftrag | Allgemein und Geschäft bleiben getrennte Quellen; falsche Revision wird sichtbar abgewiesen |
| Worker-Pause | Exakt ein unveränderter Kauf bleibt ausstehend; derselbe Worker kann ihn anschließend bestätigen |
| Abbruch nach Commit vor Receipt | Journal-Replay erzeugt keinen zweiten Kauf |
| Alter Snapshot trotz Receipt | Keine voreilige lokale Erledigung |
| Verzögertes Receipt trotz ACK | Echte Kaufänderung bleibt bis zu beiden Bestätigungen gesperrt |
| Verlorene PUT-Antwort | Manuelle Wiederverbindung weckt Retry, dieselben IDs/Bytes bleiben erhalten |
| Hintergrund während Undo | Kein Kauf und keine neue Hintergrundanfrage |
| Hintergrund nach Reservierung | Bestehender Auftrag bleibt erhalten und wird beim Resume bestätigt |
| Gleichzeitiger Start | Beide Testgeräte übernehmen dieselbe Sitzung |
| Gleichzeitiger Kauf derselben Gruppe | Genau ein Kauf, sichtbarer Konflikt beim anderen Sender; keine Doppelmenge |
| Fremde Mengenänderung während Undo | Veralteten Kauf abbrechen; neue Menge erst nach erneuter ausdrücklicher Abhakaktion kaufen |
| Fremder Kauf während Undo | Veraltete lokale Vorschau wird ohne neuen Auftrag abgebrochen |
| Fremder Abschluss während Undo | Kein nachträglicher Kauf in die geschlossene Sitzung |
| Verspätete Anwesenheit nach Abschluss | Keine fälschlich als verlorener Kauf dargestellte Statusablehnung |
| Server-Retry-After | Manuelle Wiederverbindung umgeht keine explizite Serverwartefrist |
| Echter Kauf nach Abschluss | Fachliche Ablehnung bleibt sichtbar; keine pauschal unterdrückten Konflikte |
| Neues App-Modell nach Reservierung | Gerätekennung, Sequenz und ursprünglicher Kauf bleiben erhalten |
| Speicherfehler nach Server-Commit | Keine falsche Zusicherung „nichts geschrieben“; erneutes Lesen stellt bestätigten Wagen her |

Einheiten werden gemäß der im Dialog angezeigten Einheit geprüft: 1250 ml entsprechen 1,25 l; 2500 ml und 2,5 l sind derselbe Betrag. Bei konkurrierenden Sendern wird genau ein Gewinner geprüft, keine feste Gewinnerkennung vorausgesetzt.

## Reproduzierte und korrigierte App-Fehler

1. Die feste Retry-Pause reagierte nicht auf den manuellen Verbindungsknopf. Sie ist nun weckbar; explizites `Retry-After` wird weiterhin eingehalten.
2. Eine verspätete `presence.update`-Ablehnung `TRIP_NOT_ACTIVE` erschien als fehlgeschlagene Einkaufsänderung. Nur diese überholte Statusmeldung wird nach verifiziertem Receipt/Snapshot ohne Einkaufskonflikt erledigt; echte Kaufablehnungen bleiben sichtbar.
3. Die allgemeine Speicher-/Verbindungsfehlermeldung behauptete, es seien keine Einkaufsdaten geschrieben worden. Das ist nach einem bereits erfolgten Server-Commit falsch. Die Meldung fordert jetzt die erneute Prüfung des bestätigten Stands; der zugehörige Wiederanlauf ist getestet.

## Kontrollierter S10-Testprozess

`tools/ap12_worker_session.py` startet ausschließlich den bestehenden gebundenen S10-Worker, ignoriert einen SSH-Hangup und erhält sein bisheriges privilegiertes Preflight-Verfahren. Eine private, anhängend geschriebene Logdatei erfasst auch spätere Abbrüche. Kein Boot-Autostart, keine automatische Fehlerwiederholung und keine Änderung des alten Dienstes. Bestehende Prozesse werden nicht ersetzt; PID, Startzeit und Befehlsidentität sichern Stop/Status gegen veraltete PID-Dateien. Erster Bereitschaftsnachweis muss aus dem neuen Lauf stammen.

Neun Linux-Prozesstests prüfen HUP-Fortlauf, exakten Stop, Wiederholungsstart, vorhandenen Vordergrundprozess, geänderte PID-Identität, private Dateien, Symlink-Abweisung, lesenden Status, nachträgliche Bereitschaft bei langsamem Preflight und alte Bereitschaftszeilen. Der genaue Hostgrund früherer Prozessenden und ein möglicher hostseitiger Session-Cgroup-Abbruch sind damit nicht nachträglich bewiesen; dafür bleibt das private Laufprotokoll erhalten. Die gebundenen bisherigen Worker-/PHP-/Credentialquellen bleiben bytegleich.

## Ausführung und aktuelle Ergebnisse

[Strukturierter Prüfbericht](../test-results/ap12-shopping-flow-audit-2026-11-16.json). Lokal zuerst JVM/Prozesstests/Lint und Room-Kompilierung. Die lokale native Robolectric-Laufzeit kann wegen eines HTTP-403 beim Maven-Redirect nicht geladen werden; tatsächliche native Room-/Compose-Ausführung erfolgt deshalb gezielt im Runner.

Die Paketprüfung erstellt auf PR-Ereignissen **keine installierbare APK**. Sie prüft die Abwesenheit einer APK ausdrücklich. Eine optionale Review-APK erfordert einen späteren manuellen Workflow mit `build_review_apk=true`, nach erfolgreichen Tests. Der geschützte permanente Release bleibt ein separater, hier nicht gestarteter Vorgang.

Der erste Runner-Lauf führte 177 Tests aus: 176 erfolgreich, ein neuer Room-Fall mit unzutreffender Test-Zeitannahme. Der Test forderte einen Refresh an, während der vorherige Room-Poll noch lief; die App ignoriert dabei weitere Refresh-Aufrufe. Der Test wartet jetzt dessen Abschluss ab und prüft den tatsächlich beobachteten fremden Snapshot vor Ablauf der Undo-Frist ausdrücklich. Die Mengen-/Queue-Assertions bleiben erhalten. Zusätzlich ist die kritische fremde Mengenänderung während Undo bis zum anschließenden bewussten Kauf geprüft. Dies sind Testpräzisierungen, keine vierte behauptete App-Fehlerkorrektur. Abschließender Runner-Nachweis im strukturierten Prüfbericht.

**Abschließender Nachweis:** [Android-Lauf 43970548154](https://github.com/Bhomas86/Korbiva/actions/runs/43970548154) für `0b91a32` erfolgreich: 179 Tests und Lint, einschließlich aller neuen 21 JVM-/22 Native-Room-/drei Compose-Fälle. Explizite Keine-APK-Prüfung erfolgreich, alle APK-Bau-/Paket-/Uploadschritte übersprungen; einziges Artefakt enthält Prüfberichte. Worker/Vertrag im selben Paket grün. Der anschließend ergänzte lesende Bereitschaftsstatus des separaten Sitzungshalters ist lokal mit neun Prozesstests und sämtlichen 280 Werkzeugtests geprüft (acht optionale Auslassungen); diese Änderung berührt keine Android-/Peer- oder gebundenen Workerquellen. CI-Werkzeuglauf mit 279 Fällen gehört zum dokumentierten Stand vor dieser Status-Ergänzung. Handy- und Live-Nextcloud-Abnahme bleiben offen.
