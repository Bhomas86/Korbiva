package de.korbiva.connectionbeta

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

private fun decodeLogo(bytes: ByteArray): android.graphics.Bitmap? {
    if (bytes.size > StoreLogos.LIMIT) return null
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    if (bounds.outWidth !in 1..64 || bounds.outWidth != bounds.outHeight || bounds.outMimeType != "image/png") return null
    return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
}

@Composable fun StoreBadge(row: JsonObject, model: ConnectionModel, fallback: @Composable () -> Unit) {
    val ref = StoreLogos.reference(row)
    val bytes = model.logos[row.text("id")]
    val digest = ref?.text("sha256")
    // Cached verified bytes are available even when the initial connection fails.
    LaunchedEffect(row.text("id"), digest, model.online) { model.loadLogo(row.text("id")) }
    val bitmap = remember(bytes, digest) { bytes?.takeIf { ref != null && StoreLogos.verify(ref, it) }?.let(::decodeLogo) }
    if (bitmap != null) Image(bitmap.asImageBitmap(), "Logo ${row.text("name")}", Modifier.size(48.dp)) else fallback()
}

@Composable fun StoreLogoDialog(row: JsonObject, model: ConnectionModel, dismiss: () -> Unit, send: (JsonObject) -> Unit) {
    var site by remember(row.text("id")) { mutableStateOf(row.nullText("website") ?: "") }
    var choices by remember { mutableStateOf<List<StoreLogos.Candidate>>(emptyList()) }
    var chosen by remember { mutableStateOf<Int?>(null) }
    var searchedSite by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val latest = model.session?.snapshot?.let { ShoppingCommands(it).rows("stores").firstOrNull { s -> s.text("id") == row.text("id") } }
    val valid = model.canEdit && latest?.number("revision") == row.number("revision")
    AlertDialog(onDismissRequest = dismiss, title = { Text("Geschäftslogo") }, text = {
        Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(site, { site = it; choices = emptyList(); chosen = null }, label = { Text("Website (HTTPS)") }, singleLine = true, enabled = !busy)
            Text("Nur auf Wunsch suchen. Das gewählte Logo wird für alle Geräte in Nextcloud gespeichert.")
            TextButton({
                busy = true; error = null
                scope.launch {
                    try {
                        val searched = site
                        val result = model.findLogos(searched)
                        choices = result; searchedSite = searched
                        chosen = if (result.size == 1) 0 else null
                        if (result.isEmpty()) error = "Kein geeignetes Logo gefunden. Das Kürzel bleibt erhalten."
                    } catch (e: CancellationException) { throw e }
                    catch (_: Exception) { error = "Logo konnte nicht geladen werden. Bitte Website und Verbindung prüfen." }
                    finally { busy = false }
                }
            }, enabled = valid && !busy && site.isNotBlank()) { Text(if (busy) "Logo wird gesucht …" else "Logo suchen/aktualisieren") }
            choices.forEachIndexed { index, candidate ->
                TextButton({ chosen = index }) {
                    val bitmap = remember(candidate) { decodeLogo(candidate.png) }
                    if (bitmap != null) Image(bitmap.asImageBitmap(), "Logovorschlag ${index+1}", Modifier.size(40.dp))
                    Text("${if (chosen == index) "✓ " else ""}Vorschlag ${index+1}")
                }
            }
            if (!valid) Text("Der Geschäftsstand wurde geändert oder wartet auf Bestätigung. Bitte erneut öffnen.")
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            if (StoreLogos.reference(row) != null) TextButton({
                try { send(StoreLogos.operation(row, site.takeIf { it.isNotBlank() }, null)) }
                catch (e: TestFailure) { error = e.safeMessage }
            }, enabled = valid && !busy) { Text("Logo entfernen") }
        }
    }, confirmButton = { TextButton({
        try { send(StoreLogos.operation(row, searchedSite, choices[chosen!!].png)) }
        catch (e: TestFailure) { error = e.safeMessage }
    }, enabled = valid && !busy && chosen != null && site == searchedSite) { Text("Logo speichern") } },
        dismissButton = { TextButton(dismiss) { Text("Abbrechen") } })
}
