package de.korbiva.connectionbeta

import com.google.gson.*
import kotlinx.coroutines.*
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
        val item = OutboxItem(r.text("operation_id"), "n", r.text("device_id"), 1, r.toString().toByteArray(), status = "uploaded_unconfirmed")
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
        var inspections = 0
        var receiptReads = 0
        val puts = mutableListOf<Long>()
        val files = mutableMapOf<String, ByteArray>()
        val transport = object : SyncTransport {
            override suspend fun snapshot(previous: Snapshot?, etag: String?): Pair<Snapshot, String?> {
                snapshots++
                val raw = if (ticked && snapshotVisible) events.last().getAsJsonObject("snapshot").toString() else initial.raw
                return Contract.snapshot(raw, previous) to null
            }
            override suspend fun inspect(item: OutboxItem): ByteArray? { inspections++; return files[item.id] }
            override suspend fun submit(item: OutboxItem) {
                files[item.id]?.let {
                    if (!it.contentEquals(item.bytes)) throw TestFailure("Conflicting artificial file")
                    return
                }
                puts.add(item.sequence); files[item.id] = item.bytes.copyOf()
                if (stopAt == item.sequence) foreground = false
                if (failAt == item.sequence) { failAt = null; throw IOException("lost upload response") }
            }
            override suspend fun receipt(item: OutboxItem): String? {
                receiptReads++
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
    @Test fun freshBatchNeedsNoReceiptOrInboxReadsBeforeUploading() = runBlocking {
        val b = Batch()
        b.pump()
        assertEquals(5, b.puts.size); assertEquals(0, b.inspections)
        assertEquals(5, b.receiptReads)
    }
    @Test fun inputsReservedWhileFirstPutRunsJoinSamePump() = runBlocking {
        val b = Batch(); b.store.items.clear(); b.store.items.add(b.items.first())
        val transport = object : SyncTransport by b.transport {
            override suspend fun submit(item: OutboxItem) {
                b.transport.submit(item)
                if (item.sequence == 1L) b.store.items.addAll(b.items.drop(1))
            }
        }
        SyncEngine(b.store, transport, { true }, { true }).pump("n")
        assertEquals((1L..5L).toList(), b.puts)
        assertEquals(0, b.inspections)
    }
    @Test fun fourUploadsOverlapAndOutOfOrderRepliesStillCompleteInSequence() = runBlocking {
        val b = Batch(); b.tickWhenFull = true
        val allStarted = CompletableDeferred<Unit>()
        val finished = (1L..4L).associateWith { CompletableDeferred<Unit>() }
        var inFlight = 0; var peak = 0; var started = 0
        val completionOrder = mutableListOf<Long>()
        val transport = object : SyncTransport by b.transport {
            override suspend fun submit(item: OutboxItem) {
                assertEquals("uploading", b.store.items.single { it.id == item.id }.status)
                inFlight++; peak = maxOf(peak, inFlight)
                if (item.sequence <= 4) {
                    started++; if (started == 4) allStarted.complete(Unit)
                    allStarted.await()
                    if (item.sequence < 4) finished.getValue(item.sequence + 1).await()
                }
                b.transport.submit(item); completionOrder.add(item.sequence); inFlight--
                finished[item.sequence]?.complete(Unit)
            }
        }
        withTimeout(5_000) { SyncEngine(b.store, transport, { true }, { true }).pump("n") }
        assertEquals(4, peak); assertEquals(listOf(4L, 3L, 2L, 1L, 5L), completionOrder)
        assertEquals(0, b.store.count("n"))
        assertEquals(listOf("applied", "rejected", "applied", "applied", "applied"), b.store.completions.map { it.status })
    }
    @Test fun reusedFreshSnapshotDoesNotTriggerAnotherInitialGet() = runBlocking {
        val b = Batch(); b.store.items.clear()
        val transport = object : SyncTransport by b.transport {
            override suspend fun snapshot(previous: Snapshot?, etag: String?): Pair<Snapshot, String?> = error("Already read in this foreground cycle")
        }
        assertEquals(b.initial, SyncEngine(b.store, transport, { true }, { true }).pump("n", b.initial to "fresh"))
    }
    @Test fun aMissingPreviouslyUploadedFileIsRecoveredWithoutChangingIdentity() = runBlocking {
        val b = Batch(); b.pump()
        val missing = b.items[2]; b.files.remove(missing.id)
        b.pump()
        assertEquals(6, b.puts.size); assertEquals(3L, b.puts.last())
        assertArrayEquals(missing.bytes, b.files[missing.id])
        b.ticked = true; b.pump()
        assertEquals(0, b.store.count("n")); assertEquals(6, b.puts.size)
    }
    @Test fun directConditionalUploadResolvesUnclearExistingFileThroughActualDavAdapter() = runBlocking {
        val b = Batch(); b.store.items.removeAll { it.sequence != 1L }
        val item = b.items.first(); val calls = mutableListOf<String>()
        val transport = NextcloudDavTransport(LoginSecret("https://cloud.example.test", "test", "alias", "artificial"), "uid",
            Wire { method, url, headers, body ->
                val area = if (url.endsWith("state/current.json")) "state" else if (url.contains("/receipts/")) "receipt" else "inbox"
                calls.add("$method $area")
                when {
                    area == "state" -> Reply(200, b.initial.raw)
                    area == "receipt" -> Reply(404, "")
                    method == "PUT" -> { assertEquals("*", headers["If-None-Match"]); assertEquals(String(item.bytes), body); Reply(412, "") }
                    else -> Reply(200, String(item.bytes))
                }
            })
        SyncEngine(b.store, transport, { true }, { true }).pump("n")
        assertEquals(listOf("GET state", "PUT inbox", "GET inbox", "GET receipt"), calls)
        assertEquals("uploaded_unconfirmed", b.store.first("n")!!.status)
        assertArrayEquals(item.bytes, b.store.first("n")!!.bytes)
    }
    @Test fun backgroundTransitionWithFourInFlightDoesNotStartAnotherWindow() = runBlocking {
        val b = Batch(); val gate = CompletableDeferred<Unit>(); var started = 0
        val transport = object : SyncTransport by b.transport {
            override suspend fun submit(item: OutboxItem) {
                started++; if (started == 4) { b.foreground = false; gate.complete(Unit) }
                gate.await(); b.transport.submit(item)
            }
        }
        try { withTimeout(5_000) { SyncEngine(b.store, transport, { b.foreground }, { true }).pump("n") }; fail() }
        catch (_: TestFailure) { }
        assertEquals(4, started); assertEquals((1L..4L).toSet(), b.puts.toSet())
        assertEquals(5, b.store.count("n"))
        b.foreground = true; b.tickWhenFull = true; b.pump()
        assertEquals(5, b.puts.size); assertEquals(0, b.store.count("n"))
    }
    @Test fun parallelReceiptsKeepLaterCommandsPendingUntilFirstReceiptArrives() = runBlocking {
        val b = Batch(); b.ticked = true
        val transport = object : SyncTransport by b.transport {
            override suspend fun receipt(item: OutboxItem) = if (item.sequence == 1L) null else b.transport.receipt(item)
        }
        SyncEngine(b.store, transport, { true }, { true }).pump("n")
        assertEquals(5, b.store.count("n")); assertTrue(b.store.completions.isEmpty())
        assertTrue(b.store.items.drop(1).all { it.status == "receipt_received" })
        b.pump(); assertEquals(0, b.store.count("n")); assertTrue(b.puts.isEmpty())
    }
    @Test fun receiptReadsOverlapButNeverExceedFourRequests() = runBlocking {
        val b = Batch(); b.ticked = true
        val gate = CompletableDeferred<Unit>(); var started = 0; var inFlight = 0; var peak = 0
        val transport = object : SyncTransport by b.transport {
            override suspend fun receipt(item: OutboxItem): String? {
                started++; inFlight++; peak = maxOf(peak, inFlight)
                if (started == 4) gate.complete(Unit)
                gate.await(); yield()
                val raw = b.transport.receipt(item); inFlight--; return raw
            }
        }
        withTimeout(5_000) { SyncEngine(b.store, transport, { true }, { true }).pump("n") }
        assertEquals(4, peak); assertEquals(5, started); assertEquals(0, b.store.count("n"))
    }
    @Test fun eightRapidCommandsUploadInTwoNetworkWindowsBeforeReceiptPolling() = runBlocking {
        val b = Batch()
        val items = (1L..8L).map { sequence ->
            val raw = StrictJson.parse(String(b.items.first().bytes)).apply {
                addProperty("sequence", sequence); addProperty("operation_id", sequence.toString(16).padStart(32, '0'))
            }
            b.items.first().copy(id = raw.text("operation_id"), sequence = sequence, bytes = raw.toString().toByteArray())
        }
        val store = MemoryStore(b.initial, items.first(), items.drop(1))
        val gates = List(2) { CompletableDeferred<Unit>() }; val starts = IntArray(2)
        var uploaded = 0; var receiptReads = 0
        val transport = object : SyncTransport {
            override suspend fun snapshot(previous: Snapshot?, etag: String?) = b.initial to null
            override suspend fun inspect(item: OutboxItem): ByteArray? = error("No preliminary inbox GET")
            override suspend fun submit(item: OutboxItem) {
                val window = ((item.sequence - 1) / 4).toInt()
                starts[window]++; if (starts[window] == 4) gates[window].complete(Unit)
                gates[window].await(); uploaded++
            }
            override suspend fun receipt(item: OutboxItem): String? {
                assertEquals(8, uploaded); receiptReads++; return null
            }
        }
        withTimeout(5_000) { SyncEngine(store, transport, { true }, { true }).pump("n") }
        assertArrayEquals(intArrayOf(4, 4), starts)
        assertEquals(8, receiptReads); assertEquals(8, store.count("n"))
    }
}
