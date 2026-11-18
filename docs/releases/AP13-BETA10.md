# AP13 – vorbereitete Beta 10

`0.2.1-beta.10`, Versioncode `1010`, gemeinsamer [PR #31](https://github.com/Bhomas86/Korbiva/pull/31). **Noch keine APK gebaut, signiert oder veröffentlicht.** Der permanente bestehende Signierschlüssel bleibt unverändert.

Die App unterstützt den bisherigen v1-Zustand sowie den ausdrücklich aktivierten AP13-Worker mit Wire v2. Neue Funktionen: separat gecachter Katalog, gezielte Monatsarchive, wöchentliches Lernen während geöffneter App, geordnete dauerhafte Folgeaktionen beim Einkaufen und mehrere getrennte Rückgängigfenster. Stammdaten und Listenposten können weiterhin während ausstehender anderer Änderungen erfasst werden. Der Messbereich zeigt den Beginn des aktuellen Schritts und x/y erledigte Messschritte beziehungsweise geklärte Aktionen; Sperrwartezeiten ersetzen den Schrittbeginn nicht.

Die Room-Migration 4→5 erhält Geräteidentität, Sequenzen und alle ungeklärten Auftragsbytes. Eine Folgeaktion ist zunächst nur lokal dauerhaft vorgemerkt. Erst nach erfolgreichem Vorgänger-Receipt und unveränderten Quell-/Kaufguards erhält sie ihre endgültigen unveränderlichen Auftragsbytes. Änderungen anderer Teilnehmer und Ablehnungen werden sichtbar als Konflikt behandelt.

Grenzen und Umstellungsreihenfolge: [AP13-UMSTELLUNG](../AP13-UMSTELLUNG.md). Die alte Beta9 liest Wire v2 nicht. Deshalb zuerst die kompatible App auf den beteiligten Geräten prüfen, dann den gesonderten Worker-Einstieg aktivieren. Dieses Paket startet keinen Serverprozess und provisioniert keine Ordner oder Berechtigungen. Kein neues AP12-Gesamtprüfprogramm; echte Geräte-/HTTP-/ACL-Nachweise bleiben von synthetischen Prüfungen getrennt.

Die automatische Paketprüfung auf `63ff0df` ist erfolgreich: 237 Android-Tests/Lint, echter Java11- und kompilierter Stable-Modulausschluss, Worker 152/Werkzeuge 333 (acht optionale Auslassungen). Vollständige Nachweise werden im [Projektstatus](../PROJEKTSTATUS.md) und dem abschließenden AP13-Prüfbericht geführt. APK-/Gerätefreigabe wird dadurch nicht vorweggenommen.
