# Profil: Analyse und Synchronisierung

Nutzerauftrag vom 17.11.2026, Ergänzung des bestehenden Folgepakets PR #26. Keine neue APK und kein Release gestartet.

Im Profil zeigt eine eigene Karte den aktuellen Arbeitsschritt, Verbindung/Vordergrund, letzten erfolgreichen Abgleich und letzten Fehler mit UTC-Zeit und fester Herkunftsangabe (unter anderem Datenstand oder Auftragsbestätigung bei Formatfehlern). Eine erfolgreiche Wiederverbindung löscht den letzten Fehler nicht. Bei einer Netz-Wartephase steht der geplante Wiederholungszeitpunkt dabei.

Die Auftragsübersicht enthält auch Anwesenheitsaufträge und unterscheidet ausstehenden Upload, begonnenen unklaren Upload, übertragenen unbestätigten Auftrag, ACK ohne Receipt sowie empfangenes Ergebnis mit noch ausstehender Snapshot-/ACK-/lokaler Übernahme. Die Liste zeigt höchstens 20 Aufträge mit Sequenznummer und fest vorgegebener fachlicher Art, dazu Anzahl weiterer Aufträge und lokaler Bearbeitungsentwürfe. Die Werte stammen aus den zuletzt gelesenen lokalen Zuständen; sie sind kein direktes Serverprozess-Monitoring. Der angezeigte Snapshot ist der App-Stand, bei Fehlern möglicherweise älter als der Serverstand.

„Diagnose kopieren“ kopiert ausschließlich diesen bereinigten Bericht. Keine Serveradresse, Konten, Geräte-/Dataset-/Auftrags-UUIDs, Nutzdaten, Produktnamen, Passwörter, Tokens, Antwortkörper oder ungefilterte Exception-Texte. Fehlerklassen und Antwortquellen sind feste Labels. Das Kopieren löst keine Übertragung und keine neue Operation aus.

Die Fehlerhistorie liegt nur im aktuellen App-Prozess und wird beim Abmelden geleert. Nach vollständigem Prozessneustart ist sie leer; offene Aufträge werden aus Room wieder angezeigt. Kein neues persistentes Fehlerlog. Die App kann nicht feststellen, ob der Worker läuft; ein fehlendes Receipt beweist keinen gestoppten Worker. Unklare Aufträge bleiben unverändert erhalten.

Validierung: fünf neue lokale Tests prüfen Statusunterscheidung, Begrenzung, Ausschluss künstlicher vertraulicher Payloads und tatsächlichen ConnectionModel-HTTP503-Wiederanlauf mit erhaltenem letzten Fehler. Zusammen mit PR #26: 116 JVM-Tests erfolgreich. Lint und Kompilierung der Native-Room-/Compose-Testquellen ebenfalls erfolgreich. Der frühere 183-Test-Runnernachweis von PR #26 gilt für dessen damaligen Androidcode; keine neue native Ausführung oder echte S10-Abnahme durch diese Ergänzung behaupten.
