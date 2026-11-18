package de.korbiva.connectionbeta

import androidx.activity.compose.BackHandler

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.google.gson.*

data class ShopDialog(val kind: String, val row: JsonObject? = null, val trip: String? = null,
    val product: String? = null, val operation: JsonObject? = null, val snapshot: Snapshot? = null,
    val initialName: String = "", val buildBatch: ((JsonObject) -> List<JsonObject>)? = null,
    val onQueued: (() -> Unit)? = null)

@Composable fun CartIcon(color: Color = Color.White) {
    Canvas(Modifier.size(30.dp).semantics { contentDescription = "Einkaufswagen" }) {
        withTransform({ scale(size.width / 36f, size.height / 32f, pivot = androidx.compose.ui.geometry.Offset.Zero) }) {
            val p = Path().apply { moveTo(2f, 3f); lineTo(7f, 3f); lineTo(12f, 23f); lineTo(29f, 23f); lineTo(33f, 9f); lineTo(9f, 9f) }
            drawPath(p, color, style = Stroke(2.6f, cap = androidx.compose.ui.graphics.StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round))
            drawCircle(color, 2f, androidx.compose.ui.geometry.Offset(14f, 29f))
            drawCircle(color, 2f, androidx.compose.ui.geometry.Offset(27f, 29f))
        }
    }
}

