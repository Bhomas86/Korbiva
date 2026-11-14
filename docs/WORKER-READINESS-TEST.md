# Lesender Zustands- und Zugangscheck auf dem Test-LXC

Eigenständiges Python-3.11+-Programm ohne Zusatzpakete. Nur SQLite-SELECT/PRAGMA, systemctl-Statusabfragen und optional HTTPS-GET. **Keine** Uploads, Tabellenänderungen, Migrationen, Dienststarts/-stopps, Bereinigung oder Änderung der aktiven DB. Nicht das historische `nextcloud_crud_test.py` verwenden.

## Herunterladen

Im vorhandenen LXC-Checkout:

```bash
cd ~/Korbiva-Git
git fetch origin test/worker-readiness-readonly
git show FETCH_HEAD:tools/nextcloud_worker_readiness.py > tools/nextcloud_worker_readiness.py
```

Kein Branch-Wechsel und kein Merge erforderlich. Das Programm importiert keinen Worker und startet auch dessen Migration nicht. Eine vorher vorhandene Datei bei Bedarf separat sichern, bevor sie durch den Download ersetzt wird.

## Zuerst lokal und ohne Passwörter prüfen

```bash
sudo python3 tools/nextcloud_worker_readiness.py
```

Standardkonfiguration: `/etc/korbiva/worker-run.toml`. Bei abweichender Datei `--config /vollstaendiger/pfad.toml` angeben. Aus ihr liest das Programm Serverbasis, Test-Mount und DB-Pfad; es gibt diese privaten Werte nicht aus. Erforderlich ist `test_only=true`. Es öffnet ausschließlich eine bereits existierende Korbiva-DB im Read-only-Modus. Eine fehlende DB wird nicht angelegt.

Bericht enthält Dienst-/Autostartstatus, SQLite-Integrität, Zustandsversion, Posten-/Journalanzahl und Vorhandensein des neuen Fachmodellmarkers. Ein laufender Worker muss für diesen lesenden Check nicht gestoppt werden. SQLite-WAL kann die üblichen Lesesperren/Sidecar-Mechanismen verwenden; keine Fachdatenmutation erfolgt.

## Zusätzlich beide Testkonten lesen

```bash
sudo python3 tools/nextcloud_worker_readiness.py --accounts
```

Konto A/B: standardmäßig `Thomas`/`Test-User`, bei Bedarf mit `--user-a`/`--user-b` überschreiben. Je ein eigenes Nextcloud-App-Passwort vor Ort unsichtbar eingeben. Kein App-Passwort in Chat, Git oder Kommandozeile schreiben. Das Dienstkonto-Passwort wird hierfür nicht benötigt: Die zwei Nutzer lesen ihren gemeinsamen Snapshot selbst.

Das Programm bestimmt die tatsächliche UID über OCS, liest den geteilten State per WebDAV und vergleicht ihn mit einer konsistenten SQLite-Lesesicht. Unterschiedliche Login-Aliase werden nicht als UID angenommen. Bericht weist lediglich nach, ob zwei verschiedene UIDs erfolgreich bestätigt wurden; keine UID-/Host-/Tokenwerte ausgegeben.

Optional können bereits vorhandene private reguläre Dateien über `--password-file-a /privater/pfad` und `--password-file-b /privater/pfad` genutzt werden. Dateien dürfen keine Gruppen-/Fremdrechte besitzen; Symlinks werden abgelehnt. Keine neue Secret-Datei durch dieses Programm angelegt.

## Bericht weitergeben

Die JSON-Ausgabe kann hier eingefügt werden. Sie enthält keine Passwörter, Tokens, Serveradresse, privaten Dateipfade, Artikelinhalte oder tatsächlichen UIDs. Optional selbst als Bericht speichern:

```bash
sudo python3 tools/nextcloud_worker_readiness.py --accounts | tee korbiva-readiness-report.json
```

Exitcode 0: die angeforderten lesenden Prüfungen sind konsistent. 2: lokale Konfiguration/DB nicht lesbar oder nicht unterstützt. 3: nicht bestätigter Kontozugriff, Integritätsfehler oder abweichende/bewegte Momentaufnahme. Bei `moving-snapshot-repeat-later` später erneut lesen; keine automatische Reparatur. Bei `different-inspect-before-upgrade` erst prüfen, nicht die aktive DB/Cloud überschreiben.

`model_marker=false` bedeutet: bestehender Legacy-Staging-Kern, noch keine freigegebene neue App-Fachprojektion. Auch bei erfolgreichen Zugriffen bleibt `app_write_ready=false`: Der Bericht ist **kein** Schreib-/ACL-Isolations-, Zwei-Geräte-, Produktions- oder Backupnachweis. Insbesondere keine Testdaten löschen und keinen Boot-Autostart aktivieren.
