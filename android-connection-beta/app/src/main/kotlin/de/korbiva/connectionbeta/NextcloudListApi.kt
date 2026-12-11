package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.util.UUID

internal data class NativeCatalogItem(val id: String, val name: String, val symbol: String? = null)
internal data class NativeListItem(
    val id: String, val name: String, val storeId: String?, val quantity: String?, val unitId: String?, val revision: Long
)
internal data class NativeList(
    val dataset: String, val version: Long, val items: List<NativeListItem>,
    val stores: List<NativeCatalogItem> = emptyList(),
    val products: List<NativeCatalogItem> = emptyList(),
    val units: List<NativeCatalogItem> = emptyList(),
)
internal data class NativeListReceipt(val status: String, val version: Long?)

internal class NextcloudListApi(secret: LoginSecret, wire: Wire) {
    private val api = NextcloudOcsApi(secret, "korbiva", wire, maxResponseBytes = 3_145_728)

    fun read(): NativeList {
        val data = api.call("list/planning")
        val dataset = data.text("dataset").also { if (!it.matches(datasetPattern)) StrictJson.bad() }
        val version = data.number("version")
        val stores = catalog(data, "stores", 100)
        val products = catalog(data, "products", 500)
        val units = catalog(data, "units", 100)
        val storeIds = stores.map { it.id }.toSet()
        val unitIds = units.map { it.id }.toSet()
        val rows = data.ocsArray("items")
        if (rows.size() > 500) StrictJson.bad()
        val items = rows.map {
            if (!it.isJsonObject) StrictJson.bad()
            val item = it.asJsonObject
            val store = item.optionalText("store_id")
            val unit = item.optionalText("unit_id")
            val quantity = item.optionalText("quantity")
            val revision = item.number("revision")
            if (store != null && store !in storeIds || unit != null && unit !in unitIds || revision < 1 ||
                quantity != null && quantityInput(quantity) != quantity) StrictJson.bad()
            NativeListItem(item.entityId(), item.label(), store, quantity, unit, revision)
        }
        if (items.map { it.id }.toSet().size != items.size) StrictJson.bad()
        return NativeList(dataset, version, items, stores, products, units)
    }

    private fun catalog(data: JsonObject, key: String, limit: Int): List<NativeCatalogItem> {
        val rows = data.ocsArray(key)
        if (rows.size() > limit) StrictJson.bad()
        val result = rows.map {
            if (!it.isJsonObject) StrictJson.bad()
            val item = it.asJsonObject
            val symbol = if (key == "units") item.text("symbol") else null
            if (symbol != null && (!validName(symbol) || symbol.codePointCount(0, symbol.length) > 16)) StrictJson.bad()
            NativeCatalogItem(item.entityId(), item.label(), symbol)
        }
        if (result.map { it.id }.toSet().size != result.size) StrictJson.bad()
        return result
    }

    private fun JsonObject.entityId() = text("id").also { if (!it.matches(idPattern)) StrictJson.bad() }
    private fun JsonObject.label() = text("name").also { if (!validName(it)) StrictJson.bad() }
    private fun JsonObject.optionalText(key: String) = if (get(key)?.isJsonNull == true) null else text(key)

    fun add(body: String): NativeListReceipt {
        val request = StrictJson.parse(body, 2048)
        val id = request.entityId()
        val route = if (request.has("operation")) "list/planning" else "list/items"
        val (http, data) = api.exchange(route, body, setOf(409))
        if (data.text("id") != id) StrictJson.bad()
        val status = data.text("status")
        return when {
            http == 200 && status == "confirmed" -> NativeListReceipt(status, data.number("version"))
            http == 409 && status in setOf("dataset_changed", "operation_conflict", "list_full", "entry_changed", "unknown_store", "unknown_unit", "already_exists", "catalog_full") -> NativeListReceipt(status, null)
            else -> StrictJson.bad()
        }
    }

    companion object {
        private val datasetPattern = Regex("[0-9a-f]{64}")
        private val idPattern = Regex("[0-9a-f]{32}")

        fun validName(name: String): Boolean =
            name.isNotBlank() && name == name.trim() && name.codePointCount(0, name.length) <= 120 && name.none(Char::isISOControl)

        fun command(dataset: String, operation: JsonObject): String {
            require(dataset.matches(datasetPattern))
            return JsonObject().apply {
                addProperty("dataset", dataset)
                addProperty("id", UUID.randomUUID().toString().replace("-", ""))
                add("operation", operation)
            }.toString()
        }
    }
}
