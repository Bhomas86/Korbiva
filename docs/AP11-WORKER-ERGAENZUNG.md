# AP-11: Worker-Fachstand, Gerätebindung und Presence

Entwicklungsstand, kein Deployment. Dieser Zweig führt den vorhandenen Fach-/Laborstand `test/worker-domain-preview` (5ec6e0b) mit dem aktuellen AP-10-main zusammen. Bestehende Fachregeln, Live-Berichte und Testprogramme bleiben erhalten. Die neue native Schreibanbindung wird separat entwickelt.

## Vertragsanpassung innerhalb Schema 1 / Fachmodell 1

Die explizite Betreiberkonfiguration `configure_owners` veröffentlicht bei aktivem Fachmodell im Dataset-Marker zusätzlich `client_protocol: 1`, `device_owners` (Device-ID → OCS-UID) und `capabilities: ["presence.v1"]`. Der Android-Client darf seinen Schreibweg nur bei exakter Übereinstimmung mit der bereits über OCS bestätigten eigenen UID freigeben. Es gibt keine Registrierung durch Client-JSON und keine Übernahme fremder Testgeräte-IDs. Gerät und Unterordner/ACLs müssen außerhalb der App gezielt provisioniert werden. Die Veröffentlichung einer neuen Gerätebindung erhöht die globale Version einmal; unveränderte Konfiguration schreibt sie nicht erneut fort. Alte Zuordnungen sind nicht umbindbar.

`presence.update` trägt `trip_id`, boolesches `active` und ein bis vier Buchstaben `initials`. Gerät und Nutzer stammen ausschließlich aus dem Envelope und der Betreiberbindung. Nur aktive Trips erlauben eine aktive Presence. Pro Installation gibt es höchstens einen aktiven Trip-Eintrag; der Teilnehmer kann keine andere Installation abmelden. Heartbeat-Startwert 15 s im Vordergrund, serverseitige Laufzeit 45 s. Presence-Operationen erhalten dieselben unveränderlichen Upload-/Receipt-/Sequenzregeln wie andere Operationen; Replay verlängert keine Lease.

Snapshot-Array `presence`: `id`, `trip_id`, `device_id`, `actor_user_id`, `initials`, `active`, `last_seen_at`, `expires_at`. Zeitwerte stammen vom Worker. Diese Zeilen sind Anzeigeinformationen, keine Kaufsperre und keine Berechtigung. Sie verändern weder Triprevision noch Lernhistorie.

Der Worker entfernt abgelaufene oder zu geschlossenen Trips gehörige Einträge auch bei ansonsten leerer Inbox. Die Wartung erhöht bei tatsächlicher Änderung die globale Version, lässt Geräte-ACKs und Operationsreceipts unberührt und wird über den normalen verifizierten Snapshot veröffentlicht. Dadurch ändern sich Daten nie heimlich bei gleicher Version. Erneuter Wartungslauf ist idempotent. Bei unterbrochener Veröffentlichung publiziert der Wiederanlauf den lokal committed Stand.

## Betrieb und verbleibende Nachweise

Bei ausdrücklicher Quellauswahl dürfen `trip.buy_partial.source_amounts` und `trip.return_partial.source_amounts` für einen unbezifferten Anteil `null` tragen: dies bedeutet genau diesen Anteil vollständig kaufen/zurückgeben, niemals eine erfundene Menge 1. Bezifferte Anteile verlangen weiterhin eine positive, höchstens verfügbare Decimal-Menge. Sämtliche Gruppen-/Quellrevisionsprüfungen bleiben erhalten.

Ein Merge oder ein Offline-Test verändert keine laufende Laborinstanz. Die neue Capability-/Geräteprojektion wird erst bei ausdrücklich aktualisiertem und konfiguriertem Testworker verfügbar. Ein alter Worker bleibt für Android lesbar und gibt die neue Schreiboberfläche nicht frei. Vor Live-Einsatz: eigenen App-Geräteordner provisionieren, effektive create-only-/read-only-ACLs und OCS-Zuordnung prüfen, vorhandene DB sichern und den separaten Laborcodeplan kontrolliert aktualisieren. Keine aktiven Labordateien/IDs zurücksetzen.

Keine automatischen Nextcloud-Aktionen, kein Produktionsstart und keine Bereinigung. Echte Android-Zweigeräte-/Netzwerk-/Recoveryprüfungen bleiben AP-12/T-10/T-16. Presence-Journale und Receipts unterliegen weiterhin der noch festzulegenden Retention; kein unbestätigtes Löschen.

## Bestehenden Betreiberbestand vorbereiten

Die bestätigten getrennten Dienst-/Laborpfade, die lokale Vorprüfung sowie die verifizierte Sicherung und Updateprobe auf einer Kopie sind in [AP11-SERVER-VORBEREITUNG.md](AP11-SERVER-VORBEREITUNG.md) beschrieben. Das neue Werkzeug ändert keine alte Codebindung, startet keinen Worker und liest kein App-Passwort. Gerätefreischaltung und Cloud-Abgleich folgen nach dem tatsächlichen Vorprüfbericht.
