package de.korbiva.connectionbeta

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.ui.Alignment
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.font.FontWeight
import kotlinx.coroutines.delay
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.ui.input.pointer.pointerInput
import java.time.Instant
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

private data class NativeCatalogEdit(val item: NativeCatalogItem, val isStore: Boolean)

@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun NativeListScreen(model: ConnectionModel, dark: Boolean, profile: () -> Unit) {
    val labels = appStrings()
    val decimal = LocalDecimalSeparator.current
    var page by rememberSaveable { mutableStateOf("lists") }
    var storeId by rememberSaveable { mutableStateOf<String?>(null) }
    var shoppingStore by rememberSaveable { mutableStateOf<String?>(null) }
    var shoppingBack by rememberSaveable { mutableStateOf("shops") }
    var name by rememberSaveable { mutableStateOf("") }
    var quantity by rememberSaveable { mutableStateOf("") }
    var unitId by rememberSaveable { mutableStateOf<String?>(null) }
    var unitOverride by rememberSaveable { mutableStateOf(false) }
    var create by rememberSaveable { mutableStateOf<String?>(null) }
    var editing by remember { mutableStateOf<NativeListItem?>(null) }
    var showSuggestions by rememberSaveable(storeId) { mutableStateOf(true) }
    var planningSession by rememberSaveable { mutableStateOf(freshId()) }
    var chosen by rememberSaveable(planningSession) { mutableStateOf(arrayListOf<String>()) }
    var shownProposals by remember(planningSession) { mutableStateOf<List<String>>(emptyList()) }
    var archiveTrip by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    var logoStore by remember { mutableStateOf<NativeCatalogItem?>(null) }
    val focus = LocalFocusManager.current
    val keyboard = LocalSoftwareKeyboardController.current
    val addTarget = remember { BringIntoViewRequester() }
    var amountFocused by remember { mutableStateOf(false) }
    val keyboardHeight = WindowInsets.ime.getBottom(LocalDensity.current)
    LaunchedEffect(page, keyboardHeight, amountFocused) {
        if (page == "entry" && amountFocused) {
            delay(350)
            addTarget.bringIntoView()
        }
    }
    val mint = if (dark) Color(0xFF254839) else Color(0xFFD9F4E4)
    val enabled = model.online && !model.nativePending
    val list = model.nativeList
    var removing by remember(list?.dataset) { mutableStateOf<NativeListItem?>(null) }
    var catalogEdit by remember(list?.dataset) { mutableStateOf<NativeCatalogEdit?>(null) }
    var frozenOrders by rememberSaveable(list?.dataset) { mutableStateOf(arrayListOf<String>()) }
    val checkoutAvailable = list?.learningGeneration != null
    val prepare: (String?) -> Unit = { store ->
        if (store != storeId) { name = ""; quantity = ""; unitId = null; unitOverride = false }
        storeId = store
        planningSession = freshId()
        page = "entry"
    }
    val shop: (String?) -> Unit = { store ->
        if (list?.activeTrips?.any { it.storeId == store } == true ||
            model.submitNativeOperation(obj("trip.start", "store_id" to store))) {
            shoppingStore = store
            shoppingBack = page
            page = "shop"
        }
    }
    val parsed = runCatching { quantityInput(quantity) }
    val trimmedName = name.trim()
    val product = list?.products?.firstOrNull { it.name == trimmedName }
    val selectedUnit = if (unitOverride) unitId else product?.defaultUnitId
    val canAdd = enabled && NextcloudListApi.validName(trimmedName) && parsed.isSuccess
    val add = {
        val amount = parsed.getOrNull()
        if (canAdd && model.submitNativeOperation(obj("entry.add", "name" to trimmedName, "store_id" to storeId,
                "quantity" to amount, "unit_id" to selectedUnit.takeIf { amount != null || unitOverride }, "planning_session_id" to planningSession,
                "product_id" to product?.id?.takeIf { list?.supportsCatalogEditing == true }))) {
            product?.id?.let { if (it !in chosen) chosen = ArrayList(chosen + it) }
            name = ""; quantity = ""; unitId = null; unitOverride = false
            focus.clearFocus()
            keyboard?.hide()
        }
    }
    val done = {
        focus.clearFocus()
        keyboard?.hide()
        add()
    }
    val back = {
        if (editing != null) editing = null
        else if (page == "lists") profile()
        else page = when (page) {
            "archive-detail" -> "archive"
            "general-shops" -> "entry"
            "shop" -> shoppingBack
            else -> "lists"
        }
    }

    BackHandler(onBack = back)
    Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
        val selectedStoreId = when (page) { "entry" -> storeId; "shop" -> shoppingStore; else -> null }
        val selectedStore = list?.stores?.firstOrNull { it.id == selectedStoreId }
        val title = when (page) {
            "entry" -> selectedStore?.name ?: labels.text(R.string.allgemeine_liste)
            "catalog" -> labels.text(R.string.verwalten)
            "shops", "general-shops" -> labels.text(R.string.einkaufen)
            "shop" -> selectedStore?.name ?: labels.text(R.string.allgemeiner_einkauf)
            "archive" -> labels.text(R.string.verlauf)
            "archive-detail" -> when {
                archiveTrip.size != 3 -> labels.text(R.string.einkaufsdetails)
                archiveTrip[2].isEmpty() -> labels.text(R.string.allgemeiner_einkauf)
                else -> archiveTrip[1]
            }
            else -> "Korbiva"
        }
        val status = when {
            !model.online -> if (list != null) labels.text(R.string.offline_nur_ansehen) else labels.notice(model.message)
            model.nativePending -> labels.text(R.string.warte_auf_bestatigung)
            else -> labels.text(R.string.synchronisiert)
        }
        if (page == "lists") {
            val statusTint = when {
                !model.online -> Color(0xFFB6C7C4)
                model.nativePending -> Color(0xFFFFCC71)
                else -> Color(0xFFA8EE58)
            }
            NativeHomeHeader(status, statusTint, model.session?.account?.displayName.orEmpty().trim().take(1).uppercase(), profile)
        } else {
            NativePageHeader(
                title = title,
                subtitle = when (page) {
                    "entry" -> labels.text(R.string.vorbereiten)
                    "shop" -> labels.text(R.string.einkaufen)
                    "archive-detail" -> labels.text(R.string.einkaufsdetails)
                    else -> null
                },
                status = status.takeUnless { page == "catalog" && model.online && !model.nativePending },
                back = back,
                badge = selectedStore?.let { store ->
                    { NativeStoreBadge(store, model) {
                        Text(title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    } }
                },
            )
        }
        val prepareEntries = if (page == "entry") list?.items.orEmpty().filter { it.storeId == storeId } else emptyList()
        if (page == "entry" && list != null) {
            val eligibleIds = list.products.filterNot { product ->
                product.id in chosen || product.name == name || prepareEntries.any { it.productId == product.id || it.name == product.name }
            }.map { it.id }.toSet()
            val ranking = model.nativeRanking(list)
            LaunchedEffect(eligibleIds, ranking.plans, storeId) {
                val kept = shownProposals.filter { it in eligibleIds }
                if (kept.size >= 6) return@LaunchedEffect
                val products = list.products.filter { it.id in eligibleIds && it.id !in kept }.map {
                    obj("product", "id" to it.id, "name" to it.name)
                }
                shownProposals = kept + ranking.suggestions(products, model.session?.account?.uid.orEmpty(), storeId,
                    emptySet(), chosen, Instant.now()).take(6 - kept.size).map { it.text("id") }
            }
        }
        val content = Modifier.weight(1f)
        if (list != null && page == "shop" && checkoutAvailable &&
            (selectedStore != null || shoppingStore == null && list.supportsGeneralCheckout)) {
            val trip = list.activeTrips.firstOrNull { it.storeId == selectedStore?.id }
            val stored = frozenOrders.firstOrNull { it.substringBefore(':') == trip?.id }
            val order = remember(trip?.id) {
                stored?.substringAfter(':')?.split(',')?.filter(String::isNotEmpty)
                    ?: selectedStore?.let { model.nativeRanking(list).purchaseOrder(it.id) }.orEmpty()
            }
            LaunchedEffect(trip?.id) {
                if (trip != null && stored == null) {
                    frozenOrders = ArrayList(frozenOrders.takeLast(9) + (trip.id + ":" + order.joinToString(",")))
                }
            }
            NativeShoppingScreen(model, list, selectedStore, order, dark, content)
        } else if (list != null && page == "archive" && checkoutAvailable) {
            NativeArchiveScreen(model, list, content) { trip ->
                archiveTrip = arrayListOf(trip.id, trip.store, trip.storeId.orEmpty())
                page = "archive-detail"
            }
        } else if (list != null && page == "archive-detail" && archiveTrip.size == 3 && checkoutAvailable) {
            NativeArchiveDetail(model, list, archiveTrip[0], dark, content) {
                shoppingStore = archiveTrip[2].takeIf(String::isNotEmpty)
                shoppingBack = "archive"
                page = "shop"
            }
        } else LazyColumn(
            content.fillMaxWidth(),
            contentPadding = PaddingValues(if (page == "lists") 14.dp else 20.dp),
            verticalArrangement = Arrangement.spacedBy(if (page == "lists") 8.dp else 12.dp)
        ) {
            if (!model.online) {
                item { TextButton({ model.refresh() }, enabled = !model.busy) { Text(labels.text(R.string.verbindung_erneut_prufen)) } }
            }
            if (!model.online && list == null) item { Text(model.message) }
            model.nativeNotice?.let { notice -> item { Text(labels.notice(notice), color = MaterialTheme.colorScheme.error) } }
            if (list != null) {
                when (page) {
                    "lists" -> {
                        val counts = list.items.groupingBy { it.storeId }.eachCount()
                        itemsIndexed(list.activeTrips, key = { _, trip -> "active-${trip.id}" }) { index, trip ->
                            if (index == 0) {
                                HomeSection(labels.text(if (list.activeTrips.size == 1) R.string.aktueller_einkauf else R.string.laufende_einkaufe))
                            }
                            HomeActiveShopping(labels.tripName(trip)) { shop(trip.storeId) }
                        }
                        item {
                            HomeSection(labels.text(R.string.allgemein))
                            HomeGeneralList(labels.text(R.string.allgemeine_liste), labels.openItemCount(counts[null] ?: 0), dark) {
                                prepare(null)
                            }
                        }
                        item { HomeSection(labels.text(R.string.deine_geschafte)) }
                        itemsIndexed(list.stores, key = { _, store -> store.id }) { index, store ->
                            val colors = homeStoreColors(dark, index)
                            HomeStoreRow(
                                name = store.name, count = labels.openItemCount(counts[store.id] ?: 0), colors = colors,
                                cartEnabled = list.canShop(store.id, enabled),
                                cartDescription = labels.text(R.string.bei_einkaufen, store.name).takeIf { checkoutAvailable },
                                badge = { NativeStoreRowBadge(store, model, colors.badge) },
                                openList = { prepare(store.id) }, startShopping = { shop(store.id) },
                            )
                        }
                        item {
                            HomeAddStore(labels.text(R.string.geschaft_hinzufugen_2), enabled, dark) { create = "store.create" }
                            TextButton({ page = "catalog" }) { Text(labels.text(R.string.verwalten)) }
                        }
                    }
                    "shops", "general-shops" -> {
                        if (page == "shops" && list.supportsGeneralCheckout) item {
                            NativeGeneralShoppingButton(list, enabled) { shop(null) }
                        }
                        if (page == "general-shops") item { NativeSectionTitle(labels.text(R.string.geschaft_auswahlen)) }
                        if (list.stores.isEmpty()) item {
                            if (!list.supportsGeneralCheckout) Text(labels.text(R.string.lege_ein_geschaft_an_um_einen_einkauf_zu_starten))
                            TextButton({ create = "store.create" }, enabled = enabled) { Text(labels.text(R.string.geschaft_hinzufugen_2)) }
                        }
                        items(list.stores, key = { it.id }) { store ->
                            val running = list.activeTrips.firstOrNull { it.storeId == store.id }
                            if (running != null) NativeActiveTrip(running) { shop(store.id) }
                            else Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                NativeStoreRowBadge(store, model, mint)
                                Text(store.name, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                                NativeCartButton(store.name, list.canShop(store.id, enabled)) { shop(store.id) }
                            }
                        }
                    }
                    "catalog" -> {
                        item { NativeCatalogHeader(labels.text(R.string.geschafte_2), labels.text(R.string.geschaft_hinzufugen_2), enabled) { create = "store.create" } }
                        items(list.stores, key = { "store-${it.id}" }) { store ->
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                NativeStoreRowBadge(store, model, mint)
                                Text(store.name, Modifier.weight(1f).padding(horizontal = 12.dp))
                                if (list.supportsCatalogEditing) {
                                    NativeCatalogEditButton(store, enabled) { catalogEdit = NativeCatalogEdit(store, isStore = true) }
                                }
                                TextButton({ logoStore = store }, enabled = enabled) { Text(labels.text(R.string.logo)) }
                            }
                        }
                        item { NativeCatalogHeader(labels.text(R.string.artikel), labels.text(R.string.artikel_anlegen), enabled) { create = "product.create" } }
                        items(list.products, key = { "product-${it.id}" }) { product ->
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text(product.name)
                                    list.units.firstOrNull { it.id == product.defaultUnitId }?.let {
                                        Text(it.name, style = MaterialTheme.typography.bodySmall)
                                    }
                                }
                                if (list.supportsCatalogEditing) {
                                    NativeCatalogEditButton(product, enabled) { catalogEdit = NativeCatalogEdit(product, isStore = false) }
                                }
                            }
                        }
                        item { NativeCatalogHeader(labels.text(R.string.einheiten), labels.text(R.string.einheit_anlegen), enabled) { create = "unit.create" } }
                        items(list.units, key = { "unit-${it.id}" }) { Text("${it.name} (${it.symbol})") }
                    }
                    "entry" -> {
                        val entries = prepareEntries
                        if (checkoutAvailable && selectedStore == null && list.supportsGeneralCheckout) item {
                            val leavePreparation = {
                                focus.clearFocus()
                                keyboard?.hide()
                                editing = null
                            }
                            NativeGeneralShoppingButton(list, enabled) {
                                leavePreparation()
                                shop(null)
                            }
                            OutlinedButton({
                                leavePreparation()
                                page = "general-shops"
                            }, Modifier.fillMaxWidth(), enabled = enabled || list.activeTrips.any { it.storeId != null }) {
                                Text(labels.text(R.string.geschaft_auswahlen))
                            }
                        } else if (checkoutAvailable) item {
                            val running = selectedStore != null && list.activeTrips.any { it.storeId == selectedStore.id }
                            val canOpen = if (selectedStore == null) enabled || list.activeTrips.isNotEmpty()
                                else list.canShop(selectedStore.id, enabled)
                            FilledTonalButton({
                                focus.clearFocus()
                                keyboard?.hide()
                                editing = null
                                if (selectedStore == null) page = "general-shops" else shop(selectedStore.id)
                            }, Modifier.fillMaxWidth(), enabled = canOpen) {
                                CartIcon(MaterialTheme.colorScheme.onSecondaryContainer)
                                Spacer(Modifier.width(10.dp))
                                Text(if (running) labels.text(R.string.einkauf_fortsetzen) else labels.text(R.string.einkauf_starten))
                            }
                        }
                        item {
                            NativeSectionTitle(labels.text(R.string.artikel_hinzufugen))
                            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text(labels.text(R.string.artikel)) },
                                singleLine = true, enabled = model.online && !model.nativePending,
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions(onDone = { done() }))
                            val suggestions = remember(list.products, name) {
                                if (name.length <= 120) searchProductsByName(list.products, name) { it.name }
                                    .filterNot { it.name == name }.take(4)
                                else emptyList()
                            }
                            suggestions.forEach { product -> TextButton({ name = product.name }) { Text(product.name) } }
                            NativeQuantityField(quantity, { quantity = it }, selectedUnit, { unitId = it; unitOverride = true }, list.units, done,
                                Modifier.onFocusChanged { amountFocused = it.isFocused })
                            Button(add, Modifier.fillMaxWidth().bringIntoViewRequester(addTarget), enabled = canAdd) { Text(labels.text(R.string.hinzufugen)) }
                        }
                        val proposals = shownProposals.mapNotNull { id -> list.products.firstOrNull { it.id == id } }
                        if (proposals.isNotEmpty()) item {
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Text(labels.text(R.string.vorschlage), Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                                TextButton({ showSuggestions = !showSuggestions }) {
                                    Text(if (showSuggestions) labels.text(R.string.ausblenden) else labels.text(R.string.einblenden))
                                }
                            }
                            if (showSuggestions) Card(
                                modifier = Modifier.pointerInput(planningSession) {
                                    var distance = 0f
                                    detectHorizontalDragGestures(onDragStart = { distance = 0f }, onDragEnd = {
                                        if (distance < -56.dp.toPx()) showSuggestions = false
                                    }) { change, amount -> change.consume(); distance += amount }
                                },
                                colors = CardDefaults.cardColors(containerColor = mint)
                            ) {
                                Column(Modifier.fillMaxWidth().padding(8.dp)) {
                                    proposals.chunked(2).forEach { row ->
                                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                            row.forEach { product ->
                                                TextButton({
                                                    name = product.name
                                                    chosen = ArrayList(chosen + product.id)
                                                }, Modifier.weight(1f), enabled = model.online) {
                                                    Text(product.name, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                                }
                                            }
                                            if (row.size == 1) Spacer(Modifier.weight(1f))
                                        }
                                    }
                                }
                            }
                        }
                        item { NativeSectionTitle(labels.text(R.string.offene_artikel)) }
                        if (entries.isEmpty()) item { Text(labels.text(R.string.die_liste_ist_leer)) }
                        items(entries, key = { it.id }) { entry ->
                            val symbol = list.units.firstOrNull { it.id == entry.unitId }?.symbol
                            val amount = listOfNotNull(entry.quantity?.let(decimal::format), symbol).joinToString(" ")
                            Card(Modifier.fillMaxWidth(), shape = NativeListCardShape,
                                colors = nativeArticleCardColors(dark, list, storeId)) {
                                Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
                                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                        Text(entry.name, Modifier.weight(1f).padding(vertical = 14.dp))
                                        TextButton({ editing = if (editing?.id == entry.id) null else entry },
                                            enabled = enabled,
                                            colors = ButtonDefaults.textButtonColors(contentColor = LocalContentColor.current)) {
                                            Text(amount.ifBlank { labels.text(R.string.menge) })
                                        }
                                        if (list.supportsEntryRemoval) {
                                            IconButton({ removing = entry }, enabled = enabled) {
                                                Icon(painterResource(R.drawable.list_remove),
                                                    labels.text(R.string.artikel_aus_liste_entfernen, entry.name))
                                            }
                                        }
                                    }
                                    editing?.takeIf { it.id == entry.id }?.let { selected ->
                                        NativeQuantityEditor(selected, list.units, enabled, { editing = null }) { amount, unit ->
                                            val saved = model.submitNativeOperation(obj("entry.quantity.set",
                                                "entry_id" to selected.id, "expected_revision" to selected.revision,
                                                "quantity" to amount, "unit_id" to unit))
                                            if (saved) {
                                                editing = null
                                                focus.clearFocus()
                                                keyboard?.hide()
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
        if (checkoutAvailable && page in listOf("lists", "shops", "archive")) {
            HomeNavigation(page, dark) { page = it }
        }
    }
    removing?.let { selected ->
        val changed = list?.items?.firstOrNull { it.id == selected.id }?.revision != selected.revision
        AlertDialog(
            onDismissRequest = { removing = null },
            title = { Text(labels.text(R.string.artikel_entfernen_frage)) },
            text = {
                if (changed) Text(labels.text(R.string.dieser_posten_wurde_inzwischen_geandert_bitte_schliessen_und_den))
                else Text(labels.text(R.string.artikel_wird_aus_liste_entfernt, selected.name))
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (model.submitNativeOperation(obj("entry.remove", "entry_id" to selected.id,
                                "expected_revision" to selected.revision))) {
                            if (editing?.id == selected.id) editing = null
                            removing = null
                        }
                    },
                    enabled = enabled && !changed && list?.supportsEntryRemoval == true,
                ) { Text(labels.text(R.string.entfernen)) }
            },
            dismissButton = { TextButton({ removing = null }) { Text(labels.text(R.string.abbrechen)) } },
        )
    }
    logoStore?.let { store -> NativeStoreLogoDialog(store, model, enabled) { logoStore = null } }
    catalogEdit?.let { edit ->
        if (list != null) {
            NativeCatalogEditDialog(edit, list, enabled && list.supportsCatalogEditing, { catalogEdit = null }) { input, unit ->
                val operation = if (edit.isStore) {
                    obj("store.rename", "store_id" to edit.item.id, "expected_revision" to edit.item.revision, "name" to input)
                } else {
                    obj("product.update", "product_id" to edit.item.id, "expected_revision" to edit.item.revision,
                        "name" to input, "default_unit_id" to unit)
                }
                if (model.submitNativeOperation(operation)) catalogEdit = null
            }
        }
    }
    create?.let { type ->
        val units = list?.takeIf { type == "product.create" && it.supportsProductCreationUnit }?.units
        NativeCreateDialog(type, units, enabled, { create = null }) { input, symbol, defaultUnit ->
            if (model.submitNativeOperation(obj(type, "name" to input, "symbol" to symbol,
                    "default_unit_id" to defaultUnit))) create = null
        }
    }

}

private fun NativeList.canShop(store: String?, enabled: Boolean) = activeTrips.any { it.storeId == store } ||
    enabled && items.any { it.storeId == null || it.storeId == store }

@Composable
private fun NativeGeneralShoppingButton(list: NativeList, enabled: Boolean, open: () -> Unit) {
    val labels = appStrings()
    val running = list.activeTrips.any { it.storeId == null }
    FilledTonalButton(open, Modifier.fillMaxWidth(), enabled = list.canShop(null, enabled)) {
        CartIcon(MaterialTheme.colorScheme.onSecondaryContainer)
        Spacer(Modifier.width(10.dp))
        Text(if (running) labels.text(R.string.allgemeinen_einkauf_fortsetzen) else labels.text(R.string.allgemeinen_einkauf_starten))
    }
}

@Composable
private fun NativeCartButton(store: String, enabled: Boolean, open: () -> Unit) {
    val labels = appStrings()
    FilledIconButton(open, modifier = Modifier.size(48.dp).semantics { contentDescription = labels.text(R.string.bei_einkaufen, store) }, enabled = enabled) {
        CartIcon(if (enabled) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
private fun NativeActiveTrip(trip: NativeTrip, open: () -> Unit) {
    val labels = appStrings()
    val ink = Color(0xFF493620)
    Card(onClick = open, modifier = Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color(0xFFFFEABB), contentColor = ink)) {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            CartIcon(ink)
            Column {
                Text(labels.tripName(trip), style = MaterialTheme.typography.titleMedium)
                Text(labels.text(R.string.einkauf_lauft_fortsetzen))
            }
        }
    }
}

@Composable
internal fun NativeStoreRowBadge(store: NativeCatalogItem, model: ConnectionModel, tint: Color) {
    NativeStoreBadge(store, model) {
        NativeTextBadge(store.name.take(if (store.name.length == 2) 2 else 1), tint)
    }
}

private fun AppStrings.openItemCount(count: Int) =
    if (count == 1) text(R.string.count_1_artikel_offen) else text(R.string.artikel_offen, count)

@Composable
private fun NativeCatalogHeader(name: String, action: String, enabled: Boolean, create: () -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(name, Modifier.weight(1f).padding(top = 12.dp), style = MaterialTheme.typography.titleMedium)
        TextButton(create, enabled = enabled) { Text(action) }
    }
}

@Composable
private fun NativeQuantityField(
    text: String, onText: (String) -> Unit, unitId: String?, onUnit: (String?) -> Unit,
    units: List<NativeCatalogItem>, done: () -> Unit, amountModifier: Modifier = Modifier
) {
    val labels = appStrings()
    OutlinedTextField(text, onText, amountModifier.fillMaxWidth(), label = { Text(labels.text(R.string.menge_optional)) },
        isError = runCatching { quantityInput(text) }.isFailure, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { done() }))
    Choice(labels.text(R.string.einheit), unitId, listOf(null to labels.text(R.string.ohne_einheit)) + units.map { it.id to (it.symbol ?: it.name) }, onUnit)
}