@Composable fun ShoppingScreen(model: ConnectionModel, dark: Boolean, settings: () -> Unit) {
    val s = model.session ?: return
    val snapshot = s.snapshot ?: return
    val commands = ShoppingCommands(snapshot)
    val learning = remember(snapshot.raw, model.learned) { model.learning(snapshot) }
    var frozenOrder by remember { mutableStateOf<List<String>>(emptyList()) }
    var frozenTrip by remember { mutableStateOf<String?>(null) }
    var page by rememberSaveable { mutableStateOf("home") }
    var dialog by remember { mutableStateOf<ShopDialog?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var cartOpen by rememberSaveable(page) { mutableStateOf(false) }
    var observedTrip by rememberSaveable(page) { mutableStateOf<String?>(null) }
    var historyFilter by rememberSaveable { mutableStateOf<String?>(null) }
    var historyMonth by rememberSaveable { mutableStateOf<String?>(null) }
    val historyCommands = ShoppingCommands(model.archiveSnapshot ?: snapshot)
    val historyVisible = page == "history" || page.startsWith("detail:")
    LaunchedEffect(historyMonth, model.archiveGeneration, historyVisible, model.online) {
        if (historyVisible) model.loadMonth(historyMonth)
    }
    val cardText = if (dark) Color(0xFFF0F5F1) else Color(0xFF17271D)
    val green = Color(0xFF126546)
    val mint = if (dark) Color(0xFF254839) else Color(0xFFD9F4E4)
    val yellow = if (dark) Color(0xFF5B481F) else Color(0xFFFFE6A5)
    val store = page.takeIf { it.startsWith("prepare:") || it.startsWith("shop:") }?.substringAfter(':')?.takeUnless { it == "general" }
    val trip = if (page.startsWith("shop:") && store != null) commands.tripFor(store) else null
    fun run(action: () -> Unit) { try { action(); error = null } catch (e: Exception) { error = (e as? TestFailure)?.safeMessage ?: "Diese Änderung ist im aktuellen Stand nicht möglich." } }
    fun navigate(target: String) { if (page != target) model.enterTrip(null); page = target }
    BackHandler(enabled = dialog != null || page != "home") {
        if (dialog != null) dialog = null
        else navigate(if (page.startsWith("detail:")) "history" else "home")
    }
    fun shop(id: String) {
        navigate("shop:$id")
        if (commands.tripFor(id) == null) run { model.startShopping(id) }
    }
    LaunchedEffect(trip?.nullText("id")) {
        val id = trip?.nullText("id")
        if (id != frozenTrip) {
            frozenTrip = id
            frozenOrder = store?.let { learning.purchaseOrder(it) } ?: emptyList()
        }
    }
    LaunchedEffect(trip?.nullText("id"), page) { model.enterTrip(trip?.text("id")); if (trip != null) observedTrip = trip.text("id") }
    DisposableEffect(Unit) { onDispose { model.enterTrip(null) } }
    Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
        Column(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(Color(0xFF08774F), Color(0xFF3E9D55)))).padding(18.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(if (page == "home") "Korbiva" else when { page.startsWith("prepare:") -> "Vorbereiten"; page.startsWith("shop:") -> "Einkaufen"; page == "history" -> "Verlauf"; page == "manage" -> "Verwalten"; else -> "Einkaufsdetails" }, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 28.sp)
                    val headingStore = store?.let { id -> commands.rows("stores").firstOrNull { it.text("id") == id } }
                    if (page.startsWith("prepare:") && headingStore != null && StoreLogos.reference(headingStore) != null)
                        StoreBadge(headingStore, model) { Text(headingStore.text("name"), color = Color.White) }
                    else Text(if (page == "home") "Alles für deinen nächsten Einkauf." else store?.let { commands.name("stores", it) } ?: "Gemeinsame Listen", color = Color.White)
                }
                TextButton({ model.enterTrip(null); settings() }) { Text("Profil", color = Color.White) }
            }
            Text(when { !model.online -> if (model.busy) "Verbindung wird geprüft · nur ansehen" else "Offline · nur ansehen"; model.pendingCount > 0 -> "${model.pendingCount} Auftrag noch unbestätigt"; !snapshot.deviceApproved(s.device, s.account.uid) -> "Verbunden · Gerät noch nicht zum Schreiben freigeschaltet"; else -> "Synchronisiert" }, color = Color.White)
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            if (model.conflicts.isNotEmpty()) Card(colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer)) {
                Column(Modifier.padding(12.dp)) {
                    Text("Nicht gespeichert: " + model.conflicts.joinToString { productConflictLabel(it, model.conflicts) + conflictText(it.code) })
                    Text("Bitte den aktuellen Stand prüfen. Änderungen werden nicht automatisch mit neuen Revisionen wiederholt.")
                    TextButton({ model.clearConflicts() }) { Text("Verstanden") }
                }
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            when {
                page == "home" -> {
                    val active = commands.rows("trips").filter { it.text("state") == "active" }
                    if (active.isNotEmpty()) {
                        Text("AKTUELLER EINKAUF", fontWeight = FontWeight.Bold)
                        for (t in active) Card(colors = CardDefaults.cardColors(containerColor = yellow, contentColor = cardText)) {
                            Column(Modifier.fillMaxWidth().padding(16.dp)) {
                                val finishing = model.pendingOperations.any { it.nullText("trip_id") == t.text("id") && it.text("type") in setOf("trip.finish", "trip.finish.request") }
                                Text(if (finishing) "Abschluss vorgemerkt · Bestätigung ausstehend" else "Gemeinsamer Einkauf läuft", fontWeight = FontWeight.Bold)
                                Text(commands.name("stores", t.text("store_id")), style = MaterialTheme.typography.headlineSmall)
                                Button({ shop(t.text("store_id")) }, colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFD96908))) { Text(if (finishing) "Einkauf ansehen  ›" else "Fortsetzen  ›") }
                            }
                        }
                    }
                    Text("ALLGEMEIN", fontWeight = FontWeight.Bold)
                    Card(Modifier.fillMaxWidth().clickable { navigate("prepare:general") }, colors = CardDefaults.cardColors(containerColor = mint, contentColor = cardText)) {
                        Column(Modifier.padding(18.dp)) { Text("Allgemeine Liste  ›", style = MaterialTheme.typography.titleLarge); Text("${commands.planned(null).map { it.text("product_id") }.distinct().size} Artikel offen") }
                    }
                    Text("DEINE GESCHÄFTE", fontWeight = FontWeight.Bold)
                    val pastels = if (dark) listOf(Color(0xFF254839), Color(0xFF51372F), Color(0xFF40324D)) else listOf(Color(0xFFE2F2E8), Color(0xFFFFEBE0), Color(0xFFF0EAFB))
                    for ((index, e) in commands.rows("stores").sortedBy { it.text("name").lowercase() }.withIndex()) Card(colors = CardDefaults.cardColors(containerColor = pastels[index % 3], contentColor = cardText)) {
                        Row(Modifier.fillMaxWidth().padding(8.dp), verticalAlignment = Alignment.CenterVertically) {
                            StoreBadge(e, model) { Text(e.text("name").take(2), Modifier.background(mint, RoundedCornerShape(12.dp)).padding(12.dp), fontWeight = FontWeight.Bold, fontSize = 22.sp) }
                            Column(Modifier.weight(1f).clickable { navigate("prepare:${e.text("id")}") }.padding(12.dp)) {
                                Text(e.text("name"), style = MaterialTheme.typography.titleLarge)
                                Text("${commands.planned(e.text("id")).map { it.text("product_id") }.distinct().size} Artikel offen")
                            }
                            FilledIconButton({ shop(e.text("id")) }, Modifier.size(56.dp), colors = IconButtonDefaults.filledIconButtonColors(containerColor = green)) { CartIcon() }
                        }
                    }
                    OutlinedButton({ dialog = ShopDialog("store.create") }, enabled = model.canPlan, modifier = Modifier.fillMaxWidth()) { Text("Geschäft hinzufügen") }
                    TextButton({ navigate("manage") }) { Text("Produkte, Einheiten und Geschäfte verwalten") }
                }
                page.startsWith("prepare:") -> {
                    Preparation(model, commands, learning, store, { dialog = it }, { run(it) })
                    if (store != null) Button({ shop(store) }, Modifier.fillMaxWidth()) { CartIcon(); Spacer(Modifier.width(10.dp)); Text("Bei ${commands.name("stores", store)} einkaufen") }
                    else OutlinedButton({ navigate("choose") }, Modifier.fillMaxWidth()) { Text("Geschäft zum Einkaufen wählen") }
                }
                page.startsWith("shop:") -> {
                    if (trip == null) {
                        ShoppingStartPanel(store?.let { model.startPending(it) } == true,
                            store?.let { model.hasShoppingItems(it) } == true,
                            store?.let { model.canStartShopping(it) } == true, observedTrip != null) {
                            store?.let { model.startShopping(it) }
                        }
                    } else {
                        val tid = trip.text("id")
                        val preview = ShoppingPreview.from(commands, tid, model.pendingOperations)
                        val pendingCart = preview.pending.keys
                        val awaitingPurchaseReceipts = model.pendingOperations.filter {
                            it.nullText("trip_id") == tid && it.text("type") in setOf("trip.check_group", "trip.buy_partial")
                        }.mapNotNull { it.nullText("product_id") }.toSet()
                        val people = commands.rows("presence").filter { it.text("trip_id") == tid && model.online &&
                            model.serverNowMillis?.let { now -> parseServerInstant(it.text("expires_at")).toEpochMilli() > now } == true }
                        if (people.isNotEmpty()) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            for (p in people.distinctBy { it.text("actor_user_id") }) Text(p.text("initials"), Modifier.background(mint, CircleShape).padding(12.dp), fontWeight = FontWeight.Bold)
                        }
                        Text(if (frozenOrder.isEmpty()) "Alphabetisch · noch keine ausreichende bestätigte Lernhistorie" else "Gewohnte Reihenfolge · für diesen Einkauf beibehalten", style = MaterialTheme.typography.bodySmall)
                        for ((product, sources) in preview.open.groupBy { it.text("product_id") }.toSortedMap(compareBy<String> { frozenOrder.indexOf(it).takeIf { i -> i >= 0 } ?: Int.MAX_VALUE }.thenBy { commands.name("products", it).lowercase() })) {
                            Card {
                                Row(Modifier.fillMaxWidth().padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Checkbox(product in model.undoProducts, { run { model.checkAfterUndo(tid, product) } },
                                        modifier = Modifier.semantics { contentDescription = "Artikel ${commands.name("products", product)}" },
                                        enabled = model.canCheck(product) || product in model.undoProducts)
                                    Column(Modifier.weight(1f)) { Text(commands.name("products", product), style = MaterialTheme.typography.titleLarge); Text(commands.quantity(sources)); if (product in model.undoProducts) Text("Vorgemerkt · 2 Sekunden Rückgängig") }
                                    TextButton({ dialog = ShopDialog("purchase.partial", trip = tid, product = product, snapshot = snapshot) },
                                        modifier = Modifier.semantics { contentDescription = "Details zu ${commands.name("products", product)}" },
                                        enabled = model.canCheck(product)) { Text("Details") }
                                }
                            }
                        }
                        val purchased = commands.purchases(tid).groupBy { it.text("product_id") }
                        val cartProducts = purchased.keys + pendingCart
                        Card(colors = CardDefaults.cardColors(containerColor = mint, contentColor = cardText)) {
                            Column(Modifier.fillMaxWidth().padding(12.dp)) {
                                TextButton({ cartOpen = !cartOpen }) { CartIcon(if (dark) Color(0xFF8AD9B2) else green); Spacer(Modifier.width(10.dp)); Text("Einkaufswagen · ${cartProducts.size} Artikel  ${if (cartOpen) "⌃" else "⌄"}") }
                                if (cartOpen) for (product in pendingCart) {
                                    Text(commands.name("products", product), fontWeight = FontWeight.Bold)
                                    Text(commands.quantity(purchased[product].orEmpty() + preview.pending.getValue(product), purchased = true))
                                    Text("Kauf vorgemerkt · Bestätigung steht aus")
                                }
                                if (cartOpen) for ((product, parts) in purchased) {
                                    if (product in pendingCart) continue
                                    Text(commands.name("products", product), fontWeight = FontWeight.Bold); Text(commands.quantity(parts, purchased = true))
                                    if (product in awaitingPurchaseReceipts) Text("Kauf vorgemerkt · Bestätigung steht aus")
                                    Row {
                                        TextButton({ run { model.submit(commands.undo(tid, product)) } }, enabled = model.canCheck(product)) { Text("Rückgängig") }
                                        TextButton({ dialog = ShopDialog("purchase.return", trip = tid, product = product, snapshot = snapshot) }, enabled = model.canCheck(product)) { Text("Teilmenge zurück") }
                                    }
                                }
                            }
                        }
                        val finishing = model.pendingOperations.any { it.nullText("trip_id") == tid && it.text("type") in setOf("trip.finish", "trip.finish.request") }
                        val canFinish = model.canPlan && model.undoProducts.isEmpty() && !finishing && cartProducts.isNotEmpty() &&
                            model.pendingOperations.all { it.text("type") == "presence.update" || it.nullText("trip_id") == tid && it.text("type") in setOf("trip.check_group","trip.buy_partial") }
                        Button({ dialog = ShopDialog("finish.local", trip = tid, snapshot = snapshot) }, Modifier.fillMaxWidth().heightIn(min = 56.dp), enabled = canFinish) { Text(if (finishing) "Abschluss vorgemerkt" else "Einkauf abschließen") }
                    }
                }
                page == "history" -> {
                    if (snapshot.partitionedCurrent != null) Choice("Monat", historyMonth,
                        listOf(null to "Letzte drei Einkäufe") + model.archiveMonths.map { it to it }) { historyMonth = it }
                    model.archiveMessage?.let { Text(it); TextButton({ model.loadMonth(historyMonth, force = true) }, enabled = model.online) { Text("Monat erneut laden") } }
                    Choice("Geschäft", historyFilter, listOf(null to "Alle Geschäfte") + commands.rows("stores").map { it.text("id") to it.text("name") }) { historyFilter = it }
                    val trips = historyCommands.rows("trips").filter { it.text("state") == "closed" &&
                        (historyMonth == null || it.nullText("finished_at")?.startsWith(historyMonth!!) == true) &&
                        (historyFilter == null || it.text("store_id") == historyFilter) }.sortedByDescending { it.nullText("finished_at") }
                    if (trips.isEmpty() && (historyMonth == null || model.archiveSnapshot != null)) Text("Noch keine abgeschlossenen Einkäufe.")
                    for (t in trips) Card(Modifier.fillMaxWidth().clickable { navigate("detail:${t.text("id")}") }, colors = CardDefaults.cardColors(containerColor = mint, contentColor = cardText)) {
                        Column(Modifier.padding(16.dp)) { Text(commands.name("stores", t.text("store_id")), style = MaterialTheme.typography.titleLarge); Text(t.nullText("finished_at") ?: ""); Text("${historyCommands.purchases(t.text("id")).map { it.text("product_id") }.distinct().size} Artikel  ›") }
                    }
                }
                page.startsWith("detail:") -> {
                    model.archiveMessage?.let { Text(it); TextButton({ model.loadMonth(historyMonth, force = true) }, enabled = model.online) { Text("Monat erneut laden") } }
                    val tid = page.substringAfter(':')
                    val t = historyCommands.rows("trips").firstOrNull { it.text("id") == tid }
                    if (t == null) Text("Einkaufsdetails werden neu geladen. Bitte den Monat erneut öffnen.")
                    else {
                    Text(commands.name("stores", t.text("store_id")), style = MaterialTheme.typography.headlineSmall)
                    for ((product, parts) in historyCommands.purchases(tid).groupBy { it.text("product_id") }) {
                        Text(commands.name("products", product), fontWeight = FontWeight.Bold); Text(commands.quantity(parts, true))
                    }
                    val restoreReason = historyCommands.restoreBlockReason(tid)
                    OutlinedButton({ run { dialog = ShopDialog("restore", trip = tid,
                        operation = historyCommands.restore(tid), snapshot = historyCommands.snapshot) } },
                        enabled = model.canEdit && restoreReason == null) { Text("Einkauf wiederherstellen") }
                    restoreReason?.let { Text(it) }
                    Text("Dieselbe Sitzung wird wieder geöffnet. Gekaufte Artikel bleiben im gemeinsamen Wagen.")
                    if (t.text("state") == "active") Button({ shop(t.text("store_id")) }) { Text("Gemeinsamen Einkauf fortsetzen") }
                    }
                }
                page == "manage" -> {
                    OutlinedButton({ run {
                        val additions = MetricUnits.setup(model.catalogRows("units"))
                        if (additions.isNotEmpty()) model.submitBatch(additions)
                    } }, enabled = model.canPlan) { Text("Metrische Einheiten einrichten (ml/l, g/kg)") }
                    for ((table, title, kind) in listOf(Triple("stores", "Geschäfte", "store"), Triple("products", "Produkte", "product"), Triple("units", "Einheiten", "unit"))) {
                        Text(title, style = MaterialTheme.typography.titleLarge)
                        OutlinedButton({ dialog = ShopDialog("$kind.create") }, enabled = model.canPlan) { Text("Neu anlegen") }
                        for (r in model.catalogRows(table).sortedBy { it.text("name").lowercase() }) Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) { Text(r.text("name")); if (model.catalogPending(kind, r.text("id"))) Text("Änderung vorgemerkt", style = MaterialTheme.typography.bodySmall) }
                            if (kind != "unit") TextButton({ dialog = ShopDialog("$kind.rename", row = r.deepCopy()) }, enabled = model.canPlan) { Text("Umbenennen") }
                            if (kind == "product") TextButton({ dialog = ShopDialog("product.units", row = r.deepCopy()) }, enabled = model.canPlan) { Text("Einheiten") }
                            if (kind == "store" && StoreLogos.supported(snapshot)) TextButton({ dialog = ShopDialog("store.logo", row = r.deepCopy()) }, enabled = model.canEdit && !model.catalogPending("store", r.text("id"))) { Text("Logo") }
                        }
                    }
                }
                else -> for (e in commands.rows("stores")) OutlinedButton({ shop(e.text("id")) }, Modifier.fillMaxWidth()) { CartIcon(if (dark) Color(0xFF8AD9B2) else green); Spacer(Modifier.width(10.dp)); Text(e.text("name")) }
            }
            if (!snapshot.deviceApproved(s.device, s.account.uid)) {
                Text("Dieses Gerät ist noch nicht zum Bearbeiten freigeschaltet. Der bestätigte Bestand bleibt lesbar.", style = MaterialTheme.typography.bodySmall)
                TextButton({ model.enterTrip(null); settings() }) { Text("Gerätefreischaltung anzeigen") }
            }
            if (model.pendingCount > 0 || !model.online) Text(model.message, style = MaterialTheme.typography.bodySmall)
        }
        NavigationBar {
            for ((target, label) in listOf("home" to "Listen", "choose" to "Einkaufen", "history" to "Verlauf")) NavigationBarItem(
                selected = page == target || target == "choose" && page.startsWith("shop:"), onClick = { navigate(target) },
                icon = { if (target == "choose") CartIcon(MaterialTheme.colorScheme.primary) else Text(if (target == "home") "☷" else "↶", fontSize = 26.sp) }, label = { Text(label) })
        }
    }
    dialog?.let { spec -> ShoppingDialog(spec, model, commands, { dialog = null }, { operation -> run {
        if (spec.kind == "finish.local") model.finishShopping(spec.trip!!) { queued -> if (queued) { dialog = null; navigate("home") } }
        else model.submitBatch(spec.buildBatch?.invoke(operation) ?: listOf(operation)) { queued -> if (queued) { spec.onQueued?.invoke(); dialog = null } }
    } }) }
}

