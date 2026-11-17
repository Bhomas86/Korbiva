package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import kotlinx.coroutines.ExperimentalCoroutinesApi
import org.junit.Assert.*
import java.math.BigDecimal

@OptIn(ExperimentalCoroutinesApi::class)
internal object ShoppingAuditCases {
    fun malformedReceiptRecoveryCycle(audit: ShoppingAudit) = malformedReplyRecoveryCycle(audit, false)
    fun malformedSnapshotRecoveryCycle(audit: ShoppingAudit) = malformedReplyRecoveryCycle(audit, true)

    private fun malformedReplyRecoveryCycle(audit: ShoppingAudit, snapshotFailure: Boolean) {
        val a = audit.actor(); val trip = audit.begin(a)
        // Resolve presence first so the failing response belongs to the frozen purchase.
        a.pulse(); audit.peer.tick(); a.pulse()
        a.model.checkAfterUndo(trip, audit.unspecified); audit.expire(a)
        val frozen = a.outbox().single()
        val nextSequence = kotlinx.coroutines.runBlocking { a.queue.identity(a.namespace).nextSequence }
        val displayed = a.model.session!!.snapshot!!.raw
        audit.peer.tick()
        assertEquals(1, ShoppingCommands(audit.peer.database()).purchases(trip, audit.unspecified).size)
        a.wire.malformedSnapshot = snapshotFailure
        a.wire.malformedReceipt = !snapshotFailure
        a.pulse()
        assertFalse(a.model.online)
        assertEquals(displayed, a.model.session!!.snapshot!!.raw)
        assertEquals(1, a.outbox().size)
        assertArrayEquals(frozen.bytes, a.outbox().single().bytes)
        val failure = a.model.message
        assertTrue(failure, failure.contains(if (snapshotFailure) "Datenstand" else "Auftragsbestätigung"))
        assertFalse(failure.contains("artificial-body"))
        var queued: Boolean? = null
        a.model.submit(a.commands().finish(trip)) { queued = it }
        assertEquals(false, queued)
        assertEquals("A blocked action must preserve the diagnostic cause", failure, a.model.message)
        assertArrayEquals(frozen.bytes, a.outbox().single().bytes)

        // Recreate from the older protected session plus the actual persisted queue.
        // In the receipt case Room can already hold the newer committed snapshot.
        val b = audit.actor(existing = a)
        assertTrue(b.model.online); assertTrue(b.outbox().isEmpty())
        assertEquals(nextSequence, kotlinx.coroutines.runBlocking { b.queue.identity(b.namespace).nextSequence })
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        assertEquals(frozen.id, audit.peer.uploads("trip.check_group").single().text("operation_id"))
        val purchase = b.commands().purchases(trip, audit.unspecified).single().text("id")
        // Keep a second purchased group for the final nonempty close after undo.
        // Undoing the only purchase would correctly end an empty trip instead.
        b.model.enterTrip(trip); buy(audit, b, trip, audit.milk)
        assertEquals("2.5", bought(b, trip, audit.milk).stripTrailingZeros().toPlainString())
        b.submit(b.commands().finish(trip)); audit.commit(b)
        assertEquals("closed", b.commands().entity("trips", trip).text("state"))
        b.submit(b.commands().restore(trip)); audit.commit(b)
        assertEquals(trip, b.commands().tripFor(audit.storeId)!!.text("id"))
        assertEquals(purchase, b.commands().purchases(trip, audit.unspecified).single().text("id"))
        b.submit(b.commands().undo(trip, audit.unspecified)); audit.commit(b)
        assertTrue(b.commands().purchases(trip, audit.unspecified).isEmpty())
        assertTrue(b.commands().open(audit.storeId).any { it.text("product_id") == audit.unspecified && it.get("quantity").isJsonNull })
        b.submit(b.commands().finish(trip)); audit.commit(b)
        assertEquals(1, b.commands().rows("trips").size)
        assertEquals(2L, b.commands().entity("trips", trip).number("completion_revision"))
        assertEquals("closed", b.commands().entity("trips", trip).text("state"))
        assertEquals("2.5", bought(b, trip, audit.milk).stripTrailingZeros().toPlainString())
        assertTrue(b.model.conflicts.isEmpty())
    }

