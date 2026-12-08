package de.korbiva.connectionbeta.bench

import de.korbiva.connectionbeta.*
import kotlinx.coroutines.*
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import org.junit.Assert.*
import org.junit.Test

/** Recovery on real queue/DAV/SQLite peer, including server COMMIT before lost response. */
class SpeedLabHttpAuditTest {
    private fun exercise(fault: String, status: Int) = runBlocking {
        BenchPeer().use { peer ->
            val queue = AuditMemoryQueue()
            var injected = false; var snapshots = 0
            val writes = mutableMapOf<String, MutableList<String>>()
            fun factory(root: String, active: () -> Boolean, parallel: Int) = LabWire(root, active, parallel, object : Wire {
                override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply {
                    val path = url.removePrefix(root)
                    if (method == "GET" && path == "state/current.json") snapshots++
                    val selected = (method == "GET" && when(fault) {
                        "receipt" -> path.startsWith("receipts/")
                        "manifest" -> path == "benchmark.json"
                        "stats" -> path == "benchmark-stats.json"
                        "postcommit_snapshot" -> path == "state/current.json" && queue.items.any { it.receipt != null }
                        "put_after_commit" -> false
                        else -> path == "state/current.json" && snapshots == 2
                    }) || (method == "PUT" && fault == "control" && path == "benchmark-control.json")
                    if (selected && !injected) { injected = true; return Reply(status, "private-response-must-not-be-exported") }
                    if (method == "PUT" && path.startsWith("inbox/")) synchronized(writes) { writes.getOrPut(path) { mutableListOf() }.add(body!!) }
                    val actual=peer.http(method,path,body,headers)
                    if(method=="PUT" && path.startsWith("inbox/") && fault=="put_after_commit" && !injected) { injected=true;return Reply(423,"") }
                    return actual
                }
            })
            fun lab() = SpeedLab(ShoppingAudit.headlessApplication(), peer.session, peer.folder, { true }, {}, ::factory, { BenchQueue(queue, {}) })
            val failed = StrictJson.parse(lab().run(8, 1, 3000))
            assertTrue(injected)
            assertEquals(failed.toString(), if(status == 423) "completed" else "failed", failed.text("status"))
            if (status == 423) {
                assertEquals(1,failed.getAsJsonObject("transport").number("lock_responses"))
                assertEquals(1,failed.getAsJsonObject("transport").number("retry_attempts_started"))
                assertTrue(queue.items.isEmpty())
                assertTrue(writes.values.all { it.distinct().size == 1 })
                return@use
            }
            assertEquals("HttpFailure", failed.text("error_class"))
            assertEquals(status.toLong(), failed.getAsJsonObject("failure").number("http_status"))
            assertFalse(failed.toString().contains("private-response"))
            val frozen = queue.items.map { it.copy(bytes=it.bytes.copyOf()) }
            if (fault == "receipt") assertEquals(1, frozen.size) else assertTrue(frozen.isEmpty())
            val resumed = StrictJson.parse(lab().run(8, 1, 3000))
            assertEquals(resumed.toString(), "completed", resumed.text("status"))
            assertTrue(queue.items.isEmpty())
            for (item in frozen) {
                val original = String(item.bytes)
                assertTrue(writes.values.any { it.contains(original) })
                assertTrue(writes.values.filter { it.contains(original) }.all { it.distinct().size == 1 })
            }
            assertTrue(writes.values.all { it.distinct().size == 1 })
        }
    }
    @Test(timeout=60000) fun temporaryReceipt423RecoversWithoutReplacingOperations() { exercise("receipt", 423) }
    @Test(timeout=60000) fun temporarySnapshot423RecoversWithoutCounterReset() { exercise("snapshot", 423) }
    @Test(timeout=60000) fun initialManifestLockRecovers() { exercise("manifest",423) }
    @Test(timeout=30000) fun simulatedDevicesShareAuditQueueWithoutLosingUpdates() = runBlocking {
        val snapshot = BenchPeer().use { peer ->
            Contract.snapshot(peer.http("GET", "state/current.json", null, emptyMap()).body)
        }
        val queue = AuditMemoryQueue()
        val start = CompletableDeferred<Unit>()
        val actors = (1..4).map { actor ->
            val namespace = "audit-$actor"
            queue.attach(namespace, "%032x".format(actor), snapshot, null)
            async(Dispatchers.Default) {
                start.await()
                repeat(40) { index ->
                    val id = "%032x".format(actor * 100 + index)
                    val item = queue.enqueue(namespace, obj("store.create"), snapshot.version, operationId = id)
                    queue.update(item.copy(status = "uploaded_unconfirmed"))
                    assertEquals(index + 1, queue.pending(namespace).size)
                }
            }
        }
        start.complete(Unit)
        actors.awaitAll()
        assertEquals(160, queue.items.map { it.id }.toSet().size)
        assertTrue(queue.items.all { it.status == "uploaded_unconfirmed" })
    }
    @Test(timeout=60000) fun controlWriteLockRecovers() { exercise("control",423) }
    @Test(timeout=60000) fun statisticsReadLockRecovers() { exercise("stats",423) }
    @Test(timeout=60000) fun postcommitSnapshotLockRecovers() { exercise("postcommit_snapshot",423) }
    @Test(timeout=60000) fun commitBeforeLostPutResponseDoesNotReplaceOperation() { exercise("put_after_commit",423) }
    @Test(timeout=60000) fun permanentReceiptLockPreservesOutboxForReopen() = runBlocking {
        val store=AuditMemoryQueue()
        LabRecoveryCases.durableReceiptRecovery(ShoppingAudit.headlessApplication(),{BenchQueue(store,{})},false)
    }
    @Test(timeout=60000) fun cancelledWaitSavesReportAndPreservesOutboxForReopen() = runBlocking {
        val store=AuditMemoryQueue()
        LabRecoveryCases.durableReceiptRecovery(ShoppingAudit.headlessApplication(),{BenchQueue(store,{})},true)
    }
    @Test(timeout=60000) fun replacementRunWaitsForCancelledInflightRequest() = runBlocking {
        BenchPeer().use { peer ->
            val entered=CompletableDeferred<Unit>();val release=CountDownLatch(1);val secondCalls=AtomicInteger()
            fun factory(first:Boolean): (String,()->Boolean,Int)->LabWire = { root,active,n -> LabWire(root,active,n,Wire {method,url,headers,body->
                if(first) { entered.complete(Unit);check(release.await(5,TimeUnit.SECONDS)) } else secondCalls.incrementAndGet()
                peer.http(method,url.removePrefix(root),body,headers)
            }) }
            fun lab(first:Boolean)=SpeedLab(ShoppingAudit.headlessApplication(),peer.session,peer.folder,{true},{},factory(first),{BenchQueue(AuditMemoryQueue(),{})})
            val old=launch { lab(true).run(8,1,3000) }
            withTimeout(5000) { entered.await() }
            val replacement=async { lab(false).run(8,1,3000) }
            try { delay(50);old.cancel();delay(20);assertEquals(0,secondCalls.get()) }
            finally { release.countDown() }
            old.join()
            assertEquals("completed",StrictJson.parse(replacement.await()).text("status"))
        }
    }
    @Test(timeout=15000) fun earlyForbiddenProducesReportBeforeOpeningQueue() = runBlocking {
        BenchPeer().use { peer ->
            var opened=false;var saved=""
            val result=StrictJson.parse(SpeedLab(ShoppingAudit.headlessApplication(),peer.session,peer.folder,{true},{},
                {root,active,n->LabWire(root,active,n,Wire {_,_,_,_->Reply(401,"private-token")})},
                { opened=true;error("queue must not be opened") },{saved=it}).run(8,1,3000))
            assertEquals("failed",result.text("status"));assertFalse(opened)
            assertEquals(401,result.getAsJsonObject("failure").number("http_status"))
            assertEquals("manifest",result.getAsJsonObject("failure").text("resource"))
            assertFalse(saved.contains("private-token"));assertTrue(saved.isNotEmpty())
        }
    }
    @Test(timeout=60000) fun receipt403IsReportedWithoutAutomaticRetryOrOperationReplacement() { exercise("receipt", 403) }
}
