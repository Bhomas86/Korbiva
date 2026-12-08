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
        var open by remember { mutableStateOf(false) }
        Card {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Beta · Nativer Schreibtest", style = MaterialTheme.typography.titleMedium)
                if (open) {
                    WriteTest(session) { open = false }
                } else {
                    TextButton(onClick = { open = true }) { Text("Schreibtest öffnen") }
                }
            }
        }
    }
}

@Composable
private fun WriteTest(session: SavedSession, close: () -> Unit) {
    val directory = LocalContext.current.noBackupFilesDir
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val active = remember(owner) { AtomicBoolean(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
    val outbox = remember(directory) { NativeWriteOutbox(directory, session.secret.base, session.account.uid) }
    val api = remember(active) {
        NextcloudNativeWriteApi(session.secret, HttpsWire(active::get, NextcloudNativeWriteApi.RECEIPT_ERRORS))
    }
    var job by remember { mutableStateOf<Job?>(null) }
    var busy by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf<NativeWriteOperation?>(null) }
    var snapshot by remember { mutableStateOf<NativeWriteSnapshot?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var amount by remember { mutableStateOf("") }

    fun closeTest() {
        active.set(false)
        job?.cancel()
        close()
    }

    fun request(operation: NativeWriteOperation? = null, reserve: Boolean = false) {
        if (busy || !active.get()) return
        busy = true
        snapshot = null
        status = if (operation == null) "Testposten wird geladen …" else "Mengenänderung wird gesendet …"
        job = scope.launch {
            var result: String? = null
            try {
                pending = runInterruptible(Dispatchers.IO) {
                    if (reserve) outbox.reserve(checkNotNull(operation))
                    outbox.load()
                }
                val receipt = operation?.let { runInterruptible(Dispatchers.IO) { outbox.send(api, it) } }
                if (receipt != null) {
                    pending = null
                    result = when (receipt.outcome) {
                        NativeWriteOutcome.CONFIRMED -> "Menge bestätigt."
                        NativeWriteOutcome.REVISION_CONFLICT -> "Die Menge wurde inzwischen geändert."
                        NativeWriteOutcome.ID_CONFLICT -> "Die Auftrags-ID wurde abgewiesen."
                        NativeWriteOutcome.ENTRY_MISSING -> "Der Testposten ist nicht mehr verfügbar."
                    }
                }
                val current = runInterruptible(Dispatchers.IO) { api.snapshot() }
                if (receipt?.revision != null && current.entry.revision < receipt.revision) StrictJson.bad()
                snapshot = current
                amount = current.entry.item.quantity?.replace('.', ',').orEmpty()
                status = result
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                pending = runInterruptible(Dispatchers.IO) { runCatching { outbox.load() }.getOrNull() }
                status = listOfNotNull(result, writeTestError(error), pending?.let { "Der Auftrag bleibt zum erneuten Senden gespeichert." })
                    .joinToString(" ")
            } finally {
                busy = false
            }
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

    TextButton(onClick = ::closeTest) { Text("Schreibtest schließen") }
    status?.let { Text(it) }
    snapshot?.let { current ->
        val entry = current.entry
        val quantity = entry.item.quantity?.let { "${it.replace('.', ',')} ${entry.item.unit}" } ?: "Menge offen"
        Text("${entry.item.name} · ${entry.item.store ?: "Allgemein"}")
        Text("$quantity · Revision ${entry.revision}")
        if (pending == null) {
            OutlinedTextField(amount, { if (it.length <= 24) amount = it }, Modifier.fillMaxWidth(),
                label = { Text("Testmenge (${entry.item.unit})") }, enabled = !busy, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
            Button(onClick = {
                try {
                    request(NativeWriteOperation.create(entry, amount), reserve = true)
                } catch (error: TestFailure) {
                    status = error.safeMessage
                }
            }, enabled = !busy) { Text("Testmenge speichern") }
        }
    }
    pending?.let { operation ->
        Text("Ausstehender Auftrag · Revision ${operation.revision}")
        Button(onClick = { request(operation) }, enabled = !busy) { Text("Erneut senden") }
    }
    TextButton(onClick = { request() }, enabled = !busy) { Text("Neu laden") }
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
