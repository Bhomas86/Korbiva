package de.korbiva.connectionbeta

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.background
import androidx.compose.ui.Alignment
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp

@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun NativeListScreen(model: ConnectionModel, dark: Boolean, profile: () -> Unit) {
    var page by rememberSaveable { mutableStateOf("lists") }
    var storeId by rememberSaveable { mutableStateOf<String?>(null) }
    var name by rememberSaveable { mutableStateOf("") }
    var quantity by rememberSaveable { mutableStateOf("") }
    var unitId by rememberSaveable { mutableStateOf<String?>(null) }
    var create by rememberSaveable { mutableStateOf<String?>(null) }
    var editing by remember { mutableStateOf<NativeListItem?>(null) }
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
    val enabled = model.online && !model.busy && !model.nativePending
    val list = model.nativeList
    val parsed = runCatching { quantityInput(quantity) }
    val canAdd = enabled && NextcloudListApi.validName(name.trim()) && parsed.isSuccess
    val add = {
        if (canAdd && model.submitNativeOperation(obj("entry.add", "name" to name.trim(), "store_id" to storeId,
                "quantity" to parsed.getOrNull(), "unit_id" to unitId))) {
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
    val back = { if (page == "lists") profile() else page = "lists" }

    BackHandler(onBack = back)
    Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
        Surface(color = Color.Transparent, contentColor = Color.White) {
            Row(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(Color(0xFF08774F), Color(0xFF3E9D55))))
                .padding(20.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                Column(Modifier.weight(1f)) {
                    val selectedStore = if (page == "entry") list?.stores?.firstOrNull { it.id == storeId } else null
                    val title = when (page) {
                        "entry" -> selectedStore?.name ?: "Allgemeine Liste"
                        "catalog" -> "Verwalten"
                        else -> "Korbiva"
                    }
                    if (selectedStore == null) Text(title, style = MaterialTheme.typography.headlineSmall)
                    else NativeStoreBadge(selectedStore, model) { Text(title, style = MaterialTheme.typography.headlineSmall) }
                    Text(when {
                        !model.online -> model.message
                        model.nativePending -> "Warte auf Bestätigung"
                        else -> "Synchronisiert"
                    })
                }
                TextButton(if (page == "lists") profile else back,
                    colors = ButtonDefaults.textButtonColors(contentColor = Color.White)) {
                    Text(if (page == "lists") "Profil" else "Listen")
                }
            }
        }
        LazyColumn(
            Modifier.fillMaxSize(),
            contentPadding = PaddingValues(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            if (!model.online) {
                item { TextButton({ model.refresh() }, enabled = !model.busy) { Text("Verbindung erneut prüfen") } }
            }
            model.nativeNotice?.let { notice -> item { Text(notice, color = MaterialTheme.colorScheme.error) } }
            if (list != null) {
                when (page) {
                    "lists" -> {
                        item {
                            NativeListLink("Allgemeine Liste", list.items.count { it.storeId == null }, mint) {
                                storeId = null; page = "entry"
                            }
                            Spacer(Modifier.height(16.dp))
                            Text("Deine Geschäfte", style = MaterialTheme.typography.titleMedium)
                        }
                        itemsIndexed(list.stores, key = { _, store -> store.id }) { index, store ->
                            val badge: @Composable () -> Unit = { NativeStoreRowBadge(store, model, mint) }
                            NativeListLink(store.name, list.items.count { it.storeId == store.id },
                                storeColors[index % storeColors.size], badge) {
                                storeId = store.id; page = "entry"
                            }
                        }
                        item {
                            TextButton({ create = "store.create" }, enabled = enabled) { Text("Geschäft hinzufügen") }
                            TextButton({ page = "catalog" }) { Text("Verwalten") }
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
                        val entries = list.items.filter { it.storeId == storeId }
                        item {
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
                        if (entries.isEmpty()) item { Text("Die Liste ist leer.") }
                        items(entries, key = { it.id }) { entry ->
                            val symbol = list.units.firstOrNull { it.id == entry.unitId }?.symbol
                            val amount = listOfNotNull(entry.quantity?.replace('.', ','), symbol).joinToString(" ")
                            Card(Modifier.fillMaxWidth()) {
                                Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp),
                                    horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(entry.name, Modifier.weight(1f).padding(vertical = 14.dp))
                                    TextButton({ editing = entry }, enabled = enabled) {
                                        Text(amount.ifBlank { "Menge" })
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    logoStore?.let { store -> NativeStoreLogoDialog(store, model, enabled) { logoStore = null } }
    create?.let { type ->
        NativeCreateDialog(type, enabled, { create = null }) { input, symbol ->
            if (model.submitNativeOperation(obj(type, "name" to input, "symbol" to symbol))) create = null
        }
    }
    editing?.let { entry ->
        NativeQuantityDialog(entry, list?.units.orEmpty(), enabled, { editing = null }) { amount, unit ->
            if (model.submitNativeOperation(obj("entry.quantity.set", "entry_id" to entry.id,
                    "expected_revision" to entry.revision, "quantity" to amount, "unit_id" to unit))) editing = null
        }
    }
}

@Composable
private fun NativeStoreRowBadge(store: NativeCatalogItem, model: ConnectionModel, tint: Color) {
    NativeStoreBadge(store, model) {
        Box(Modifier.size(48.dp).background(tint, RoundedCornerShape(12.dp)), contentAlignment = Alignment.Center) {
            Text(store.name.take(2), fontWeight = FontWeight.Bold)
        }
    }
}

@Composable
private fun NativeListLink(name: String, count: Int, tint: Color, badge: (@Composable () -> Unit)? = null, open: () -> Unit) {
    Card(Modifier.fillMaxWidth().clickable(onClick = open), colors = CardDefaults.cardColors(containerColor = tint)) {
        Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
            if (badge != null) {
                badge()
                Spacer(Modifier.width(12.dp))
            }
            Column {
                Text(name, style = MaterialTheme.typography.titleLarge)
                Text(if (count == 1) "1 Artikel offen" else "$count Artikel offen")
            }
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
private fun NativeQuantityDialog(
    entry: NativeListItem, units: List<NativeCatalogItem>, enabled: Boolean, dismiss: () -> Unit, save: (String?, String?) -> Unit
) {
    var quantity by rememberSaveable(entry.id) { mutableStateOf(entry.quantity?.replace('.', ',').orEmpty()) }
    var unitId by rememberSaveable(entry.id) { mutableStateOf(entry.unitId) }
    val parsed = runCatching { quantityInput(quantity) }
    val confirm = { if (enabled && parsed.isSuccess) save(parsed.getOrNull(), unitId) }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(entry.name) },
        text = { Column { NativeQuantityField(quantity, { quantity = it }, unitId, { unitId = it }, units, confirm) } },
        confirmButton = { TextButton(confirm, enabled = enabled && parsed.isSuccess) { Text("Speichern") } },
        dismissButton = { TextButton(dismiss) { Text("Abbrechen") } }
    )
}
