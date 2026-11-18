package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.time.Instant

/** Metadata and pure joins; network requests stay in the foreground model. */
object HistoryRepository {
    fun index(raw: String, snapshot: Snapshot): JsonObject {
        val current = snapshot.partitionedCurrent ?: StrictJson.bad()
        val value = PartitionedSnapshots.resource(raw, PartitionedSnapshots.reference(current, "archive_index"), snapshot.dataset!!)
        if (value.keySet() != setOf("schema_version", "dataset", "marker", "months", "learning_generation", "invalidated_at_version") ||
            value.getAsJsonObject("marker") != snapshot.data.getAsJsonArray("history").firstOrNull { it.asJsonObject.nullText("record_type") == "dataset" }) StrictJson.bad()
        value.number("invalidated_at_version")
        if (!value.text("learning_generation").matches(Regex("[0-9a-f]{64}"))) StrictJson.bad()
        val refs = value.get("months")?.takeIf { it.isJsonArray }?.asJsonArray ?: StrictJson.bad()
        val paths = refs.map { ResourceReference.parse(it.asJsonObject).path.also { p -> if (!p.startsWith("archive/") || p == "archive/index.json") StrictJson.bad() } }
        if (paths.distinct().size != paths.size || paths.size > 1200) StrictJson.bad()
        return value
    }
    fun months(index: JsonObject): List<ResourceReference> = index.getAsJsonArray("months").map { ResourceReference.parse(it.asJsonObject) }.sortedByDescending { it.path }
    fun month(raw: String, ref: ResourceReference, snapshot: Snapshot): JsonObject {
        val value = PartitionedSnapshots.resource(raw, ref, snapshot.dataset!!)
        if (value.keySet() != setOf("schema_version", "dataset", "month", "data") ||
            value.text("month") != ref.path.removePrefix("archive/").removeSuffix(".json")) StrictJson.bad()
        val data = value.getAsJsonObject("data") ?: StrictJson.bad()
        if (data.keySet() != setOf("entries", "trips", "purchased_entries", "history")) StrictJson.bad()
        val complete = data.deepCopy().apply {
            for (k in listOf("stores", "products", "units")) add(k, snapshot.data.get(k).deepCopy())
            add("presence", JsonArray())
            getAsJsonArray("history").add(snapshot.data.getAsJsonArray("history").first { it.asJsonObject.nullText("record_type") == "dataset" }.deepCopy())
        }
        DomainContract.validate(complete)
        return data
    }
    fun view(snapshot: Snapshot, archives: List<JsonObject>): Snapshot {
        val result = snapshot.json.deepCopy()
        val data = result.getAsJsonObject("data")
        for (kind in listOf("entries", "trips", "purchased_entries", "history")) {
            val key = if (kind == "entries") "entry_id" else "id"
            val merged = linkedMapOf<String, JsonObject>()
            archives.forEach { archive -> archive.getAsJsonArray(kind).forEach { merged[it.asJsonObject.text(key)] = it.asJsonObject } }
            data.getAsJsonArray(kind).forEach { merged[it.asJsonObject.text(key)] = it.asJsonObject }
            data.add(kind, JsonArray().apply { merged.values.forEach { add(it.deepCopy()) } })
        }
        DomainContract.validate(data)
        return snapshot.copy(json = result)
    }
}

data class LearningCache(val succeededAt: Long, val generation: String, val version: Long, val ranking: LearningRanking)
object WeeklyLearning {
    const val WEEK_MILLIS = 7L * 24 * 60 * 60 * 1000
    private val gson = com.google.gson.Gson()
    fun key(secret: LoginSecret, uid: String, dataset: String) = sha256(syncNamespace(secret, uid, dataset) + "\u0000weekly-learning-v1")
    fun read(store: ResourceStore, key: String): LearningCache? = runCatching {
        val j = StrictJson.parse(store.get(key) ?: return@runCatching null)
        val plans = j.getAsJsonArray("plans").map { e -> e.asJsonObject.let {
            LearnedPlan(it.text("id"), it.text("actor"), it.nullText("store"), parseServerInstant(it.text("at")), it.getAsJsonArray("products").map { p -> p.asString }) } }
        val trips = j.getAsJsonArray("trips").map { e -> e.asJsonObject.let {
            LearnedTrip(it.text("id"), it.text("store"), parseServerInstant(it.text("at")), it.getAsJsonArray("products").map { p -> p.asString }) } }
        LearningCache(j.number("succeeded_at"), j.text("generation"), j.number("version"), LearningRanking(plans, trips))
    }.getOrNull()
    fun due(cache: LearningCache?, generation: String, now: Long) = cache == null ||
        now >= cache.succeededAt && now - cache.succeededAt >= WEEK_MILLIS && generation != cache.generation
    fun usable(cache: LearningCache?, index: JsonObject): LearningRanking =
        if (cache != null && index.number("invalidated_at_version") <= cache.version) cache.ranking else LearningRanking(emptyList(), emptyList())
    fun save(store: ResourceStore, key: String, cache: LearningCache) {
        val value = JsonObject().apply {
            addProperty("succeeded_at", cache.succeededAt); addProperty("generation", cache.generation); addProperty("version", cache.version)
            add("plans", JsonArray().apply { cache.ranking.plans.forEach { p -> add(JsonObject().apply {
                addProperty("id", p.id); addProperty("actor", p.actor); addProperty("store", p.store); addProperty("at", p.at.toString())
                add("products", JsonArray().apply { p.products.forEach { add(it) } }) }) } })
            add("trips", JsonArray().apply { cache.ranking.trips.forEach { t -> add(JsonObject().apply {
                addProperty("id", t.id); addProperty("store", t.store); addProperty("at", t.at.toString())
                add("products", JsonArray().apply { t.products.forEach { add(it) } }) }) } })
        }
        store.put(key, value.toString())
    }
}