@Composable
private fun NativeCatalogEditButton(item: NativeCatalogItem, enabled: Boolean, edit: () -> Unit) {
    val labels = appStrings()
    IconButton(edit, enabled = enabled) {
        Icon(painterResource(R.drawable.catalog_edit), labels.text(R.string.eintrag_bearbeiten, item.name))
    }
}

@Composable
private fun NativeCatalogEditDialog(
    edit: NativeCatalogEdit, list: NativeList, enabled: Boolean, dismiss: () -> Unit, save: (String, String?) -> Unit,
) {
    val labels = appStrings()
    val item = edit.item
    var name by rememberSaveable(item.id) { mutableStateOf(item.name) }
    var unit by rememberSaveable(item.id) { mutableStateOf(item.defaultUnitId) }
    val current = (if (edit.isStore) list.stores else list.products).firstOrNull { it.id == item.id }
    val stale = current?.revision != item.revision
    val changed = name.trim() != item.name || unit != item.defaultUnitId
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(labels.text(if (edit.isStore) R.string.namen_andern else R.string.artikel_bearbeiten)) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(name, { name = it }, label = { Text(labels.text(R.string.name)) }, singleLine = true)
                if (!edit.isStore) {
                    NativeDefaultUnitChoice(unit, list.units) { unit = it }
                }
                if (stale) Text(labels.text(R.string.dieser_posten_wurde_inzwischen_geandert_bitte_schliessen_und_den))
            }
        },
        confirmButton = {
            TextButton({ save(name.trim(), unit) }, enabled = enabled && !stale && changed && NextcloudListApi.validName(name.trim())) {
                Text(labels.text(R.string.speichern))
            }
        },
        dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } },
    )
}