@Composable fun Choice(label: String, selected: String?, options: List<Pair<String?, String>>, choose: (String?) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        OutlinedButton({ expanded = true }) { Text("$label: ${options.firstOrNull { it.first == selected }?.second ?: "Auswählen"}") }
        DropdownMenu(expanded, { expanded = false }) { for ((id, text) in options) DropdownMenuItem(text = { Text(text) }, onClick = { choose(id); expanded = false }) }
    }
}

@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable private fun Preparation(model: ConnectionModel, commands: ShoppingCommands, learning: LearningRanking, store: String?, show: (ShopDialog) -> Unit, safely: (() -> Unit) -> Unit) {
    val keyboard = LocalSoftwareKeyboardController.current
    val focus = LocalFocusManager.current
    val addTarget = remember { BringIntoViewRequester() }
    var amountFocused by remember { mutableStateOf(false) }
    val keyboardHeight = WindowInsets.ime.getBottom(LocalDensity.current)
    LaunchedEffect(keyboardHeight, amountFocused) {
        if (amountFocused) {
            // Also works with adjustResize keyboards that report no IME inset.
            // Wait for the keyboard animation and the field's own focus scroll.
            kotlinx.coroutines.delay(350)
            addTarget.bringIntoView()
        }
    }
    var name by rememberSaveable(store) { mutableStateOf("") }
    var amount by rememberSaveable(store) { mutableStateOf("") }
    var unit by rememberSaveable(store) { mutableStateOf<String?>(null) }
    val planning = rememberSaveable(store) { freshId() }
    var suggestions by rememberSaveable(store) { mutableStateOf(true) }
    var chosen by rememberSaveable(store) { mutableStateOf(listOf<String>()) }
    var merge by remember { mutableStateOf<JsonObject?>(null) }
    val products = commands.rows("products")
    // Freeze the displayed chips while typing or a background snapshot arrives.
    var offeredIds by remember(store) { mutableStateOf<List<String>>(emptyList()) }
    val existingIds = commands.planned(store).map { it.text("product_id") }.toSet() +
        model.planningEdits.filter { it.status == "pending" && it.isAddition && !it.removed && it.operation().nullText("store_id") == store }
            .map { it.operation().text("product_id") }
    LaunchedEffect(store, chosen, existingIds) {
        val excluded = existingIds + chosen
        val keep = offeredIds.filter { it !in excluded && products.any { p -> p.text("id") == it } }
        val ranked = learning.suggestions(products, model.session!!.account.uid, store, excluded + keep.toSet(), chosen,
            model.serverNowMillis?.let { java.time.Instant.ofEpochMilli(it) } ?: java.time.Instant.EPOCH)
        offeredIds = (keep + ranked.map { it.text("id") }).take(6)
    }
    val selected = products.firstOrNull { it.text("name").equals(name.trim(), true) }
    LaunchedEffect(selected?.nullText("id")) { unit = selected?.nullText("default_unit_id") }
    fun createProduct() = safely {
        val quantity = quantityInput(amount)
        show(ShopDialog("product.create", initialName = name.trim(), buildBatch = { product ->
            productAndListEntry(product, store, quantity, planning, commands)
        }, onQueued = { name = ""; amount = ""; unit = null; focus.clearFocus(); keyboard?.hide() }))
    }
    fun add() = safely {
        if (!model.canPlan) throw TestFailure("Bearbeiten erst bei bestätigter Verbindung und freigeschaltetem Gerät.")
        val p = selected
        if (p == null) { createProduct(); return@safely }
        val operation = commands.add(p.text("id"), store, quantityInput(amount), unit ?: throw TestFailure("Bitte eine Einheit auswählen."), planning)
        val foreign = commands.rows("entries").any { it.get("removed") == JsonPrimitive(false) && it.text("product_id") == p.text("id") && it.nullText("store_id") != store }
        if (foreign) merge = commands.add(p.text("id"), store, quantityInput(amount), unit!!, planning, merge = true)
        else {
            val submittedName = name; val submittedAmount = amount
            model.submit(operation) { queued -> if (queued) {
            chosen = chosen + p.text("id")
            if (name == submittedName && amount == submittedAmount) {
                name = ""; amount = ""; focus.clearFocus(); keyboard?.hide()
            }
        } } }
    }
    OutlinedTextField(name, { name = it }, label = { Text("Artikel") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
    if (name.isNotBlank() && selected == null) {
        for (p in searchProducts(products, name).take(6)) TextButton({ name = p.text("name") }) { Text(p.text("name")) }
        TextButton({ createProduct() }, enabled = model.canPlan) { Text("Neuen Artikel anlegen") }
    }
    OutlinedTextField(amount, { amount = it }, label = { Text("Menge (optional)") }, modifier = Modifier.fillMaxWidth().onFocusChanged { amountFocused = it.isFocused }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal, imeAction = ImeAction.Done), keyboardActions = KeyboardActions(onDone = { focus.clearFocus(); keyboard?.hide(); add() }))
    Choice("Einheit", unit, commands.rows("units").filter { u -> selected?.getAsJsonArray("unit_ids")?.any { it.asString == u.text("id") } == true }.map { it.text("id") to it.text("symbol") }) { unit = it }
    Button({ add() }, enabled = model.canPlan && name.isNotBlank(), modifier = Modifier.fillMaxWidth().bringIntoViewRequester(addTarget)) { Text("Hinzufügen") }
    if (suggestions) SuggestionSwipe({ suggestions = false }) { Card {
        Column(Modifier.fillMaxWidth().padding(12.dp)) {
            Text("Vorschläge", fontWeight = FontWeight.Bold)
            val offered = offeredIds.filter { it !in existingIds && it !in chosen }.mapNotNull { id -> products.firstOrNull { it.text("id") == id } }
            for (pair in offered.chunked(2)) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for (p in pair) SuggestionChip(onClick = { name = p.text("name") }, label = { Text(p.text("name")) }, modifier = Modifier.weight(1f))
            }
            TextButton({ suggestions = false }) { Text("Vorschläge ausblenden") }
        }
    } } else TextButton({ suggestions = true }) { Text("Vorschläge anzeigen") }
    for (edit in model.planningEdits.filter { it.status == "pending" && it.isAddition && it.operation().nullText("store_id") == store }) key(edit.id) {
      PlanningSwipe(model.canPlan && !edit.removed, edit.name,
        { safely { model.editPlanning(edit.id, edit.quantity, edit.unit, true) } }, removalPending = edit.removed) { Card {
        Column(Modifier.fillMaxWidth().padding(12.dp)) {
            Text(edit.name, style = MaterialTheme.typography.titleLarge)
            Text(if (edit.removed) "Entfernung vorgemerkt" else (edit.quantity ?: "Menge offen") + " " + commands.entity("units", edit.unit).text("symbol"))
            Text("Ausstehende eigene Hinzufügung · noch nicht endgültig bestätigt")
            if (!edit.removed) Row {
                TextButton({ show(ShopDialog("pending.quantity", product = edit.id)) }, enabled = model.canPlan) { Text("Menge ändern") }
                TextButton({ model.editPlanning(edit.id, edit.quantity, edit.unit, true) }, enabled = model.canPlan) { Text("Entfernen") }
            }
        }
    }
    } }
    for (e in commands.planned(store).sortedBy { commands.name("products", it.text("product_id")).lowercase() }) key(e.text("entry_id")) {
        val edit = model.planningEdits.lastOrNull { !it.isAddition && it.entryId == e.text("entry_id") && it.status == "pending" }
        val removal = commands.remove(e)
        PlanningSwipe(model.canPlan && edit?.removed != true, commands.name("products", e.text("product_id")),
            { safely { if (edit != null) model.editPlanning(edit.id, edit.quantity, edit.unit, true) else model.submit(removal) } },
            removalPending = e.text("entry_id") in model.pendingRemovalEntryIds) { Card {
        Column(Modifier.fillMaxWidth().padding(12.dp)) {
            Text(commands.name("products", e.text("product_id")), style = MaterialTheme.typography.titleLarge)
            TextButton({ if (edit != null) show(ShopDialog("pending.quantity", product = edit.id)) else show(ShopDialog("entry.quantity", row = e.deepCopy())) }, enabled = model.canPlan && edit?.removed != true) { Text(if (edit != null) (if (edit.removed) "Entfernung vorgemerkt" else (edit.quantity ?: "Menge offen") + " · ausstehend") else commands.quantity(listOf(e))) }
            Row {
                TextButton({ show(ShopDialog("entry.move", row = e.deepCopy())) }, enabled = model.canEdit) { Text("Verschieben / mehr") }
                TextButton({ if (edit != null) model.editPlanning(edit.id, edit.quantity, edit.unit, true) else model.submit(commands.remove(e)) }, enabled = model.canPlan) { Text("Entfernen") }
            }
        }
    }
    } }
    val undo = commands.rows("history").filter { it.nullText("record_type") == "operation" && it.nullText("actor_user_id") == model.session?.account?.uid &&
        it.getAsJsonObject("operation")?.nullText("type")?.startsWith("entry.") == true }.maxByOrNull { it.number("state_version") }
    if (undo != null) TextButton({ model.submit(obj("planning.undo", "operation_id" to undo.text("id"))) }, enabled = model.canEdit) { Text("Letzte Planung rückgängig") }
    merge?.let { operation -> AlertDialog(onDismissRequest = { merge = null }, title = { Text("Artikel ist auch auf einer anderen Liste") },
        text = { Text("Die Quelllisten bleiben getrennt, wenn du nicht ausdrücklich zusammenlegst.") },
        confirmButton = { TextButton({ model.submit(operation) { queued -> if (queued) { merge = null; name = ""; amount = ""; focus.clearFocus(); keyboard?.hide() } } }) { Text("Zusammenlegen") } },
        dismissButton = { TextButton({ val separate = operation.deepCopy().apply { remove("merge_source_revisions") }; model.submit(separate) { queued -> if (queued) { merge = null; name = ""; amount = ""; focus.clearFocus(); keyboard?.hide() } } }) { Text("Getrennt behalten") } }) }
}

