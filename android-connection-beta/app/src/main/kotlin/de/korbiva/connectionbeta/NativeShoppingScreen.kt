package de.korbiva.connectionbeta

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import java.math.BigDecimal
import java.text.Collator
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private data class MarkedPurchase(val sources: Map<String, Long>, val readyAt: Long, val amounts: Map<String, String?>? = null)
private data class PartialSelection(val product: String, val entries: List<NativeListItem>)
private data class CancelSelection(val checkout: NativeCheckout, val sources: Map<String, Long>)
private val archiveDate = DateTimeFormatter.ofPattern("dd.MM.yyyy, HH:mm", Locale.ROOT)

internal fun shoppingDate(date: Instant): String = date.atZone(ZoneId.systemDefault()).format(archiveDate)

@Composable
internal fun NativeShoppingScreen(model: ConnectionModel, list: NativeList, store: NativeCatalogItem?, frozen: List<String>, dark: Boolean, modifier: Modifier) {
    val labels = appStrings()
    val decimal = LocalDecimalSeparator.current
    val active = list.activeTrips.singleOrNull { it.storeId == store?.id }
    var tripId by rememberSaveable(store?.id) { mutableStateOf(active?.id) }
    val id = active?.id ?: tripId
    var detail by remember(id) { mutableStateOf<NativeCheckout?>(null) }
    var readError by remember(id) { mutableStateOf(false) }
    var retry by remember(id) { mutableIntStateOf(0) }
    var cartOpen by rememberSaveable(id) { mutableStateOf(false) }
    var finish by remember(id) { mutableStateOf<NativeTrip?>(null) }
    var cancel by remember(id) { mutableStateOf<CancelSelection?>(null) }
    var marked by remember(id) { mutableStateOf(emptyMap<String, MarkedPurchase>()) }
    var discarded by remember(id) { mutableStateOf(false) }
    var submitted by remember(id) { mutableStateOf(emptyMap<String, MarkedPurchase>()) }
    var partial by remember(id) { mutableStateOf<PartialSelection?>(null) }
    var alphabetical by rememberSaveable(id) { mutableStateOf(false) }
    val ranks = if (alphabetical) emptyMap() else frozen.withIndex().associate { it.value to it.index }
    val open = list.items.filter { it.storeId == null || it.storeId == store?.id }.groupBy { it.productId!! }
    val openRevisions = open.values.flatten().associate { it.id to it.revision }
    val cart = detail?.purchases.orEmpty().groupBy { it.productId }
    val collator = remember(labels.locale) { Collator.getInstance(labels.locale) }
    val products = open.entries.sortedWith(compareBy<Map.Entry<String, List<NativeListItem>>> { ranks[it.key] ?: Int.MAX_VALUE }
        .thenComparator { a, b -> collator.compare(a.value.first().name, b.value.first().name) }.thenBy { it.key })
    val stableCart = active != null && detail?.trip?.revision == active.revision && detail?.trip?.state == "active"
    val writable = model.online && !model.nativePending && active != null
    val articleColors = nativeArticleCardColors(dark, list, store?.id)

    LaunchedEffect(active?.id) { if (active != null) tripId = active.id }
    LaunchedEffect(id, active?.revision, model.online, retry) {
        if (id == null || !model.online) return@LaunchedEffect
        readError = false
        try {
            detail = model.readNativeCheckout(list.dataset, id)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            readError = true
        }
    }
    LaunchedEffect(id, active != null, model.online) {
        if ((active == null || !model.online) && marked.isNotEmpty()) {
            discarded = true
            marked = emptyMap()
        }
    }
    LaunchedEffect(model.nativePending) {
        if (!model.nativePending) submitted = emptyMap()
    }
    LaunchedEffect(marked, active, writable, cancel != null) {
        if (!writable || marked.isEmpty() || cancel != null) return@LaunchedEffect
        val next = marked.values.minOf { it.readyAt }
        // Coalesce nearby taps, allowing each one the full undo interval.
        delay((next + 150L - android.os.SystemClock.elapsedRealtime()).coerceAtLeast(0))
        val now = android.os.SystemClock.elapsedRealtime()
        val ready = marked.entries.sortedBy { it.value.readyAt }.takeWhile { it.value.readyAt <= now }.take(16)
        val first = ready.firstOrNull() ?: return@LaunchedEffect
        val amounts = first.value.amounts
        val send = if (amounts == null) ready.takeWhile { it.value.amounts == null } else listOf(first)
        val operation = if (amounts == null) nativeCheck(active, send.associate { it.key to it.value.sources })
            else nativeBuyPartial(active, first.key, first.value.sources, amounts)
        if (model.submitNativeOperation(operation)) {
            submitted = send.associate { it.key to it.value }
            marked = marked - submitted.keys
        }
    }

    LazyColumn(modifier.fillMaxWidth(), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        model.nativeNotice?.let { notice -> item { Text(labels.notice(notice), color = MaterialTheme.colorScheme.error) } }
        if (discarded) item { Text(labels.text(R.string.vorgemerkte_hakchen_wurden_nicht_ubernommen), color = MaterialTheme.colorScheme.error) }
        if (active == null) {
            item {
                val closed = detail?.trip?.takeIf { it.state == "closed" }
                Text(when {
                    closed != null -> closed.finishedBy?.let { labels.text(R.string.einkauf_von_abgeschlossen, it) } ?: labels.text(R.string.einkauf_abgeschlossen)
                    detail?.trip?.state == "cancelled" -> labels.text(R.string.einkauf_abgebrochen)
                    model.nativePending || id != null && !readError -> labels.text(R.string.einkauf_wird_geladen)
                    store == null -> labels.text(R.string.es_lauft_gerade_kein_allgemeiner_einkauf)
                    else -> labels.text(R.string.fur_dieses_geschaft_lauft_gerade_kein_einkauf)
                })
            }
        }
        if (readError) item {
            Text(labels.text(R.string.der_einkaufswagen_konnte_nicht_geladen_werden))
            TextButton({ retry++ }, enabled = model.online) { Text(labels.text(R.string.erneut_laden)) }
        }
        if (active != null) {
            item {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(labels.text(R.string.offene_artikel_2, open.size), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                    if (frozen.isNotEmpty()) TextButton({ alphabetical = !alphabetical }) {
                        Text(if (alphabetical) labels.text(R.string.alphabetisch) else labels.text(R.string.gewohnheit))
                    }
                }
            }
            items(products, key = { it.key }) { (product, entries) ->
                val staged = marked[product]
                val awaiting = submitted[product]
                val amount = labels.shoppingAmount(entries.map { it.quantity to list.units.firstOrNull { unit -> unit.id == it.unitId }?.symbol }, decimal)
                val toggle = {
                    if (staged != null) marked = marked - product
                    else if (model.online) {
                        discarded = false
                        marked = marked + (product to MarkedPurchase(entries.associate { it.id to it.revision }, android.os.SystemClock.elapsedRealtime() + 2000L))
                    }
                }
                Card(onClick = toggle, enabled = model.online && awaiting == null, modifier = Modifier.fillMaxWidth(),
                    shape = NativeListCardShape, colors = articleColors) {
                    Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(staged?.let { it.amounts == null } == true || awaiting?.let { it.amounts == null } == true,
                            null, enabled = model.online)
                        Column(Modifier.weight(1f).padding(horizontal = 10.dp)) {
                            Text(entries.first().name, style = MaterialTheme.typography.titleMedium)
                            if (staged != null) Text(if (staged.amounts == null) labels.text(R.string.ruckgangig) else labels.text(R.string.teilmenge_vorgemerkt_ruckgangig),
                                style = MaterialTheme.typography.labelMedium)
                            if (awaiting != null) Text(labels.text(R.string.warte_auf_bestatigung), style = MaterialTheme.typography.labelMedium)
                        }
                        if (amount.isNotEmpty()) Text(amount)
                        if (list.supportsPartialPurchase && entries.any { it.quantity != null }) {
                            NativePurchaseOptions(entries.first().name, writable && staged == null && awaiting == null) {
                                partial = PartialSelection(product, entries)
                            }
                        }
                    }
                }
            }
            item {
                Card(onClick = { cartOpen = !cartOpen }, modifier = Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = Color(0xFFFFEABB), contentColor = Color(0xFF493620))) {
                    Row(Modifier.fillMaxWidth().padding(16.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        CartIcon(Color(0xFF493620))
                        Text(if (detail == null) labels.text(R.string.einkaufswagen) else labels.text(R.string.einkaufswagen_2, cart.size),
                            Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                        Text(if (cartOpen) "⌃" else "⌄")
                    }
                }
            }
            if (cartOpen) items(cart.entries.toList(), key = { "cart-${it.key}" }) { (product, parts) ->
                Card(onClick = {
                    model.submitNativeOperation(obj("trip.undo", "trip_id" to active.id, "expected_revision" to active.revision,
                        "product_id" to product, "expected_sources" to nativeRevisions(open[product].orEmpty().associate { it.id to it.revision }),
                        "expected_purchases" to nativeRevisions(parts.associate { it.id to it.revision })))
                }, enabled = writable && stableCart && marked.isEmpty(), modifier = Modifier.fillMaxWidth(),
                    shape = NativeListCardShape, colors = articleColors) {
                    NativePurchaseRow(parts.first().name, labels.shoppingAmount(parts.map { it.quantity to it.unit }, decimal), labels.text(R.string.ruckgangig))
                }
            }
            item {
                Button({ finish = active }, Modifier.fillMaxWidth(), enabled = writable && stableCart && cart.isNotEmpty() && marked.isEmpty()) {
                    Text(labels.text(R.string.einkauf_abschliessen))
                }
            }
            if (list.supportsCheckoutCancel) item {
                OutlinedButton({ detail?.let { cancel = CancelSelection(it, openRevisions) } },
                    Modifier.fillMaxWidth(), enabled = writable && stableCart) {
                    Text(labels.text(R.string.einkauf_abbrechen))
                }
            }
        }
    }
    partial?.let { selected ->
        val sources = selected.entries.associate { it.id to it.revision }
        val changed = sources != open[selected.product].orEmpty().associate { it.id to it.revision }
        NativePartialPurchaseDialog(selected.entries, list.units, store?.name, writable, changed, { partial = null }) { amounts ->
            discarded = false
            marked = marked + (selected.product to MarkedPurchase(sources, android.os.SystemClock.elapsedRealtime() + 2000L, amounts))
            partial = null
        }
    }
    finish?.let { selected ->
        AlertDialog(onDismissRequest = { finish = null }, title = { Text(labels.text(R.string.einkauf_abschliessen_2)) }, text = {
            Text(labels.text(R.string.gekauft_noch_offen_n_noffene_artikel_bleiben_auf_ihren_listen, store?.name ?: labels.text(R.string.allgemeiner_einkauf), cart.size, open.size))
        }, confirmButton = {
            Button({
                val operation = obj("trip.finish", "trip_id" to selected.id, "expected_revision" to selected.revision,
                    "expected_sources" to nativeRevisions(openRevisions),
                    "expected_purchases" to nativeRevisions(detail!!.purchases.associate { it.id to it.revision }))
                if (model.submitNativeOperation(operation)) finish = null
            }, enabled = writable && stableCart && selected.revision == active?.revision) { Text(labels.text(R.string.abschliessen)) }
        }, dismissButton = { TextButton({ finish = null }) { Text(labels.text(R.string.weiter_einkaufen)) } })
    }
    cancel?.let { selected ->
        val changed = active?.revision != selected.checkout.trip.revision || openRevisions != selected.sources
        AlertDialog(onDismissRequest = { cancel = null }, title = { Text(labels.text(R.string.einkauf_abbrechen_2)) }, text = {
            Text(when {
                changed -> labels.text(R.string.der_einkauf_oder_die_liste_wurde_inzwischen_geandert_offne_den_ab)
                selected.checkout.purchases.isEmpty() -> labels.text(R.string.der_laufende_einkauf_wird_verworfen)
                else -> labels.text(R.string.alle_artikel_aus_dem_einkaufswagen_kommen_zuruck_auf_ihre_ursprun)
            })
        }, confirmButton = {
            Button({
                val operation = obj("trip.cancel", "trip_id" to selected.checkout.trip.id,
                    "expected_revision" to selected.checkout.trip.revision,
                    "expected_sources" to nativeRevisions(selected.sources),
                    "expected_purchases" to nativeRevisions(selected.checkout.purchases.associate { it.id to it.revision }))
                if (model.submitNativeOperation(operation)) {
                    marked = emptyMap()
                    discarded = false
                    cancel = null
                }
            }, enabled = writable && stableCart && !changed) { Text(labels.text(R.string.einkauf_verwerfen)) }
        }, dismissButton = { TextButton({ cancel = null }) { Text(labels.text(R.string.weiter_einkaufen)) } })
    }
}

