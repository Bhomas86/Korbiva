package de.korbiva.connectionbeta

import com.google.gson.*
import org.junit.Test
import org.junit.Assert.*

class ShoppingCommandsTest {
    @Test fun restoreAvailabilityHonorsNewerCompletionsAndSameStoreSessions() {
        val raw = fixture().getAsJsonArray("events")[3].asJsonObject.getAsJsonObject("snapshot").deepCopy()
        val selected = raw.getAsJsonObject("data").getAsJsonArray("trips")[0].asJsonObject
        val id = selected.text("id")
        assertNull(ShoppingCommands(Contract.snapshot(raw.toString())).restoreBlockReason(id))
        val trips = raw.getAsJsonObject("data").getAsJsonArray("trips")
        val base = selected.number("first_completion_ordinal")
        repeat(3) { n -> trips.add(selected.deepCopy().apply {
            addProperty("id", (n + 100).toString(16).padStart(32, '0'))
            addProperty("store_id", "f".repeat(32))
            addProperty("first_completion_ordinal", base + n + 1)
        }) }
        val view = Contract.snapshot(fixture().getAsJsonArray("events")[3].asJsonObject.getAsJsonObject("snapshot").toString()).copy(json = raw)
        assertTrue(ShoppingCommands(view).restoreBlockReason(id)!!.contains("drei"))
        trips[1].asJsonObject.apply {
            addProperty("store_id", selected.text("store_id"))
            addProperty("creation_ordinal", selected.number("creation_ordinal") + 1)
        }
        assertTrue(ShoppingCommands(view).restoreBlockReason(id)!!.contains("Geschäft"))
        assertNotNull(ShoppingCommands(view).restoreBlockReason("0".repeat(32)))
    }
    private fun fixture(): JsonObject = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
    @Test fun checkUsesExactlyBothSourcesAndPreservesGuards() {
        val f = fixture(); val c = ShoppingCommands(Contract.snapshot(f.getAsJsonObject("initial").toString()))
        val trip = c.rows("trips").single(); val product = c.rows("products").single()
        val op = c.check(trip.text("id"), product.text("id"))
        assertEquals(2, op.getAsJsonObject("source_revisions").size())
        assertEquals("3 l", c.quantity(c.open(trip.text("store_id"))))
        val partial = c.allocate(trip.text("id"), product.text("id"), "2")
        for (entry in c.open(trip.text("store_id"))) assertEquals("1", partial.get(entry.text("entry_id")).asString)
    }
    @Test fun commandsMatchActualWorkerFinishAndRestoreContracts() {
        val events = fixture().getAsJsonArray("events")
        val beforeFinish = ShoppingCommands(Contract.snapshot(events[2].asJsonObject.getAsJsonObject("snapshot").toString()))
        val finish = events[3].asJsonObject.getAsJsonObject("request").getAsJsonObject("operation")
        assertEquals(finish, beforeFinish.finish(finish.text("trip_id")))
        val beforeRestore = ShoppingCommands(Contract.snapshot(events[3].asJsonObject.getAsJsonObject("snapshot").toString()))
        val restore = events[4].asJsonObject.getAsJsonObject("request").getAsJsonObject("operation")
        assertEquals(restore, beforeRestore.restore(restore.text("trip_id")))
        val restored = events[4].asJsonObject.getAsJsonObject("snapshot").getAsJsonObject("data")
        assertTrue(restored.getAsJsonArray("purchased_entries").all { it.asJsonObject.text("status") == "checked" })
    }
    @Test fun nonTerminatingConversionDisplaysExactComponentsWithoutRoundingOrCrashing() {
        val raw = fixture().getAsJsonObject("initial").deepCopy()
        val units = raw.getAsJsonObject("data").getAsJsonArray("units")
        val first = units[0].asJsonObject
        first.addProperty("base_factor", "0.3"); first.addProperty("symbol", "portion")
        val second = first.deepCopy().apply { addProperty("id", "f".repeat(32)); addProperty("base_factor", "1"); addProperty("symbol", "l") }
        units.add(second)
        raw.getAsJsonObject("data").getAsJsonArray("products")[0].asJsonObject.getAsJsonArray("unit_ids").add(second.text("id"))
        val entries = raw.getAsJsonObject("data").getAsJsonArray("entries")
        entries[0].asJsonObject.addProperty("quantity", "1")
        entries[1].asJsonObject.addProperty("quantity", "1"); entries[1].asJsonObject.addProperty("unit_id", second.text("id"))
        val commands = ShoppingCommands(Contract.snapshot(raw.toString()))
        assertEquals("1 portion + 1 l", commands.quantity(commands.rows("entries")))
    }
    @Test fun unknownQuantityIsNotOneAndInvalidInputCannotBecomeDelta() {
        assertNull(quantityInput("")); assertEquals("2.5", quantityInput("2,50"))
        for (input in listOf("0", "-1", "1e3", "1.0000001", "NaN")) assertThrows(TestFailure::class.java) { quantityInput(input) }
    }
}
