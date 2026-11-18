package de.korbiva.connectionbeta

import com.google.gson.*
import java.math.BigDecimal

/** Validate the whole confirmed projection before it can replace a usable local view. */
object DomainContract {
    private val hex = Regex("[0-9a-f]{32}")
    private fun id(value: String): String { if (!hex.matches(value)) StrictJson.bad(); return value }
    private fun revision(row: JsonObject) { if (row.number("revision") < 1) StrictJson.bad() }
    private fun text(row: JsonObject, key: String): String = row.text(key).also { if (it.isBlank() || it.length > 512) StrictJson.bad() }
    private fun decimal(value: JsonElement?, zero: Boolean = false): BigDecimal? {
        if (value == null) StrictJson.bad()
        if (value.isJsonNull) return null
        if (!value.isJsonPrimitive || !value.asJsonPrimitive.isString || !value.asString.matches(Regex("(?:0|[1-9][0-9]*)(?:\\.[0-9]{1,9})?"))) StrictJson.bad()
        val result = value.asString.toBigDecimal()
        if (result < BigDecimal.ZERO || !zero && result == BigDecimal.ZERO || result > BigDecimal("999999999000")) StrictJson.bad()
        return result
    }
    private fun unit(row: JsonObject) { id(row.text("id")); revision(row); text(row,"name"); text(row,"symbol"); text(row,"compatibility_key"); if (decimal(row.get("base_factor")) == null) StrictJson.bad() }
    fun validate(data: JsonObject) {
        fun rows(kind: String, key: String = "id"): Map<String, JsonObject> {
            val values = data.getAsJsonArray(kind).map {
                if (!it.isJsonObject) StrictJson.bad()
                val row = it.asJsonObject
                id(row.text(key)) to row
            }
            if (values.map { it.first }.distinct().size != values.size) StrictJson.bad()
            return values.toMap()
        }
        val stores = rows("stores").also { it.values.forEach { r ->
            revision(r); text(r,"name")
            r.get("logo")?.takeUnless { it.isJsonNull }?.let { if (!it.isJsonObject || !LogoReference.valid(it.asJsonObject)) StrictJson.bad() }
            r.get("website")?.takeUnless { it.isJsonNull }?.let {
                if (!it.isJsonPrimitive || !it.asJsonPrimitive.isString) StrictJson.bad()
                try { LogoReference.website(it.asString) } catch (_: Exception) { StrictJson.bad() }
            }
        } }
        val units = rows("units").also { it.values.forEach(::unit) }
        val products = rows("products").also { values -> values.values.forEach { r ->
            revision(r); text(r,"name")
            val ids = r.get("unit_ids")?.takeIf { it.isJsonArray }?.asJsonArray?.map { if (!it.isJsonPrimitive || !it.asJsonPrimitive.isString) StrictJson.bad(); id(it.asString) } ?: StrictJson.bad()
            if (ids.isEmpty() || ids.distinct().size != ids.size || ids.any { it !in units } || r.text("default_unit_id") !in ids) StrictJson.bad()
        } }
        val entries = rows("entries", "entry_id")
        fun origin(r: JsonObject) {
            if (r.text("product_id") !in products) StrictJson.bad()
            if (r.text("list_scope") == "general") { if (r.get("store_id")?.isJsonNull != true) StrictJson.bad() }
            else if (r.text("list_scope") != "store" || r.text("store_id") !in stores) StrictJson.bad()
        }
        for (r in entries.values) {
            revision(r); origin(r); decimal(r.get("quantity"))
            val u = r.text("unit_id")
            if (u !in units || products.getValue(r.text("product_id")).getAsJsonArray("unit_ids").none { it.asString == u }) StrictJson.bad()
            val removed = r.get("removed")
            if (removed?.isJsonPrimitive != true || !removed.asJsonPrimitive.isBoolean) StrictJson.bad()
        }
        val trips = rows("trips")
        val activeStores = mutableSetOf<String>()
        for (r in trips.values) {
            revision(r)
            if (r.text("store_id") !in stores || r.text("state") !in listOf("active","closed","ended_empty")) StrictJson.bad()
            if (r.text("state") == "active" && !activeStores.add(r.text("store_id"))) StrictJson.bad()
        }
        for (r in rows("purchased_entries").values) {
            revision(r); origin(r)
            if (r.text("trip_id") !in trips || r.text("source_entry_id") !in entries || r.text("status") !in listOf("checked","archived","cancelled")) StrictJson.bad()
            decimal(r.get("quantity"), r.text("status") == "cancelled")
            unit(r.getAsJsonObject("unit_snapshot") ?: StrictJson.bad())
        }
        for (r in rows("history").values) {
            if (r.text("record_type") !in listOf("dataset", "operation")) StrictJson.bad()
            if (r.text("record_type") == "dataset") {
                r.get("capabilities")?.let { caps ->
                    if (!caps.isJsonArray || caps.asJsonArray.any { !it.isJsonPrimitive || !it.asJsonPrimitive.isString }) StrictJson.bad()
                }
                r.get("device_owners")?.let { owners ->
                    if (!owners.isJsonObject) StrictJson.bad()
                    owners.asJsonObject.entrySet().forEach { (device, uid) ->
                        id(device)
                        if (!uid.isJsonPrimitive || !uid.asJsonPrimitive.isString || uid.asString.isBlank()) StrictJson.bad()
                    }
                }
                for (flag in listOf("planning_complete", "purchases_complete")) r.get(flag)?.let {
                    if (!it.isJsonPrimitive || !it.asJsonPrimitive.isBoolean) StrictJson.bad()
                }
                r.get("learning_since_version")?.let { if (r.number("learning_since_version") < 1) StrictJson.bad() }
                if (r.getAsJsonArray("capabilities")?.any { it.asString == "learning.cohort.v1" } == true && !r.has("learning_since_version")) StrictJson.bad()
            }
            if (r.text("record_type") == "operation") {
                r.get("actor_user_id")?.takeUnless { it.isJsonNull }?.let { if (!it.isJsonPrimitive || !it.asJsonPrimitive.isString) StrictJson.bad() }
                val operation = r.get("operation")?.takeIf { it.isJsonObject }?.asJsonObject ?: StrictJson.bad()
                text(operation, "type"); if (r.number("state_version") < 1) StrictJson.bad()
            }
        }
        for (r in rows("presence").values) {
            if (r.text("trip_id") !in trips) StrictJson.bad()
            id(r.text("device_id")); text(r,"actor_user_id"); text(r,"initials")
            if (r.get("active") != JsonPrimitive(true)) StrictJson.bad()
            parseServerInstant(r.text("last_seen_at")); parseServerInstant(r.text("expires_at"))
        }
    }
}
