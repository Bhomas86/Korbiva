package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant

/** Artificial twenty-trip history, never claimed as household observations. */
class LearningRankingTest {
    private val now = Instant.parse("2026-11-16T12:00:00Z")
    private fun product(id: String, name: String) = JsonObject().apply { addProperty("id", id); addProperty("name", name) }
    private val products = listOf(product("milk", "Milch"), product("bread", "Brot"), product("apple", "Apfel"), product("rice", "Reis"))
    private fun plans(count: Int, actor: String = "a", order: List<String> = listOf("milk", "bread", "rice")) =
        (1..count).map { LearnedPlan("$actor-$it", actor, "market", now.minusSeconds(it * 86400L), order) }
    private fun rank(ranking: LearningRanking, actor: String = "a", store: String? = "market", excluded: Set<String> = emptySet(), selected: List<String> = emptyList()) =
        ranking.suggestions(products, actor, store, excluded, selected, now).map { it.text("id") }
    @Test fun ninePlansAndIncompleteHistoryUseAlphabeticalFallback() {
        assertEquals(listOf("apple", "bread", "milk", "rice"), rank(LearningRanking(plans(9), emptyList())))
        val fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        val ranking = LearningRanking.from(ShoppingCommands(Contract.snapshot(fixture.getAsJsonObject("initial").toString())))
        assertTrue(ranking.plans.isEmpty()); assertTrue(ranking.trips.isEmpty())
    }
    @Test fun twentyPlansLearnPersonalTransitionsAndNeverSuggestExistingProducts() {
        val ranking = LearningRanking(plans(20) + plans(20, "b", listOf("rice", "milk", "bread")), emptyList())
        assertEquals("bread", rank(ranking, selected = listOf("milk"), excluded = setOf("milk")).first())
        assertEquals("milk", rank(ranking, actor = "b", selected = listOf("rice"), excluded = setOf("rice")).first())
        assertFalse("milk" in rank(ranking, excluded = setOf("milk")))
        assertEquals(listOf("apple", "bread", "milk", "rice"), rank(ranking, actor = "unknown"))
    }
    @Test fun duplicatesSingleClickSessionsAndFutureEventsCannotInventTenPlans() {
        val nine = plans(9)
        val ranking = LearningRanking(nine + nine + listOf(LearnedPlan("single", "a", "market", now, listOf("milk")),
            LearnedPlan("future", "a", "market", now.plusSeconds(1), listOf("milk", "bread"))), emptyList())
        assertEquals("apple", rank(ranking).first())
    }
    @Test fun storeSpecificOrderDoesNotLeakBetweenChains() {
        val a = plans(10)
        val b = plans(10).map { it.copy(id = "other-${it.id}", store = "other", products = listOf("rice", "milk", "bread")) }
        val ranking = LearningRanking(a + b, emptyList())
        assertEquals("rice", rank(ranking, selected = listOf("bread"), excluded = setOf("bread")).first())
        assertEquals("milk", rank(ranking, store = "other", selected = listOf("rice"), excluded = setOf("rice")).first())
    }
    @Test fun twentyFinalTripsLearnOneSharedOrderAndDeduplicateRestoredTripIds() {
        val trips = (1..20).map { LearnedTrip("trip$it", "market", now, listOf("milk", "bread", "rice")) }
        assertEquals(listOf("milk", "bread", "rice"), LearningRanking(emptyList(), trips).purchaseOrder("market"))
        assertEquals(emptyList<String>(), LearningRanking(emptyList(), trips).purchaseOrder("other"))
        val nine = trips.take(9)
        assertEquals(emptyList<String>(), LearningRanking(emptyList(), nine + nine).purchaseOrder("market"))
    }
    @Test fun prospectiveCohortFiltersOldUnboundAndUndoneEventsWithoutChangingCompleteFlags() {
        val fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        val raw = fixture.getAsJsonObject("initial").deepCopy()
        val history = raw.getAsJsonObject("data").getAsJsonArray("history")
        val marker = history.first { it.asJsonObject.text("record_type") == "dataset" }.asJsonObject
        marker.getAsJsonArray("capabilities").add("learning.cohort.v1")
        marker.addProperty("learning_since_version", 100)
        val device = fixture.text("device_id"); val actor = fixture.text("actor_uid")
        val product = raw.getAsJsonObject("data").getAsJsonArray("products")[0].asJsonObject.text("id")
        fun captured(id: Int, version: Int, bound: Boolean = true): JsonObject = JsonObject().apply {
            addProperty("id", "%032x".format(id)); addProperty("record_type", "operation")
            addProperty("state_version", version); addProperty("device_id", device)
            addProperty("actor_user_id", if (bound) actor else "unverified")
            addProperty("planning_capture", true); addProperty("planning_session_id", "%032x".format(id + 1000))
            addProperty("at", now.toString()); add("operation", obj("entry.add", "product_id" to product, "store_id" to null))
        }
        history.add(captured(800, 99)); history.add(captured(801, 101, false)); history.add(captured(802, 102)); history.add(captured(803, 103))
        history.add(JsonObject().apply {
            addProperty("id", "%032x".format(804)); addProperty("record_type", "operation"); addProperty("state_version", 104)
            add("operation", obj("planning.undo", "operation_id" to "%032x".format(803)))
        })
        val ranking = LearningRanking.from(ShoppingCommands(Contract.snapshot(raw.toString())))
        assertEquals(1, ranking.plans.size)
        assertEquals(actor, ranking.plans.single().actor)
        assertEquals(false, marker.get("planning_complete").asBoolean)
    }

}