@Composable
private fun NativeDefaultUnitChoice(unit: String?, units: List<NativeCatalogItem>, choose: (String?) -> Unit) {
    val labels = appStrings()
    Choice(labels.text(R.string.standardeinheit), unit,
        listOf(null to labels.text(R.string.ohne_einheit)) + units.map { it.id to it.name }, choose)
}

@Composable
private fun NativeCreateDialog(
    type: String, defaultUnits: List<NativeCatalogItem>?, enabled: Boolean,
    dismiss: () -> Unit, save: (String, String?, String?) -> Unit,
) {
    val labels = appStrings()
    var name by rememberSaveable(type) { mutableStateOf("") }
    var symbol by rememberSaveable(type) { mutableStateOf("") }
    var defaultUnit by rememberSaveable(type) { mutableStateOf<String?>(null) }
    val unit = type == "unit.create"
    val valid = NextcloudListApi.validName(name.trim()) &&
        (!unit || NextcloudListApi.validName(symbol.trim()) && symbol.trim().codePointCount(0, symbol.trim().length) <= 16)
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(when (type) { "unit.create" -> labels.text(R.string.einheit_anlegen); "product.create" -> labels.text(R.string.artikel_anlegen); else -> labels.text(R.string.geschaft_hinzufugen_2) }) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(name, { name = it }, label = { Text(labels.text(R.string.name)) }, singleLine = true)
                if (unit) OutlinedTextField(symbol, { symbol = it }, label = { Text(labels.text(R.string.kurzel)) }, singleLine = true)
                if (defaultUnits != null) {
                    NativeDefaultUnitChoice(defaultUnit, defaultUnits) { defaultUnit = it }
                }
            }
        },
        confirmButton = {
            TextButton({ save(name.trim(), if (unit) symbol.trim() else null, defaultUnit.takeIf { defaultUnits != null }) },
                enabled = enabled && valid) { Text(labels.text(R.string.speichern)) }
        },
        dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } }
    )
}

@Composable
private fun NativeQuantityEditor(
    entry: NativeListItem, units: List<NativeCatalogItem>, enabled: Boolean, dismiss: () -> Unit, save: (String?, String?) -> Unit
) {
    val labels = appStrings()
    val decimal = LocalDecimalSeparator.current
    var quantity by rememberSaveable(entry.id) { mutableStateOf(entry.quantity?.let(decimal::format).orEmpty()) }
    var unitId by rememberSaveable(entry.id) { mutableStateOf(entry.unitId) }
    val parsed = runCatching { quantityInput(quantity) }
    val confirm = { if (enabled && parsed.isSuccess) save(parsed.getOrNull(), unitId) }
    NativeQuantityField(quantity, { quantity = it }, unitId, { unitId = it }, units, confirm)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
        TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) }
        TextButton(confirm, enabled = enabled && parsed.isSuccess) { Text(labels.text(R.string.menge_speichern)) }
    }
}
