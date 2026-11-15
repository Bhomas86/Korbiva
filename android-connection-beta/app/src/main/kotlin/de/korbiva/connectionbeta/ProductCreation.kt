package de.korbiva.connectionbeta

import com.google.gson.JsonObject

/** One durable local batch; the server confirms each operation separately. */
fun productAndListEntry(product: JsonObject, store: String?, quantity: String?, planning: String, commands: ShoppingCommands): List<JsonObject> {
    if (product.text("type") != "product.create") throw TestFailure("Ungültige Produktanlage.")
    return listOf(product.deepCopy(), commands.add(product.text("id"), store, quantity,
        product.text("default_unit_id"), planning))
}

fun productConflictLabel(conflict: SyncConflict, conflicts: List<SyncConflict>): String {
    val op = conflict.operation?.let { runCatching { StrictJson.parse(it).getAsJsonObject("operation") }.getOrNull() } ?: return ""
    val name = op.nullText("name") ?: op.nullText("product_id")?.let { id -> conflicts.mapNotNull { c ->
        c.operation?.let { runCatching { StrictJson.parse(it).getAsJsonObject("operation") }.getOrNull() }
    }.firstOrNull { it.nullText("id") == id }?.nullText("name") }
    return name?.let { "„$it“: " } ?: ""
}

data class ProductListLine(val name: String, val quantity: String?, val unit: String, val store: String?)
fun pendingProductLines(items: List<OutboxItem>, snapshot: Snapshot? = null): List<ProductListLine> {
    val operations = items.map { StrictJson.parse(String(it.bytes, Charsets.UTF_8)).getAsJsonObject("operation") }
    val confirmed = snapshot?.data?.getAsJsonArray("products")?.map { it.asJsonObject } ?: emptyList()
    val products = (confirmed + operations.filter { it.text("type") == "product.create" }).associateBy { it.text("id") }
    return operations.filter { it.text("type") == "entry.add" && products.containsKey(it.text("product_id")) }.map {
        ProductListLine(products.getValue(it.text("product_id")).text("name"), it.nullText("quantity"), it.text("unit_id"), it.nullText("store_id"))
    }
}
