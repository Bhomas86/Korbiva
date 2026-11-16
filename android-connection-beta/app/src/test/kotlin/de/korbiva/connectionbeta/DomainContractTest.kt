package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonPrimitive
import org.junit.Test
import org.junit.Assert.*

class DomainContractTest {
    private fun source() = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }.getAsJsonObject("initial")
    @Test fun brokenReferencesCannotReplaceTheConfirmedView() {
        val raw = source()
        raw.getAsJsonObject("data").getAsJsonArray("entries")[0].asJsonObject.addProperty("unit_id", "f".repeat(32))
        assertThrows(TestFailure::class.java) { Contract.snapshot(raw.toString()) }
    }
    @Test fun duplicateIdsAndWrongQuantityTypesAreRejectedBeforeUiProjection() {
        val raw = source(); val products = raw.getAsJsonObject("data").getAsJsonArray("products")
        products.add(products[0].deepCopy())
        assertThrows(TestFailure::class.java) { Contract.snapshot(raw.toString()) }
        val other = source(); other.getAsJsonObject("data").getAsJsonArray("entries")[0].asJsonObject.add("quantity", JsonPrimitive(2))
        assertThrows(TestFailure::class.java) { Contract.snapshot(other.toString()) }
    }
    @Test fun malformedUserIdentityAndPresenceCannotCrashTheShoppingUi() {
        val raw = source(); raw.getAsJsonObject("data").getAsJsonArray("history").first { it.asJsonObject.text("record_type") == "operation" }.asJsonObject.add("actor_user_id", JsonArray())
        assertThrows(TestFailure::class.java) { Contract.snapshot(raw.toString()) }
    }
    @Test fun malformedLearningMetadataCannotReachRankingUi() {
        for ((key, value) in listOf("capabilities" to JsonPrimitive("not-an-array"),
            "learning_since_version" to JsonPrimitive(0), "planning_complete" to JsonPrimitive("true"),
            "device_owners" to JsonArray())) {
            val raw = source()
            val marker = raw.getAsJsonObject("data").getAsJsonArray("history").first { it.asJsonObject.text("record_type") == "dataset" }.asJsonObject
            marker.add(key, value)
            assertThrows(TestFailure::class.java) { Contract.snapshot(raw.toString()) }
        }
    }

}