@Composable
private fun NativePurchaseOptions(name: String, enabled: Boolean, partial: () -> Unit) {
    val labels = appStrings()
    var expanded by remember { mutableStateOf(false) }
    Box {
        IconButton({ expanded = true }, Modifier.semantics { contentDescription = labels.text(R.string.artikeloptionen_fur, name) }, enabled = enabled) {
            Text("⋮", style = MaterialTheme.typography.titleLarge)
        }
        DropdownMenu(expanded, { expanded = false }) {
            DropdownMenuItem(text = { Text(labels.text(R.string.teilmenge_gekauft)) }, onClick = {
                expanded = false
                partial()
            }, enabled = enabled)
        }
    }
}

@Composable
internal fun NativeArchiveScreen(model: ConnectionModel, list: NativeList, modifier: Modifier, open: (NativeTrip) -> Unit) {
    val labels = appStrings()
    var storeId by rememberSaveable { mutableStateOf<String?>(null) }
    var rows by remember(list.dataset, storeId) { mutableStateOf<List<NativeTrip>>(emptyList()) }
    var next by remember(list.dataset, storeId) { mutableStateOf<Long?>(null) }
    val sharedGeneration = list.learningGeneration?.substringAfter(':')
    var cursor by remember(list.dataset, storeId, sharedGeneration) { mutableLongStateOf(0L) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    LaunchedEffect(list.dataset, storeId, sharedGeneration, cursor, reload, model.online) {
        if (!model.online) return@LaunchedEffect
        loading = true
        error = false
        try {
            val result = model.readNativeArchive(list.dataset, cursor, storeId)
            rows = if (cursor == 0L) result.trips else (rows + result.trips).distinctBy { it.id }
            next = result.next
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            error = true
        } finally {
            loading = false
        }
    }
    LazyColumn(modifier.fillMaxWidth(), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            val general = if (list.supportsGeneralCheckout) listOf(GENERAL_ARCHIVE_FILTER to labels.text(R.string.allgemeine_einkaufe)) else emptyList()
            Choice(labels.text(R.string.filter), storeId, listOf(null to labels.text(R.string.alle_einkaufe)) + general + list.stores.map { it.id to it.name }) { storeId = it }
        }
        if (rows.isEmpty()) item {
            Text(when {
                error -> labels.text(R.string.der_verlauf_konnte_nicht_geladen_werden)
                !model.online -> labels.text(R.string.verlauf_offline_nicht_verfugbar)
                loading -> labels.text(R.string.verlauf_wird_geladen)
                else -> labels.text(R.string.keine_abgeschlossenen_einkaufe_in_dieser_auswahl)
            })
        }
        items(rows, key = { it.id }) { trip ->
            Card(onClick = { open(trip) }, modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    list.stores.firstOrNull { it.id == trip.storeId }?.let { NativeStoreRowBadge(it, model, MaterialTheme.colorScheme.primaryContainer) }
                    Column(Modifier.weight(1f)) {
                        Text(labels.tripName(trip), style = MaterialTheme.typography.titleMedium)
                        Text(trip.finished?.let(::shoppingDate).orEmpty())
                        Text(if (trip.productCount == 1) labels.text(R.string.count_1_artikel) else labels.text(R.string.artikel_2, trip.productCount))
                    }
                    Text("›", style = MaterialTheme.typography.titleLarge)
                }
            }
        }
        if (error) item { TextButton({ reload++ }, enabled = model.online) { Text(labels.text(R.string.erneut_laden)) } }
        next?.let { available -> item { TextButton({ cursor = available }, enabled = model.online && !loading) { Text(labels.text(R.string.weitere_einkaufe_laden)) } } }
    }
}

