package de.korbiva.connectionbeta

import android.content.Context
import android.os.SystemClock
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.atomic.AtomicBoolean

@Composable
internal fun NextcloudPilotProfile(session: SavedSession?) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val prefs = remember(context) { context.getSharedPreferences("nextcloud-pilot-outbox", Context.MODE_PRIVATE) }
    // A prepared batch contains only synthetic item IDs and booleans. Its
    // storage key is scoped to the signed-in identity and server, not a folder.
    val key = session?.let { sha256(it.secret.base + "\u0000" + it.account.uid) }
    val wake = remember(key) { Channel<Unit>(Channel.CONFLATED) }
    val active = remember(owner) { AtomicBoolean(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
    var open by remember(key) { mutableStateOf(false) }
    var ready by remember(key) { mutableStateOf(false) }
    var controlsBusy by remember(key) { mutableStateOf(false) }
    var status by remember(key) { mutableStateOf("Pilotliste noch nicht geöffnet.") }
    var report by remember(key) { mutableStateOf<String?>(null) }
    var snapshot by remember(key) { mutableStateOf<PilotSnapshot?>(null) }
    var draft by remember(key) { mutableStateOf<List<PilotOperation>>(emptyList()) }
    var due by remember(key) { mutableStateOf(0L) }
    var pending by remember(key) { mutableStateOf<PilotBatch?>(null) }

    DisposableEffect(owner, active) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_START) active.set(true)
            if (event == Lifecycle.Event.ON_STOP) active.set(false)
        }
        owner.lifecycle.addObserver(observer)
        onDispose {
            active.set(false)
            owner.lifecycle.removeObserver(observer)
        }
    }

    LaunchedEffect(open, key, session?.secret, owner) {
        if (!open || key == null) return@LaunchedEffect
        val api = NextcloudPilotApi(session.secret, HttpsWire(active::get))
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            var nextPoll = 0L
            var blocked = false
            try {
                pending = prefs.getString(key, null)?.let(PilotBatch::parse)
                while (true) {
                    currentCoroutineContext().ensureActive()
                    val now = SystemClock.elapsedRealtime()
                    if (blocked) {
                        wake.receive()
                        blocked = false
                    } else if (pending == null && draft.isNotEmpty() && now < due) {
                        withTimeoutOrNull(due - now) { wake.receive() }
                        continue
                    } else if (pending == null && draft.isEmpty() && now < nextPoll) {
                        withTimeoutOrNull(nextPoll - now) { wake.receive() }
                        continue
                    }
                    // Refreshing a confirmed list should not disable its checkboxes.
                    controlsBusy = !ready || pending != null || draft.isNotEmpty()
                    try {
                        if (pending == null && draft.isNotEmpty()) {
                            val batch = PilotBatch.of(draft)
                            withContext(Dispatchers.IO) {
                                synchronized(prefs) {
                                    check(prefs.getString(key, null) == null)
                                    check(prefs.edit().putString(key, batch.body).commit())
                                }
                            }
                            pending = batch
                            draft = emptyList()
                        }
                        val batch = pending
                        if (batch != null) {
                            val start = SystemClock.elapsedRealtime()
                            val receipts = withContext(Dispatchers.IO) { api.send(batch) }
                            val elapsed = SystemClock.elapsedRealtime() - start
                            withContext(Dispatchers.IO) {
                                synchronized(prefs) {
                                    if (prefs.getString(key, null) == batch.body) check(prefs.edit().remove(key).commit())
                                }
                            }
                            pending = null
                            val confirmed = receipts.count { it.status == "confirmed" }
                            report = "${receipts.size} Aufträge · $confirmed bestätigt · " +
                                "${receipts.size - confirmed} Konflikte · API $elapsed ms"
                        }
                        val prior = snapshot
                        if (batch != null || prior == null ||
                            withContext(Dispatchers.IO) { api.version() } != prior.version) {
                            snapshot = withContext(Dispatchers.IO) { api.snapshot() }
                        }
                        ready = true
                        status = "Synchronisiert · Version ${snapshot?.version}"
                        nextPoll = SystemClock.elapsedRealtime() + 2_000
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        ready = false
                        draft = emptyList()
                        status = when ((e as? HttpFailure)?.status) {
                            401, 403 -> {
                                snapshot = null
                                "Kein Zugriff auf die Pilotliste. Anmeldung und Pilotgruppe prüfen."
                            }
                            404 -> "Korbiva-Pilot-API auf diesem Server nicht verfügbar."
                            507 -> "Die Aufnahmegrenze der Pilotliste ist erreicht."
                            else -> "Pilotverbindung unterbrochen. Bitte erneut prüfen."
                        }
                        if (pending != null) status += " Der gespeicherte Stapel bleibt zur Wiederholung bereit."
                        // Wait for explicit retry after an error; discard old wake signals first.
                        while (wake.tryReceive().isSuccess) Unit
                        blocked = true
                    } finally {
                        controlsBusy = false
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                status = "Der lokal gespeicherte Pilotauftrag konnte nicht gelesen werden."
            } finally {
                ready = false
                controlsBusy = false
                draft = emptyList()
                snapshot = null
            }
        }
    }
    Card {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text("Beta · Nextcloud-Pilotliste", style = MaterialTheme.typography.titleMedium)
            if (session == null) {
                Text("Melde dich zuerst mit einem Konto der Pilotgruppe an.")
            } else {
                TextButton(onClick = { open = !open }) { Text(if (open) "Pilotliste schließen" else "Pilotliste öffnen") }
                if (open) {
                    Text("Acht Testartikel. Nach dem letzten Häkchen bleiben zwei Sekunden zum Rückgängigmachen.")
                    Text(status)
                    if (draft.isNotEmpty()) Text("${draft.size} Änderungen vorgemerkt")
                    if (pending != null) Text("${pending!!.operations.size} Aufträge warten auf Bestätigung")
                    report?.let { Text(it) }
                    snapshot?.items?.forEach { item ->
                        val selected = draft.firstOrNull { it.item == item.id }
                        val queued = pending?.operations?.firstOrNull { it.item == item.id }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(
                                checked = selected?.checked ?: queued?.checked ?: item.checked,
                                enabled = ready && !controlsBusy && pending == null,
                                onCheckedChange = {
                                    draft = if (selected == null) draft + PilotOperation.toggle(item) else draft - selected
                                    due = SystemClock.elapsedRealtime() + 2_000
                                    wake.trySend(Unit)
                                }
                            )
                            Text(item.name)
                        }
                    }
                    if (!ready && !controlsBusy) TextButton(onClick = { wake.trySend(Unit) }) { Text("Erneut prüfen") }
                }
            }
        }
    }
}
