package de.korbiva.connectionbeta

import java.time.Instant

/** Read-only operational information; never a write authorization or liveness proof. */
object WorkerMaintenance {
    fun describe(raw: String, now: Instant = Instant.now()): String {
        val v=StrictJson.parse(raw,maxBytes=8192)
        if(v.keySet()!=setOf("schema","status","version","updated_at","last_cycle_at","state_version","last_error") || v.number("schema")!=1L) StrictJson.bad()
        val version=v.text("version")
        if(!version.matches(Regex("[A-Za-z0-9._-]{1,128}"))) StrictJson.bad()
        val at=parseServerInstant(v.text("updated_at"))
        val age=java.time.Duration.between(at,now).seconds
        val status=when(v.text("status")) {
            "starting" -> "Worker startet"
            "running" -> "Letzte Meldung: Worker arbeitet"
            "stopped" -> "Worker wurde beendet"
            "failed" -> "Worker wurde wegen eines Fehlers beendet"
            else -> StrictJson.bad()
        }
        val cycle=if(v.get("last_cycle_at").isJsonNull) "Noch kein vollständiger Durchlauf gemeldet" else {
            parseServerInstant(v.text("last_cycle_at")); "Letzter vollständiger Durchlauf: ${v.text("last_cycle_at")}"
        }
        val state=if(v.get("state_version").isJsonNull) "" else {
            if(v.number("state_version")<0) StrictJson.bad();"\nDatenstand: ${v.number("state_version")}" }
        val error=v.get("last_error")
        val lastError=if(error.isJsonNull) "Kein gespeicherter Fehler" else {
            if(!error.isJsonObject) StrictJson.bad()
            val e=error.asJsonObject
            if(e.keySet()!=setOf("at","code")) StrictJson.bad()
            parseServerInstant(e.text("at"))
            val code=e.text("code")
            val reason=when(code) {
                "SyncError", "ProtocolError", "ResourceError" -> "Synchronisierungsdaten oder Übertragung konnten nicht bestätigt werden"
                "ConfigError" -> "Dienstkonfiguration prüfen"
                "OperationalError", "IntegrityError" -> "Lokale Datenbank prüfen"
                "OSError" -> "Serverdateien oder Zugriffsrechte prüfen"
                "ValueError", "unexpected-error" -> "Interne Prüfung fehlgeschlagen"
                else -> StrictJson.bad()
            }
            "Letzter Fehler: ${e.text("at")}\n$reason ($code)"
        }
        val freshness=when { age< -5 -> "Zeitangabe prüfen"; age>120 -> "Meldung veraltet · aktueller Betrieb nicht bestätigt"; else -> "Letzte Servermeldung: ${v.text("updated_at")}" }
        return "$status\n$freshness\nVersion: $version\n$cycle$state\n$lastError"
    }
}
