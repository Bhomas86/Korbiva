# AP12 – Beta 0.2.1-beta.2 / Code 1002

In main integrierte Folgeversion für die beiden S10-Befunde aus Beta 1. Automatisierte Paketprüfung erfolgreich: 89 Android-Tests einschließlich 22 Room- und vier Compose-Gestentests, Lint und Review-APK. PR #20 ist gemergt. [Permanenter Release-Lauf](https://github.com/Bhomas86/Korbiva/actions/runs/43867588720) gestartet, aktuell noch in der Warteschlange; noch nicht permanent veröffentlicht; maßgeblich sind [Projektstatus](../PROJEKTSTATUS.md) und [Prüfprotokoll](../test-results/ap12-beta2-fixes-2026-11-16.json).

## Änderungen

- Bis zu 20 dauerhaft reservierte Aufträge werden in lückenloser Reihenfolge hochgeladen, bevor die App auf ihre Bestätigung wartet. Dadurch kann der bestehende Worker mehrere schnelle Eingaben im selben Durchlauf verarbeiten. Je nach Ankunft am Poll können weitere Durchläufe nötig sein. Jede Mutation behält ihre eigene ID, Sequenz, Bytes, Revisionsprüfung und ihr Receipt. Kein neues Sammeldateiformat.
- Abgebrochene Wischgesten erhalten beim Wechsel zu Undo oder schreibgeschützter Ansicht keinen alten Verschiebezustand. Verlust der Schreibbereitschaft verwirft eine noch nicht gesendete Entfernung. Der rote Wischhintergrund bleibt auf die abgerundete Kachel begrenzt und ist im Ruhezustand ausgeblendet.
- App-ID und lokale Datenbankschemata bleiben erhalten. Keine Änderung des laufenden Fachtest-Workers oder seiner Quellenbindung erforderlich.

## Veröffentlichung und S10-Nachtest

1. PR #20 einschließlich gezielter Android-Paketprüfung mit Room- und Compose-Tests prüfen. Den vollständig geprüften Stand nach main übernehmen.
2. Anschließend den bestehenden Workflow „Korbiva permanent signed release“ auf main starten. Er ist auf main begrenzt und baut mit dem vorhandenen permanenten Schlüssel. Release muss `android-0.2.1-beta.2`, App-ID `de.korbiva.app` und Code `1002` bestätigen; keinen Schlüssel erneut erzeugen.
3. Die permanente APK auf dem S10 über Beta 1 installieren, ohne Deinstallation. Anmeldung und Gerätekennung erhalten; Workerterminal offen lassen. Review-APK ist ein separates Paket und für diesen Updatevergleich ungeeignet.
4. Fünf Testartikel schnell eingeben, gemeinsame Übertragung und dauerhaften Erhalt prüfen. Kurzen/abgebrochenen Wisch, Rückgängig und Wechsel zur schreibgeschützten Ansicht während einer Teilgeste nachprüfen. A/B erst anhand des tatsächlichen Ergebnisses aktualisieren.

Der reguläre Updateversuch allein erfüllt nicht den vollständigen AP12-Block F mit kontrolliert ungeklärtem Auftrag. S25 bleibt auf Nutzerwunsch zurückgestellt; keine Produktions-/Autostart-/Bereinigungsfreigabe.
