package de.korbiva.connectionbeta

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.google.gson.JsonObject
import kotlinx.coroutines.runBlocking
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode
import java.io.File
import java.io.IOException
import java.nio.file.Files

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class PresenceQueueTest {
    private lateinit var directory: File
    private lateinit var db: SyncDatabase
    private lateinit var store: RoomSyncStore
    private lateinit var fixture: JsonObject
    private lateinit var initial: Snapshot
    private val ns = "artificial-presence-queue"
    @Before fun setup() = runBlocking {
        fixture = javaClass.classLoader!!.getResourceAsStream("presence-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        initial = Contract.snapshot(fixture.getAsJsonObject("initial").toString())
        directory = Files.createTempDirectory("korbiva-presence-test").toFile()
        reopen(); store.attach(ns, fixture.text("device_id"), initial, null)
        Unit
    }
    private fun reopen() {
        db = Room.databaseBuilder(ApplicationProvider.getApplicationContext<Context>(), SyncDatabase::class.java, File(directory, "queue.sqlite3").absolutePath).build()
        store = RoomSyncStore(db)
    }
    @After fun cleanup() { db.close(); directory.deleteRecursively() }
    private fun event(index: Int) = fixture.getAsJsonArray("events")[index].asJsonObject
    private suspend fun queue(index: Int): OutboxItem {
        val req = event(index).getAsJsonObject("request")
        return store.enqueue(ns, req.getAsJsonObject("operation"), initial.version, req.text("operation_id"), req.text("client_created_at"))
    }
    private inner class Server : SyncTransport {
        var current = initial
        var receiptsVisible = true
        var loseReply = false
        var puts = 0
        val files = mutableMapOf<String, ByteArray>()
        val receipts = mutableMapOf<String, String>()
        override suspend fun snapshot(previous: Snapshot?, etag: String?) = Contract.snapshot(current.raw, previous) to "etag-${current.version}"
        override suspend fun inspect(item: OutboxItem) = files[item.id]
        override suspend fun receipt(item: OutboxItem) = if (receiptsVisible) receipts[item.id] else null
        override suspend fun submit(item: OutboxItem) {
            files[item.id]?.let { assertArrayEquals(it, item.bytes); return }
            puts++; files[item.id] = item.bytes.copyOf()
            for (event in fixture.getAsJsonArray("events").map { it.asJsonObject }) {
                val req = event.getAsJsonObject("request")
                if (req.number("sequence") <= current.ack(item.device)) continue
                if (req.number("sequence") != current.ack(item.device) + 1 || req.text("operation_id") !in files) break
                assertEquals(req.getAsJsonObject("operation"), StrictJson.parse(String(files.getValue(req.text("operation_id")))).getAsJsonObject("operation"))
                current = Contract.snapshot(event.getAsJsonObject("snapshot").toString())
                receipts[req.text("operation_id")] = event.getAsJsonObject("receipt").toString()
            }
            if (loseReply) { loseReply = false; throw IOException("Artificial lost reply") }
        }
    }
    private fun pump(server: Server) = SyncEngine(store, server, { true }) { it.deviceApproved(fixture.text("device_id"), fixture.text("actor_uid")) }
    @Test fun purchaseCanQueueBehindPresenceAndBothSurviveRestartWithExactSequences() = runBlocking {
        val presence = queue(0)
        assertEquals(0, PendingWork.from(store.pending(ns)).changeCount)
        val purchase = queue(1)
        assertEquals(1, PendingWork.from(store.pending(ns)).changeCount)
        db.close(); reopen()
        val restored = store.pending(ns)
        assertEquals(listOf(1L, 2L), restored.map { it.sequence })
        assertArrayEquals(presence.bytes, restored[0].bytes); assertArrayEquals(purchase.bytes, restored[1].bytes)
        val server = Server(); pump(server).pump(ns)
        assertEquals(0, store.count(ns)); assertEquals(2, server.puts)
        assertEquals(1, ShoppingCommands(Contract.snapshot(store.cached(ns)!!.raw)).purchases(fixture.text("trip_id")).size)
    }
    @Test fun presenceWithLostUploadReplyKeepsItsIdentityWithoutBlockingBusinessEditing() = runBlocking {
        val presence = queue(0); val server = Server().apply { loseReply = true }
        try { pump(server).pump(ns); fail() } catch (_: IOException) { }
        db.close(); reopen()
        assertEquals(1, PendingWork.from(store.pending(ns)).totalCount)
        assertEquals(0, PendingWork.from(store.pending(ns)).changeCount)
        assertEquals(presence.id, store.first(ns)!!.id); assertArrayEquals(presence.bytes, store.first(ns)!!.bytes)
        pump(server).pump(ns)
        assertEquals(0, store.count(ns)); assertEquals(1, server.puts); assertEquals(2L, store.identity(ns).nextSequence)
    }
    @Test fun presenceAckWithoutReceiptRemainsDurableAndDoesNotAllocateAnotherOperation() = runBlocking {
        val presence = queue(0); val server = Server().apply { receiptsVisible = false }
        pump(server).pump(ns); pump(server).pump(ns)
        assertEquals(1L, Contract.snapshot(store.cached(ns)!!.raw).ack(presence.device))
        assertEquals(0, PendingWork.from(store.pending(ns)).changeCount)
        assertArrayEquals(presence.bytes, store.first(ns)!!.bytes); assertEquals(2L, store.identity(ns).nextSequence)
        server.receiptsVisible = true; pump(server).pump(ns)
        assertEquals(0, store.count(ns)); assertEquals(1, server.puts)
    }
    @Test fun purchaseAckWithoutReceiptStillCountsUntilBothCommitProofsArrive() = runBlocking {
        queue(0); val purchase = queue(1); val server = Server().apply { receiptsVisible = false }
        pump(server).pump(ns); pump(server).pump(ns)
        assertEquals(2L, Contract.snapshot(store.cached(ns)!!.raw).ack(purchase.device))
        assertEquals(1, PendingWork.from(store.pending(ns)).changeCount)
        assertEquals(2, PendingWork.from(store.pending(ns)).totalCount)
        server.receiptsVisible = true; pump(server).pump(ns)
        assertEquals(0, PendingWork.from(store.pending(ns)).changeCount); assertEquals(0, store.count(ns))
        assertEquals(2, server.puts)
    }
}
