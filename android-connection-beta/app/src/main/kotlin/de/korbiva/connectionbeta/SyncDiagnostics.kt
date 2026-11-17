package de.korbiva.connectionbeta

/** Only allowlisted labels and protocol counters leave the queue. Never export payloads. */
data class DiagnosticWork(val sequence: Long, val kind: String, val state: String)

fun diagnosticWork(item: OutboxItem, snapshot: Snapshot? = null): DiagnosticWork {
    val type = runCatching { outboxOperations(listOf(item)).single().text("type") }.getOrNull()
    val kind = when (type) {
        "trip.start" -> "Einkaufsstart"
        "trip.check_group", "trip.buy_partial" -> "Kauf"
        "trip.undo_group", "trip.return_partial" -> "Kauf-Rücknahme"
        "trip.finish" -> "Einkaufsabschluss"
        "trip.restore" -> "Wiederherstellung"
        "presence.update" -> "Anwesenheit"
        else -> "Listen-/Stammdatenänderung"
    }
    val state = when (item.status) {
        "pending_upload" -> "Upload ausstehend"
        "uploading" -> "Upload begonnen; Ergebnis möglicherweise unklar"
        "uploaded_unconfirmed" -> if (snapshot != null && snapshot.ack(item.device) >= item.sequence) "Server-ACK vorhanden; Ergebnisbeleg (Receipt) fehlt" else "Übertragen; Worker-/Publikationsbestätigung steht aus"
        "receipt_received" -> "Ergebnis empfangen; passender Snapshot/ACK oder lokale Übernahme steht aus"
        else -> "Lokalen Auftragszustand prüfen"
    }
    return DiagnosticWork(item.sequence, kind, state)
}

fun diagnosticReport(phase: String, foreground: Boolean, online: Boolean, busy: Boolean,
    version: Long?, ack: Long?, checked: String?, work: List<DiagnosticWork>, drafts: Int,
    undo: Boolean, lastError: String?, lastSuccess: String?, retryUntil: String?): String = buildString {
    appendLine("Korbiva Diagnose · ${BuildConfig.VERSION_NAME}")
    appendLine("App: ${if (foreground) "Vordergrund" else "Hintergrund – Synchronisierung pausiert"}")
    appendLine("Verbindung: ${if (online) "bestätigt" else "nicht bestätigt"}")
    appendLine("Aktivität: ${if (!foreground) "Synchronisierung pausiert" else if (busy) phase else if (undo) "Lokale Zwei-Sekunden-Rücknahmefrist" else if (retryUntil != null) "Wartephase bis $retryUntil" else if (work.isNotEmpty()) "Warte auf Auftragsbestätigung" else "Bereit / nächster Abgleich"}")
    appendLine("Letzter erfolgreicher Abgleich: ${lastSuccess ?: checked ?: "noch keiner"}")
    appendLine("Snapshot-Version: ${version ?: "–"} · Geräte-ACK: ${ack ?: "–"}")
    appendLine("Ausstehende Aufträge: ${work.size} (einschließlich Anwesenheit)")
    appendLine("Lokale Bearbeitungsentwürfe: $drafts")
    work.take(20).forEach { appendLine("#${it.sequence} · ${it.kind}: ${it.state}") }
    if (work.size > 20) appendLine("Weitere ${work.size - 20} Aufträge vorhanden.")
    if (work.isNotEmpty()) appendLine("Die App kann nicht feststellen, ob der Server-Worker läuft. Upload allein bestätigt keinen Kauf.")
    appendLine("Letzter Fehler dieser App-Sitzung: ${lastError ?: "keiner erfasst"}")
    append("Ohne Konten, Serveradresse, Token, Gerätekennungen oder Artikelinhalte. Fehlerhistorie nur im aktuellen App-Prozess; nach vollständigem Neustart oder Abmelden leer.")
}
