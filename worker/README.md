# Korbiva – Sync-API-v1-Worker

**AP13:** Der separate Einstieg `python3 -m worker.partitioned_service` ergänzt Wire-v2-Snapshots, Katalog/Monatsarchive und eine Sekunde Standardpause. Fachaufträge/Receipts bleiben v1; SQLite/Journal und der Writer-Lock bleiben erhalten. Alte AP12-Quellbindungen werden nicht umgeschrieben. [Koordinierte Umstellung und Paketprüfung](../docs/AP13-UMSTELLUNG.md), [neue Konfigurationsvorlage](../deploy/systemd/worker-ap13.toml.example). Keine automatische Aktivierung oder Provisionierung.

Der SQLite-Single-Writer verarbeitet unveränderliche WebDAV-Aufträge und publiziert bestätigte Snapshots/Receipts. AP11-Fachmodell einschließlich Produkte, Einheiten, Geschäfte, Listen, Trip-Kauf/Undo/Abschluss/Restore, Presence und Gerätebindungen ist über PR #18 integriert. AP12/PR #19 ergänzt die prospektive Lernhistoriengrenze. [Aktueller Projektstatus](../docs/PROJEKTSTATUS.md), [Fachvertrag](../docs/FACHVERTRAG-V1.md), [Sync-Vertrag](../docs/SYNC-API-V1.md).

`service.py` bietet `check`, `once` und `run`; `processor.py` koordiniert SQLite/Publikation, `webdav.py` den DAV-Austausch, `domain.py` die Fachoperationen. Ein HTTP-Upload ist keine fachliche Bestätigung. Wiederholte identische Operationen bleiben idempotent.

## Prüfung

```bash
python3 -m unittest discover -s worker/tests -p 'test_*.py'
```

AP12-Nachweis: 126 lokale Worker-Tests und erfolgreicher [Worker-/Werkzeuglauf](https://github.com/Bhomas86/Korbiva/actions/runs/43785991746). Diese Prüfungen sind offline. Ältere Live-Nachweise behalten ihren damaligen Quell-/Geräteumfang.

## Betrieb und Grenzen

Nur ausdrücklich freigegebener Test-/Pilotbestand. SQLite liegt außerhalb von Nextcloud Files; genau ein Writer mit lokaler Prozesssperre. Credentials über systemd oder geschützte Datei. Keine automatische Installation, Provisionierung oder Autostartfreigabe. [Betriebsvorlagen](../deploy/systemd/README.md), [AP11-Vorbereitung](../docs/AP11-SERVER-VORBEREITUNG.md).

Neue permanente App-Geräte müssen separat an OCS-Identität und wirksame ACLs gebunden werden. Beim nächsten kontrollierten aktualisierten Workerstart wird `learning.cohort.v1` publiziert; alte anonyme Daten werden nicht nachträglich Personen zugeschrieben. Kein Deployment durch Code-Merge.

Reale aktuelle Handy-/HTTP-/Recovery-Abnahme, externes Backup/Restore, Monitoring/Retention und gezielte Bereinigung bleiben offen. Keine produktive Freigabe aus bestandenem CI ableiten.
