package de.korbiva.connectionbeta

import com.google.gson.*
import java.math.BigDecimal
import java.math.RoundingMode
import java.util.UUID

fun freshId() = UUID.randomUUID().toString().replace("-", "")
fun obj(type: String, vararg fields: Pair<String, Any?>): JsonObject = JsonObject().apply {
    addProperty("type", type)
    for ((key, value) in fields) add(key, when (value) {
        null -> JsonNull.INSTANCE
        is JsonElement -> value.deepCopy()
        is Number -> JsonPrimitive(value)
        is Boolean -> JsonPrimitive(value)
        is Iterable<*> -> JsonArray().apply { value.forEach { add(it.toString()) } }
        else -> JsonPrimitive(value.toString())
    })
}
fun JsonObject.text(key: String): String = StrictJson.text(this, key)
fun JsonObject.number(key: String): Long = StrictJson.integer(this, key)
fun JsonObject.nullText(key: String): String? = get(key)?.takeUnless { it.isJsonNull }?.asString
fun quantityInput(value: String): String? {
    if (value.isBlank()) return null
    val normalized = value.trim().replace(',', '.')
    if (!normalized.matches(Regex("(?:0|[1-9][0-9]*)(?:\\.[0-9]{1,6})?"))) throw TestFailure("Bitte eine positive Menge mit höchstens sechs Nachkommastellen eingeben.")
    val number = normalized.toBigDecimal()
    if (number <= BigDecimal.ZERO || number > BigDecimal("999999999")) throw TestFailure("Die Menge muss größer als null sein und im gültigen Bereich liegen.")
    return number.stripTrailingZeros().toPlainString()
}