@Composable
internal fun NativeArchiveDetail(model: ConnectionModel, list: NativeList, id: String, dark: Boolean, modifier: Modifier, restored: () -> Unit) {
    val labels = appStrings()
    val decimal = LocalDecimalSeparator.current
    var detail by remember(id) { mutableStateOf<NativeCheckout?>(null) }
    var requested by rememberSaveable(id) { mutableStateOf(false) }
    var confirm by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf(false) }
    var reload by remember { mutableIntStateOf(0) }
    LaunchedEffect(id, list.learningGeneration?.substringAfter(':'), model.online, reload) {
        if (!model.online) return@LaunchedEffect
        error = false
        try {
            detail = model.readNativeCheckout(list.dataset, id)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            error = true
        }
    }
    val active = list.activeTrips.any { it.id == id }
    LaunchedEffect(requested, active, model.nativePending) {
        if (requested && active) restored()
        else if (requested && !model.nativePending) requested = false
    }
    LazyColumn(modifier.fillMaxWidth(), contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        model.nativeNotice?.let { notice -> item { Text(labels.notice(notice), color = MaterialTheme.colorScheme.error) } }
        if (active) item {
            Text(labels.text(R.string.dieser_einkauf_wurde_wiederhergestellt))
            Button(restored) { Text(labels.text(R.string.einkauf_fortsetzen)) }
        } else {
            item { Text(detail?.trip?.finished?.let(::shoppingDate).orEmpty()) }
            if (detail == null) item { Text(if (!model.online) labels.text(R.string.details_offline_nicht_verfugbar) else if (error) labels.text(R.string.details_konnten_nicht_geladen_werden) else labels.text(R.string.details_werden_geladen)) }
            val purchases = detail?.purchases.orEmpty().groupBy { it.productId }
            items(purchases.entries.toList(), key = { it.key }) { (_, parts) ->
                Card(Modifier.fillMaxWidth(), shape = NativeListCardShape,
                    colors = nativeArticleCardColors(dark, list, detail?.trip?.storeId)) {
                    NativePurchaseRow(parts.first().name, labels.shoppingAmount(parts.map { it.quantity to it.unit }, decimal))
                }
            }
            if (error) item { TextButton({ reload++ }, enabled = model.online) { Text(labels.text(R.string.erneut_laden)) } }
            if (detail?.trip?.state == "closed") item {
                OutlinedButton({ confirm = true }, enabled = model.online && !model.nativePending) { Text(labels.text(R.string.einkauf_wiederherstellen)) }
            }
        }
    }
    if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text(labels.text(R.string.einkauf_wiederherstellen_2)) },
        text = { Text(labels.text(R.string.die_gekauften_artikel_bleiben_im_gemeinsamen_einkaufswagen)) },
        confirmButton = { Button({
            requested = model.submitNativeOperation(obj("trip.restore", "trip_id" to id, "expected_revision" to detail?.trip?.revision))
            confirm = false
        }, enabled = model.online && !model.nativePending && !active) { Text(labels.text(R.string.wiederherstellen)) } },
        dismissButton = { TextButton({ confirm = false }) { Text(labels.text(R.string.abbrechen)) } })
}

