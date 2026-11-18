package de.korbiva.connectionbeta

import com.google.gson.JsonNull
import com.google.gson.JsonObject
import java.math.BigDecimal

/** Rendering only. The confirmed snapshot and immutable requests stay untouched. */
data class ShoppingPreview(val open: List<JsonObject>, val pending: Map<String, List<JsonObject>>) {
    companion object {
        fun from(commands: ShoppingCommands, trip: String, operations: List<JsonObject>): ShoppingPreview {
            val store = commands.entity("trips", trip).text("store_id")
            val open = commands.open(store).associate { it.text("entry_id") to it.deepCopy() }.toMutableMap()
            val pending = linkedMapOf<String, MutableList<JsonObject>>()
            for (operation in operations.filter { it.nullText("trip_id") == trip && it.text("type") in setOf("trip.check_group", "trip.buy_partial") }) {
                val product = operation.text("product_id")
                val guards = operation.getAsJsonObject("source_revisions") ?: continue
                val sources = open.values.filter { it.text("product_id") == product }
                if (sources.isEmpty() || commands.guards(sources, "entry_id") != guards) continue
                val proposed = mutableListOf<Pair<JsonObject, String?>>()
                var valid = true
                for (source in sources) {
                    val quantity = source.nullText("quantity")
                    val bought = if (operation.text("type") == "trip.check_group") quantity
                        else operation.getAsJsonObject("source_amounts")?.get(source.text("entry_id"))?.let { if (it.isJsonNull) null else it.asString }
                    if (operation.text("type") == "trip.buy_partial" && operation.getAsJsonObject("source_amounts")?.has(source.text("entry_id")) != true) continue
                    if ((quantity == null) != (bought == null) || bought != null && (bought.toBigDecimal() <= BigDecimal.ZERO || bought.toBigDecimal() > quantity!!.toBigDecimal())) { valid = false; break }
                    proposed.add(source to bought)
                }
                if (!valid) continue
                for ((source, bought) in proposed) {
                    val remainder = if (bought == null) BigDecimal.ZERO else source.text("quantity").toBigDecimal() - bought.toBigDecimal()
                    if (remainder == BigDecimal.ZERO || remainder.compareTo(BigDecimal.ZERO) == 0) open.remove(source.text("entry_id"))
                    else { source.addProperty("quantity", remainder.stripTrailingZeros().toPlainString()); source.addProperty("revision", source.number("revision")+1) }
                    pending.getOrPut(product) { mutableListOf() }.add(JsonObject().apply {
                        if (bought == null) add("quantity", JsonNull.INSTANCE) else addProperty("quantity", bought)
                        add("unit_snapshot", commands.entity("units", source.text("unit_id")).deepCopy())
                    })
                }
            }
            return ShoppingPreview(open.values.toList(), pending)
        }
    }
}
