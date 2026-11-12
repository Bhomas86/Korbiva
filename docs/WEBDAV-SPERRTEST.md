# Korbiva – nativer WebDAV-Sperrtest mit zwei Nextcloud-Konten

**Status (12.11.2026): Live-Test mit beiden Accounts erfolgreich.** Testdatei-ID 1060270; beide Accounts konnten ohne Sperre schreiben (HTTP 204). Jeweils exklusiver LOCK HTTP 200, gegnerischer LOCK und tokenloses PUT HTTP 423, UNLOCK HTTP 204. Die Sperre funktionierte in beiden Richtungen. Noch ungetestet: Ablauf, Refresh, Crash-Recovery, echte parallele Requests und Tables-Journal.

## Warum ein separater Test?

Bisher sind die geteilten Nextcloud-Tables-Lese- und Schreibrechte mit Thomas und Test-User nachgewiesen. Das beweist aber noch **keine sichere Serialisierung** paralleler Änderungen. Nextcloud 34 bietet über `files_lock` sowohl native WebDAV-`LOCK`/`UNLOCK` mit Lock-Token (Typ 2) als auch benutzerbezogene `X-User-Lock`-Sperren (Typ 0). Wir testen hier **nur native tokenbasierte, exklusive WebDAV-Sperren** – **keine** manuelle Benutzersperre.