@Composable
private fun NativePurchaseRow(name: String, amount: String, action: String? = null) {
    Row(Modifier.fillMaxWidth().padding(14.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Column(Modifier.weight(1f)) {
            Text(name, style = MaterialTheme.typography.titleMedium)
            if (action != null) Text(action, style = MaterialTheme.typography.labelMedium)
        }
        if (amount.isNotEmpty()) Text(amount)
    }
}

internal fun AppStrings.shoppingAmount(parts: List<Pair<String?, String?>>, decimal: DecimalSeparator): String =
    nativeShoppingAmount(parts, decimal, text(R.string.ohne_menge))

internal fun AppStrings.tripName(trip: NativeTrip): String =
    if (trip.storeId == null) text(R.string.allgemeiner_einkauf) else trip.store

internal fun nativeShoppingAmount(
    parts: List<Pair<String?, String?>>,
    decimal: DecimalSeparator = DecimalSeparator.COMMA,
    withoutQuantity: String = "ohne Menge",
): String {
    val sums = linkedMapOf<String?, BigDecimal>()
    val sourceUnits = mutableMapOf<String?, MutableSet<String?>>()
    parts.forEach { (quantity, symbol) ->
        val amount = quantity?.toBigDecimal() ?: return@forEach
        val base = nativeShoppingBaseUnit(symbol)
        val standardized = amount.movePointRight(nativeShoppingUnitScale(symbol))
        sums[base] = (sums[base] ?: BigDecimal.ZERO) + standardized
        sourceUnits.getOrPut(base) { mutableSetOf() }.add(symbol)
    }
    val formatted = sums.map { (unit, quantity) ->
        val original = sourceUnits.getValue(unit).singleOrNull()
        val larger = when (unit) {
            "g" -> "kg".takeIf { original == "kg" || original == null && quantity >= BigDecimal(1000) }
            "ml" -> "l".takeIf { original == "l" || original == null && quantity >= BigDecimal(1000) }
            else -> null
        }
        val formatted = decimal.format((if (larger == null) quantity else quantity.movePointLeft(3)).stripTrailingZeros().toPlainString())
        listOfNotNull(formatted, larger ?: unit).joinToString(" ")
    }
    return (if (formatted.isNotEmpty() && parts.any { it.first == null }) formatted + withoutQuantity else formatted).joinToString(" + ")
}
