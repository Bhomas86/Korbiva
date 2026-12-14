package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.util.UUID
import java.util.Base64
import java.security.MessageDigest

internal data class NativeLogo(val sha256: String, val bytes: Int) {
    fun decode(encoded: String): ByteArray? {
        if (encoded.length > (StoreLogos.DETAILED_LIMIT + 2) / 3 * 4) return null
        val raw = try { Base64.getDecoder().decode(encoded) } catch (_: IllegalArgumentException) { return null }
        if (raw.size != bytes) return null
        val digest = MessageDigest.getInstance("SHA-256").digest(raw).joinToString("") { "%02x".format(it) }
        return raw.takeIf { digest == sha256 }
    }
}

internal data class NativeCatalogItem(
    val id: String, val name: String, val symbol: String? = null, val revision: Long = 1,
    val website: String? = null, val logo: NativeLogo? = null, val defaultUnitId: String? = null,
)
internal data class NativeListItem(
    val id: String, val name: String, val storeId: String?, val quantity: String?, val unitId: String?, val revision: Long,
    val productId: String? = null
)
internal data class NativeList(
    val dataset: String, val version: Long, val items: List<NativeListItem>,
    val stores: List<NativeCatalogItem> = emptyList(),
    val products: List<NativeCatalogItem> = emptyList(),
    val units: List<NativeCatalogItem> = emptyList(),
    val activeTrips: List<NativeTrip> = emptyList(),
    val learningGeneration: String? = null,
    val learningInvalidations: Map<String, Long> = emptyMap(),
    val supportsGeneralCheckout: Boolean = false,
    val supportsPartialPurchase: Boolean = false,
    val supportsCheckoutCancel: Boolean = false,
    val supportsEntryRemoval: Boolean = false,
    val supportsCatalogEditing: Boolean = false,
    val supportsDetailedLogos: Boolean = false,
    val supportsProductCreationUnit: Boolean = false,
) {
    fun follows(previous: NativeList): Boolean {
        if (dataset != previous.dataset) return true
        if (version < previous.version) return false
        if (version > previous.version || this == previous) return true
        val previousCapabilities = copy(
            supportsPartialPurchase = supportsPartialPurchase && previous.supportsPartialPurchase,
            supportsCheckoutCancel = supportsCheckoutCancel && previous.supportsCheckoutCancel,
            supportsEntryRemoval = supportsEntryRemoval && previous.supportsEntryRemoval,
            supportsCatalogEditing = supportsCatalogEditing && previous.supportsCatalogEditing,
            supportsDetailedLogos = supportsDetailedLogos && previous.supportsDetailedLogos,
            supportsProductCreationUnit = supportsProductCreationUnit && previous.supportsProductCreationUnit,
            stores = if (supportsDetailedLogos && !previous.supportsDetailedLogos) stores.map { store ->
                if ((store.logo?.bytes ?: 0) > StoreLogos.LIMIT) store.copy(logo = null) else store
            } else stores,
        )
        if (previousCapabilities == previous) return true
        if (!previous.supportsGeneralCheckout && supportsGeneralCheckout && previousCapabilities.copy(
                supportsGeneralCheckout = false, activeTrips = activeTrips.filter { it.storeId != null }) == previous) return true
        return previous.learningGeneration == null && learningGeneration != null && activeTrips.isEmpty() &&
            previous.items == items.map { it.copy(productId = null) } && previous.stores == stores &&
            previous.products == products && previous.units == units
    }
}
internal data class NativeListReceipt(val status: String, val version: Long?, val code: String? = null)

internal class NextcloudListApi(secret: LoginSecret, wire: Wire) {
    private val api = NextcloudOcsApi(secret, "korbiva", wire, maxResponseBytes = MAX_RESPONSE_BYTES,
        additionalHeaders = mapOf("X-Korbiva-General-Checkout" to "1", "X-Korbiva-Detailed-Logos" to "1"))

    fun read(): NativeList = readConfirmed().first

    fun readConfirmed(): Pair<NativeList, String> {
        val data = api.call("list/planning")
        return decodeList(data) to data.toString()
    }

    fun add(body: String): NativeListReceipt {
        val request = StrictJson.parse(body, MAX_REQUEST_BYTES)
        val id = request.text("id").also { if (!it.matches(idPattern)) StrictJson.bad() }
        val route = if (request.has("operation")) "list/planning" else "list/items"
        val (http, data) = api.exchange(route, body, setOf(409))
        if (data.text("id") != id) StrictJson.bad()
        val status = data.text("status")
        return when {
            http == 200 && status == "confirmed" -> NativeListReceipt(status, data.number("version"))
            http == 409 && status in setOf("dataset_changed", "operation_conflict", "list_full", "entry_changed",
                "unknown_store", "unknown_unit", "already_exists", "catalog_full", "store_changed", "product_changed") -> NativeListReceipt(status, null)
            http == 409 && status == "checkout_conflict" -> NativeListReceipt(status, null, data.text("code"))
            else -> StrictJson.bad()
        }
    }

    fun checkout(dataset: String, id: String): NativeCheckout = NativeCheckoutProtocol.detail(api.call("list/checkout/${id.nativeId()}"), dataset, id)

