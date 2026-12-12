package de.korbiva.connectionbeta

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.google.gson.*
import java.text.Normalizer

@Composable fun ShoppingDialog(spec: ShopDialog, model: ConnectionModel, commands: ShoppingCommands,
    dismiss: () -> Unit, send: (JsonObject) -> Unit) {
    val labels = appStrings()
    val decimal = LocalDecimalSeparator.current
    var error by remember(spec) { mutableStateOf<String?>(null) }
    fun safely(make: () -> JsonObject) {
        try { send(make()) } catch (e: Exception) { error = (e as? TestFailure)?.safeMessage ?: labels.text(R.string.bitte_die_eingabe_prufen) }
    }
    if (spec.kind == "pending.quantity") {
        val edit = model.planningEdits.firstOrNull { it.id == spec.product } ?: return
        var quantity by remember(spec) { mutableStateOf(edit.quantity?.let(decimal::format).orEmpty()) }
        var unit by remember(spec) { mutableStateOf(edit.unit) }
        val source = edit.operation()
        val product = source.nullText("product_id")?.let { id -> commands.rows("products").firstOrNull { it.text("id") == id } }
        val allowed = product?.getAsJsonArray("unit_ids")?.map { it.asString } ?: listOf(edit.unit)
        AlertDialog(onDismissRequest = dismiss, title = { Text(edit.name) }, text = { Column {
            OutlinedTextField(quantity, { quantity = it }, label = { Text(labels.text(R.string.menge_optional)) }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
            Choice(labels.text(R.string.einheit), unit, commands.rows("units").filter { it.text("id") in allowed }.map { it.text("id") to it.text("symbol") }) { unit = it ?: unit }
            error?.let { Text(labels.notice(it), color = MaterialTheme.colorScheme.error) }
        } }, confirmButton = { TextButton({ try {
            model.editPlanning(edit.id, quantityInput(quantity), unit, false, dismiss)
        } catch (e: TestFailure) { error = e.safeMessage } }, enabled = model.canPlan) { Text(labels.text(R.string.anderung_vormerken)) } }, dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
        return
    }
    when (spec.kind) {
        "store.logo" -> StoreLogoDialog(spec.row!!, model, dismiss, send)
        "finish", "finish.local", "restore" -> {
            val old = spec.snapshot?.let { ShoppingCommands(it) } ?: commands
            val t = old.rows("trips").firstOrNull { it.nullText("id") == spec.trip }
            if (t == null) {
                AlertDialog(onDismissRequest = dismiss, title = { Text(labels.text(R.string.einkauf_nicht_geladen)) },
                    text = { Text(labels.text(R.string.bitte_den_dialog_schliessen_und_den_einkauf_erneut_offnen)) },
                    confirmButton = { TextButton(dismiss) { Text(labels.text(R.string.schliessen)) } })
                return
            }
            if (spec.kind == "finish.local") {
                val view = ShoppingPreview.from(old, t.text("id"), model.pendingOperations)
                val bought = (old.purchases(t.text("id")).map { it.text("product_id") } + view.pending.keys).distinct().size
                val open = view.open.map { it.text("product_id") }.distinct().size
                AlertDialog(onDismissRequest = dismiss, title = { Text(labels.text(R.string.einkauf_abschliessen_2)) },
                    text = { Text(labels.text(R.string.gekauft_offen_nder_abschluss_wird_lokal_gespeichert_und_nach_den, bought, open)) },
                    confirmButton = { TextButton({ send(obj("trip.finish.request", "trip_id" to spec.trip)) }, enabled = model.canPlan) { Text(labels.text(R.string.gemeinsam_abschliessen)) } },
                    dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
                return
            }
            AlertDialog(onDismissRequest = dismiss, title = { Text(if (spec.kind == "finish") labels.text(R.string.einkauf_abschliessen_2) else labels.text(R.string.einkauf_wiederherstellen_2)) },
                text = { Text(if (spec.kind == "finish") labels.text(R.string.gekauft_offen_noffene_artikel_bleiben_auf_ihren_listen_der_abschl, old.purchases(t.text("id")).map { it.text("product_id") }.distinct().size, old.open(t.text("store_id")).map { it.text("product_id") }.distinct().size)
                    else labels.text(R.string.dieselbe_gemeinsame_sitzung_wird_erneut_geoffnet_gekaufte_artikel)) },
                confirmButton = { TextButton({ send(spec.operation!!) }, enabled = model.canEdit) { Text(if (spec.kind == "finish") labels.text(R.string.gemeinsam_abschliessen) else labels.text(R.string.wiederherstellen)) } },
                dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
        }
        "entry.quantity", "entry.move" -> {
            val row = spec.row!!
            var amount by remember(spec) { mutableStateOf(row.nullText("quantity")?.let(decimal::format).orEmpty()) }
            var unit by remember(spec) { mutableStateOf<String?>(row.text("unit_id")) }
            var destination by remember(spec) { mutableStateOf<String?>(if (row.nullText("store_id") == null) commands.rows("stores").firstOrNull()?.text("id") else null) }
            var mode by remember { mutableStateOf<String?>("move") }
            var merge by remember { mutableStateOf(false) }
            val latest = commands.rows("entries").firstOrNull { it.text("entry_id") == row.text("entry_id") }
            val stale = latest == null || latest.number("revision") != row.number("revision")
            val product = commands.entity("products", row.text("product_id"))
            AlertDialog(onDismissRequest = dismiss, title = { Text(if (spec.kind == "entry.quantity") labels.text(R.string.menge_andern) else labels.text(R.string.artikel_verschieben)) },
                text = { Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(commands.name("products", row.text("product_id")))
                    if (spec.kind == "entry.move") {
                        Choice(labels.text(R.string.ziel), destination, listOf(null to labels.text(R.string.allgemein)) + commands.rows("stores").map { it.text("id") to it.text("name") }) { destination = it }
                        Choice(labels.text(R.string.aktion), mode, listOf("move" to labels.text(R.string.verschieben), "copy" to labels.text(R.string.kopieren), "split" to labels.text(R.string.teilmenge_verschieben))) { mode = it }
                        Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(merge, { merge = it }); Text(labels.text(R.string.mit_vorhandenem_zielposten_zusammenlegen)) }
                    }
                    if (spec.kind == "entry.quantity" || mode == "split") OutlinedTextField(amount, { amount = it }, label = { Text(labels.text(R.string.menge_optional)) }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                    if (spec.kind == "entry.quantity") Choice(labels.text(R.string.einheit), unit, commands.rows("units").filter { u -> product.getAsJsonArray("unit_ids").any { it.asString == u.text("id") } }.map { it.text("id") to it.text("symbol") }) { unit = it }
                    if (stale) Text(labels.text(R.string.dieser_posten_wurde_inzwischen_geandert_bitte_schliessen_und_den), color = MaterialTheme.colorScheme.error)
                    error?.let { Text(labels.notice(it), color = MaterialTheme.colorScheme.error) }
                } },
                confirmButton = { TextButton({ safely {
                    if (spec.kind == "entry.quantity") commands.setQuantity(row, quantityInput(amount), unit ?: throw TestFailure(labels.text(R.string.bitte_einheit_wahlen)))
                    else commands.move(row, destination, mode!!, if (mode == "split") quantityInput(amount) ?: throw TestFailure(labels.text(R.string.bitte_eine_teilmenge_eingeben)) else null, merge)
                } }, enabled = model.canPlan && !stale) { Text(labels.text(R.string.speichern)) } }, dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
        }
        "purchase.partial", "purchase.return" -> {
            val old = ShoppingCommands(spec.snapshot!!)
            val returning = spec.kind == "purchase.return"
            val sources = if (returning) old.purchases(spec.trip!!, spec.product) else old.open(old.entity("trips", spec.trip!!).text("store_id")).filter { it.text("product_id") == spec.product }.sortedBy { if (it.text("list_scope") == "store") 0 else 1 }
            val idKey = if (returning) "id" else "entry_id"
            var manual by remember { mutableStateOf(returning || sources.any { it.nullText("quantity") == null }) }
            var total by remember { mutableStateOf("") }
            val amounts = remember { mutableStateMapOf<String, String>() }
            val unspecified = remember { mutableStateMapOf<String, Boolean>() }
            AlertDialog(onDismissRequest = dismiss, title = { Text(if (returning) labels.text(R.string.teilmenge_zuruckgeben) else labels.text(R.string.artikeldetails_teilkauf)) },
                text = { Column(Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(old.name("products", spec.product))
                    if (!returning) Row(verticalAlignment = Alignment.CenterVertically) { Checkbox(manual, { manual = it }); Text(labels.text(R.string.quellanteile_selbst_auswahlen)) }
                    if (!manual) {
                        val u = old.entity("units", sources.first().text("unit_id"))
                        OutlinedTextField(total, { total = it }, label = { Text(labels.text(R.string.gekaufte_menge, u.text("symbol"))) }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                        Text(labels.text(R.string.zuerst_geschaft_dann_allgemein_herkunft_bleibt_getrennt_erhalten))
                    } else for (source in sources) {
                        val id = source.text(idKey)
                        val unit = if (returning) source.getAsJsonObject("unit_snapshot") else old.entity("units", source.text("unit_id"))
                        Text(if (source.text("list_scope") == "general") labels.text(R.string.allgemein) else old.name("stores", source.nullText("store_id")))
                        if (source.nullText("quantity") == null) Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(unspecified[id] == true, { unspecified[id] = it }); Text(if (returning) labels.text(R.string.unbezifferten_anteil_vollstandig_zuruckgeben) else labels.text(R.string.unbezifferten_anteil_vollstandig_kaufen))
                        } else OutlinedTextField(amounts[id] ?: "", { amounts[id] = it }, label = { Text(labels.text(R.string.anteil_hochstens, unit.text("symbol"), decimal.format(source.text("quantity")))) }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
                    }
                    error?.let { Text(labels.notice(it), color = MaterialTheme.colorScheme.error) }
                } }, confirmButton = { TextButton({ safely {
                    val selected = if (!manual) old.allocate(spec.trip, spec.product!!, quantityInput(total) ?: throw TestFailure(labels.text(R.string.bitte_eine_teilmenge_eingeben))) else JsonObject().apply {
                        for ((id, value) in amounts) quantityInput(value)?.let { addProperty(id, it) }
                        for ((id, yes) in unspecified) if (yes) add(id, JsonNull.INSTANCE)
                        if (size() == 0) throw TestFailure(labels.text(R.string.bitte_mindestens_einen_anteil_auswahlen))
                    }
                    if (returning) old.returnPartial(spec.trip, selected) else old.partial(spec.trip, spec.product!!, selected)
                } }, enabled = model.canEdit) { Text(if (returning) labels.text(R.string.zuruckgeben) else labels.text(R.string.teilkauf_bestatigen)) } }, dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
        }
        else -> CatalogDialog(spec, model, commands, dismiss, send)
    }
}

private fun normalizedName(s: String) = Normalizer.normalize(s, Normalizer.Form.NFC).trim().replace(Regex("\\s+"), " ")

@Composable private fun CatalogDialog(spec: ShopDialog, model: ConnectionModel, commands: ShoppingCommands, dismiss: () -> Unit, send: (JsonObject) -> Unit) {
    val labels = appStrings()
    val rename = spec.kind.endsWith("rename")
    val unitsEdit = spec.kind == "product.units"
    val table = if (spec.kind.startsWith("store")) "stores" else "products"
    val current = spec.row?.let { row -> model.catalogRows(table).firstOrNull { it.text("id") == row.text("id") } }
    var text by remember(spec) { mutableStateOf(spec.row?.text("name") ?: spec.initialName) }
    var original by remember(spec) { mutableStateOf(text) }
    var revision by remember(spec) { mutableStateOf(spec.row?.number("revision") ?: 0) }
    var symbol by remember { mutableStateOf("") }
    var unit by remember(spec) { mutableStateOf<String?>(spec.row?.nullText("default_unit_id")) }
    var selected by remember(spec) { mutableStateOf(spec.row?.getAsJsonArray("unit_ids")?.map { it.asString }?.toSet() ?: emptySet()) }
    var error by remember { mutableStateOf<String?>(null) }
    val stale = current != null && current.number("revision") != revision
    LaunchedEffect(current?.number("revision"), current?.text("name")) {
        if (!unitsEdit && current != null && (text == original || normalizedName(text) == current.text("name"))) {
            text = current.text("name"); original = text; revision = current.number("revision")
        }
    }
    AlertDialog(onDismissRequest = dismiss, title = { Text(when { rename -> labels.text(R.string.namen_andern); unitsEdit -> labels.text(R.string.artikeleinheiten); spec.kind == "store.create" -> labels.text(R.string.geschaft_anlegen); spec.kind == "unit.create" -> labels.text(R.string.einheit_anlegen); else -> labels.text(R.string.produkt_anlegen) }) },
        text = { Column(Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (!unitsEdit) OutlinedTextField(text, { text = it }, label = { Text(labels.text(R.string.name)) }, singleLine = true)
            if (spec.kind == "unit.create") OutlinedTextField(symbol, { symbol = it }, label = { Text(labels.text(R.string.kurzel_z_b_stk)) }, singleLine = true)
            if (spec.kind == "product.create" || unitsEdit) {
                if (unitsEdit && unit != null) TextButton({ selected = selected + MetricUnits.compatible(unit!!, model.catalogRows("units")) }) { Text(labels.text(R.string.kompatible_metrische_einheiten_erganzen)) }
                if (unitsEdit) for (u in model.catalogRows("units")) Row(verticalAlignment = Alignment.CenterVertically) {
                    val id = u.text("id")
                    val required = id in model.requiredProductUnits(spec.row!!.text("id"))
                    Checkbox(id in selected, { yes ->
                        selected = if (yes) selected + MetricUnits.compatible(id, model.catalogRows("units")) else selected - id
                        if (unit !in selected) unit = selected.sorted().firstOrNull()
                    }, enabled = !required, modifier = Modifier.semantics { contentDescription = labels.text(R.string.einheit_2, u.text("name")) })
                    Text(u.text("name") + if (required) " · bereits verwendet" else "")
                }
                Choice(labels.text(R.string.standardeinheit), unit, model.catalogRows("units").filter { !unitsEdit || it.text("id") in selected }.map { it.text("id") to it.text("name") }) { unit = it }
            }
            if (stale) {
                Text(labels.text(R.string.dieser_stand_wurde_inzwischen_geandert_dein_entwurf_bleibt_erhalt), color = MaterialTheme.colorScheme.error)
                TextButton({
                    revision = current!!.number("revision"); text = current.text("name"); original = text
                    if (unitsEdit) { selected = current.getAsJsonArray("unit_ids").map { it.asString }.toSet(); unit = current.text("default_unit_id") }
                }) { Text(labels.text(R.string.aktuellen_stand_ubernehmen)) }
                TextButton({
                    revision = current!!.number("revision"); original = current.text("name")
                    if (unitsEdit) selected = selected + current.getAsJsonArray("unit_ids").map { it.asString }
                }) { Text(labels.text(R.string.meinen_entwurf_fur_diesen_stand_beibehalten)) }
            }
            error?.let { Text(labels.notice(it), color = MaterialTheme.colorScheme.error) }
        } }, confirmButton = { TextButton({
            try {
                val label = normalizedName(text)
                if (!unitsEdit && label.isBlank()) throw TestFailure(labels.text(R.string.bitte_einen_namen_eingeben))
                val operation = when {
                    rename -> obj(spec.kind, "id" to spec.row!!.text("id"), "expected_revision" to revision, "name" to label)
                    unitsEdit -> obj("product.units.set", "id" to spec.row!!.text("id"), "expected_revision" to revision, "unit_ids" to selected.sorted(), "default_unit_id" to (unit?.takeIf { it in selected } ?: throw TestFailure(labels.text(R.string.bitte_gultige_standardeinheit_auswahlen))))
                    spec.kind == "product.create" -> obj(spec.kind, "id" to freshId(), "name" to label, "unit_ids" to MetricUnits.compatible(unit ?: throw TestFailure(labels.text(R.string.bitte_eine_einheit_auswahlen)), model.catalogRows("units")), "default_unit_id" to unit)
                    spec.kind == "unit.create" -> obj(spec.kind, "id" to freshId(), "name" to label, "symbol" to symbol.trim(), "compatibility_key" to freshId(), "base_factor" to "1")
                    else -> obj("store.create", "id" to freshId(), "name" to label)
                }
                send(operation)
            } catch (e: Exception) { error = (e as? TestFailure)?.safeMessage ?: labels.text(R.string.bitte_die_eingabe_prufen) }
        }, enabled = model.canPlan && !stale) { Text(labels.text(R.string.speichern)) } }, dismissButton = { TextButton(dismiss) { Text(labels.text(R.string.abbrechen)) } })
}