    private fun bought(a: ShoppingAudit.Actor, trip: String, product: String): BigDecimal = a.commands().purchases(trip, product)
        .fold(BigDecimal.ZERO) { sum, p -> sum + p.text("quantity").toBigDecimal() * p.getAsJsonObject("unit_snapshot").text("base_factor").toBigDecimal() }
    private fun buy(audit: ShoppingAudit, a: ShoppingAudit.Actor, trip: String, product: String) {
        assertTrue(a.model.canEdit); a.model.checkAfterUndo(trip, product); audit.expire(a); audit.commit(a)
    }
    fun unspecified(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.unspecified)
        assertEquals(audit.unspecified, a.model.undoProduct)
        audit.expire(a)
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        audit.commit(a)
        assertTrue(a.model.canEdit)
        assertTrue(a.commands().purchases(trip).single().get("quantity").isJsonNull)
        assertTrue(a.commands().open(audit.storeId).none { it.text("product_id") == audit.unspecified })
        assertEquals(0, a.wire.backgroundCalls)
    }
    fun undoBeforeDeadline(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.milk)
        audit.scheduler.advanceTimeBy(1_000); audit.scheduler.runCurrent()
        a.model.checkAfterUndo(trip, audit.milk)
        audit.scheduler.advanceTimeBy(3_000); audit.scheduler.runCurrent()
        a.settle { !a.model.busy }
        assertNull(a.model.undoProduct); assertEquals(0, a.model.pendingCount)
        assertTrue(audit.peer.uploads("trip.check_group").isEmpty())
        assertEquals("2.5", a.commands().open(audit.storeId).filter { it.text("product_id") == audit.milk }.fold(BigDecimal.ZERO) { total, row -> total + row.text("quantity").toBigDecimal() * a.commands().entity("units", row.text("unit_id")).text("base_factor").toBigDecimal() }.stripTrailingZeros().toPlainString())
    }
    fun completeCycle(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        val amount = a.commands().allocate(trip, audit.milk, "1250")
        a.submit(a.commands().partial(trip, audit.milk, amount)); audit.commit(a)
        assertEquals("1.25", bought(a, trip, audit.milk).stripTrailingZeros().toPlainString())
        val literPart = a.commands().purchases(trip, audit.milk).single { it.getAsJsonObject("unit_snapshot").text("symbol") == "l" }
        a.submit(a.commands().returnPartial(trip, JsonObject().apply { addProperty(literPart.text("id"), "0.25") })); audit.commit(a)
        assertEquals("1", bought(a, trip, audit.milk).stripTrailingZeros().toPlainString())
        assertEquals("1.5 l", a.commands().quantity(a.commands().open(audit.storeId).filter { it.text("product_id") == audit.milk }))
        buy(audit, a, trip, audit.milk); buy(audit, a, trip, audit.unspecified)
        assertEquals("2.5", bought(a, trip, audit.milk).stripTrailingZeros().toPlainString())
        val purchaseIds = a.commands().purchases(trip).map { it.text("id") }.toSet()
        a.submit(a.commands().finish(trip)); audit.commit(a); a.model.enterTrip(null)
        assertEquals("closed", a.commands().entity("trips", trip).text("state"))
        assertTrue(a.commands().purchases(trip).all { it.text("status") == "archived" })
        assertTrue(a.commands().open(audit.storeId).any { it.text("product_id") == audit.remains })
        a.submit(a.commands().restore(trip)); audit.commit(a); a.model.enterTrip(trip)
        assertEquals(trip, a.commands().tripFor(audit.storeId)!!.text("id"))
        assertEquals(purchaseIds, a.commands().purchases(trip).map { it.text("id") }.toSet())
        assertTrue(a.commands().purchases(trip).all { it.text("status") == "checked" })
        a.submit(a.commands().undo(trip, audit.unspecified)); audit.commit(a)
        assertTrue(a.commands().open(audit.storeId).any { it.text("product_id") == audit.unspecified && it.get("quantity").isJsonNull })
        a.submit(a.commands().finish(trip)); audit.commit(a)
        assertEquals(1, a.commands().rows("trips").size)
        assertEquals(2L, a.commands().entity("trips", trip).number("completion_revision"))
        val foreignStore = a.commands().planned("00000000000000000000000000000004")
        assertEquals("1", foreignStore.single().text("quantity"))
        assertTrue(a.model.conflicts.isEmpty())
    }
    fun groupUndoAndStaleGuard(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        val old = a.commands().check(trip, audit.milk)
        buy(audit, a, trip, audit.milk)
        assertEquals(2, a.commands().purchases(trip, audit.milk).size)
        a.submit(a.commands().undo(trip, audit.milk)); audit.commit(a)
        assertTrue(a.commands().purchases(trip, audit.milk).isEmpty())
        assertEquals("2.5", a.commands().open(audit.storeId).filter { it.text("product_id") == audit.milk }.fold(BigDecimal.ZERO) { total, row -> total + row.text("quantity").toBigDecimal() * a.commands().entity("units", row.text("unit_id")).text("base_factor").toBigDecimal() }.stripTrailingZeros().toPlainString())
        a.submit(old); audit.commit(a)
        assertTrue(a.model.conflicts.any { it.code == "VERSION_CONFLICT" })
        assertTrue(a.commands().purchases(trip, audit.milk).isEmpty())
        assertTrue(a.model.canEdit)
    }
    fun workerPause(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.unspecified); audit.expire(a)
        val queued = a.outbox().single { outboxOperations(listOf(it)).single().text("type") == "trip.check_group" }
        repeat(3) { a.pulse() }
        assertEquals(1, a.model.pendingCount); assertFalse(a.model.canEdit); assertTrue(a.model.online)
        assertTrue(a.commands().purchases(trip).isEmpty())
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        assertArrayEquals(queued.bytes, a.outbox().single { it.id == queued.id }.bytes)
        audit.peer.call("restart"); audit.commit(a)
        assertEquals(1, a.commands().purchases(trip).size)
    }
    fun publicationCrash(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.milk); audit.expire(a)
        assertTrue(audit.peer.tick("before_receipt").has("worker_error"))
        a.pulse(); assertEquals(1, a.model.pendingCount)
        audit.peer.call("restart"); audit.commit(a)
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        assertEquals("2.5", bought(a, trip, audit.milk).stripTrailingZeros().toPlainString())
    }
    fun staleSnapshot(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.wire.staleSnapshot = a.model.session!!.snapshot
        a.model.checkAfterUndo(trip, audit.milk); audit.expire(a)
        audit.peer.tick(); a.pulse()
        assertEquals(1, a.model.pendingCount); assertTrue(a.commands().purchases(trip).isEmpty())
        a.wire.staleSnapshot = null; a.pulse()
        assertEquals(0, a.model.pendingCount); assertEquals(2, a.commands().purchases(trip).size)
    }
    fun delayedReceipt(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.wire.hideReceipts = true
        a.model.checkAfterUndo(trip, audit.milk); audit.expire(a)
        audit.peer.tick(); a.pulse()
        assertEquals(1, a.model.pendingCount); assertFalse(a.model.canEdit)
        a.wire.hideReceipts = false; a.pulse()
        assertEquals(0, a.model.pendingCount); assertEquals(2, a.commands().purchases(trip).size)
    }
    fun manualRetryAfterLostReply(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        // Resolve the entry presence before injecting the business request failure.
        a.pulse(); audit.peer.tick(); a.pulse()
        a.wire.losePutReply = true
        a.model.checkAfterUndo(trip, audit.unspecified); audit.expire(a)
        assertFalse(a.model.online); val frozen = a.outbox().single()
        audit.peer.tick(); a.pulse()
        assertTrue("Manual reconnect must wake the retry pause", a.model.online)
        assertEquals(0, a.model.pendingCount)
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        assertEquals(frozen.id, audit.peer.uploads("trip.check_group").single().text("operation_id"))
        assertEquals(1, a.commands().purchases(trip).size)
    }
    fun backgroundBeforeDeadline(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.milk); val calls = a.wire.calls
        a.model.stop(); audit.scheduler.advanceTimeBy(10_000); audit.scheduler.runCurrent()
        assertEquals(calls, a.wire.calls); assertTrue(audit.peer.uploads("trip.check_group").isEmpty())
        assertNull(a.model.undoProduct); assertFalse(a.model.canPlan)
        a.start(); assertEquals(0, a.model.pendingCount); assertEquals(0, a.wire.backgroundCalls)
    }
    fun backgroundAfterReservation(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.unspecified); audit.expire(a)
        val frozen = a.outbox().last(); val calls = a.wire.calls
        a.model.stop(); audit.peer.tick(); a.pulse()
        assertEquals(calls, a.wire.calls); assertEquals(1, a.model.pendingCount)
        assertArrayEquals(frozen.bytes, a.outbox().last().bytes)
        a.start(); assertEquals(0, a.model.pendingCount)
        assertEquals(1, a.commands().purchases(trip).size); assertEquals(0, a.wire.backgroundCalls)
    }
    fun concurrentStart(audit: ShoppingAudit) {
        val a = audit.actor(); val b = audit.actor(true)
        a.model.startShopping(audit.storeId); b.model.startShopping(audit.storeId)
        a.settle { a.model.pendingCount == 1 && !a.model.busy }; b.settle { b.model.pendingCount == 1 && !b.model.busy }
        audit.peer.tick(); a.pulse(); b.pulse()
        assertEquals(a.commands().tripFor(audit.storeId), b.commands().tripFor(audit.storeId))
        assertEquals(1, audit.peer.database().data.getAsJsonArray("trips").size())
    }
    fun concurrentPurchase(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a); val b = audit.actor(true)
        b.model.enterTrip(trip); b.pulse()
        a.model.checkAfterUndo(trip, audit.milk); b.model.checkAfterUndo(trip, audit.milk)
        audit.scheduler.advanceTimeBy(2_001); audit.scheduler.runCurrent()
        a.settle { a.model.pendingCount == 1 && !a.model.busy }; b.settle { b.model.pendingCount == 1 && !b.model.busy }
        audit.peer.tick(); a.pulse(); b.pulse()
        assertEquals(2, a.commands().purchases(trip, audit.milk).size)
        assertEquals(a.commands().purchases(trip, audit.milk), b.commands().purchases(trip, audit.milk))
        assertEquals(1, listOf(a, b).count { actor -> actor.model.conflicts.any { it.code == "VERSION_CONFLICT" } })
        assertEquals(0, a.model.pendingCount); assertEquals(0, b.model.pendingCount)
    }
    fun foreignPurchaseDuringUndo(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.milk); audit.scheduler.advanceTimeBy(1_000); audit.scheduler.runCurrent()
        audit.peer.foreign(ShoppingCommands(audit.peer.cloud()).check(trip, audit.milk)); a.pulse()
        assertEquals("The foreign purchase must be observed before the undo deadline", audit.peer.cloud().version, a.model.session!!.snapshot!!.version)
        audit.scheduler.advanceTimeBy(1_001); audit.scheduler.runCurrent(); a.settle { !a.model.busy }
        assertNull(a.model.undoProduct); assertEquals(0, a.model.pendingCount)
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        assertEquals("0000000000000000000000000000005d", audit.peer.uploads("trip.check_group").single().text("device_id"))
    }
    fun foreignQuantityDuringUndo(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.milk); audit.scheduler.advanceTimeBy(1_000); audit.scheduler.runCurrent()
        val commands = ShoppingCommands(audit.peer.cloud())
        val source = commands.open(audit.storeId).single { it.text("product_id") == audit.milk && it.nullText("store_id") == null }
        audit.peer.foreign(commands.setQuantity(source, "3", source.text("unit_id"))); a.pulse()
        assertEquals(audit.peer.cloud().version, a.model.session!!.snapshot!!.version)
        audit.scheduler.advanceTimeBy(1_001); audit.scheduler.runCurrent(); a.settle { !a.model.busy }
        assertNull(a.model.undoProduct); assertEquals(0, a.model.pendingCount)
        assertTrue(audit.peer.uploads("trip.check_group").isEmpty())
        assertTrue(a.commands().purchases(trip).isEmpty())
        assertEquals("3.5 l", a.commands().quantity(a.commands().open(audit.storeId).filter { it.text("product_id") == audit.milk }))
        buy(audit, a, trip, audit.milk)
        assertEquals("3.5", bought(a, trip, audit.milk).stripTrailingZeros().toPlainString())
    }
    fun foreignFinishDuringUndo(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        buy(audit, a, trip, audit.unspecified)
        a.model.checkAfterUndo(trip, audit.milk); audit.scheduler.advanceTimeBy(1_000); audit.scheduler.runCurrent()
        audit.peer.foreign(ShoppingCommands(audit.peer.cloud()).finish(trip)); a.pulse()
        assertEquals("The foreign finish must be observed before the undo deadline", audit.peer.cloud().version, a.model.session!!.snapshot!!.version)
        audit.scheduler.advanceTimeBy(1_001); audit.scheduler.runCurrent(); a.settle { !a.model.busy }
        assertNull(a.model.undoProduct); assertEquals(0, a.model.pendingCount)
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
        assertEquals("closed", a.commands().entity("trips", trip).text("state"))
    }
    fun latePresenceAfterFinish(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        buy(audit, a, trip, audit.unspecified)
        a.model.enterTrip(null); a.pulse(); a.pulse(); audit.peer.tick(); a.pulse()
        a.model.enterTrip(trip); a.pulse()
        audit.peer.foreign(ShoppingCommands(audit.peer.cloud()).finish(trip))
        a.pulse(); audit.peer.tick(); a.pulse()
        assertEquals(0, a.model.pendingCount)
        assertTrue("A late advisory lease must not report a failed purchase", a.model.conflicts.isEmpty())
        assertEquals("closed", a.commands().entity("trips", trip).text("state"))
    }
    fun serverRetryAfterIsHonored(audit: ShoppingAudit) {
        val a = audit.actor(); audit.begin(a)
        a.wire.failNextSnapshot = 429; a.wire.retryAfterMillisNext = 10_000
        a.pulse(); assertFalse(a.model.online)
        val calls = a.wire.calls
        a.pulse(); assertEquals(calls, a.wire.calls)
        audit.scheduler.advanceTimeBy(9_999); audit.scheduler.runCurrent()
        assertEquals(calls, a.wire.calls)
        audit.scheduler.advanceTimeBy(2); audit.scheduler.runCurrent(); a.settle { a.model.online && !a.model.busy }
        assertTrue(a.wire.calls > calls)
    }
    fun lateBusinessAfterFinishRemainsAConflict(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        buy(audit, a, trip, audit.unspecified)
        val oldCheck = a.commands().check(trip, audit.milk)
        audit.peer.foreign(ShoppingCommands(audit.peer.cloud()).finish(trip)); a.pulse()
        oldCheck.addProperty("expected_revision", a.commands().entity("trips", trip).number("revision"))
        a.submit(oldCheck); audit.commit(a)
        assertTrue(a.model.conflicts.any { it.code == "TRIP_NOT_ACTIVE" })
        assertEquals(1, a.commands().purchases(trip).size)
    }

    fun appRecreationRestoresFrozenPurchase(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.unspecified); audit.expire(a)
        val frozen = a.outbox().single { outboxOperations(listOf(it)).single().text("type") == "trip.check_group" }
        a.model.stop(); audit.peer.tick()
        val resumed = audit.actor(existing = a)
        assertEquals(a.device, resumed.model.session!!.device)
        assertEquals(0, resumed.model.pendingCount)
        assertEquals(1, resumed.commands().purchases(trip).size)
        assertEquals(frozen.id, audit.peer.uploads("trip.check_group").single().text("operation_id"))
        assertEquals(StrictJson.parse(String(frozen.bytes)), audit.peer.uploads("trip.check_group").single())
    }

    fun protectedSaveFailureAfterCommitIsRecoverable(audit: ShoppingAudit) {
        val a = audit.actor(); val trip = audit.begin(a)
        a.model.checkAfterUndo(trip, audit.unspecified); audit.expire(a)
        audit.peer.tick(); a.sessions.failNextSave = true; a.pulse()
        assertFalse(a.model.online)
        assertFalse("A storage error must not falsely claim no server write", a.model.message.contains("keine Einkaufsdaten geschrieben"))
        a.pulse(); assertTrue(a.model.online); assertEquals(0, a.model.pendingCount)
        assertEquals(1, a.commands().purchases(trip).size)
        assertEquals(1, audit.peer.uploads("trip.check_group").size)
    }

}
