package de.korbiva.connectionbeta

import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import com.google.gson.JsonObject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.util.Base64

private fun decodeLogo(bytes: ByteArray): android.graphics.Bitmap? {
    if (bytes.size > StoreLogos.DETAILED_LIMIT) return null
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    if (bounds.outWidth !in 1..StoreLogos.DETAILED_EDGE || bounds.outWidth != bounds.outHeight || bounds.outMimeType != "image/png") return null
    return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
}

@Composable fun StoreBadge(row: JsonObject, model: ConnectionModel, fallback: @Composable () -> Unit) {
    val labels = appStrings()
    val ref = StoreLogos.reference(row)
    val bytes = model.logos[row.text("id")]
    val digest = ref?.text("sha256")
    // Cached verified bytes are available even when the initial connection fails.
    LaunchedEffect(row.text("id"), digest, model.online) { model.loadLogo(row.text("id")) }
    val bitmap = remember(bytes, digest) { bytes?.takeIf { ref != null && StoreLogos.verify(ref, it) }?.let(::decodeLogo) }
    if (bitmap != null) Image(bitmap.asImageBitmap(), labels.text(R.string.logo_2, row.text("name")), Modifier.size(48.dp)) else fallback()
}

@Composable fun StoreLogoDialog(row: JsonObject, model: ConnectionModel, dismiss: () -> Unit, send: (JsonObject) -> Unit) {
    val latest = model.session?.snapshot?.let { ShoppingCommands(it).rows("stores").firstOrNull { s -> s.text("id") == row.text("id") } }
    StoreLogoEditor(row.nullText("website"), StoreLogos.reference(row) != null,
        latest?.number("revision") == row.number("revision"), model.canEdit, false, { model.findLogos(it) }, dismiss) { site, image ->
        send(StoreLogos.operation(row, site, image))
    }
}

@Composable
internal fun NativeStoreBadge(store: NativeCatalogItem, model: ConnectionModel, fallback: @Composable () -> Unit) {
    val ref = store.logo
    key(store.id, ref?.sha256) {
        val online = model.online
        val bitmap by produceState<android.graphics.Bitmap?>(null, online, ref) {
            value = try {
                model.loadNativeLogo(store)?.let(::decodeLogo)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                null
            }
        }
        val picture = bitmap
        if (picture == null) {
            fallback()
        } else {
            Surface(
                modifier = Modifier.size(48.dp),
                shape = NativeBadgeShape,
                color = Color.Transparent,
                border = BorderStroke(1.dp, LocalContentColor.current.copy(alpha = 0.22f)),
            ) {
                Image(picture.asImageBitmap(), store.name, Modifier.fillMaxSize(), contentScale = ContentScale.Fit)
            }
        }
    }
}

@Composable
internal fun NativeStoreLogoDialog(store: NativeCatalogItem, model: ConnectionModel, enabled: Boolean, dismiss: () -> Unit) {
    val latest = model.nativeList?.stores?.firstOrNull { it.id == store.id }
    val detailed = model.nativeList?.supportsDetailedLogos == true
    StoreLogoEditor(store.website, store.logo != null, latest?.revision == store.revision, enabled,
        true, { model.findLogos(it, detailed) }, dismiss, detailedFiles = detailed) { site, image ->
        val website = site?.let { LogoWeb.address(it).toASCIIString() }
        val command = obj("store.logo.set", "store_id" to store.id, "expected_revision" to store.revision,
            "website" to website, "png_base64" to image?.let { Base64.getEncoder().encodeToString(it) })
        if (model.submitNativeOperation(command)) dismiss()
    }
}

