package de.korbiva.connectionbeta

import com.google.gson.*
import kotlinx.coroutines.runBlocking
import org.junit.Test
import org.junit.Assert.*
import java.io.IOException

/** Protocol orchestration against real-worker fixtures; Room durability is tested separately. */
class SyncEngineTest {
    private fun fixture() = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
    private class MemoryStore(val initial: Snapshot, val item: OutboxItem, rest: List<OutboxItem> = emptyList()) : SyncStore {
        var cached = ConfirmedSnapshot("n", initial.raw, null)
        val items = (listOf(item) + rest).toMutableList()
        val pending get() = items.firstOrNull()
        val completions = mutableListOf<OperationReceipt>()
        var completed: OperationReceipt? = null
        override suspend fun identity(ns: String) = SyncIdentity(ns, item.device, 1 + items.size.toLong())
        override suspend fun attach(ns: String, preferredDevice: String, snapshot: Snapshot, etag: String?) = identity(ns)
        override suspend fun cached(ns: String) = cached
        override suspend fun accept(ns: String, snapshot: Snapshot, etag: String?) { Contract.snapshot(snapshot.raw, Contract.snapshot(cached.raw)); cached = ConfirmedSnapshot(ns, snapshot.raw, etag) }
        override suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String, createdAt: String): OutboxItem = error("The engine must never invent a new operation")
        override suspend fun first(ns: String) = pending
        override suspend fun pending(ns: String) = items.toList()
        override suspend fun count(ns: String) = items.size
        override suspend fun update(item: OutboxItem) { items[items.indexOfFirst { it.id == item.id }] = item }
        override suspend fun complete(item: OutboxItem, receipt: OperationReceipt) {
            assertEquals(item.id, items.first().id)
            completed = receipt; completions.add(receipt); items.removeAt(0)
        }
        override suspend fun dropCache(ns: String) { }
        override suspend fun conflicts(ns: String) = emptyList<SyncConflict>()
        override suspend fun clearConflicts(ns: String, ids: List<String>) { }
    }
    @Test fun lostResponseUsesOriginalIdentityAndFindsReceiptWithoutSecondPut() = runBlocking {
        val f = fixture(); val event = f.getAsJsonArray("events")[0].asJsonObject
        val request = event.getAsJsonObject("request")
        val initial = Contract.snapshot(f.getAsJsonObject("initial").toString())
        val item = OutboxItem(request.text("operation_id"), "n", request.text("device_id"), 1, request.toString().toByteArray())
        val store = MemoryStore(initial, item)
        var puts = 0; var applied = false
        val transport = object : SyncTransport {
            override suspend fun snapshot(previous: Snapshot?, etag: String?) = Contract.snapshot((if (applied) event.getAsJsonObject("snapshot") else f.getAsJsonObject("initial")).toString(), previous) to null
            override suspend fun inspect(item: OutboxItem): ByteArray? = null
            override suspend fun receipt(item: OutboxItem): String? = if (applied) event.getAsJsonObject("receipt").toString() else null
            override suspend fun submit(item: OutboxItem) { puts++; applied = true; throw IOException("artificial lost response") }
        }
        val engine = SyncEngine(store, transport, { true }, { true })
        try { engine.pump("n"); fail() } catch (_: IOException) { }
        assertArrayEquals(item.bytes, store.pending!!.bytes)
        engine.pump("n")
        assertEquals(1, puts); assertNull(store.pending); assertEquals("applied", store.completed!!.status)
    }
    @Test fun appliedReceiptWithoutNewSnapshotKeepsDurablePendingState() = runBlocking {
        val f = fixture(); val event = f.getAsJsonArray("events")[0].asJsonObject; val r = event.getAsJsonObject("request")
        val initial = Contract.snapshot(f.getAsJsonObject("initial").toString())
        val item = OutboxItem(r.text("operation_id"), "n", r.text("device_id"), 1, r.toString().toByteArray())
        val store = MemoryStore(initial, item)
        val transport = object : SyncTransport {
            override suspend fun snapshot(previous: Snapshot?, etag: String?) = initial to null
            override suspend fun receipt(item: OutboxItem) = event.getAsJsonObject("receipt").toString()
            override suspend fun inspect(item: OutboxItem): ByteArray? = error("Receipt already available")
            override suspend fun submit(item: OutboxItem) = error("Receipt already available")
        }
        SyncEngine(store, transport, { true }, { true }).pump("n")
        assertEquals("receipt_received", store.pending!!.status); assertNull(store.completed)
    }

    /** The real-worker fixture includes applied, rejected, check, finish and restore in order. */
    private inner class Batch {
        val f = fixture()
        val events = f.getAsJsonArray("events").map { it.asJsonObject }
        val initial = Contract.snapshot(f.getAsJsonObject("initial").toString())
        val items = events.map { e -> e.getAsJsonObject("request").let { r ->
            OutboxItem(r.text("operation_id"), "n", r.text("device_id"), r.number("sequence"), r.toString().toByteArray())
        } }
        val store = MemoryStore(initial, items.first(), items.drop(1))
        var ticked = false
        var tickWhenFull = false
        var snapshotVisible = true
        var receiptsVisible = true
        var failAt: Long? = null
        var foreground = true
        var stopAt: Long? = null
        var snapshots = 0
        val puts = mutableListOf<Long>()
        val files = mutableMapOf<String, ByteArray>()
        val transport = object : SyncTransport {
            override suspend fun snapshot(previous: Snapshot?, etag: String?): Pair<Snapshot, String?> {
                snapshots++
                val raw = if (ticked && snapshotVisible) events.last().getAsJsonObject("snapshot").toString() else initial.raw
                return Contract.snapshot(raw, previous) to null
            }
            override suspend fun inspect(item: OutboxItem) = files[item.id]
            override suspend fun submit(item: OutboxItem) {
                puts.add(item.sequence); files[item.id] = item.bytes.copyOf()
                if (stopAt == item.sequence) foreground = false
                if (failAt == item.sequence) { failAt = null; throw IOException("lost upload response") }
            }
            override suspend fun receipt(item: OutboxItem): String? {
                if (tickWhenFull && files.size == items.size) ticked = true
                return if (ticked && receiptsVisible) events.single { it.getAsJsonObject("request").text("operation_id") == item.id }.getAsJsonObject("receipt").toString() else null
            }
        }
        suspend fun pump() = SyncEngine(store, transport, { foreground }, { true }).pump("n")
    }
    @Test fun fiveQueuedCommandsReachWorkerBeforeAnyReceiptAndConfirmWithOneSnapshotRefresh() = runBlocking {
        val b = Batch(); b.tickWhenFull = true
        b.pump()
        assertEquals(listOf(1L, 2L, 3L, 4L, 5L), b.puts)
        assertEquals(0, b.store.count("n")); assertEquals(2, b.snapshots)
        assertEquals(listOf("applied", "rejected", "applied", "applied", "applied"), b.store.completions.map { it.status })
    }
    @Test fun workerTickBetweenPumpsConfirmsWholeBatchWithoutReupload() = runBlocking {
        val b = Batch(); b.pump()
        assertEquals(5, b.puts.size); assertEquals(5, b.store.count("n"))
        assertTrue(b.store.items.all { it.status == "uploaded_unconfirmed" })
        b.ticked = true; b.pump()
        assertEquals(5, b.puts.size); assertEquals(0, b.store.count("n")); assertEquals(2, b.snapshots)
    }
    @Test fun lostMiddleUploadResponseResumesIdenticalFilesBeforeSendingRest() = runBlocking {
        val b = Batch(); b.failAt = 3
        try { b.pump(); fail() } catch (_: IOException) { }
        assertEquals(listOf(1L, 2L, 3L), b.puts); assertEquals(5, b.store.count("n"))
        b.tickWhenFull = true; b.pump()
        assertEquals(listOf(1L, 2L, 3L, 4L, 5L), b.puts); assertEquals(0, b.store.count("n"))
        for (item in b.items) assertArrayEquals(item.bytes, b.files[item.id])
    }
    @Test fun enteringBackgroundStopsBatchBeforeNextNetworkRequest() = runBlocking {
        val b = Batch(); b.stopAt = 2
        try { b.pump(); fail() } catch (_: TestFailure) { }
        assertEquals(listOf(1L, 2L), b.puts); assertEquals(5, b.store.count("n"))
    }
    @Test fun batchReceiptsWithoutMatchingSnapshotRetainEveryCommand() = runBlocking {
        val b = Batch(); b.tickWhenFull = true; b.snapshotVisible = false
        b.pump(); assertEquals(5, b.store.count("n"))
        assertTrue(b.store.items.all { it.status == "receipt_received" })
        b.snapshotVisible = true; b.pump()
        assertEquals(0, b.store.count("n")); assertEquals(5, b.puts.size)
    }
    @Test fun advancedBatchAckWithoutReceiptsDoesNotConfirmOrResubmit() = runBlocking {
        val b = Batch(); b.tickWhenFull = true; b.receiptsVisible = false
        b.pump(); b.pump()
        assertEquals(5, b.store.count("n")); assertEquals(5, b.puts.size)
        assertTrue(b.store.completions.isEmpty())
    }
    @Test fun missingLocalSequenceStopsBeforeAnyBatchUpload() = runBlocking {
        val b = Batch(); b.store.items.removeAt(1)
        try { b.pump(); fail() } catch (_: TestFailure) { }
        assertTrue(b.puts.isEmpty())
    }
    @Test fun conflictingFirstFileStopsBeforeUploadingAnyLaterSequence() = runBlocking {
        val b = Batch(); b.files[b.items.first().id] = byteArrayOf(1)
        try { b.pump(); fail() } catch (_: TestFailure) { }
        assertTrue(b.puts.isEmpty()); assertEquals(5, b.store.count("n"))
    }
    @Test fun aLargeBacklogIsBoundedToTwentyUploadsPerPump() = runBlocking {
        val b = Batch()
        val items = (1L..25L).map { sequence ->
            val raw = StrictJson.parse(String(b.items.first().bytes)).apply {
                addProperty("sequence", sequence); addProperty("operation_id", sequence.toString(16).padStart(32, '0'))
            }
            b.items.first().copy(id = raw.text("operation_id"), sequence = sequence, bytes = raw.toString().toByteArray())
        }
        val store = MemoryStore(b.initial, items.first(), items.drop(1))
        SyncEngine(store, b.transport, { true }, { true }).pump("n")
        assertEquals((1L..20L).toList(), b.puts)
        assertEquals(25, store.count("n")); assertTrue(store.completions.isEmpty())
    }
}
