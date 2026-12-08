package de.korbiva.connectionbeta

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runInterruptible
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.concurrent.atomic.AtomicBoolean

@Composable
internal fun NextcloudNativeProfile(session: SavedSession?) {
    val secret = session?.secret ?: return
    val owner = LocalLifecycleOwner.current
    val active = remember(owner, secret, session.account.uid) {
        AtomicBoolean(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))
    }
    var open by remember(secret, session.account.uid) { mutableStateOf(false) }
    var attempt by remember(secret, session.account.uid) { mutableIntStateOf(0) }
    var busy by remember(secret, session.account.uid) { mutableStateOf(false) }
    var snapshot by remember(secret, session.account.uid) { mutableStateOf<NativeOverview?>(null) }
    var status by remember(secret, session.account.uid) { mutableStateOf<String?>(null) }

    DisposableEffect(owner, active) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_START) active.set(true)
            if (event == Lifecycle.Event.ON_STOP) {
                active.set(false)
                open = false
                snapshot = null
            }
        }
        owner.lifecycle.addObserver(observer)
        onDispose {
            active.set(false)
            owner.lifecycle.removeObserver(observer)
        }
    }

    LaunchedEffect(open, attempt, secret, session.account.uid, owner) {
        if (!open) return@LaunchedEffect
        busy = true
        snapshot = null
        status = "Bestand wird abgerufen …"
        try {
            val api = NextcloudNativeApi(secret, HttpsWire(active::get))
            snapshot = runInterruptible(Dispatchers.IO) { api.overview() }
            status = null
        } catch (e: CancellationException) {
            throw e
        } catch (e: HttpFailure) {
            status = when (e.status) {
                401 -> "Die Nextcloud-Anmeldung ist ungültig."
                403 -> "Dieses Nextcloud-Konto ist für den nativen Bestand nicht freigegeben."
                404 -> "Die native Korbiva-Schnittstelle ist auf diesem Server nicht verfügbar."
                503 -> "Für den nativen Bestand liegen noch keine Daten vor."
                else -> "Der Abruf ist fehlgeschlagen (HTTP ${e.status})."
            }
        } catch (_: ProtocolFormatFailure) {
            status = "Die Nextcloud-Antwort konnte nicht gelesen werden."
        } catch (_: Exception) {
            status = "Der native Bestand konnte nicht abgerufen werden."
        } finally {
            busy = false
        }
    }

    Card {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Beta · Nativer Korbiva-Bestand", style = MaterialTheme.typography.titleMedium)
            TextButton(onClick = {
                open = !open
                if (!open) snapshot = null
            }) { Text(if (open) "Bestand schließen" else "Bestand lesen") }
            if (open) {
                status?.let { Text(it) }
                snapshot?.let { NativeOverviewContent(it) }
                TextButton(onClick = { attempt++ }, enabled = !busy) { Text("Neu laden") }
            }
        }
    }
}

@Composable
private fun NativeOverviewContent(overview: NativeOverview) {
    Text("Datenstand ${overview.version} · ${overview.storesCount} Geschäfte")
    Text("${overview.openCount} offene Posten · ${overview.closedCount} abgeschlossene Einkäufe")
    if (overview.openItems.isNotEmpty()) {
        val visible = overview.openItems.size
        val title = if (visible.toLong() < overview.openCount) "Offene Posten · $visible von ${overview.openCount}" else "Offene Posten"
        Text(title, style = MaterialTheme.typography.titleSmall)
        overview.openItems.forEach { item ->
            val quantity = item.quantity?.let { "${it.replace('.', ',')} ${item.unit}" } ?: "Menge offen"
            Text("${item.name} · $quantity · ${item.store ?: "Allgemein"}")
        }
    }
    if (overview.recentTrips.isNotEmpty()) {
        val date = remember {
            DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM).withZone(ZoneId.systemDefault())
        }
        Text("Letzte Einkäufe", style = MaterialTheme.typography.titleSmall)
        overview.recentTrips.forEach { Text("${date.format(it.finishedAt)} · ${it.store}") }
    }
}
