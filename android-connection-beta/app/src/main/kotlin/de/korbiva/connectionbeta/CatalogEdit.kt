package de.korbiva.connectionbeta

import androidx.room.Entity
import com.google.gson.JsonObject

@Entity(tableName = "catalog_edit", primaryKeys = ["namespace", "family", "objectId"])
data class CatalogEdit(val namespace: String, val family: String, val objectId: String,
    val base: String, val wish: String, val sent: String, val revision: Long,
    val wireId: String?, val status: String = "pending")

fun catalogFamily(operation: JsonObject): String? = when (operation.text("type")) {
    "product.create", "product.rename", "product.units.set" -> "product"
    "store.create", "store.rename" -> "store"
    "unit.create" -> "unit"
    else -> null
}

fun catalogFields(operation: JsonObject): JsonObject = JsonObject().apply {
    val keys = when (operation.text("type")) {
        "product.create" -> listOf("name", "unit_ids", "default_unit_id")
        "product.units.set" -> listOf("unit_ids", "default_unit_id")
        "unit.create" -> listOf("name", "symbol", "compatibility_key", "base_factor")
        else -> listOf("name")
    }
    for (key in keys) add(key, operation.get(key)?.deepCopy() ?: StrictJson.bad())
}

fun mergeCatalogWish(previous: String, operation: JsonObject): String = StrictJson.parse(previous).apply {
    for ((key, value) in catalogFields(operation).entrySet()) add(key, value.deepCopy())
}.toString().also { if (it.toByteArray(Charsets.UTF_8).size > 16384) throw TestFailure("Dieser Entwurf ist zu groß.") }

fun remainingCatalogWish(edit: CatalogEdit): JsonObject {
    val sent = StrictJson.parse(edit.sent)
    return StrictJson.parse(edit.wish).apply { for (key in keySet().toList()) if (get(key) == sent.get(key)) remove(key) }
}

/** Only a receipt-bound own revision can create another absolute operation. */
fun nextCatalogOperation(edit: CatalogEdit, row: JsonObject): JsonObject? {
    val remaining = remainingCatalogWish(edit)
    if (remaining.size() == 0) return null
    if (row.text("id") != edit.objectId || row.number("revision") != edit.revision || edit.revision < 1)
        throw TestFailure("Der Eintrag wurde inzwischen anderweitig geändert. Bitte den Entwurf prüfen.")
    if (remaining.has("name")) return obj("${edit.family}.rename", "id" to edit.objectId,
        "expected_revision" to edit.revision, "name" to remaining.text("name"))
    if (edit.family != "product") throw TestFailure("Diese Folgeänderung ist nicht verfügbar.")
    return obj("product.units.set", "id" to edit.objectId, "expected_revision" to edit.revision,
        "unit_ids" to (remaining.get("unit_ids") ?: row.get("unit_ids")),
        "default_unit_id" to (remaining.get("default_unit_id") ?: row.get("default_unit_id")))
}

/** Local drafts overlay only catalog views, never the confirmed snapshot. */
fun catalogRows(snapshot: Snapshot, edits: List<CatalogEdit>, table: String): List<JsonObject> {
    val rows = snapshot.data.getAsJsonArray(table).map { it.asJsonObject.deepCopy() }.associateBy { it.text("id") }.toMutableMap()
    for (edit in edits.filter { it.status == "pending" && it.family + "s" == table }) {
        val row = rows[edit.objectId] ?: StrictJson.parse(edit.base)
        for ((key, value) in StrictJson.parse(edit.wish).entrySet()) row.add(key, value.deepCopy())
        row.addProperty("revision", edit.revision)
        rows[edit.objectId] = row
    }
    return rows.values.toList()
}

fun outboxOperations(items: List<OutboxItem>): List<JsonObject> = items.map {
    StrictJson.parse(String(it.bytes, Charsets.UTF_8)).getAsJsonObject("operation")
}

fun pendingStartStores(operations: List<JsonObject>): Set<String> = operations
    .filter { it.text("type") == "trip.start" }.map { it.text("store_id") }.toSet()

fun allowedWithPending(operation: JsonObject): Boolean = catalogFamily(operation) != null || operation.text("type") in
    setOf("entry.add", "entry.quantity.set", "entry.remove", "entry.move", "trip.start", "trip.check_group", "trip.undo_group", "trip.buy_partial", "trip.return_partial", "trip.finish.request")
