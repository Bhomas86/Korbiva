# Bestehenden T-09-Lauf nach HTTP 412 fortsetzen

**Inzwischen erfolgreich abgeschlossen:** [Vollständiger Livebericht vom 14.11.2026](test-results/t09-complete-passed-2026-11-14.json) bestätigt T-09, alle 55 logischen Prüfungen und vier getrennte 404-Denialproben für B/PUT/DELETE auf receipt_A und inbox_A. Inhalt und ETag blieben erhalten, ursprüngliche Bedingungen und Code unverändert. Der eigene Laborworker darf wieder starten; keine Wiederholung oder weitere Korrektur nötig. Die folgenden Schritte dokumentieren die bereits bestandene Wiederaufnahme. `app_write_ready=false`/`journal_verified=false` bleiben korrekt.

**AP-11 · GPT-6.1 Sol · hoch (`high`), weiterhin bestätigt.** [Echter Nutzerbericht](test-results/t09-receipt-a-412-2026-11-14.json): `t09.probe.B.put.receipt_A`, HTTP 412 statt beobachtetem Denial. Die ursprüngliche bedingte Probe liefert damit noch keinen Berechtigungsnachweis. Bei einem unsichtbaren Ziel kann die Vorbedingung scheitern, bevor die eigentliche Zugriffsprüfung einen 403/404 liefert; die genaue Serverursache ist durch den Status allein nicht bewiesen.

[90 betroffene lokale Prüfungen bestanden](test-results/t09-412-resume-offline-2026-11-14.json), davon zehn neue Regressionen: nachgestellte Vorbedingungsprüfung vor Zugriffskontrolle, exakt erhaltener Originallauf, Antwort-/Speicherabbruch, unerwartete Freigabe, unveränderte Bytes/ETags, keine Guard-Entfernung bei Creates/positiven Operationen, unbekannte Quellversionen gesperrt und weiterhin kein 412 als Erfolg. Der erfolgreiche echte Folgebericht ist oben verlinkt.

## Jetzt ausführen

Den **Laborworker weiter angehalten lassen**. Im bisherigen Testcheckout:

```bash
cd ~/Korbiva-worker-preview
git fetch origin test/worker-domain-preview
git switch --detach FETCH_HEAD
python3 tools/nextcloud_t09_resume.py --use-sudo --operator-sudo
```

Keine Dateien, IDs, ETags oder privaten Hashwerte zurücksetzen. Dieses Update ergänzt ein eigenes Wiederaufnahmeprogramm. `nextcloud_t09.py`, Audit-/Credential-Client und sämtliche im Labor gepinnten Fachdateien bleiben bytegleich. Der bestehende Laborplan, ursprüngliche Lauf, seine Bedingungen und bereits bestandenen Schritte werden erhalten. Der neue Einstieg verweigert unbekannte Originalcode-Versionen und einen fehlenden ursprünglichen Lauf.

## Zusatzprobe mit eigenem Nachweis

Der bisherige Client setzt seine 55 logischen Prüfungen fort. Nur wenn er für eine **verweigerte PUT-/DELETE-Probe auf einer bereits vorhandenen, neu reservierten Prüfdatei** wieder 412 meldet, kommt eine separate Zusatzprobe infrage:

1. Bisherigen Ablauf/Codebindung, aktuellen Rechteaudit und drei reine `occ --test`-Nachweise prüfen. Labor-/DB-Writer-/Client-Sperren bleiben gehalten.
2. Gespeicherten Zielpfad, Inhalt und das ursprüngliche Worker-ETag erneut kontrollieren. Keine frisch ausgedachten Guards oder Ersatzdateien, keine Änderung der ursprünglichen `If-Match`-Bedingung.
3. Die **getrennte Probe** mit denselben Testbytes auf exakt derselben disponierbaren Prüfdatei ohne HTTP-Vorbedingung vor dem Request dauerhaft speichern. Sie prüft unmittelbar die Rechteentscheidung und ist keine normale App-Schreiboperation.
4. Nur ein tatsächlich beobachtetes 403/404 und unveränderter Inhalt **sowie unverändertes ETag** zählen als Erfolg. 412/423/401 bleiben Fehler. 2xx oder eine unerwartete Änderung sperrt den ursprünglichen Lauf ohne Reparatur/Löschung.
5. Genau die blockierte logische Negativprüfung mit Verweis auf die neue Evidenz abschließen. Danach den unveränderten Originalclient weiterlaufen lassen.

Anlegeproben mit `If-None-Match: *`, positive Updates und positive Löschungen behalten ihre ursprünglichen Bedingungen. Kein PUT/DELETE auf echte Receipts, Snapshot oder alte Mutationen. Diese begrenzte Zusatzprobe betrifft ausschließlich die fünf vom ursprünglichen Lauf reservierten Prüffiles (`state`, `receipt_A/B`, `inbox_A/B`).

Neue private Nebenakte: `~/.local/state/korbiva/model-lab/acl-live-denials/run.json`. Sie bindet den Original-Lauf und den Ergänzungscode und enthält beide Bedingungen getrennt: ursprünglicher Status 412/Header sowie zusätzlicher Request ohne Bedingung, dessen beobachteter Denialstatus und Kontrollbefund. Die ursprüngliche Laufdatei erhält nur die fertig geprüfte logische Negativprüfung samt Zusatzverweis; kein Plan-/Codehash-Rebind.

Bei Antwortverlust dieselbe neue Befehlszeile wiederholen. Bereits bestätigte Zusatzproben werden anhand gespeicherter Evidenz und erneuter Kontrollen fortgesetzt; kein pauschales Ignorieren von 412. Bis zum Gesamterfolg bleibt `safe_to_restart_lab_worker=false`. Unerwartete Freigaben brauchen weiterhin gezielte Prüfung, keinen Reset.

Der Endbericht nennt die ursprünglichen 55 logischen Prüfungen **und zusätzlich** die separat belegten Denialproben. `original_conditional_status=412` bleibt sichtbar und wird nicht als Berechtigungsverweigerung gezählt. Erst nach `passed=true` und `safe_to_restart_lab_worker=true` den bisherigen Laborworker wieder starten. `app_write_ready=false` und `journal_verified=false` bleiben korrekt.
