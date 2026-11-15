# Neuer Fachkern: Prüfung auf getrennten Kopien

Vorbereitung der Testumgebung, **kein Deployment**. Benötigt Python 3.11+ und dieselbe private Konfiguration wie der bereits erfolgreiche Readiness-Test. Kein App-Passwort und kein Cloud-Zugriff benötigt.

## Laden und ausführen

Hier muss der gesamte Kandidaten-Code in einen **separaten Git-Worktree**, da das Prüfprogramm den neuen Worker-Kern benötigt. Der bestehende Checkout, `/opt/korbiva`, laufender Dienst, aktuelle SQLite und Nextcloud-Dateien bleiben erhalten.

```bash
cd ~/Korbiva-Git
git fetch origin test/worker-domain-preview
git worktree add --detach ../Korbiva-worker-preview FETCH_HEAD
cd ../Korbiva-worker-preview
python3 tools/nextcloud_worker_candidate.py
```

Falls der Zielordner bereits existiert, nicht überschreiben oder löschen: stattdessen einen neuen freien Zielnamen wählen. Die Standardkonfiguration ist `/etc/korbiva/worker-run.toml`; bei Bedarf explizit `--config /vollstaendiger/pfad.toml` verwenden. Es muss eine Testkonfiguration mit `test_only=true` sein.

Auf dem Test-LXC werden Python-Dateien laut Nutzer ohne `sudo` ausgeführt; keine Rechteanpassung erforderlich.

## Was geprüft wird

1. Aktive SQLite ausschließlich read-only öffnen und über die SQLite-Backup-API konsistent in einen privaten temporären Ordner kopieren. Der laufende Worker darf währenddessen weiterarbeiten.
2. Neue additive Fachschema-Erweiterung ausschließlich auf dieser Kopie ausführen. Integrität, komplette fachliche Projektion und sämtliche bisherigen Journal-/Receipt-Zeilen auf unveränderten Inhalt prüfen.
3. Noch unaufgelöste Produkt-/Einheiten-/Geschäftsreferenzen zählen. Keine Artikelnamen oder Einheiten erfinden und vorhandene Testposten nicht löschen.
4. Auf einer zweiten frischen künstlichen SQLite ohne Bezug zu Haushaltsdaten Kataloganlage, Modellmarker, gemeinsame Käufe, stale Abschluss, Restore mit Wagen, Herkunftsrückgabe, veraltete Namensänderung und identischen Replay prüfen.
5. Nur die selbst angelegten temporären Testkopien automatisch entfernen. Keine dauerhaften Sicherungen oder Staging-Ressourcen bereinigen.

Die JSON-Ausgabe enthält nur Prüfstatus/Zähler, keine Datenbankinhalte, Serveradressen, privaten Pfade, Kontonamen oder Secrets. Ausgabe hier zurückmelden. Exitcode 0 bedeutet: Kopien-/Synthetikprüfung bestanden; 2 bedeutet: Fehler, keine Live-Reparatur.

`model_active=false` bei der Kopie ist beim bisherigen Legacy-v6-Bestand erwartbar. `unresolved_*` zeigt, welche Katalogzuordnung noch fehlt. `synthetic_checks.model_marker=true` belegt den Marker nur für den künstlichen neuen Testbestand. Beides nicht verwechseln und daraus keine schon aktive neue Serverinstallation ableiten.

## Danach

Der Nutzerbericht vom 14.11.2026 bestätigt den Kopientest. Der nächste gezielte Schritt ist der [Zwei-Konten-Inbox-/Receipt-/Replay-Test](WORKER-LIVE-INBOX-TEST.md) mit absichtlich abgelehnten Aufträgen; er benötigt noch keinen neuen Fachtestbestand und ändert keine Einkaufsdaten.

Erst anhand des Berichts einen konkreten isolierten Live-Testaufbau auswählen: neuen separaten Testbestand aufbauen oder ausdrücklich zugeordnete Legacy-Testposten übernehmen. Dabei Konto-/Geräte-ACLs und persistierte Geräte-IDs beachten. Keine aktive DB austauschen, keine unbekannten Katalogreferenzen automatisch umdeuten, kein `systemctl enable`, keine Inbox-Schreibprobe und kein Upload aus diesem Programm. `app_write_ready` bleibt bewusst false.
