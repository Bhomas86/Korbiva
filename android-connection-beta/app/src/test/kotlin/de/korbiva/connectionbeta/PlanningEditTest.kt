package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test

class PlanningEditTest {
    private fun snapshot(): Snapshot {
        val f = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        return Contract.snapshot(f.getAsJsonObject("initial").toString())
    }
    private fun edit(quantity: String?, removed: Boolean = false): PlanningEdit {
        val s = snapshot(); val row = s.data.getAsJsonArray("entries")[0].asJsonObject
        val op = ShoppingCommands(s).add(row.text("product_id"), null, "1", row.text("unit_id"), freshId())
        return PlanningEdit("local", "n", op.toString(), "Milch", quantity, row.text("unit_id"), removed, "1", row.text("unit_id"), false, null, row.text("entry_id"), row.number("revision"))
    }
    @Test fun amountChangeOnlyAdjustsOurContribution() {
        val op = nextPlanningOperation(edit("3"), snapshot())!!
        assertEquals("2", op.text("delta")); assertEquals("entry.quantity.adjust", op.text("type"))
    }
    @Test fun removingOurPartPreservesExistingAmount() {
        val op = nextPlanningOperation(edit("1", true), snapshot())!!
        assertEquals("-1", op.text("delta"))
    }
    @Test fun unchangedWishCreatesNoDuplicateOperation() { assertNull(nextPlanningOperation(edit("1"), snapshot())) }
    @Test fun ambiguousUnspecifiedMergedAmountIsNotOverwritten() {
        assertThrows(TestFailure::class.java) { nextPlanningOperation(edit(null), snapshot()) }
    }
    private fun removalWish(): PlanningEdit {
        val s = snapshot(); val row = s.data.getAsJsonArray("entries")[0].asJsonObject
        return edit("1", true).copy(source = ShoppingCommands(s).remove(row).toString())
    }
    @Test fun aDurableRemovalWishHidesTheConfirmedRowBeforeAnyReceipt() {
        val wish = removalWish()
        assertEquals(setOf(wish.entryId), pendingPlanningRemovals(emptyList(), listOf(wish)))
    }
    @Test fun rejectedRemovalShowsConfirmedRowAgain() {
        assertTrue(pendingPlanningRemovals(emptyList(), listOf(removalWish().copy(status = "conflict"))).isEmpty())
    }
    @Test fun cancellingOurMergedAdditionDoesNotHideAnotherPersonsRemainingRow() {
        assertTrue(pendingPlanningRemovals(emptyList(), listOf(edit("1", true))).isEmpty())
    }
    @Test fun anActualFollowupRemovalHidesRowEvenWhenWishBeganAsAnAddition() {
        val wish = edit("1", true)
        val raw = com.google.gson.JsonObject().apply { add("operation", ShoppingCommands(snapshot()).remove(snapshot().data.getAsJsonArray("entries")[0].asJsonObject)) }
        val item = OutboxItem("a".repeat(32), "n", "b".repeat(32), 1, raw.toString().toByteArray())
        assertEquals(setOf(wish.entryId), pendingPlanningRemovals(listOf(item), listOf(wish)))
    }
}
