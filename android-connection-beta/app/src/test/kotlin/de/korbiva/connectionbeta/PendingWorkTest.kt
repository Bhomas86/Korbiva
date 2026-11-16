package de.korbiva.connectionbeta

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.yield
import org.junit.Test
import org.junit.Assert.*

class PendingWorkTest {
    private fun fixture() = javaClass.classLoader!!.getResourceAsStream("presence-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
    private fun item(index: Int): OutboxItem {
        val f = fixture(); val request = f.getAsJsonArray("events")[index].asJsonObject.getAsJsonObject("request")
        return OutboxItem(request.text("operation_id"), "artificial", request.text("device_id"), request.number("sequence"), request.toString().toByteArray())
    }
    @Test fun presenceRemainsDurableWithoutCountingAsAnUnconfirmedPurchase() {
        val work = PendingWork.from(listOf(item(0), item(2)))
        assertEquals(2, work.totalCount); assertEquals(0, work.changeCount)
        assertEquals(listOf(true, false), work.operations.map { it.get("active").asBoolean })
    }
    @Test fun realPurchaseInSameSequenceStillBlocksFurtherGuardedChanges() {
        val work = PendingWork.from(listOf(item(0), item(1), item(2)))
        assertEquals(3, work.totalCount); assertEquals(1, work.changeCount)
        val unknown = item(1).copy(bytes = obj("envelope", "operation" to obj("future.business.change")).toString().toByteArray())
        assertEquals(1, PendingWork.from(listOf(unknown)).changeCount)
    }
    @Test fun realWorkerPresenceDoesNotChangePurchaseGuardsOrInvalidateSnapshots() {
        val f = fixture(); var previous = Contract.snapshot(f.getAsJsonObject("initial").toString())
        val commands = ShoppingCommands(previous)
        val before = commands.check(f.text("trip_id"), f.text("product_id"))
        assertTrue(commands.open(commands.entity("trips", f.text("trip_id")).text("store_id")).all { it.nullText("quantity") == null })
        for ((index, event) in f.getAsJsonArray("events").withIndex()) {
            previous = Contract.snapshot(event.asJsonObject.getAsJsonObject("snapshot").toString(), previous)
            if (index == 0) assertEquals(before, ShoppingCommands(previous).check(f.text("trip_id"), f.text("product_id")))
        }
        assertEquals(1, ShoppingCommands(previous).purchases(f.text("trip_id")).size)
        assertTrue(ShoppingCommands(previous).purchases(f.text("trip_id")).single().get("quantity").isJsonNull)
        assertThrows(TestFailure::class.java) { ShoppingCommands(previous).check(f.text("trip_id"), f.text("product_id")) }
    }
    @Test fun presenceCommitDuringUndoDoesNotCancelOrDuplicateThePurchase() = runBlocking {
        val f = fixture(); var current = Contract.snapshot(f.getAsJsonObject("initial").toString())
        val operation = ShoppingCommands(current).check(f.text("trip_id"), f.text("product_id"))
        val clock = CompletableDeferred<Unit>(); var commits = 0
        val task = UndoWindow.start(this,
            { ShoppingCommands(current).check(f.text("trip_id"), f.text("product_id")) == operation },
            { commits++ }, { fail("Presence must not invalidate the purchase") }, {}, { clock.await() })
        yield(); assertEquals(0, commits)
        current = Contract.snapshot(f.getAsJsonArray("events")[0].asJsonObject.getAsJsonObject("snapshot").toString(), current)
        clock.complete(Unit); task.join()
        assertEquals(1, commits)
    }
    @Test fun malformedPresenceSnapshotIsStillRejected() {
        val raw = fixture().getAsJsonArray("events")[0].asJsonObject.getAsJsonObject("snapshot").deepCopy()
        raw.getAsJsonObject("data").getAsJsonArray("presence")[0].asJsonObject.addProperty("trip_id", "f".repeat(32))
        assertThrows(TestFailure::class.java) { Contract.snapshot(raw.toString()) }
    }
}
