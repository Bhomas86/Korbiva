package de.korbiva.connectionbeta

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class SuccessorWakeTest {
    @Test fun newlyReservedSuccessorUploadsWithoutAnotherPollingSecond() = runTest {
        val base=AuditMemoryQueue()
        var following:((Snapshot)->com.google.gson.JsonObject)?=null
        val store=object:SyncStore by base {
            override suspend fun complete(item:OutboxItem,receipt:OperationReceipt) {
                base.complete(item,receipt)
                val next=following
                if(next!=null && outboxOperations(listOf(item)).single().text("type")=="trip.check_group") {
                    following=null
                    val confirmed=Contract.snapshot(base.cached(item.namespace)!!.raw)
                    // Simulate the durable queue allocating a revision-dependent
                    // successor only after complete() verified receipt + snapshot.
                    base.enqueue(item.namespace,next(confirmed),confirmed.version,freshId(),"2026-11-19T00:00:00Z")
                }
            }
        }
        ShoppingAudit(testScheduler,ShoppingAudit.headlessApplication(),{
            AuditQueueHandle(store,{}, {}, {error("unused")})
        }).use { audit ->
            val a=audit.actor();val trip=audit.begin(a)
            a.model.checkAfterUndo(trip,audit.unspecified);audit.expire(a)
            following={ShoppingCommands(it).check(trip,audit.milk)}
            val before=testScheduler.currentTime
            audit.peer.tick();a.pulse()
            assertEquals(before,testScheduler.currentTime)
            assertEquals(2,audit.peer.uploads("trip.check_group").size)
            assertEquals("uploaded_unconfirmed",a.outbox().first {outboxOperations(listOf(it)).single().text("type")=="trip.check_group"}.status)
            assertEquals(1,a.model.pendingCount)
            audit.peer.tick();a.pulse()
            assertEquals(0,a.model.pendingCount)
        }
    }
}
