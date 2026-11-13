# Korbiva Worker v1 – Staging-Vorbereitung (NICHT produktiv installieren)

Dieser Ordner enthält **lediglich Vorlagen** für den späteren Nextcloud-LXC-Betrieb. Die Dateien werden vom GitHub-PR **nicht installiert und nicht aktiviert**. Der aktuell geschützte Worker akzeptiert ausschließlich Test-/Pilot-Mounts; eine Produktionskonfiguration wird abgelehnt.

## Für die nächsten isolierten Live-Tests vorzubereiten

1. Einen **neuen** Nextcloud-Ordner namens \`Korbiva-Worker-Test\` unter einer dedizierten Worker-Nextcloud-Identität einrichten – **nicht** die alte \`Korbiva-Pilot\`-Testumgebung oder realen Einkaufslisten verwenden.
2. In diesem Testordner folgende Struktur mit einem administrativen Nextcloud-Zugriff **vorab manuell** erstellen:

\`\`\`text
Korbiva-Worker-Test/
  inbox/
    aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa/
    bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb/
  state/
  receipts/
    aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa/
    bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb/
\`\`\`

3. Vor einer Schreibfreigabe nachweisen, dass Thomas/Test-User jeweils nur die **eigene** Inbox erstellen dürfen, aber **keine** Datei in \`state/\` oder \`receipts/\` überschreiben können. Gemeinsamer uneingeschränkter Schreibzugriff auf den gesamten Ordner ist **nur für isolierte Experimente**, nicht für ein produktives System geeignet. Diese Trennung muss durch Nextcloud-Freigaben/ACLs tatsächlich erzwungen werden; die per JSON mitgelieferte Geräte-ID ist kein Authentisierungsnachweis. Solange das nicht geklärt ist, **nicht \`allow_writes=true\` setzen**.
4. Worker-Dienstkonto mit minimalen Rechten und einem eigenen Nextcloud-App-Passwort anlegen; echtes Passwort niemals in Git, im Terminalbefehl, in Logs oder in Chat-Nachrichten veröffentlichen.

## Nur lesender Test (nach Provisionierung)

\`\`\`bash
cd ~/Korbiva-Git
git fetch origin feature/sync-v1-worker-core
# Den Testworker in einem separaten Git-Worktree betreiben, nicht
# die bereits vorhandenen Testskripte oder das produktive Haupt-Repo überschreiben:
git worktree add --detach ~/Korbiva-Worker-Test FETCH_HEAD
cd ~/Korbiva-Worker-Test
python3 -m unittest discover -s worker/tests -p 'test_*.py' -v
\`\`\`

Kopiere \`deploy/systemd/worker.toml.example\` an einen **eigenen** privaten Testpfad, trage **nur Testordner, Worker-Konto und Test-Device-UUIDs** ein. Für einen manuellen lesenden Test ist eine mit Dateirechten \`0600\` geschützte Passwortdatei über \`nextcloud.password_file\` erlaubt. \`--config\` steht **vor** dem Modus:

\`\`\`bash
python3 -m worker.service --config /pfad/zur/test-worker.toml check
\`\`\`

Dieser Befehl führt ausschließlich PROPFIND/GET durch, schreibt weder SQLite noch WebDAV und erzeugt keine DAV-Ordner. Bei fehlenden Ordnern, anderen Geräte-UUIDs, ungültigem Credential oder unbekanntem Snapshot erfolgt ein Sicherheitsabbruch.

## Schreibender Einmaltest (noch nicht freigegeben)

Erst nach erfolgreichem **kontrolliertem ACL-Nachweis** und bewusster lokaler Zustimmung: \`safety.allow_writes=true\` setzen und ein einziges Mal mit \`--enable-writes once\` starten. **Nur** unter isolierten Testdaten:

\`\`\`bash
python3 -m worker.service --config /pfad/zur/test-worker.toml --enable-writes once
\`\`\`

Danach den bestätigten Zustand unter \`state/current.json\`, die \`receipts/<device>\` sowie die SQLite-Datenbank vergleichen und Abstürze/Neuversuche gezielt testen.

## systemd – Vorlage für eine spätere Staging-Installation

Die Datei \`korbiva-worker.service.example\` demonstriert einen unprivilegierten Dienst unter \`User=korbiva\`, einen von Nextcloud Files getrennten \`StateDirectory\`, die systemd-Anweisung \`LoadCredential\` und einen automatischen Restart **nur bei vorübergehenden Fehlern**. Konfiguration und Secret liegen getrennt; systemd stellt das Secret dem Prozess unter \`CREDENTIALS_DIRECTORY/nextcloud-password\` bereit. Der Worker gibt weder Passwort noch Basic-Authorization im Log aus.

**Die Unit ist absichtlich nicht aktiv.** Vor dem Kopieren nach \`/etc/systemd/system/\` sind Unix-Nutzer, Python-Version, Arbeitsverzeichnis, Nextcloud-DAV-Rechte und ein isolierter Testordner zu prüfen. \`RestartPreventExitStatus=78\` verhindert Neustart-Schleifen bei irreparablen Sicherheits-/Konfigurationsfehlern; ein vorübergehender Netzwerkfehler wird begrenzt wiederholt. Signal SIGTERM führt zum kontrollierten Stop nach der aktuellen Verarbeitung.

Der Worker legt keine Nextcloud-Ordner eigenständig an und schreibt ohne **zwei unabhängige Freigaben** (\`allow_writes=true\` in Testkonfiguration **und** \`--enable-writes\`) nicht.

## Bisher nicht enthalten

Eine echte Nextcloud-Prüfung mit separaten Konto-Freigaben, kompletter Geschäfts-/Einkaufs-/Archiv-Datenbank, Worker-spezifische Login-/Rollenfreigaben, regelmäßige SQLite-Backup-Tests, Retention und ein produktives Upgrade-/Migrationstool. Die Domain-Operationen außerhalb des SQLite-Kerns bleiben derzeit unsupported. Bis zur Freigabe darf der Dienst nicht mit echten Einkaufsdaten betrieben werden.
