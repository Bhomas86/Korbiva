package de.korbiva.connectionbeta

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import de.korbiva.connectionbeta.bench.SpeedLab
import kotlinx.coroutines.*
import java.util.concurrent.atomic.AtomicBoolean

@Composable fun BetaToolsProfile(session: SavedSession?, pauseSync: () -> Unit, resumeSync: () -> Unit) {
    val context = LocalContext.current
    BetaToolsCard(session, pauseSync, resumeSync) { saved, folder, count, repeats, poll, active, progress ->
        SpeedLab(context.applicationContext, saved, folder, active, progress, checkpoint = { value ->
            context.getSharedPreferences("beta-speed-lab",Context.MODE_PRIVATE).edit().putString("report",value).commit()
        }).run(count, repeats, poll)
    }
    NextcloudPilotProfile(session)
    NextcloudNativeProfile(session)
    NextcloudNativeWriteProfile(session)
    NextcloudShoppingTestProfile(session)
}

internal typealias SpeedLabRunner = suspend (SavedSession, String, Int, Int, Int, () -> Boolean, suspend (String) -> Unit) -> String

@Composable internal fun BetaToolsCard(session: SavedSession?, pauseSync: () -> Unit, resumeSync: () -> Unit, runner: SpeedLabRunner) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val prefs = remember { context.getSharedPreferences("beta-speed-lab", Context.MODE_PRIVATE) }
    var expanded by remember { mutableStateOf(false) }
    var folder by remember { mutableStateOf(prefs.getString("folder", "") ?: "") }
    var count by remember { mutableStateOf(8) }
    var repeats by remember { mutableStateOf(1) }
    var poll by remember { mutableStateOf(1000) }
    var running by remember { mutableStateOf(false) }
    var job by remember { mutableStateOf<Job?>(null) }
    var status by remember { mutableStateOf("Noch keine Messung gestartet.") }
    var showDetails by remember { mutableStateOf(false) }
    var report by remember { mutableStateOf(prefs.getString("report", "") ?: "") }
    val active = remember { AtomicBoolean(owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) }
    var foreground by remember { mutableStateOf(active.get()) }
    LaunchedEffect(session) { if (running) job?.cancel() }
    DisposableEffect(owner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) { active.set(false); foreground = false; job?.cancel() }
            if (event == Lifecycle.Event.ON_START) { active.set(true); foreground = true }
        }
        owner.lifecycle.addObserver(observer)
        onDispose { active.set(false); job?.cancel(); owner.lifecycle.removeObserver(observer) }
    }
    Card {
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Beta · Geschwindigkeit und Konflikte", style = MaterialTheme.typography.titleMedium)
            TextButton({ if (expanded && running) job?.cancel(); expanded = !expanded }) { Text(if (expanded) "Messbereich schließen" else "Messbereich öffnen") }
            if (expanded) {
                Text("Nur für ein separat vorbereitetes Tempo-Test-Labor. Keine echten Einkaufsdaten. Während der Messung pausiert die normale Synchronisierung. Beim Verlassen der App wird der Test abgebrochen.")
                OutlinedTextField(folder, { folder = it }, label = { Text("Geteilter Tempo-Test-Ordner") }, enabled = !running, modifier = Modifier.fillMaxWidth(), singleLine = true)
                Text("Das Labor muss zuvor mit beta_speed_lab.py vorbereitet und sein eigener Worker gestartet werden. Zwei Installationen desselben Testkontos werden simuliert; dies prüft keine Zwei-Benutzer-Rechte.", style = MaterialTheme.typography.bodySmall)
                Text("Artikel je Phase")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { for (n in listOf(8, 20)) FilterChip(count == n, { count = n }, enabled = !running, label = { Text("$n") }) }
                Text("Wiederholungen (Reihenfolge der Varianten wechselt)")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { for (n in listOf(1, 3)) FilterChip(repeats == n, { repeats = n }, enabled = !running, label = { Text("$n") }) }
                Text("Worker-Pause nach jedem Testzyklus")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { for (n in listOf(3000, 1000, 500)) FilterChip(poll == n, { poll = n }, enabled = !running, label = { Text("$n ms") }) }
                Text("Verglichen werden einzeln, Stapel mit geordneten Käufen und Stapel mit absichtlich konkurrierenden Käufen. Die Zwei-Sekunden-Undo-Frist und menschliche Eingabe sind nicht Teil der Zeitmessung. Ergebnisse sind keine Messung der normalen Listenbedienung.", style = MaterialTheme.typography.bodySmall)
                Button({
                    val saved = session ?: return@Button
                    prefs.edit().putString("folder", folder.trim()).apply()
                    running = true; status = "Labor prüfen …"
                    job = scope.launch {
                        pauseSync()
                        try {
                            report = runner(saved, folder.trim(), count, repeats, poll, { active.get() }, { text ->
                                withContext(Dispatchers.Main) { status = text }
                            })
                            prefs.edit().putString("report", report).apply()
                            status = if (StrictJson.parse(report).nullText("status") == "failed") "Messung fehlgeschlagen – Bericht prüfen." else "Vergleich abgeschlossen. Vollständigkeit und Konflikte im Bericht prüfen."
                        } catch (e: CancellationException) {
                            report = prefs.getString("report",report) ?: report
                            status = "Abgebrochen. Offene Laboraufträge bleiben erhalten und werden vor dem nächsten Test geklärt."
                            throw e
                        } catch (e: Exception) {
                            status = "Messung nicht abgeschlossen: " + (if (e is HttpFailure) "HTTP ${e.status}" else e.javaClass.simpleName) + ". Labor und Worker prüfen."
                            report = "{\"schema\":1,\"status\":\"failed\",\"stage\":\"lab_connection_or_setup\"}"
                            prefs.edit().putString("report", report).apply()
                        } finally {
                            running = false
                            if (owner.lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) resumeSync()
                        }
                    }
                }, enabled = !running && foreground && session != null && folder.matches(Regex("Tempo-Test-[0-9a-f]{32}"))) { Text("Drei Varianten vergleichen") }
                if (running) {
                    LinearProgressIndicator(Modifier.fillMaxWidth())
                    OutlinedButton({ job?.cancel() }) { Text("Messung abbrechen") }
                }
                Text(status)
                if (report.isNotEmpty()) {
                    val parsed = remember(report) { runCatching { StrictJson.parse(report) }.getOrNull() }
                    val transport = runCatching { parsed?.getAsJsonObject("transport") }.getOrNull()
                    Text("Bericht: ${parsed?.nullText("app_version") ?: "unbekannte Version"} · ${transport?.nullText("started_at_utc") ?: "ohne Startzeit"}",style=MaterialTheme.typography.bodySmall)
                    if (transport != null) Text("${transport.number("lock_responses")} Sperrantworten · ${transport.number("retry_attempts_started")} Wiederholungen · ${transport.number("actual_retry_wait_ms")} ms Wartezeit")
                    Text("Im Bericht: Uploadstatus, Receipt-/Snapshot-Wartezustand und letzte HTTP-Antwort. Der laufende Serverworker kann vom Handy nicht sicher erkannt werden.",style=MaterialTheme.typography.bodySmall)
                    val reason=parsed?.nullText("reason")
                    if(reason!=null) Text("Abbruchgrund: $reason · Phase: ${parsed?.nullText("stage") ?: "unbekannt"}")
                    val failure=runCatching { parsed?.getAsJsonObject("failure") }.getOrNull()
                    if(failure!=null) Text("HTTP ${failure.number("http_status")} bei ${failure.text("resource")} · ${failure.number("attempts")} Versuche · ${failure.text("reason")}")
                    if(running) Text("Die folgenden Daten gehören zum letzten gespeicherten Bericht.",style=MaterialTheme.typography.bodySmall)
                    TextButton({showDetails=!showDetails}) { Text(if(showDetails) "Berichtsdetails ausblenden" else "Berichtsdetails anzeigen") }
                    if(showDetails) SelectionContainer { Text(report, style = MaterialTheme.typography.bodySmall) }
                    TextButton({ (context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Korbiva Beta-Messung", report)) }) { Text("Messbericht kopieren") }
                }
            }
        }
    }
}
