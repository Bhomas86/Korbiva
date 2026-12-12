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

internal fun diagnosticReport(phase: String, foreground: Boolean, online: Boolean, busy: Boolean,
    version: Long?, ack: Long?, checked: String?, work: List<DiagnosticWork>, drafts: Int,
    undo: Boolean, lastError: String?, lastSuccess: String?, retryUntil: String?, labels: AppStrings? = null): String = buildString {
    fun text(id: Int, german: String, vararg args: Any): String =
        labels?.text(id, *args) ?: String.format(java.util.Locale.ROOT, german, *args)

    appendLine(text(R.string.korbiva_diagnose, "Korbiva Diagnose · %1\$s", BuildConfig.VERSION_NAME))
    appendLine(text(R.string.app, "App: %1\$s", if (foreground) text(R.string.vordergrund, "Vordergrund") else text(R.string.hintergrund_synchronisierung_pausiert, "Hintergrund – Synchronisierung pausiert")))
    appendLine(text(R.string.verbindung, "Verbindung: %1\$s", if (online) text(R.string.bestatigt, "bestätigt") else text(R.string.nicht_bestatigt, "nicht bestätigt")))
    val activity = when {
        !foreground -> text(R.string.synchronisierung_pausiert, "Synchronisierung pausiert")
        busy -> labels?.notice(phase) ?: phase
        undo -> text(R.string.lokale_zwei_sekunden_rucknahmefrist, "Lokale Zwei-Sekunden-Rücknahmefrist")
        retryUntil != null -> text(R.string.wartephase_bis, "Wartephase bis %1\$s", retryUntil)
        work.isNotEmpty() -> text(R.string.warte_auf_auftragsbestatigung, "Warte auf Auftragsbestätigung")
        else -> text(R.string.bereit_nachster_abgleich, "Bereit / nächster Abgleich")
    }
    appendLine(text(R.string.aktivitat, "Aktivität: %1\$s", activity))
    appendLine(text(R.string.letzter_erfolgreicher_abgleich, "Letzter erfolgreicher Abgleich: %1\$s", lastSuccess ?: checked ?: text(R.string.noch_keiner, "noch keiner")))
    appendLine(text(R.string.snapshot_version_gerate_ack, "Snapshot-Version: %1\$s · Geräte-ACK: %2\$s", version ?: "–", ack ?: "–"))
    appendLine(text(R.string.ausstehende_auftrage_einschliesslich_anwesenheit, "Ausstehende Aufträge: %1\$s (einschließlich Anwesenheit)", work.size))
    appendLine(text(R.string.lokale_bearbeitungsentwurfe, "Lokale Bearbeitungsentwürfe: %1\$s", drafts))
    work.take(20).forEach { appendLine("#${it.sequence} · ${it.kind}: ${it.state}") }
    if (work.size > 20) appendLine(text(R.string.weitere_auftrage_vorhanden, "Weitere %1\$s Aufträge vorhanden.", work.size - 20))
    if (work.isNotEmpty()) appendLine(text(R.string.die_app_kann_nicht_feststellen_ob_der_server_worker_lauft_upload, "Die App kann nicht feststellen, ob der Server-Worker läuft. Upload allein bestätigt keinen Kauf."))
    appendLine(text(R.string.letzter_fehler_dieser_app_sitzung, "Letzter Fehler dieser App-Sitzung: %1\$s", lastError ?: text(R.string.keiner_erfasst, "keiner erfasst")))
    append(text(R.string.ohne_konten_serveradresse_token_geratekennungen_oder_artikelinhal, "Ohne Konten, Serveradresse, Token, Gerätekennungen oder Artikelinhalte. Fehlerhistorie nur im aktuellen App-Prozess; nach vollständigem Neustart oder Abmelden leer."))
}