    fun archive(dataset: String, cursor: Long, store: String?): NativeArchive {
        val filter = when (store) {
            null -> "all"
            GENERAL_ARCHIVE_FILTER -> GENERAL_ARCHIVE_FILTER
            else -> store.nativeId()
        }
        return NativeCheckoutProtocol.archive(api.call("list/archive/$cursor/$filter"), dataset, cursor, store)
    }

    fun learning(dataset: String, actor: String): LearningCache = NativeCheckoutProtocol.learning(api.call("list/learning"), dataset, actor)

    fun logo(storeId: String, expected: NativeLogo): String {
        if (!storeId.matches(idPattern) || !expected.sha256.matches(datasetPattern)) StrictJson.bad()
        val data = api.call("list/logos/$storeId/${expected.sha256}")
        val encoded = data.text("png_base64")
        if (data.text("sha256") != expected.sha256 || data.number("bytes") != expected.bytes.toLong() ||
            expected.decode(encoded) == null) StrictJson.bad()
        return encoded
    }

    companion object {
        private const val MAX_RESPONSE_BYTES = 3_145_728
        fun cached(raw: String): NativeList = decodeList(StrictJson.parse(raw, MAX_RESPONSE_BYTES))

        private fun decodeList(data: JsonObject): NativeList {
            val dataset = data.text("dataset").also { if (!it.matches(datasetPattern)) StrictJson.bad() }
            val version = data.number("version")
            val stores = catalog(data, "stores", 100)
            val products = catalog(data, "products", 500)
            val units = catalog(data, "units", 100)
            val productIds = products.map { it.id }.toSet()
            val storeIds = stores.map { it.id }.toSet()
            val unitIds = units.map { it.id }.toSet()
            if (products.any { it.defaultUnitId != null && it.defaultUnitId !in unitIds }) StrictJson.bad()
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
                val product = item.get("product_id")?.let { item.text("product_id") }
                if (product != null && product !in productIds) StrictJson.bad()
                NativeListItem(item.entityId(), item.label(), store, quantity, unit, revision, product)
            }
            if (items.map { it.id }.toSet().size != items.size) StrictJson.bad()
            val generation = data.get("learning_generation")?.let { data.text("learning_generation").nativeGeneration() }
            val active = if (generation == null) emptyList() else NativeCheckoutProtocol.trips(data, "active_trips", 100)
            val generalCheckout = data.capability("general_checkout")
            val partialPurchase = data.capability("partial_purchase")
            if (active.any { it.state != "active" || (it.storeId?.let { id -> id !in storeIds } ?: !generalCheckout) } || active.map { it.storeId }.distinct().size != active.size ||
                generation != null && items.any { it.productId == null }) StrictJson.bad()
            val invalidations = if (generation == null) emptyMap() else data.ocsObject("learning_invalidations").let { invalidations ->
                invalidations.keySet().associateWith { key ->
                    if (key !in storeIds) StrictJson.bad()
                    invalidations.number(key).also { if (it !in 1..version) StrictJson.bad() }
                }
            }
            return NativeList(dataset, version, items, stores, products, units, active, generation, invalidations,
                generalCheckout, partialPurchase, data.capability("cancel_checkout"), data.capability("entry_removal"),
                data.capability("catalog_editing"), data.capability("detailed_logos"),
                data.capability("product_creation_unit"))
        }

        private fun JsonObject.capability(key: String) = get(key)?.let {
            if (!it.isJsonPrimitive || !it.asJsonPrimitive.isBoolean) StrictJson.bad()
            it.asBoolean
        } ?: false

        private fun catalog(data: JsonObject, key: String, limit: Int): List<NativeCatalogItem> {
            val rows = data.ocsArray(key)
            if (rows.size() > limit) StrictJson.bad()
            val result = rows.map {
                if (!it.isJsonObject) StrictJson.bad()
                val item = it.asJsonObject
                val symbol = if (key == "units") item.text("symbol") else null
                if (symbol != null && (!validName(symbol) || symbol.codePointCount(0, symbol.length) > 16)) StrictJson.bad()
                val revision = if (key == "stores" || item.has("revision")) item.number("revision") else 1L
                val defaultUnitId = if (key == "products" && item.has("default_unit_id")) item.optionalText("default_unit_id") else null
                val website = item.get("website")?.takeUnless { it.isJsonNull }?.let { item.text("website") }
                val logo = item.get("logo")?.takeUnless { it.isJsonNull }?.let {
                    val reference = item.ocsObject("logo")
                    val hash = reference.text("sha256")
                    val bytes = reference.number("bytes")
                    if (!hash.matches(datasetPattern) || bytes !in 1..StoreLogos.DETAILED_LIMIT.toLong()) StrictJson.bad()
                    NativeLogo(hash, bytes.toInt())
                }
                if (revision < 1 || website != null && website.length > 512) StrictJson.bad()
                NativeCatalogItem(item.entityId(), item.label(), symbol, revision, website, logo, defaultUnitId)
            }
            if (result.map { it.id }.toSet().size != result.size) StrictJson.bad()
            return result
        }

        private fun JsonObject.entityId() = text("id").also { if (!it.matches(idPattern)) StrictJson.bad() }
        private fun JsonObject.label() = text("name").also { if (!validName(it)) StrictJson.bad() }
        private fun JsonObject.optionalText(key: String) = if (get(key)?.isJsonNull == true) null else text(key)

        const val MAX_REQUEST_BYTES = 65_536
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