Quellen: [Nextcloud files_lock README](https://github.com/nextcloud/files_lock#readme), [WebDAV Lock-Verhalten](https://webdav.readthedocs.io/en/latest/nextcloud-compliance-check.html).

## Vorbereitung in Nextcloud Files

**Erstelle mit deinem Nextcloud-Konto Thomas eine neue, separate Testdatei** (nicht in einer produktiven Dokumentenablage):

- Dateiname: `korbiva-lock-probe.txt`
- Inhalt: exakt `KORBIVA_LOCK_PROBE_V1` (ein Zeilenumbruch am Ende ist in Ordnung)
- Teile die **Datei** direkt mit dem Nextcloud-Konto **Test-User** mit **Bearbeitungsrecht**.
- Schließe die Datei in Nextcloud Text/Office und auf anderen Geräten, bevor du den Test startest.
- Im Standardfall sollte die Datei bei beiden unter „Dateien“ liegen, mit demselben relativen Pfad `korbiva-lock-probe.txt`. Wurde sie in einem Ordner angelegt oder eine Freigabe anders eingebunden, fragt das Skript **für jedes Konto getrennt** nach dem jeweiligen relativen Pfad.
- Keine Daten aus Tabellen 1, 2 oder 3 werden benötigt.

Der Test ist **nicht** für andere Dateien gedacht. Das Skript liest die eindeutige `oc:fileid`-Datei-ID über WebDAV aus und verlangt dieselbe ID und denselben exakten Testinhalt für beide Accounts. Unpassender Pfad, fehlendes Dateirecht, ein Ordner oder fremde Inhalte führen zum Abbruch.

## Auf dem bestehenden Nextcloud-LXC ausführen

Die GitHub-Anmeldung und `~/Korbiva-Git` sind bereits eingerichtet. Das neue Prüfskript befindet sich auf dem noch nicht gemergten Branch `test/nextcloud-webdav-lock`.

```bash
cd ~/Korbiva-Git
git fetch origin test/nextcloud-webdav-lock
git show FETCH_HEAD:tools/nextcloud_webdav_lock_test.py > tools/nextcloud_webdav_lock_test.py

# Erst lesen und Datei-ID/Freigabe prüfen (keine Schreibzugriffe):
python3 tools/nextcloud_webdav_lock_test.py

# Erst bei erfolgreicher Vorprüfung:
python3 tools/nextcloud_webdav_lock_test.py --execute
```

Die Passwörter der beiden Konten werden verdeckt eingegeben. **Nicht an ChatGPT senden, nicht in GitHub committen.** Zum Start der eigentlichen Sperrprüfung muss zusätzlich `JA` eingegeben werden.

### Was passiert bei `--execute`?

1. Beide Nextcloud-Identitäten werden mit OCS bestätigt; die WebDAV-Datei-ID und der spezifische Testinhalt müssen **übereinstimmen**. Zu diesem Zeitpunkt wird noch nichts verändert.
2. Beide Konten führen nacheinander ein `PUT` **mit genau dem bisherigen Dateiinhalt** aus. Dadurch sind ihre echten Schreibrechte geprüft; eventuell wird eine neue Nextcloud-Dateiversion angelegt, aber kein anderer Text gespeichert.
3. **Thomas sperrt die Datei** mit dem standardkonformen exklusiven WebDAV-`LOCK` (Typ 2) und einem Timeout-Wunsch `Second-120`. Das Skript nimmt den tatsächlichen Lock-Token entgegen, **ohne ihn auszugeben**.
4. Während dieser Sperre muss Test-User beim eigenen `LOCK` **HTTP 423 Locked** erhalten. Sein tokenloses `PUT` mit identischem Dateiinhalt muss ebenfalls **HTTP 423** ergeben. Andere Fehlerwerte sind **kein Exklusivitätsnachweis**, auch wenn sie die Operation verhindern.
5. Nach `UNLOCK` mit dem tatsächlichen Token wiederholt das Skript diese Gegenprobe **mit Test-User als Sperrinhaber** und Thomas als gesperrtem Konto.
6. Jeder erfolgreiche Sperrerwerb wird im `finally`-Block nach Möglichkeit mit `UNLOCK` aufgelöst. Wenn eine Sperre bestätigt, aber ohne zurückgelieferten Token nicht entfernt werden kann, stoppt der Test mit einem **deutlichen Hinweis auf mögliche verbleibende Sperre**.

**Wichtig:** Der Server entscheidet über die tatsächliche Lebensdauer eines Locks. `Second-120` ist ein **Wunschwert**, keine geprüfte serverseitige Garantie. Der Test belegt nur die kurzfristige Exklusivität und die bestätigte Freigabe. Ein wirklich sicherer Einsatz benötigt zusätzlich Sperr-Refresh, Ablauf-/Absturztests und Wiederaufnahme der Operationen.

## Ergebnisse interpretieren

- **200/201 + Lock-Token** beim Sperrinhaber, **423** beim zweiten `LOCK` und tokenlosen `PUT`, danach **200/204** beim `UNLOCK`: positive Exklusivitätsprobe für die beteiligten Konten und Datei.
- **405/501/400** beim ersten `LOCK`: native WebDAV-Sperren nicht unterstützt oder Anfrage inkompatibel – **nicht** als Erfolg interpretieren.
- **401/403** beim Vorab-`PUT`: fehlendes Login-/Bearbeitungsrecht; kein aussagekräftiger Sperrtest.
- **200/201** beim zweiten `LOCK` oder **200/201/204** beim tokenlosen `PUT`: **negative Sicherheitsprobe**, exklusive Koordination so nicht verwenden.
- **Abweichende Datei-IDs**: Die Accounts sehen **nicht dieselbe physische Datei** oder unterschiedliche Freigabeziele; **Abbruch**.
- **UNLOCK fehlgeschlagen**: Sperre kann noch bestehen. Keine weiteren Tests ausführen; Status der einzigen Testdatei in Nextcloud prüfen und ggf. ihre Sperre gezielt aufheben. Nicht pauschal Nextcloud-Sperrtabellen leeren.

## Architekturgrenze

Selbst ein positiver Sperrtest bedeutet **nicht**, dass Tables-v1-Updates von Nextcloud automatisch an diese Datei gebunden sind. Die Android-Clients müssen freiwillig und ausnahmslos dasselbe lockbare Dateiobjekt vor jeder logisch zusammengehörigen Tabellenänderung sperren, die betroffenen Tabellen neu lesen, ein wiederaufnehmbares Journal benutzen und nach verifiziertem Abschluss wieder freigeben. Ein Client, der den Dateilock umgeht, kann weiterhin Tables ändern. Deshalb sind später noch parallele Lasttests sowie Wiederanlauf-/Timeout-Prüfungen erforderlich.

Das Skript und die zugehörigen Offline-Tests sind unter [PR #3](https://github.com/Bhomas86/Korbiva/pull/3) nachvollziehbar; es werden keine echten Nextcloud-Zugangsdaten gespeichert.

## Live-Ergebnis und Grenzen

Die reale Ausführung des Nutzers bestätigte die identische Dateifreigabe (fileid 1060270), erfolgreiche Grundschreibrechte für beide Accounts und die gegenseitige native exklusive Sperre. In beiden Richtungen: LOCK 200, konkurrierender LOCK 423, konkurrierender PUT ohne Token 423, UNLOCK 204. Dies belegt **nur** Sperre auf der gemeinsam geteilten Datei, nicht automatisch Transaktionssicherheit bei Nextcloud Tables. Die separate Testdatei wurde mit unverändertem Inhalt geschrieben, wodurch ggf. neue Dateiversionen entstanden sein können. Es wurden keine Tabellen geändert.
