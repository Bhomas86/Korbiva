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
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.ui.input.pointer.pointerInput
import java.time.Instant
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun NativeListScreen(model: ConnectionModel, dark: Boolean, profile: () -> Unit) {
    var page by rememberSaveable { mutableStateOf("lists") }
    var storeId by rememberSaveable { mutableStateOf<String?>(null) }
    var shoppingStore by rememberSaveable { mutableStateOf<String?>(null) }
    var shoppingBack by rememberSaveable { mutableStateOf("shops") }
    var name by rememberSaveable { mutableStateOf("") }
    var quantity by rememberSaveable { mutableStateOf("") }
    var unitId by rememberSaveable { mutableStateOf<String?>(null) }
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
    val storeColors = if (dark) listOf(Color(0xFF254839), Color(0xFF51372F), Color(0xFF40324D))
        else listOf(Color(0xFFE2F2E8), Color(0xFFFFEBE0), Color(0xFFF0EAFB))
    val enabled = model.online && !model.nativePending
    val list = model.nativeList
    var frozenOrders by rememberSaveable(list?.dataset) { mutableStateOf(arrayListOf<String>()) }
    val checkoutAvailable = list?.learningGeneration != null
    val prepare: (String?) -> Unit = { store ->
        if (store != storeId) { name = ""; quantity = ""; unitId = null }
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
    val canAdd = enabled && NextcloudListApi.validName(name.trim()) && parsed.isSuccess
    val add = {
        if (canAdd && model.submitNativeOperation(obj("entry.add", "name" to name.trim(), "store_id" to storeId,
                "quantity" to parsed.getOrNull(), "unit_id" to unitId, "planning_session_id" to planningSession))) {
            list?.products?.firstOrNull { it.name == name.trim() }?.id?.let { if (it !in chosen) chosen = ArrayList(chosen + it) }
            name = ""; quantity = ""; unitId = null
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
            "entry" -> selectedStore?.name ?: "Allgemeine Liste"
            "catalog" -> "Verwalten"
            "shops", "general-shops" -> "Einkaufen"
            "shop" -> selectedStore?.name ?: "Allgemeiner Einkauf"
            "archive" -> "Verlauf"
            "archive-detail" -> archiveTrip.getOrNull(1) ?: "Einkaufsdetails"
            else -> "Korbiva"
        }
        val status = when {
            !model.online -> if (list != null) "Offline · nur ansehen" else model.message
            model.nativePending -> "Warte auf Bestätigung"
            else -> "Synchronisiert"
        }
        NativePageHeader(
            title = title,
            subtitle = when (page) {
                "entry" -> "Vorbereiten"
                "shop" -> "Einkaufen"
                "archive-detail" -> "Einkaufsdetails"
                "lists" -> "Alles für deinen nächsten Einkauf"
                else -> null
            },
            status = status.takeUnless { page == "catalog" && model.online && !model.nativePending },
            back = if (page == "lists") null else back,
            badge = if (selectedStore == null) null else {
                { NativeStoreBadge(selectedStore, model) {
                    Text(title, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                } }
            },
            profile = if (page == "lists") profile else null,
            initials = model.session?.account?.displayName.orEmpty().trim().take(1).uppercase(),
        )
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
            NativeShoppingScreen(model, list, selectedStore, order, content)
        } else if (list != null && page == "archive" && checkoutAvailable) {
            NativeArchiveScreen(model, list, content) { trip ->
                archiveTrip = arrayListOf(trip.id, trip.store, trip.storeId.orEmpty())
                page = "archive-detail"
            }
        } else if (list != null && page == "archive-detail" && archiveTrip.size == 3 && checkoutAvailable) {
            NativeArchiveDetail(model, list, archiveTrip[0], content) {
                shoppingStore = archiveTrip[2].takeIf(String::isNotEmpty)
                shoppingBack = "archive"
                page = "shop"
            }
        } else LazyColumn(
            content.fillMaxWidth(),
            contentPadding = PaddingValues(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            if (!model.online) {
                item { TextButton({ model.refresh() }, enabled = !model.busy) { Text("Verbindung erneut prüfen") } }
            }
            if (!model.online && list == null) item { Text(model.message) }
            model.nativeNotice?.let { notice -> item { Text(notice, color = MaterialTheme.colorScheme.error) } }
            if (list != null) {
                when (page) {
                    "lists" -> {
                        if (list.activeTrips.isNotEmpty()) item { NativeSectionTitle("Laufende Einkäufe") }
                        items(list.activeTrips, key = { "active-${it.id}" }) { trip ->
                            NativeActiveTrip(trip) { shop(trip.storeId) }
                        }
                        item {
                            NativeSectionTitle("Allgemein")
                            NativeListLink("Allgemeine Liste", list.items.count { it.storeId == null }, mint,
                                badge = { NativeTextBadge("✓", MaterialTheme.colorScheme.primaryContainer) }) {
                                prepare(null)
                            }
                            Spacer(Modifier.height(16.dp))
                            NativeSectionTitle("Deine Geschäfte")
                        }
                        itemsIndexed(list.stores, key = { _, store -> store.id }) { index, store ->
                            val badge: @Composable () -> Unit = { NativeStoreRowBadge(store, model, storeColors[index % storeColors.size]) }
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                NativeListLink(store.name, list.items.count { it.storeId == store.id },
                                    storeColors[index % storeColors.size], badge, Modifier.weight(1f)) { prepare(store.id) }
                                if (checkoutAvailable) NativeCartButton(store.name, list.canShop(store.id, enabled)) { shop(store.id) }
                            }
                        }
                        item {
                            FilledTonalButton({ create = "store.create" }, Modifier.fillMaxWidth(), enabled = enabled) {
                                Text("+ Geschäft hinzufügen")
                            }
                            TextButton({ page = "catalog" }) { Text("Verwalten") }
                        }
                    }
                    "shops", "general-shops" -> {
                        if (page == "shops" && list.supportsGeneralCheckout) item {
                            NativeGeneralShoppingButton(list, enabled) { shop(null) }
                        }
                        if (page == "general-shops") item { NativeSectionTitle("Geschäft auswählen") }
                        if (list.stores.isEmpty()) item {
                            if (!list.supportsGeneralCheckout) Text("Lege ein Geschäft an, um einen Einkauf zu starten.")
                            TextButton({ create = "store.create" }, enabled = enabled) { Text("Geschäft hinzufügen") }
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
                        item { NativeCatalogHeader("Geschäfte", "Geschäft hinzufügen", enabled) { create = "store.create" } }
                        items(list.stores, key = { "store-${it.id}" }) { store ->
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                NativeStoreRowBadge(store, model, mint)
                                Text(store.name, Modifier.weight(1f).padding(horizontal = 12.dp))
                                TextButton({ logoStore = store }, enabled = enabled) { Text("Logo") }
                            }
                        }
                        item { NativeCatalogHeader("Artikel", "Artikel anlegen", enabled) { create = "product.create" } }
                        items(list.products, key = { "product-${it.id}" }) { Text(it.name) }
                        item { NativeCatalogHeader("Einheiten", "Einheit anlegen", enabled) { create = "unit.create" } }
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
                                Text("Geschäft auswählen")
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
                                Text(if (running) "Einkauf fortsetzen" else "Einkauf starten")
                            }
                        }
                        item {
                            NativeSectionTitle("Artikel hinzufügen")
                            OutlinedTextField(name, { name = it }, Modifier.fillMaxWidth(), label = { Text("Artikel") },
                                singleLine = true, enabled = model.online && !model.nativePending,
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions(onDone = { done() }))
                            val suggestions = remember(list.products, name) {
                                if (name.length <= 120) searchProductsByName(list.products, name) { it.name }
                                    .filterNot { it.name == name }.take(4)
                                else emptyList()
                            }
                            suggestions.forEach { product -> TextButton({ name = product.name }) { Text(product.name) } }
                            NativeQuantityField(quantity, { quantity = it }, unitId, { unitId = it }, list.units, done,
                                Modifier.onFocusChanged { amountFocused = it.isFocused })
                            Button(add, Modifier.fillMaxWidth().bringIntoViewRequester(addTarget), enabled = canAdd) { Text("Hinzufügen") }
                        }
                        val proposals = shownProposals.mapNotNull { id -> list.products.firstOrNull { it.id == id } }
                        if (proposals.isNotEmpty()) item {
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Text("Vorschläge", Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                                TextButton({ showSuggestions = !showSuggestions }) {
                                    Text(if (showSuggestions) "Ausblenden" else "Einblenden")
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
                        item { NativeSectionTitle("Offene Artikel") }
                        if (entries.isEmpty()) item { Text("Die Liste ist leer.") }
                        items(entries, key = { it.id }) { entry ->
                            val symbol = list.units.firstOrNull { it.id == entry.unitId }?.symbol
                            val amount = listOfNotNull(entry.quantity?.replace('.', ','), symbol).joinToString(" ")
                            Card(Modifier.fillMaxWidth()) {
                                Column(Modifier.fillMaxWidth().padding(horizontal = 12.dp)) {
                                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                        Text(entry.name, Modifier.weight(1f).padding(vertical = 14.dp))
                                        TextButton({ editing = if (editing?.id == entry.id) null else entry }, enabled = enabled) {
                                            Text(amount.ifBlank { "Menge" })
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
        if (checkoutAvailable && page in listOf("lists", "shops", "archive")) NavigationBar {
            NavigationBarItem(selected = page == "lists", onClick = { page = "lists" }, icon = { Text("☷") }, label = { Text("Listen") })
            NavigationBarItem(selected = page == "shops", onClick = { page = "shops" }, icon = { CartIcon(MaterialTheme.colorScheme.onSecondaryContainer) }, label = { Text("Einkaufen") })
            NavigationBarItem(selected = page == "archive", onClick = { page = "archive" }, icon = { Text("↶") }, label = { Text("Verlauf") })
        }
    }
    logoStore?.let { store -> NativeStoreLogoDialog(store, model, enabled) { logoStore = null } }
    create?.let { type ->
        NativeCreateDialog(type, enabled, { create = null }) { input, symbol ->
            if (model.submitNativeOperation(obj(type, "name" to input, "symbol" to symbol))) create = null
        }
    }

}

private fun NativeList.canShop(store: String?, enabled: Boolean) = activeTrips.any { it.storeId == store } ||
    enabled && items.any { it.storeId == null || it.storeId == store }

@Composable
private fun NativeGeneralShoppingButton(list: NativeList, enabled: Boolean, open: () -> Unit) {
    val running = list.activeTrips.any { it.storeId == null }
    FilledTonalButton(open, Modifier.fillMaxWidth(), enabled = list.canShop(null, enabled)) {
        CartIcon(MaterialTheme.colorScheme.onSecondaryContainer)
        Spacer(Modifier.width(10.dp))
        Text(if (running) "Allgemeinen Einkauf fortsetzen" else "Allgemeinen Einkauf starten")
    }
}

@Composable
private fun NativeCartButton(store: String, enabled: Boolean, open: () -> Unit) {
    FilledIconButton(open, modifier = Modifier.size(48.dp).semantics { contentDescription = "Bei $store einkaufen" }, enabled = enabled) {
        CartIcon(if (enabled) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
private fun NativeActiveTrip(trip: NativeTrip, open: () -> Unit) {
    val ink = Color(0xFF493620)
    Card(onClick = open, modifier = Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = Color(0xFFFFEABB), contentColor = ink)) {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            CartIcon(ink)
            Column {
                Text(trip.store, style = MaterialTheme.typography.titleMedium)
                Text("Einkauf läuft · Fortsetzen")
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

@Composable
private fun NativeListLink(name: String, count: Int, tint: Color, badge: (@Composable () -> Unit)? = null, modifier: Modifier = Modifier, open: () -> Unit) {
    Card(onClick = open, modifier = modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = tint)) {
        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            if (badge != null) {
                badge()
                Spacer(Modifier.width(12.dp))
            }
            Column(Modifier.weight(1f)) {
                Text(name, style = MaterialTheme.typography.titleLarge)
                Text(if (count == 1) "1 Artikel offen" else "$count Artikel offen",
                    style = MaterialTheme.typography.bodyMedium)
            }
            Text("›", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(horizontal = 8.dp))
        }
    }
}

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
    OutlinedTextField(text, onText, amountModifier.fillMaxWidth(), label = { Text("Menge (optional)") },
        isError = runCatching { quantityInput(text) }.isFailure, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { done() }))
    Choice("Einheit", unitId, listOf(null to "Ohne Einheit") + units.map { it.id to (it.symbol ?: it.name) }, onUnit)
}

@Composable
private fun NativeCreateDialog(type: String, enabled: Boolean, dismiss: () -> Unit, save: (String, String?) -> Unit) {
    var name by rememberSaveable(type) { mutableStateOf("") }
    var symbol by rememberSaveable(type) { mutableStateOf("") }
    val unit = type == "unit.create"
    val valid = NextcloudListApi.validName(name.trim()) &&
        (!unit || NextcloudListApi.validName(symbol.trim()) && symbol.trim().codePointCount(0, symbol.trim().length) <= 16)
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(when (type) { "unit.create" -> "Einheit anlegen"; "product.create" -> "Artikel anlegen"; else -> "Geschäft hinzufügen" }) },
        text = {
            Column {
                OutlinedTextField(name, { name = it }, label = { Text("Name") }, singleLine = true)
                if (unit) OutlinedTextField(symbol, { symbol = it }, label = { Text("Kürzel") }, singleLine = true)
            }
        },
        confirmButton = { TextButton({ save(name.trim(), if (unit) symbol.trim() else null) }, enabled = enabled && valid) { Text("Speichern") } },
        dismissButton = { TextButton(dismiss) { Text("Abbrechen") } }
    )
}

@Composable
private fun NativeQuantityEditor(
    entry: NativeListItem, units: List<NativeCatalogItem>, enabled: Boolean, dismiss: () -> Unit, save: (String?, String?) -> Unit
) {
    var quantity by rememberSaveable(entry.id) { mutableStateOf(entry.quantity?.replace('.', ',').orEmpty()) }
    var unitId by rememberSaveable(entry.id) { mutableStateOf(entry.unitId) }
    val parsed = runCatching { quantityInput(quantity) }
    val confirm = { if (enabled && parsed.isSuccess) save(parsed.getOrNull(), unitId) }
    NativeQuantityField(quantity, { quantity = it }, unitId, { unitId = it }, units, confirm)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
        TextButton(dismiss) { Text("Abbrechen") }
        TextButton(confirm, enabled = enabled && parsed.isSuccess) { Text("Menge speichern") }
    }
}
