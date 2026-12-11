package de.korbiva.connectionbeta

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import java.util.concurrent.atomic.AtomicBoolean

@Composable
internal fun NextcloudShoppingTestProfile(session: SavedSession?) {
    if (session == null) return
    key(session.secret, session.account.uid) {
        var mode by remember { mutableStateOf<ShoppingTestMode?>(null) }
        Card {
            Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Beta · Nativer Einkaufstest", style = MaterialTheme.typography.titleMedium)
                val current = mode
                if (current != null) {
                    key(current) { ShoppingTest(session, current) { mode = null } }
                } else {
                    TextButton(onClick = { mode = ShoppingTestMode.SHOPPING }) { Text("Einkaufstest öffnen") }
                    TextButton(onClick = { mode = ShoppingTestMode.START }) { Text("Einkaufsstart testen") }
                }
            }
        }
    }
}

@Composable
private fun ShoppingTest(session: SavedSession, mode: ShoppingTestMode, close: () -> Unit) {
    val directory = LocalContext.current.noBackupFilesDir
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val foreground = remember(owner) { AtomicBoolean(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
    val api = remember(foreground) { NextcloudShoppingTestApi(session.secret, HttpsWire(foreground::get, setOf(409)), mode) }
    val outbox = remember(directory) {
        NativePendingRequest(directory, session.secret.base, session.account.uid, mode.pendingPrefix, ShoppingTestCommand.MAX_BYTES)
    }
    var job by remember { mutableStateOf<Job?>(null) }
    var busy by remember { mutableStateOf(false) }
    var pending by remember { mutableStateOf<ShoppingTestCommand?>(null) }
    var snapshot by remember { mutableStateOf<ShoppingTestSnapshot?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var stagedCheck by remember { mutableStateOf<ShoppingTestCommand?>(null) }

    fun closeTest() {
        foreground.set(false)
        job?.cancel()
        close()
    }

    fun request(command: ShoppingTestCommand? = null, reserve: Boolean = false) {
        if (busy || !foreground.get()) return
        busy = true
        snapshot = null
        status = if (command == null) "Testeinkauf wird geladen …" else "Auftrag wird gesendet …"
        job = scope.launch {
            var result: String? = null
            try {
                pending = runInterruptible(Dispatchers.IO) {
                    if (reserve) outbox.reserve(checkNotNull(command).body)
                    outbox.load()?.let(ShoppingTestCommand::parse)
                }
                val receipt = command?.let {
                    runInterruptible(Dispatchers.IO) { outbox.send(it.body) { api.send(it) } }
                }
                if (receipt != null) {
                    pending = null
                    result = when (receipt.rejection) {
                        null -> "Auftrag bestätigt."
                        "VERSION_CONFLICT", "GROUP_CHANGED", "SOURCE_CHANGED", "PURCHASES_CHANGED" ->
                            "Der Einkauf wurde inzwischen geändert."
                        else -> "Der Auftrag wurde abgewiesen."
                    }
                }
                val current = runInterruptible(Dispatchers.IO) { api.snapshot() }
                receipt?.snapshot?.let {
                    if (it.tripId != current.tripId || it.revision > current.revision) StrictJson.bad()
                }
                snapshot = current
                status = result
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: Exception) {
                pending = runInterruptible(Dispatchers.IO) {
                    runCatching { outbox.load()?.let(ShoppingTestCommand::parse) }.getOrNull()
                }
                val message = when ((error as? HttpFailure)?.status) {
                    401 -> "Die Nextcloud-Anmeldung ist ungültig."
                    403 -> "Dieses Konto ist für den Einkaufstest nicht freigegeben."
                    404, 503 -> "Der Android-Einkaufstest ist auf dem Server nicht verfügbar."
                    507 -> "Der Einkaufstest hat seine Auftragsgrenze erreicht."
                    else -> "Die Antwort für den Einkaufstest konnte nicht bestätigt werden."
                }
                status = listOfNotNull(result, message, pending?.let { "Der Auftrag bleibt zum erneuten Senden gespeichert." })
                    .joinToString(" ")
            } finally {
                busy = false
            }
        }
    }

    DisposableEffect(owner, foreground) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) closeTest()
        }
        owner.lifecycle.addObserver(observer)
        onDispose {
            foreground.set(false)
            job?.cancel()
            owner.lifecycle.removeObserver(observer)
        }
    }
    LaunchedEffect(Unit) { request() }
    LaunchedEffect(stagedCheck) {
        val command = stagedCheck ?: return@LaunchedEffect
        delay(2_000)
        if (stagedCheck != command) return@LaunchedEffect
        stagedCheck = null
        request(command, reserve = true)
    }

    TextButton(onClick = ::closeTest) { Text("Einkaufstest schließen") }
    status?.let { Text(it) }
    snapshot?.let { current ->
        if (mode == ShoppingTestMode.START) {
            current.storeName?.let { Text(it) }
            current.tripId?.let { Text("Sitzungs-ID $it", style = MaterialTheme.typography.bodySmall) }
        }
        if (current.tripId == null) {
            Text("Einkauf noch nicht gestartet")
        } else {
            val state = if (current.active) "Offener Testeinkauf" else "Abgeschlossener Testeinkauf"
            Text("$state · Revision ${current.revision}")
        }
        val section = if (current.active || current.tripId == null) "Einkaufswagen" else "Archiv"
        val positions = if (current.cart.size == 1) "Position" else "Positionen"
        Text("$section · ${current.cart.size} $positions")
        for (item in current.cart) {
            Text("${item.name} · ${item.quantity.replace('.', ',')} ${item.unit}")
        }
        val unit = current.cart.firstOrNull()?.unit ?: "Stk"
        for (entry in current.entries) {
            val list = if (entry.scope == "general") "Allgemeine Liste" else "Geschäftsliste"
            Text("$list · ${entry.quantity.replace('.', ',')} $unit offen")
        }
        if (stagedCheck != null) {
            Text("Testartikel abgehakt · wird gleich gesendet")
            TextButton(onClick = { stagedCheck = null }) { Text("Rückgängig") }
        } else if (pending == null) {
            if (mode == ShoppingTestMode.START) {
                Button(onClick = { request(ShoppingTestCommand.start(current), reserve = true) }, enabled = !busy) {
                    Text(if (current.active) "Aktiven Einkauf übernehmen" else "Testeinkauf starten")
                }
                if (current.checkSources() != null) {
                    Button(onClick = { stagedCheck = ShoppingTestCommand.checkGroup(current) }, enabled = !busy) {
                        Text("Testartikel abhaken")
                    }
                }
            } else if (!current.active) {
                Button(onClick = { request(ShoppingTestCommand.restore(current), reserve = true) }, enabled = !busy) {
                    Text("Einkauf wiederherstellen")
                }
            } else {
                if (current.partialSources() != null) {
                    Button(onClick = { request(ShoppingTestCommand.partial(current), reserve = true) }, enabled = !busy) {
                        Text("2,2 $unit in den Wagen")
                    }
                }
                if (current.returnCandidate() != null) {
                    Button(onClick = { request(ShoppingTestCommand.returnPartial(current), reserve = true) }, enabled = !busy) {
                        Text("0,4 $unit zurücklegen")
                    }
                }
                Button(onClick = { request(ShoppingTestCommand.finish(current), reserve = true) }, enabled = !busy) {
                    Text("Testeinkauf abschließen")
                }
            }
        }
    }
    pending?.let {
        Button(onClick = { request(it) }, enabled = !busy) { Text("Auftrag erneut senden") }
    }
    TextButton(onClick = { request() }, enabled = !busy && stagedCheck == null) { Text("Neu laden") }
}