@Composable
private fun StoreLogoEditor(
    initialWebsite: String?, hasLogo: Boolean, current: Boolean, enabled: Boolean, allowImageFile: Boolean,
    find: suspend (String) -> List<StoreLogos.Candidate>, dismiss: () -> Unit,
    detailedFiles: Boolean = false,
    save: (String?, ByteArray?) -> Unit,
) {
    val labels = appStrings()
    var site by remember { mutableStateOf(initialWebsite.orEmpty()) }
    var choices by remember { mutableStateOf<List<StoreLogos.Candidate>>(emptyList()) }
    var chosen by remember { mutableStateOf<Int?>(null) }
    var searchedSite by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val valid = enabled && current
    val resolver = LocalContext.current.contentResolver
    val filePicker = if (allowImageFile) rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) {
            busy = true
            error = null
            choices = emptyList()
            chosen = null
            scope.launch {
                try {
                    val png = withContext(Dispatchers.IO) {
                        val raw = resolver.openInputStream(uri)?.use { input ->
                            val output = ByteArrayOutputStream()
                            val buffer = ByteArray(8192)
                            while (true) {
                                val count = input.read(buffer)
                                if (count < 0) break
                                if (output.size() + count > IconImage.FILE_LIMIT) throw TestFailure("Bild ist zu groß.")
                                output.write(buffer, 0, count)
                            }
                            output.toByteArray()
                        }
                            ?: throw TestFailure(labels.text(R.string.bilddatei_konnte_nicht_geoffnet_werden))
                        StoreLogos.normalizeFile(raw, detailedFiles)
                    }
                    choices = listOf(StoreLogos.Candidate("datei", png))
                    searchedSite = site
                    chosen = 0
                } catch (e: CancellationException) {
                    throw e
                } catch (_: Exception) {
                    error = labels.text(R.string.quadratische_bilddatei_bis_8_mib_auswaehlen)
                } finally {
                    busy = false
                }
            }
        }
    } else null
    AlertDialog(onDismissRequest = dismiss, title = { Text(labels.text(R.string.geschaftslogo)) }, text = {
        Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(site, { site = it; choices = emptyList(); chosen = null }, label = { Text(labels.text(R.string.website_https)) }, singleLine = true, enabled = !busy)
            Text(labels.text(R.string.nur_auf_wunsch_suchen_das_gewahlte_logo_wird_fur_alle_gerate_in_n))
            TextButton({
                busy = true; error = null
                choices = emptyList(); chosen = null
                scope.launch {
                    try {
                        val searched = site
                        val result = find(searched)
                        choices = result; searchedSite = searched
                        chosen = if (result.size == 1) 0 else null
                        if (result.isEmpty()) error = labels.text(R.string.kein_geeignetes_logo_gefunden_das_kurzel_bleibt_erhalten)
                    } catch (e: CancellationException) { throw e }
                    catch (_: Exception) { error = labels.text(R.string.logo_konnte_nicht_geladen_werden_bitte_website_und_verbindung_pru) }
                    finally { busy = false }
                }
            }, enabled = valid && !busy && site.isNotBlank()) { Text(if (busy) labels.text(R.string.logo_wird_gesucht) else labels.text(R.string.logo_suchen_aktualisieren)) }
            if (filePicker != null) TextButton({ filePicker.launch(arrayOf("image/png", "image/jpeg", "image/webp")) },
                enabled = valid && !busy) { Text(labels.text(R.string.bilddatei_wahlen)) }
            choices.forEachIndexed { index, candidate ->
                TextButton({ chosen = index }) {
                    val bitmap = remember(candidate) { decodeLogo(candidate.png) }
                    if (bitmap != null) Image(bitmap.asImageBitmap(), labels.text(R.string.logovorschlag, index+1), Modifier.size(40.dp))
                    Text(labels.text(R.string.vorschlag, if (chosen == index) "✓ " else "", index+1))
                }
            }
            if (!current) Text(labels.text(R.string.das_geschaft_wurde_inzwischen_geandert_bitte_offne_das_logo_erneu))
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            if (hasLogo) TextButton({
                try { save(site.takeIf { it.isNotBlank() }, null) }
                catch (e: TestFailure) { error = labels.notice(e.safeMessage) }
            }, enabled = valid && !busy) { Text(labels.text(R.string.logo_entfernen)) }
        }
    }, confirmButton = { TextButton({
        try { save(searchedSite?.takeIf { it.isNotBlank() }, choices[chosen!!].png) }
        catch (e: TestFailure) { error = labels.notice(e.safeMessage) }
    }, enabled = valid && !busy && chosen != null && site == searchedSite) { Text(labels.text(R.string.logo_speichern)) } },
        dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
}
