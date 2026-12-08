package de.korbiva.connectionbeta

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import java.util.concurrent.atomic.AtomicBoolean

@Composable
internal fun NextcloudNativeWriteProfile(session: SavedSession?) {
    if (session == null) return
    key(session.secret, session.account.uid) {
        var mode by remember { mutableStateOf<NativeWriteMode?>(null) }
        Card {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Beta · Nativer Schreibtest", style = MaterialTheme.typography.titleMedium)
                val current = mode
                if (current != null) {
                    key(current) { WriteTest(session, current) { mode = null } }
                } else {
                    TextButton(onClick = { mode = NativeWriteMode.SINGLE }) { Text("Schreibtest öffnen") }
                    TextButton(onClick = { mode = NativeWriteMode.BATCH }) { Text("Stapeltest öffnen") }
                }
            }
        }
    }
}

@Composable
private fun WriteTest(session: SavedSession, mode: NativeWriteMode, close: () -> Unit) {
    val batch = mode == NativeWriteMode.BATCH
    val directory = LocalContext.current.noBackupFilesDir
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val active = remember(owner) { AtomicBoolean(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
    val outbox = remember(directory) { NativeWriteOutbox(directory, session.secret.base, session.account.uid, mode) }
    val api = remember(active) {
        NextcloudNativeWriteApi(session.secret, HttpsWire(active::get, NextcloudNativeWriteApi.RECEIPT_ERRORS))
    }
    var job by remember { mutableStateOf<Job?>(null) }
    var busy by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf<NativeWritePayload?>(null) }
    var entries by remember { mutableStateOf(emptyList<NativeWriteEntry>()) }
    var outcomes by remember { mutableStateOf(emptyMap<String, NativeWriteOutcome>()) }
    var status by remember { mutableStateOf<String?>(null) }
    var amounts by remember { mutableStateOf(emptyMap<String, String>()) }

    fun closeTest() {
        active.set(false)
        job?.cancel()
        close()
    }

    fun request(payload: NativeWritePayload? = null, reserve: Boolean = false) {
        if (busy || !active.get()) return
        busy = true
        entries = emptyList()
        outcomes = emptyMap()
        status = when {
            payload is NativeWriteBatch -> "Stapel wird gesendet …"
            payload != null -> "Mengenänderung wird gesendet …"
            batch -> "Testposten werden geladen …"
            else -> "Testposten wird geladen …"
        }
        job = scope.launch {
            var result: String? = null
            try {
                pending = runInterruptible(Dispatchers.IO) {
                    if (reserve) outbox.reserve(checkNotNull(payload))
                    outbox.load()
                }
                val receipts = payload?.let { sent ->
                    val replies = runInterruptible(Dispatchers.IO) { outbox.send(api, sent) }
                    sent.operations.zip(replies)
                }.orEmpty()
                if (receipts.isNotEmpty()) {
                    pending = null
                    outcomes = receipts.associate { (operation, receipt) -> operation.entryId to receipt.outcome }
                    result = if (batch) {
                        val confirmed = receipts.count { it.second.outcome == NativeWriteOutcome.CONFIRMED }
                        val conflicts = receipts.count { it.second.outcome == NativeWriteOutcome.REVISION_CONFLICT }
                        val rejected = receipts.size - confirmed - conflicts
                        val conflictLabel = if (conflicts == 1) "Revisionskonflikt" else "Revisionskonflikte"
                        val rejectedLabel = if (rejected > 0) " · $rejected abgewiesen" else ""
                        "$confirmed von ${receipts.size} bestätigt · $conflicts $conflictLabel$rejectedLabel"
                    } else {
                        receipts.single().second.outcome.message()
                    }
                }
                val current = runInterruptible(Dispatchers.IO) {
                    if (batch) api.batchEntries() else listOf(api.snapshot().entry)
                }
                val revisions = current.associate { it.id to it.revision }
                for ((operation, receipt) in receipts) {
                    val revision = receipt.revision ?: continue
                    if ((revisions[operation.entryId] ?: 0) < revision) StrictJson.bad()
                }
                amounts = current.associate { it.id to it.amountText() }
                entries = current
                status = result
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                pending = runInterruptible(Dispatchers.IO) { runCatching { outbox.load() }.getOrNull() }
                val waiting = pending?.let {
                    if (batch) "Der Stapel bleibt zum erneuten Senden gespeichert."
                    else "Der Auftrag bleibt zum erneuten Senden gespeichert."
                }
                status = listOfNotNull(result, writeTestError(error), waiting).joinToString(" ")
            } finally {
                busy = false
            }
        }
    }

    fun save() {
        try {
            val payload = if (batch) {
                val changed = entries.filter { quantityInput(amounts.getValue(it.id)) != it.item.quantity }
                if (changed.isEmpty()) {
                    status = "Keine Mengenänderung eingegeben."
                    return
                }
                NativeWriteBatch.create(changed.map { NativeWriteOperation.create(it, amounts.getValue(it.id)) })
            } else {
                val entry = entries.single()
                NativeWriteOperation.create(entry, amounts.getValue(entry.id))
            }
            request(payload, reserve = true)
        } catch (error: TestFailure) {
            status = error.safeMessage
        }
    }

    DisposableEffect(owner, active) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) closeTest()
        }
        owner.lifecycle.addObserver(observer)
        onDispose {
            active.set(false)
            job?.cancel()
            owner.lifecycle.removeObserver(observer)
        }
    }
    LaunchedEffect(Unit) { request() }

    TextButton(onClick = ::closeTest) { Text(if (batch) "Stapeltest schließen" else "Schreibtest schließen") }
    status?.let { Text(it) }
    if (batch && entries.isNotEmpty() && pending == null) {
        TextButton(onClick = {
            amounts = entries.associate { it.id to if (it.item.quantity == "2") "1" else "2" }
        }, enabled = !busy) { Text("Alle Testmengen ändern") }
        Button(onClick = ::save, enabled = !busy && entries.any { amounts[it.id] != it.amountText() }) {
            Text("Stapel speichern")
        }
    }
    for (entry in entries) {
        val quantity = entry.item.quantity?.let { "${it.replace('.', ',')} ${entry.item.unit}" } ?: "Menge offen"
        key(entry.id) {
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(if (batch) entry.item.name else "${entry.item.name} · ${entry.item.store ?: "Allgemein"}")
                Text("$quantity · Revision ${entry.revision}")
                if (batch) outcomes[entry.id]?.let { Text(it.message()) }
                if (pending == null) {
                    OutlinedTextField(
                        amounts.getValue(entry.id),
                        { if (it.length <= 24) amounts = amounts + (entry.id to it) },
                        Modifier.fillMaxWidth(),
                        label = { Text("Testmenge (${entry.item.unit})") },
                        enabled = !busy,
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal)
                    )
                }
            }
        }
    }
    if (!batch && entries.isNotEmpty() && pending == null) {
        Button(onClick = ::save, enabled = !busy) { Text("Testmenge speichern") }
    }
    pending?.let { payload ->
        Text(when (payload) {
            is NativeWriteOperation -> "Ausstehender Auftrag · Revision ${payload.revision}"
            is NativeWriteBatch -> "Ausstehender Stapel · ${payload.operations.size} Änderungen"
        })
        Button(onClick = { request(payload) }, enabled = !busy) { Text("Erneut senden") }
    }
    TextButton(onClick = { request() }, enabled = !busy) { Text("Neu laden") }
}

