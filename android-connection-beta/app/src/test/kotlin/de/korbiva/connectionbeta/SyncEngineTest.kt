package de.korbiva.connectionbeta

import com.google.gson.*
import kotlinx.coroutines.runBlocking
import org.junit.Test
import org.junit.Assert.*
import java.io.IOException

/** Protocol orchestration against real-worker fixtures; Room durability is tested separately. */
class SyncEngineTest {
    private fun fixture() = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
    private class MemoryStore(val initial: Snapshot, val item: OutboxItem) : SyncStore {
        var cached = ConfirmedSnapshot("n", initial.raw, null)
        var pending: OutboxItem? = item
        var completed: OperationReceipt? = null
        override suspend fun identity(ns: String) = SyncIdentity(ns, item.device, 2)
        override suspend fun attach(ns: String, preferredDevice: String, snapshot: Snapshot, etag: String?) = identity(ns)
        override suspend fun cached(ns: String) = cached
        override suspend fun accept(ns: String, snapshot: Snapshot, etag: String?) { Contract.snapshot(snapshot.raw, Contract.snapshot(cached.raw)); cached = ConfirmedSnapshot(ns, snapshot.raw, etag) }
        override suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String, createdAt: String): OutboxItem = error("The engine must never invent a new operation")
        override suspend fun first(ns: String) = pending
        override suspend fun count(ns: String) = if (pending == null) 0 else 1
        override suspend fun update(item: OutboxItem) { pending = item }
        override suspend fun complete(item: OutboxItem, receipt: OperationReceipt) { completed = receipt; pending = null }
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
}
