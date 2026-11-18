package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test

class ShoppingPreviewTest {
    private fun commands(): ShoppingCommands {
        val f=javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        return ShoppingCommands(Contract.snapshot(f.getAsJsonObject("initial").toString()))
    }
    @Test fun finishRequestBuildsRealPurchaseGuardsOnlyAfterOwnReceiptAndRejectsForeignRevision() {
        val f=javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        val snapshot=Contract.snapshot(f.getAsJsonArray("events")[2].asJsonObject.getAsJsonObject("snapshot").toString())
        val c=ShoppingCommands(snapshot); val trip=c.rows("trips").single().text("id")
        val revision=c.entity("trips",trip).number("revision")
        val wish=obj("trip.finish.request","trip_id" to trip,"expected_revision" to revision-1,"open_source_revisions" to c.guards(c.open(c.entity("trips",trip).text("store_id")),"entry_id"))
        val finish=confirmedTripSuccessor(wish,snapshot,revision)
        assertEquals("trip.finish",finish.text("type"));assertEquals(2,finish.getAsJsonObject("purchase_revisions").size())
        assertThrows(TestFailure::class.java) { confirmedTripSuccessor(wish,snapshot,revision-1) }
        wish.getAsJsonObject("open_source_revisions").addProperty("a".repeat(32),1)
        assertThrows(TestFailure::class.java) { confirmedTripSuccessor(wish,snapshot,revision) }
    }
    @Test fun fullPendingPurchaseMovesLocallyWithoutChangingSnapshotOrOperation() {
        val c=commands(); val trip=c.rows("trips").single().text("id"); val product=c.rows("products").single().text("id")
        val op=c.check(trip,product); val before=c.snapshot.json.toString(); val bytes=op.toString()
        val view=ShoppingPreview.from(c,trip,listOf(op))
        assertTrue(view.open.isEmpty()); assertEquals("3 l",c.quantity(view.pending.getValue(product),true))
        assertEquals(before,c.snapshot.json.toString()); assertEquals(bytes,op.toString())
        assertEquals(c.open(c.entity("trips",trip).text("store_id")),ShoppingPreview.from(c,trip,emptyList()).open)
    }
    @Test fun partialPreviewPreservesExactRemainderAndChangedSourceIsNeverHidden() {
        val c=commands(); val trip=c.rows("trips").single().text("id"); val product=c.rows("products").single().text("id")
        val op=c.partial(trip,product,c.allocate(trip,product,"1.25"))
        val view=ShoppingPreview.from(c,trip,listOf(op))
        assertEquals("1.75 l",c.quantity(view.open)); assertEquals("1.25 l",c.quantity(view.pending.getValue(product),true))
        op.getAsJsonObject("source_revisions").addProperty(c.open(c.entity("trips",trip).text("store_id")).first().text("entry_id"),999)
        val invalid=ShoppingPreview.from(c,trip,listOf(op))
        assertTrue(invalid.pending.isEmpty()); assertEquals("3 l",c.quantity(invalid.open))
    }
}
