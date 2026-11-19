# AP15 – automatische Anmeldung und Worker-Anbindung

Implementierter Arbeitsstand; noch kein installierter Produktivdienst und kein
realer Ende-zu-Ende-Nachweis mit der neuen APK.

## Authentisierte Anfrage vor der gemeinsamen Ordnerfreigabe

Neue Android-Anmeldungen nutzen weiterhin Nextcloud Login Flow v2. Nach Prüfung
der tatsächlichen Konto-UID legt die aktive App im eigenen Dateibereich
`Korbiva-Anmeldung/requests/<device>.json` an. Die Anfrage enthält ausschließlich
schema1, device_id, request_id und mount; Geräte-/Anfrage-ID sind dieselbe zufällige,
dauerhaft gespeicherte Gerätekennung. Kein Token, Passwort oder behaupteter Nutzername.
Erstellung erfolgt bedingt; vorhandene andere Bytes führen zum Konflikt.

Die lokale administrative Komponente liest nur Anfragen aktiver Mitglieder der
konfigurierten Gruppe. Native UID, Dateieigentümer, Heim-Storage und interner Pfad
müssen übereinstimmen. Geteilte Anfragebereiche, Dateien oder Vorfahren werden
anhand der serverseitigen Share-Metadaten abgewiesen. Ein gleichnamiger Mount im
persönlichen Bereich ist kein Identitätsbeweis. Auch Statusausgaben dürfen keine
fremden/geteilten Mounts beschreiben. Keine neue öffentliche HTTP-Schnittstelle.

## Rechte vorbereiten, Worker bestätigen lassen

`tools.ap15_enrollment_service` verbindet den nativen Scanner mit der geprüften
Provisioner.enroll-Rechtevorbereitung. Eine Gerätekennung bleibt an dieselbe UID
gebunden. Im privaten Journal bereits vorbereitete Geräteordner werden zunächst
nur als bekannt/inaktiv übernommen, nicht automatisch freigeschaltet.

Eine lokale, administrativ besessene Registry bindet den Mount und enthält
Gerätezuordnung, Aktivstatus und Prüfzeitpunkt. Der Worker liest diese Datei
mit O_NOFOLLOW, Eigentümer-/Schreibrechte-/Größenprüfung. Aktive Einträge werden
vor dem Zyklus im Single-Writer übernommen; bekannte inaktive Eingänge nicht
verarbeitet. Unbekannte Ordner, Besitzerwechsel oder entfernte Zuordnungshistorie
stoppen die Verarbeitung. Eine länger als120 Sekunden nicht erneuerte Registry
führt zum Sicherheitsstopp. Group-Entzug sperrt weitere Anmeldungen und setzt
bekannte Geräte inaktiv; keine gemeinsame Historie wird gelöscht. Bei erneuter
Gruppenzuweisung ist eine neue, verifizierte Vorbereitung möglich, keine stille
Reparatur manuell veränderter ACLs.

Der lokale Dienst erneuert seinen Prüfstand alle fünf Sekunden. Ein bloßes
ACL-Ergebnis gilt nicht als fertige Anmeldung. Erst wenn im tatsächlich publizierten
Wire-v2-Snapshot dieselbe UID-/Gerätebindung steht, schreibt der Dienst den
persönlichen Status auf ready. Selbst ein vom Nutzer gefälschter ready-Status
autorisiert die App nicht: Sie muss weiterhin einen gültigen bestätigten Snapshot
mit eigener Freigabe laden. Bei geschlossenem Android keine weiteren Requests;
eine unterbrochene Anmeldung verwendet nach Neustart dieselbe Anfrage.

## Sichtbare vier Schritte

1. Bei Nextcloud anmelden.
2. Zugang und Worker prüfen; ohne echte Statusdatei ausdrücklich auf Rückmeldung warten.
3. Ordner und Rechte einrichten beziehungsweise auf Workerbestätigung warten.
4. Bestätigten Datenbestand laden; erst nach erfolgreicher Freigabe Listen öffnen.

Die App zeigt den letzten tatsächlichen Worker-Zeitstempel. Polling allein ist
kein Worker-Lebenszeichen. Vorhandene gespeicherte Alt-Sitzungen werden nicht
ungefragt zu einer neuen Anmeldung umgewandelt. Neue Sitzungen speichern den
noch offenen Anmeldestatus verschlüsselt und backup-ausgeschlossen.

## Aktivierung und noch offene Integration

Der überwachte Worker unterstützt optional --registry-file und --initialize-empty.
Initialisierung ist nur für eine tatsächlich leere Datenbank zulässig und legt
eine Stück-Einheit und ein aktiviertes leeres Fachmodell an. Sie überschreibt
keinen Altbestand. Die bestehenden Test-only-/Mount-Konfigurationsschranken bleiben
erhalten. Eine gesonderte Vorlage beschreibt den administrativen Anmeldedienst;
die normale Workeridentität erhält dadurch keine Nextcloud-Administratorrechte.

Installer muss Konfiguration, geschützte Credentials, private Verzeichnisse,
Registry-Leserechte des Worker-Dienstkontos und beide Dienste kontrolliert verbinden.
Diese Dienstinstallation/Updates und App-Wartungsansicht sind noch nicht fertig.
Die aktuelle Testumgebung bleibt getrennt, kein automatischer Neustart/Umzug
vorhandener Dienste. Beta13/1013 vorbereitet, noch keine APK erzeugt.

## Prüfgrenzen

Lokale Tests prüfen Registry-Zugriff, Aufnahme/Sperrung/Zuordnung, leere Initialisierung,
echte Worker-Publikation mit künstlichem DAV, Anfrageherkunft mit synthetischem
PHP-Bootstrap, zustandsabhängige ready-Meldung und Android-Foreground-/Statusverhalten.
Ein gefälschter ready-Status schaltet ohne Snapshot keine Schreibaktion frei.
Diese Nachweise ersetzen keinen echten Gruppenentzug, persönlichen Nextcloud-
Anfrageabruf oder Android-Gerätenachtest. Native Room-/Compose-Testquellen sind
kompiliert, ihre Ausführung bleibt der gebündelten Paketprüfung vorbehalten.
