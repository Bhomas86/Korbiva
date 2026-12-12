package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.time.Instant

internal data class NativeTrip(
    val id: String, val storeId: String?, val store: String, val state: String, val revision: Long,
    val finished: Instant?, val finishedBy: String?, val productCount: Int,
)
internal data class NativePurchase(val id: String, val productId: String, val name: String, val quantity: String?, val unit: String?, val revision: Long)
internal data class NativeCheckout(val version: Long, val trip: NativeTrip, val purchases: List<NativePurchase>)
internal data class NativeArchive(val trips: List<NativeTrip>, val next: Long?)

internal const val GENERAL_ARCHIVE_FILTER = "general"

private val nativeIdPattern = Regex("[0-9a-f]{32}")
private val generationPattern = Regex("[0-9]+:[0-9]+")
internal fun String.nativeId() = also { if (!matches(nativeIdPattern)) StrictJson.bad() }
internal fun String.nativeGeneration() = also { if (!matches(generationPattern) || length > 39) StrictJson.bad() }

internal object NativeCheckoutProtocol {
    private fun version(data: JsonObject, dataset: String): Long {
        if (data.text("dataset") != dataset) StrictJson.bad()
        return data.number("version")
    }

    fun detail(data: JsonObject, dataset: String, id: String): NativeCheckout {
        val version = version(data, dataset)
        val trip = trip(data.ocsObject("trip"))
        if (trip.id != id) StrictJson.bad()
        val purchases = rows(data, "purchases", 1000).map {
            val quantity = it.optional("quantity")
            if (quantity != null && !quantity.matches(Regex("(?:0|[1-9][0-9]{0,11})(?:\\.[0-9]{1,9})?"))) StrictJson.bad()
            val unit = it.get("unit_snapshot")?.takeUnless { value -> value.isJsonNull }?.let { _ -> it.ocsObject("unit_snapshot").label("symbol") }
            NativePurchase(it.text("id").nativeId(), it.text("product_id").nativeId(), it.label("product_name_fallback"),
                quantity, unit, it.positive("revision"))
        }
        if (purchases.map { it.id }.distinct().size != purchases.size || trip.state == "cancelled" && purchases.isNotEmpty()) StrictJson.bad()
        return NativeCheckout(version, trip, purchases)
    }

    fun archive(data: JsonObject, dataset: String, cursor: Long, store: String?): NativeArchive {
        val version = version(data, dataset)
        val next = data.get("next")?.takeUnless { it.isJsonNull }?.let { data.positive("next") }
        val trips = trips(data, "trips", 30)
        if (trips.any { it.state != "closed" || store != null && (it.storeId ?: GENERAL_ARCHIVE_FILTER) != store } || next != null && (next > version || cursor > 0 && next >= cursor || trips.isEmpty())) StrictJson.bad()
        return NativeArchive(trips, next)
    }

    fun learning(data: JsonObject, dataset: String, actor: String): LearningCache {
        val version = version(data, dataset)
        val generation = data.text("generation").nativeGeneration()
        val plans = rows(data, "plans", 1200).map {
            val store = it.optional("store")?.nativeId()
            val id = it.text("id")
            if (id.substringBefore(':').nativeId() + ":" + (store ?: "general") != id) StrictJson.bad()
            LearnedPlan(id, actor, store, parseServerInstant(it.text("at")), products(it))
        }
        val trips = rows(data, "trips", 1200).map {
            LearnedTrip(it.text("id").nativeId(), it.text("store").nativeId(), parseServerInstant(it.text("at")), products(it))
        }
        if (plans.map { it.id }.distinct().size != plans.size || trips.map { it.id }.distinct().size != trips.size) StrictJson.bad()
        return LearningCache(System.currentTimeMillis(), generation, version, LearningRanking(plans, trips))
    }

    fun trips(data: JsonObject, key: String, limit: Int): List<NativeTrip> = rows(data, key, limit).map(::trip).also {
        if (it.map { trip -> trip.id }.distinct().size != it.size) StrictJson.bad()
    }

    private fun trip(row: JsonObject): NativeTrip {
        val state = row.text("state")
        val finished = row.optional("finished_at")?.let(::parseServerInstant)
        val count = if (row.has("product_count")) row.positive("product_count") else 0
        if (state !in setOf("active", "closed", "cancelled") || state == "closed" && (finished == null || count < 1)
            || state == "cancelled" && (finished == null || count != 0L) || count > 1000) StrictJson.bad()
        if (!row.has("store_id")) StrictJson.bad()
        return NativeTrip(row.text("id").nativeId(), row.optional("store_id")?.nativeId(), row.label("store_name_fallback"),
            state, row.positive("revision"), finished, row.optional("finished_by"), count.toInt())
    }

    private fun products(row: JsonObject): List<String> = row.ocsArray("products").also {
        if (it.size() !in 1..500) StrictJson.bad()
    }.map { if (!it.isJsonPrimitive || !it.asJsonPrimitive.isString) StrictJson.bad() else it.asString.nativeId() }.also {
        if (it.distinct().size != it.size) StrictJson.bad()
    }

    private fun rows(data: JsonObject, key: String, limit: Int): List<JsonObject> = data.ocsArray(key).also {
        if (it.size() > limit) StrictJson.bad()
    }.map { if (!it.isJsonObject) StrictJson.bad() else it.asJsonObject }

    private fun JsonObject.optional(key: String) = get(key)?.takeUnless { it.isJsonNull }?.let { text(key) }
    private fun JsonObject.label(key: String) = text(key).also { if (!NextcloudListApi.validName(it)) StrictJson.bad() }
    private fun JsonObject.positive(key: String) = number(key).also { if (it < 1) StrictJson.bad() }
}

internal fun nativeRevisions(values: Map<String, Long>): JsonObject = JsonObject().apply {
    values.forEach { (id, revision) -> addProperty(id, revision) }
}

internal fun nativeCheck(trip: NativeTrip, groups: Map<String, Map<String, Long>>) = obj("trip.check",
    "trip_id" to trip.id, "expected_revision" to trip.revision, "groups" to JsonArray().apply {
        groups.forEach { (product, sources) -> add(JsonObject().apply {
            addProperty("product_id", product)
            add("expected_sources", nativeRevisions(sources))
        }) }
    })

internal fun nativeBuyPartial(trip: NativeTrip, product: String, sources: Map<String, Long>, amounts: Map<String, String?>) =
    obj("trip.buy_partial", "trip_id" to trip.id, "expected_revision" to trip.revision, "product_id" to product,
        "expected_sources" to nativeRevisions(sources), "source_amounts" to JsonObject().apply {
            amounts.forEach { (id, amount) -> addProperty(id, amount) }
        })

internal fun nativeVerifiedRanking(cache: LearningCache?, list: NativeList): LearningRanking {
    if (cache == null || cache.version > list.version || list.learningGeneration == null) {
        return LearningRanking(emptyList(), emptyList())
    }
    val trips = cache.ranking.trips.filter { (list.learningInvalidations[it.store] ?: 0) <= cache.version }
    return LearningRanking(cache.ranking.plans, trips)
}