class ShoppingCommands(
    val snapshot: Snapshot,
    private val decimalSeparator: Char = '.',
    private val unspecified: String = "Menge offen",
) {
    fun rows(kind: String): List<JsonObject> = snapshot.data.getAsJsonArray(kind).map { it.asJsonObject }
    fun entity(kind: String, id: String) = rows(kind).firstOrNull { it.nullText("id") == id } ?: throw TestFailure("Der Eintrag ist nicht mehr vorhanden.")
    fun name(kind: String, id: String?) = rows(kind).firstOrNull { it.nullText("id") == id }?.nullText("name") ?: "Unbekannt"
    fun open(store: String?): List<JsonObject> = rows("entries").filter { it.get("removed") == JsonPrimitive(false) &&
        if (store == null) it.text("list_scope") == "general" else it.text("list_scope") == "general" || it.nullText("store_id") == store }
    fun planned(store: String?) = rows("entries").filter { it.get("removed") == JsonPrimitive(false) &&
        (if (store == null) it.text("list_scope") == "general" else it.nullText("store_id") == store) }
    fun tripFor(store: String) = rows("trips").firstOrNull { it.text("store_id") == store && it.text("state") == "active" }
    fun purchases(trip: String, product: String? = null) = rows("purchased_entries").filter {
        it.text("trip_id") == trip && it.text("status") != "cancelled" && (product == null || it.text("product_id") == product) }
    fun guards(rows: List<JsonObject>, id: String = "id") = JsonObject().apply { rows.forEach { addProperty(it.text(id), it.number("revision")) } }
    fun start(store: String) = obj("trip.start", "trip_id" to freshId(), "store_id" to store)
    fun check(trip: String, product: String): JsonObject {
        val t = entity("trips", trip)
        if (t.text("state") != "active") throw TestFailure("Der gemeinsame Einkauf wurde bereits beendet.")
        val sources = open(t.text("store_id")).filter { it.text("product_id") == product }
        if (sources.isEmpty()) throw TestFailure("Dieser Artikel ist nicht mehr offen.")
        return obj("trip.check_group", "trip_id" to trip, "expected_revision" to t.number("revision"), "product_id" to product,
            "source_revisions" to guards(sources, "entry_id"))
    }
    fun undo(trip: String, product: String) = obj("trip.undo_group", "trip_id" to trip, "expected_revision" to entity("trips", trip).number("revision"),
        "product_id" to product, "purchase_revisions" to guards(purchases(trip, product)))
    fun finish(trip: String): JsonObject {
        val t = entity("trips", trip)
        return obj("trip.finish", "trip_id" to trip, "expected_revision" to t.number("revision"),
            "open_source_revisions" to guards(open(t.text("store_id")), "entry_id"), "purchase_revisions" to guards(purchases(trip)))
    }
    fun restore(trip: String) = obj("trip.restore", "trip_id" to trip, "expected_revision" to entity("trips", trip).number("revision"))
    fun restoreBlockReason(trip: String): String? {
        val selected = rows("trips").firstOrNull { it.text("id") == trip }
            ?: return "Der Einkauf ist noch nicht vollständig geladen."
        if (selected.text("state") != "closed") return "Dieser Einkauf ist nicht abgeschlossen."
        if (rows("trips").any { it.text("store_id") == selected.text("store_id") &&
            it.number("creation_ordinal") > selected.number("creation_ordinal") })
            return "Für dieses Geschäft wurde bereits ein neuerer Einkauf begonnen."
        val ordinal = selected.get("first_completion_ordinal")?.takeUnless { it.isJsonNull }?.asLong ?: 0L
        if (rows("trips").count { (it.get("first_completion_ordinal")?.takeUnless { v -> v.isJsonNull }?.asLong ?: 0L) > ordinal } >= 3)
            return "Nach diesem Einkauf wurden bereits drei weitere Einkäufe abgeschlossen."
        return null
    }
    fun add(product: String, store: String?, quantity: String?, unit: String, planning: String, merge: Boolean = false): JsonObject = obj("entry.add",
        "entry_id" to freshId(), "product_id" to product, "list_scope" to if (store == null) "general" else "store",
        "store_id" to store, "quantity" to quantity, "unit_id" to unit, "planning_session_id" to planning).apply {
        if (merge) add("merge_source_revisions", guards(rows("entries").filter { it.get("removed") == JsonPrimitive(false) &&
            it.text("product_id") == product && (it.text("list_scope") != (if (store == null) "general" else "store") || it.nullText("store_id") != store) }, "entry_id"))
    }
    fun remove(entry: JsonObject) = obj("entry.remove", "entry_id" to entry.text("entry_id"), "expected_revision" to entry.number("revision"))
    fun setQuantity(entry: JsonObject, quantity: String?, unit: String) = obj("entry.quantity.set", "entry_id" to entry.text("entry_id"),
        "expected_revision" to entry.number("revision"), "quantity" to quantity, "unit_id" to unit)
    fun move(entry: JsonObject, store: String?, mode: String, amount: String?, merge: Boolean) = obj("entry.move", "entry_id" to entry.text("entry_id"),
        "expected_revision" to entry.number("revision"), "destination_scope" to if (store == null) "general" else "store", "store_id" to store,
        "mode" to mode, "target_duplicate" to if (merge) "merge" else "ask", "split_amount" to amount, "new_entry_id" to freshId())
    fun partial(trip: String, product: String, amounts: JsonObject): JsonObject = check(trip, product).apply {
        addProperty("type", "trip.buy_partial"); add("source_amounts", amounts.deepCopy())
    }
    fun returnPartial(trip: String, amounts: JsonObject): JsonObject = obj("trip.return_partial", "trip_id" to trip,
        "expected_revision" to entity("trips", trip).number("revision"), "source_amounts" to amounts,
        "purchase_revisions" to guards(purchases(trip).filter { amounts.has(it.text("id")) }))
    fun quantity(rows: List<JsonObject>, purchased: Boolean = false): String {
        if (rows.isEmpty()) return ""
        val units = rows.map { if (purchased) it.getAsJsonObject("unit_snapshot") else entity("units", it.text("unit_id")) }
        if (rows.all { it.nullText("quantity") != null } && units.map { it.text("compatibility_key") }.distinct().size == 1) {
            val base = rows.zip(units).fold(BigDecimal.ZERO) { sum, (e,u) -> sum + e.text("quantity").toBigDecimal() * u.text("base_factor").toBigDecimal() }
            val display = MetricUnits.display(base, units, rows("units")) ?: units[0]
            val qty = runCatching { base.divide(display.text("base_factor").toBigDecimal()).stripTrailingZeros().toPlainString() }.getOrNull()
            if (qty != null) return "${qty.replace('.', decimalSeparator)} ${display.text("symbol")}"
        }
        return rows.zip(units).joinToString(" + ") { (e,u) -> e.nullText("quantity")?.let { "${it.replace('.', decimalSeparator)} ${u.text("symbol")}" } ?: unspecified }
    }
    fun allocate(trip: String, product: String, total: String): JsonObject {
        val sources = open(entity("trips", trip).text("store_id")).filter { it.text("product_id") == product }.sortedBy { if (it.text("list_scope") == "store") 0 else 1 }
        if (sources.isEmpty() || sources.any { it.nullText("quantity") == null }) throw TestFailure("Bitte die Quellanteile im Detail auswählen.")
        val units = sources.map { entity("units", it.text("unit_id")) }
        if (units.map { it.text("compatibility_key") }.distinct().size != 1) throw TestFailure("Unterschiedliche Einheiten: bitte die Quellanteile auswählen.")
        var remaining = total.toBigDecimal() * units[0].text("base_factor").toBigDecimal()
        val result = JsonObject()
        for ((source, unit) in sources.zip(units)) {
            if (remaining <= BigDecimal.ZERO) break
            val factor = unit.text("base_factor").toBigDecimal()
            val taken = remaining.min(source.text("quantity").toBigDecimal() * factor)
            val amount = taken.divide(factor, 6, RoundingMode.UNNECESSARY)
            result.addProperty(source.text("entry_id"), amount.stripTrailingZeros().toPlainString())
            remaining -= taken
        }
        if (remaining > BigDecimal.ZERO) throw TestFailure("Die Teilmenge überschreitet die offene Menge.")
        return result
    }
}