private fun NativeWriteEntry.amountText(): String = item.quantity?.replace('.', ',').orEmpty()

private fun NativeWriteOutcome.message(): String = when (this) {
    NativeWriteOutcome.CONFIRMED -> "Menge bestätigt."
    NativeWriteOutcome.REVISION_CONFLICT -> "Die Menge wurde inzwischen geändert."
    NativeWriteOutcome.ID_CONFLICT -> "Die Auftrags-ID wurde abgewiesen."
    NativeWriteOutcome.ENTRY_MISSING -> "Der Testposten ist nicht mehr verfügbar."
}

private fun writeTestError(error: Exception): String = when (error) {
    is HttpFailure -> when (error.status) {
        401 -> "Die Nextcloud-Anmeldung ist ungültig."
        403 -> "Dieses Konto ist für den Schreibtest nicht freigegeben."
        404, 503 -> "Der Schreibtest ist auf dem Server momentan nicht verfügbar."
        507 -> "Die Schreibprobe hat ihre Auftragsgrenze erreicht."
        else -> "Schreibtest fehlgeschlagen (HTTP ${error.status})."
    }
    is ProtocolFormatFailure -> "Die Antwort konnte nicht bestätigt werden."
    else -> "Der Schreibtest konnte nicht abgeschlossen werden."
}