@Composable
fun ShoppingStartPanel(starting: Boolean, hasItems: Boolean, canStart: Boolean, hadTrip: Boolean, onStart: () -> Unit) {
    Text(when {
        starting -> "Gemeinsamer Einkauf wird vorbereitet …"
        hadTrip -> "Der gemeinsame Einkauf wurde beendet. Offene Posten bleiben auf ihren Listen."
        hasItems -> "Noch kein aktiver Einkauf. Du kannst ihn jetzt starten."
        else -> "Keine offenen Artikel für dieses Geschäft."
    })
    if (hasItems || starting) Button(onStart, enabled = canStart && !starting) {
        Text(if (starting) "Start noch unbestätigt" else "Einkauf starten")
    }
}

fun conflictText(code: String) = when (code) {
    "LOCAL_DEPENDENCY_CONFLICT" -> "Die Folgeänderung konnte nicht sicher angewendet werden. Bitte den bestätigten Posten prüfen."
    "VERSION_CONFLICT", "SOURCE_CHANGED", "GROUP_CHANGED", "PURCHASE_CHANGED" -> "Der Datenstand wurde zwischenzeitlich geändert."
    "RESTORE_NEWER_STORE_TRIP" -> "In diesem Geschäft wurde bereits ein neuer Einkauf begonnen."
    "RESTORE_TOO_OLD" -> "Seitdem wurden mindestens drei weitere Einkäufe abgeschlossen."
    "TRIP_NOT_ACTIVE" -> "Der Einkauf ist bereits beendet."
    "PERMISSION_DENIED" -> "Die Geräteberechtigung fehlt."
    "TARGET_DUPLICATE" -> "Im Ziel ist der Artikel bereits vorhanden. Bitte das Zusammenlegen ausdrücklich wählen."
    else -> code
}
