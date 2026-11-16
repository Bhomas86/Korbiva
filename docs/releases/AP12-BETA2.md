# AP12 – Beta 0.2.1-beta.2 / Code 1002

**Veröffentlicht:** [0.2.1-beta.2](https://github.com/Bhomas86/Korbiva/releases/tag/android-0.2.1-beta.2), App `de.korbiva.app`, Code `1002`, main `f8875a8` nach Merge von PR #20. [Permanenter Release-Lauf](https://github.com/Bhomas86/Korbiva/actions/runs/43867588720) erfolgreich: Tests/Lint, Signatur-, Paket-, Versions-, Zertifikatsvergleich mit Beta 1 und Veröffentlichung. [Release-Nachweis](../test-results/ap12-beta2-permanent-release-2026-11-16.json). Vorherige Paketprüfung: 89 Android-Tests, davon 22 Room- und vier Compose-Gestentests, Lint und Review-APK. Installation und S10-Nachtest sind noch nicht zurückgemeldet.

## Änderungen

- Bis zu 20 dauerhaft reservierte Aufträge werden in lückenloser Reihenfolge hochgeladen, bevor die App auf ihre Bestätigung wartet. Dadurch kann der bestehende Worker mehrere schnelle Eingaben im selben Durchlauf verarbeiten. Je nach Ankunft am Poll können weitere Durchläufe nötig sein. Jede Mutation behält ihre eigene ID, Sequenz, Bytes, Revisionsprüfung und ihr Receipt. Kein neues Sammeldateiformat.
- Abgebrochene Wischgesten erhalten beim Wechsel zu Undo oder schreibgeschützter Ansicht keinen alten Verschiebezustand. Verlust der Schreibbereitschaft verwirft eine noch nicht gesendete Entfernung. Der rote Wischhintergrund bleibt auf die abgerundete Kachel begrenzt und ist im Ruhezustand ausgeblendet.
- App-ID und lokale Datenbankschemata bleiben erhalten. Keine Änderung des laufenden Fachtest-Workers oder seiner Quellenbindung erforderlich.

## Veröffentlichung und S10-Nachtest

1. Erledigt: PR #20 geprüft und nach main gemergt; Quellstand des Releases ist `f8875a8`.
2. Erledigt: Der bestehende geschützte Releaseworkflow hat Beta 2 erfolgreich geprüft und veröffentlicht. Nicht erneut mit demselben Versionscode starten; vorhandenen Schlüssel beibehalten.
3. Die permanente APK auf dem S10 über Beta 1 installieren, ohne Deinstallation. Anmeldung und Gerätekennung erhalten; Workerterminal offen lassen. Review-APK ist ein separates Paket und für diesen Updatevergleich ungeeignet.
4. Fünf Testartikel schnell eingeben, gemeinsame Übertragung und dauerhaften Erhalt prüfen. Kurzen/abgebrochenen Wisch, Rückgängig und Wechsel zur schreibgeschützten Ansicht während einer Teilgeste nachprüfen. A/B erst anhand des tatsächlichen Ergebnisses aktualisieren.

Der reguläre Updateversuch allein erfüllt nicht den vollständigen AP12-Block F mit kontrolliert ungeklärtem Auftrag. S25 bleibt auf Nutzerwunsch zurückgestellt; keine Produktions-/Autostart-/Bereinigungsfreigabe.
