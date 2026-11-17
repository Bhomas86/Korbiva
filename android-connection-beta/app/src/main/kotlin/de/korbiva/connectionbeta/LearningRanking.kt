package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import com.google.gson.JsonPrimitive
import java.time.Instant
import java.time.ZoneOffset
import java.util.Locale

/** Only confirmed server history; the completeness marker deliberately fails closed. */
data class LearnedPlan(val id: String, val actor: String, val store: String?, val at: Instant, val products: List<String>)
data class LearnedTrip(val id: String, val store: String, val at: Instant, val products: List<String>)
class LearningRanking(val plans: List<LearnedPlan>, val trips: List<LearnedTrip>) {
    fun suggestions(products: List<JsonObject>, actor: String, store: String?, excluded: Set<String>,
        selected: List<String>, now: Instant): List<JsonObject> {
        val own = plans.filter { it.actor == actor && it.at <= now }.distinctBy { it.id }
        // One captured click is not an informative planning session.
        val useful = own.filter { it.products.distinct().size >= 2 }
        val local = useful.filter { it.store == store }
        val ordered = products.filter { it.text("id") !in excluded }
        if (useful.size < 10) return ordered.sortedBy { it.text("name").lowercase(Locale.ROOT) }
        val strength = ((useful.size - 9).toDouble() / 20).coerceAtMost(1.0)
        fun score(id: String): Double {
            fun frequency(events: List<LearnedPlan>) = events.count { id in it.products }.toDouble() / events.size.coerceAtLeast(1)
            val latest = useful.filter { id in it.products }.maxOfOrNull { it.at }
            val age = latest?.let { java.time.Duration.between(it, now).toDays().coerceAtLeast(0) }
            val recent = age?.let { 1.0 / (1 + it / 30.0) } ?: 0.0
            val before = selected.lastOrNull()
            val transitions = local.filter { before != null && before in it.products }
            val next = if (transitions.size < 3) 0.0 else transitions.count {
                val i = it.products.indexOf(before); i >= 0 && it.products.getOrNull(i + 1) == id
            }.toDouble() / transitions.size
            val month = now.atZone(ZoneOffset.UTC).monthValue
            val seasonal = useful.filter { it.at.atZone(ZoneOffset.UTC).monthValue == month && id in it.products }
            val season = if (seasonal.map { it.at.atZone(ZoneOffset.UTC).year }.distinct().size >= 2) 0.1 else 0.0
            return frequency(useful) + frequency(local) + recent * 0.25 + strength * next + season
        }
        return ordered.sortedWith(compareByDescending<JsonObject> { score(it.text("id")) }
            .thenBy { it.text("name").lowercase(Locale.ROOT) }.thenBy { it.text("id") })
    }
    fun purchaseOrder(store: String): List<String> {
        val local = trips.filter { it.store == store }.distinctBy { it.id }
        if (local.size < 10) return emptyList()
        val positions = mutableMapOf<String, MutableList<Double>>()
        local.forEach { trip -> trip.products.distinct().forEachIndexed { index, id ->
            positions.getOrPut(id) { mutableListOf() }.add(index.toDouble() / (trip.products.size - 1).coerceAtLeast(1))
        } }
        return positions.filterValues { it.size >= 3 }.keys.sortedWith(compareBy<String> { positions.getValue(it).average() }.thenBy { it })
    }
    companion object {
        fun from(commands: ShoppingCommands): LearningRanking {
            val history = commands.rows("history")
            val marker = history.singleOrNull { it.nullText("record_type") == "dataset" }
            val allEvents = history.filter { it.nullText("record_type") == "operation" }
            val cohort = marker?.getAsJsonArray("capabilities")?.any { it.asString == "learning.cohort.v1" } == true
            val since = if (cohort) runCatching { marker!!.number("learning_since_version").takeIf { it > 0 } }.getOrNull() else null
            val owners = marker?.getAsJsonObject("device_owners")
            val events = allEvents.filter { e ->
                val uid = e.nullText("actor_user_id")
                uid != null && owners?.get(e.nullText("device_id"))?.let { it.isJsonPrimitive && it.asJsonPrimitive.isString && it.asString == uid } == true &&
                    (since == null || e.number("state_version") >= since)
            }
            val undone = allEvents.mapNotNull { e -> e.getAsJsonObject("operation")?.takeIf { it.nullText("type") == "planning.undo" }?.nullText("operation_id") }.toSet()
            val plans = if (marker?.get("planning_complete") != JsonPrimitive(true) && since == null) emptyList() else events.filter {
                it.get("planning_capture") == JsonPrimitive(true) && it.nullText("id") !in undone && it.nullText("actor_user_id") != null && it.nullText("planning_session_id") != null
            }.groupBy { Triple(it.text("actor_user_id"), it.text("planning_session_id"), it.getAsJsonObject("operation").nullText("store_id")) }.mapNotNull { (key, values) ->
                runCatching {
                    val ordered = values.sortedBy { it.number("state_version") }
                    LearnedPlan(key.second + ":" + key.third, key.first, key.third, parseServerInstant(ordered.last().text("at")),
                        ordered.map { it.getAsJsonObject("operation").text("product_id") }.distinct())
                }.getOrNull()
            }
            val trips = if (marker?.get("purchases_complete") != JsonPrimitive(true) && since == null) emptyList() else commands.rows("trips").filter { it.text("state") == "closed" }.mapNotNull { trip ->
                runCatching {
                    val startedInCohort = since == null || events.any { e ->
                        val op = e.getAsJsonObject("operation")
                        op.nullText("type") == "trip.start" && op.nullText("trip_id") == trip.text("id")
                    }
                    val parts = commands.purchases(trip.text("id")).sortedBy { it.number("check_order") }
                    val trustedUids = owners?.entrySet()?.map { it.value.asString }?.toSet() ?: emptySet()
                    if (!startedInCohort || trip.get("is_final") != JsonPrimitive(true) || parts.isEmpty() || parts.any { it.nullText("checked_by") !in trustedUids || since != null && it.number("check_order") < since }) null else
                        LearnedTrip(trip.text("id"), trip.text("store_id"), parseServerInstant(trip.text("finished_at")), parts.map { it.text("product_id") }.distinct())
                }.getOrNull()
            }
            return LearningRanking(plans, trips)
        }
    }
}
