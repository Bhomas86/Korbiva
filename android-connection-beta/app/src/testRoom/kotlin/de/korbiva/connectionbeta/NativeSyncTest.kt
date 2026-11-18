package de.korbiva.connectionbeta

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.google.gson.*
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
class NativeSyncTest {
    private lateinit var directory: File
    private lateinit var db: SyncDatabase
    private lateinit var store: RoomSyncStore
    private lateinit var fixture: JsonObject
    private lateinit var initial: Snapshot
    private lateinit var device: String
    private val ns = "artificial-account-and-dataset-a"
    @Before fun setup() = runBlocking {
        fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        device = fixture.text("device_id")
        initial = Contract.snapshot(fixture.getAsJsonObject("initial").toString())
        directory = Files.createTempDirectory("korbiva-room-test").toFile()
        reopen()
        store.attach(ns, device, initial, "initial-etag")
        Unit
    }
    private fun reopen() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        db = Room.databaseBuilder(context, SyncDatabase::class.java, File(directory, "queue.sqlite3").absolutePath).build()
        store = RoomSyncStore(db)
    }
    @After fun cleanup() { db.close(); directory.deleteRecursively() }
    private fun event(index: Int) = fixture.getAsJsonArray("events")[index].asJsonObject
    private suspend fun enqueue(index: Int, version: Long): OutboxItem {
        val request = event(index).getAsJsonObject("request")
        return store.enqueue(ns, request.getAsJsonObject("operation"), version, request.text("operation_id"), request.text("client_created_at"))
    }
    private inner class Server : SyncTransport {
        var current = initial
        var receiptsVisible = true
        var snapshotVisible = true
        var lostReply = false
        var ackOnly = false
        var forgedReceipt: String? = null
        var calls = 0
        var puts = 0
        val files = mutableMapOf<String, ByteArray>()
        val receipts = mutableMapOf<String, String>()
        override suspend fun snapshot(previous: Snapshot?, etag: String?): Pair<Snapshot, String?> {
            calls++
            val value = if (snapshotVisible) current else initial
            return Contract.snapshot(value.raw, previous) to "etag-${value.version}"
        }
        override suspend fun inspect(item: OutboxItem): ByteArray? { calls++; return files[item.id] }
        override suspend fun receipt(item: OutboxItem): String? { calls++; return if (receiptsVisible) forgedReceipt ?: receipts[item.id] else null }
        override suspend fun submit(item: OutboxItem) {
            calls++
            files[item.id]?.let {
                if (!it.contentEquals(item.bytes)) throw TestFailure("Artificial conflicting existing file")
                return
            }
            puts++; files[item.id] = item.bytes.copyOf()
            val e = fixture.getAsJsonArray("events").map { it.asJsonObject }.single { it.getAsJsonObject("request").text("operation_id") == item.id }
            assertEquals(e.getAsJsonObject("request").getAsJsonObject("operation"), StrictJson.parse(String(item.bytes)).getAsJsonObject("operation"))
            if (ackOnly) {
                val raw = initial.json.deepCopy(); raw.getAsJsonObject("processed_sequences").addProperty(device, item.sequence)
                current = Contract.snapshot(raw.toString())
            } else {
                // DAV accepts files independently. Like the actual worker, this
                // fixture server commits only the contiguous device prefix.
                for (event in fixture.getAsJsonArray("events").map { it.asJsonObject }) {
                    val request = event.getAsJsonObject("request")
                    if (request.number("sequence") <= current.ack(device)) continue
                    if (request.number("sequence") != current.ack(device) + 1 || request.text("operation_id") !in files) break
                    current = Contract.snapshot(event.getAsJsonObject("snapshot").toString())
                    receipts[request.text("operation_id")] = event.getAsJsonObject("receipt").toString()
                }
            }
            if (lostReply) { lostReply = false; throw IOException("artificial lost response") }
        }
    }
    private fun engine(server: SyncTransport, foreground: () -> Boolean = { true }) = SyncEngine(store, server, foreground) { it.deviceApproved(device, fixture.text("actor_uid")) }

    @Test fun reservationAndExactBytesSurviveClosingAndReopeningRealRoomDatabase() = runBlocking {
        val item = enqueue(0, initial.version)
        db.close(); reopen()
        val recovered = store.first(ns)!!
        assertEquals(item.id, recovered.id); assertEquals(item.sequence, recovered.sequence)
        assertArrayEquals(item.bytes, recovered.bytes)
        assertEquals(device, store.identity(ns).device)
        assertEquals(2L, store.identity(ns).nextSequence)
    }
    @Test fun failedReservationRollsBackSequenceAndOutboxTogether() = runBlocking {
        try { store.enqueue(ns, obj("entry.add", "oversized" to "x".repeat(17_000)), initial.version); fail() } catch (_: TestFailure) { }
        assertEquals(1L, store.identity(ns).nextSequence); assertEquals(0, store.count(ns))
        try { enqueue(0, initial.version + 1); fail() } catch (_: TestFailure) { }
        assertEquals(1L, store.identity(ns).nextSequence)
    }
    @Test fun lostUploadReplyResumesSameOperationAndDoesNotReapply() = runBlocking {
        val item = enqueue(0, initial.version)
        val server = Server().apply { lostReply = true }
        try { engine(server).pump(ns); fail() } catch (_: IOException) { }
        assertArrayEquals(item.bytes, store.first(ns)!!.bytes)
        db.close(); reopen()
        engine(server).pump(ns)
        assertEquals(1, server.puts); assertEquals(0, store.count(ns))
        assertEquals(2L, store.identity(ns).nextSequence)
    }
    @Test fun wholeBatchSurvivesRoomRestartAfterLostMiddleReply() = runBlocking {
        val originals = (0..4).map { enqueue(it, initial.version) }
        val server = Server()
        var lost = false
        val transport = object : SyncTransport by server {
            override suspend fun submit(item: OutboxItem) {
                server.submit(item)
                if (item.sequence == 3L && !lost) { lost = true; throw IOException("lost middle reply") }
            }
        }
        try { engine(transport).pump(ns); fail() } catch (_: IOException) { }
        assertTrue(server.puts in 1..4); assertEquals(5, store.count(ns))
        assertArrayEquals(originals[2].bytes, server.files[originals[2].id])
        assertEquals("uploading", store.pending(ns).single { it.sequence == 3L }.status)
        db.close(); reopen()
        assertEquals("uploading", store.pending(ns).single { it.sequence == 3L }.status)
        store.pending(ns).zip(originals).forEach { (saved, original) ->
            assertEquals(original.id, saved.id); assertArrayEquals(original.bytes, saved.bytes)
        }
        val final = engine(transport).pump(ns)
        assertEquals(5, server.puts); assertEquals(0, store.count(ns))
        assertEquals(6L, store.identity(ns).nextSequence)
        assertEquals("VERSION_CONFLICT", store.conflicts(ns).single().code)
        assertEquals(event(4).getAsJsonObject("snapshot").toString(), final.raw)
    }
    @Test fun uploadAndAdvancedAckWithoutReceiptNeverMeanConfirmed() = runBlocking {
        enqueue(0, initial.version)
        val server = Server().apply { receiptsVisible = false; ackOnly = true }
        engine(server).pump(ns); engine(server).pump(ns)
        assertEquals(1, server.puts); assertEquals(1, store.count(ns))
        assertEquals("uploaded_unconfirmed", store.first(ns)!!.status)
    }
    @Test fun receiptWithoutMatchingSnapshotSurvivesRestartAndWaits() = runBlocking {
        enqueue(0, initial.version)
        val server = Server().apply { snapshotVisible = false }
        engine(server).pump(ns)
        assertEquals("receipt_received", store.first(ns)!!.status)
        db.close(); reopen(); server.snapshotVisible = true
        engine(server).pump(ns)
        assertEquals(1, server.puts); assertEquals(0, store.count(ns))
    }
    @Test fun workerVersionConflictBecomesVisibleWithoutBlockingNextSequence() = runBlocking {
        val server = Server()
        enqueue(0, initial.version); val after = engine(server).pump(ns)
        enqueue(1, after.version); engine(server).pump(ns)
        assertEquals(0, store.count(ns))
        assertEquals("VERSION_CONFLICT", store.conflicts(ns).single().code)
        assertEquals(3L, store.identity(ns).nextSequence)
        assertEquals(after.data, Contract.snapshot(store.cached(ns)!!.raw).data)
        enqueue(2, after.version); val bought = engine(server).pump(ns)
        assertEquals(0, store.count(ns)); assertEquals(2, bought.data.getAsJsonArray("purchased_entries").size())
    }
    @Test fun conflictingExistingFileIsNeverOverwritten() = runBlocking {
        val item = enqueue(0, initial.version)
        val server = Server().apply { files[item.id] = "different bytes".toByteArray() }
        try { engine(server).pump(ns); fail() } catch (_: TestFailure) { }
        assertEquals(0, server.puts); assertArrayEquals(item.bytes, store.first(ns)!!.bytes)
    }
    @Test fun forgedReceiptCannotClearDurablePendingOperation() = runBlocking {
        val item = enqueue(0, initial.version)
        val server = Server().apply { forgedReceipt = event(0).getAsJsonObject("receipt").deepCopy().apply { addProperty("operation_id", "f".repeat(32)) }.toString() }
        try { engine(server).pump(ns); fail() } catch (_: TestFailure) { }
        assertEquals(item.id, store.first(ns)!!.id)
    }
    @Test fun foregroundBoundaryPreventsAnyNetworkCallAndKeepsQueue() = runBlocking {
        enqueue(0, initial.version)
        val server = Server()
        try { engine(server) { false }.pump(ns); fail() } catch (_: TestFailure) { }
        assertEquals(0, server.calls); assertEquals(1, store.count(ns))
    }
    @Test fun lostCacheAndDifferentAccountNeverResetOrMixPendingIdentity() = runBlocking {
        val old = enqueue(0, initial.version)
        store.dropCache(ns)
        val b = "artificial-account-b"
        store.attach(b, "e".repeat(32), initial, null)
        assertNull(store.first(b)); assertEquals(1L, store.identity(b).nextSequence)
        val same = store.attach(ns, "d".repeat(32), initial, null)
        assertEquals(device, same.device); assertEquals(2L, same.nextSequence)
        assertArrayEquals(old.bytes, store.first(ns)!!.bytes)
    }
    @Test fun productAndListBatchIsDurableAndReservesConsecutiveStableSequences() = runBlocking {
        val c = ShoppingCommands(initial); val unit = c.rows("units").first().text("id")
        val p = obj("product.create", "id" to freshId(), "name" to "Haferdrink", "unit_ids" to listOf(unit), "default_unit_id" to unit)
        store.enqueueBatch(ns, productAndListEntry(p, null, "2.5", freshId(), c), initial.version)
        val first = store.first(ns)!!; assertEquals(2, store.count(ns))
        assertEquals(3L, store.identity(ns).nextSequence)
        db.close(); reopen()
        assertEquals(first.id, store.first(ns)!!.id); assertArrayEquals(first.bytes, store.first(ns)!!.bytes)
        val saved = db.openHelper.readableDatabase.query("SELECT bytes FROM outbox ORDER BY sequence").use { cursor ->
            val rows = mutableListOf<String>(); while (cursor.moveToNext()) rows.add(String(cursor.getBlob(0))); rows
        }
        assertEquals(p.text("id"), StrictJson.parse(saved[1]).getAsJsonObject("operation").text("product_id"))
    }
    @Test fun secondFailureRollsBackWholeBatchWithoutSequenceGap() = runBlocking {
        try {
            store.enqueueBatch(ns, listOf(obj("product.create", "name" to "New"), obj("entry.add", "large" to "x".repeat(17_000))), initial.version)
            fail()
        } catch (_: TestFailure) { }
        assertEquals(0, store.count(ns)); assertEquals(1L, store.identity(ns).nextSequence)
    }
    @Test fun schemaOneMigrationKeepsUnclearOperationAndIdentity() = runBlocking {
        val request = event(0).getAsJsonObject("request"); val bytes = request.toString().toByteArray()
        db.close()
        val file = File(directory, "legacy.sqlite3")
        val schema = javaClass.classLoader!!.getResourceAsStream("de.korbiva.connectionbeta.SyncDatabase/1.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }.getAsJsonObject("database")
        val old = android.database.sqlite.SQLiteDatabase.openOrCreateDatabase(file, null)
        for (e in schema.getAsJsonArray("entities")) old.execSQL(e.asJsonObject.text("createSql").replace("\${TABLE_NAME}", e.asJsonObject.text("tableName")))
        for (e in schema.getAsJsonArray("entities")) for (index in (e.asJsonObject.getAsJsonArray("indices") ?: JsonArray())) {
            old.execSQL(index.asJsonObject.text("createSql").replace("\${TABLE_NAME}", e.asJsonObject.text("tableName")))
        }
        for (q in schema.getAsJsonArray("setupQueries")) old.execSQL(q.asString)
        old.execSQL("INSERT INTO sync_identity VALUES (?,?,?)", arrayOf<Any?>(ns, device, 2))
        old.execSQL("INSERT INTO confirmed_snapshot VALUES (?,?,?)", arrayOf(ns, initial.raw, "etag"))
        old.execSQL("INSERT INTO outbox VALUES (?,?,?,?,?,?,?)", arrayOf(request.text("operation_id"), ns, device, 1, bytes, "uploaded_unconfirmed", null))
        old.version = 1; old.close()
        db = Room.databaseBuilder(ApplicationProvider.getApplicationContext<Context>(), SyncDatabase::class.java, file.absolutePath).addMigrations(SyncDatabase.MIGRATION_1_2, SyncDatabase.MIGRATION_2_3, SyncDatabase.MIGRATION_3_4, SyncDatabase.MIGRATION_4_5).build()
        store = RoomSyncStore(db)
        assertArrayEquals(bytes, store.first(ns)!!.bytes); assertEquals(2L, store.identity(ns).nextSequence)
        assertEquals(initial.raw, store.cached(ns)!!.raw)
    }
    @Test fun pendingWishCanChangeAndDeleteWithoutChangingReservedBytesOrSequence() = runBlocking {
        val c = ShoppingCommands(initial); val p = c.rows("products").first().text("id"); val u = c.rows("units").first().text("id")
        store.enqueueBatch(ns, listOf(c.add(p, null, "1", u, freshId())), initial.version)
        val wire = store.first(ns)!!
        store.changeEdit(ns, wire.id, "5", u, false)
        assertArrayEquals(wire.bytes, store.first(ns)!!.bytes)
        db.close(); reopen()
        assertEquals("5", store.edits(ns).single().quantity)
        store.changeEdit(ns, wire.id, "5", u, true)
        assertTrue(store.edits(ns).single().removed)
        assertArrayEquals(wire.bytes, store.first(ns)!!.bytes)
        assertEquals(2L, store.identity(ns).nextSequence)
    }
    @Test fun receiptCreatesNewFollowupPreservingOtherPlannedQuantity() = runBlocking {
        val c = ShoppingCommands(initial); val p = c.rows("products").first().text("id"); val u = c.rows("units").first().text("id")
        store.enqueueBatch(ns, listOf(c.add(p, null, "1", u, freshId())), initial.version)
        val wire = store.first(ns)!!
        store.changeEdit(ns, wire.id, "5", u, false)
        val confirmed = Contract.snapshot(event(0).getAsJsonObject("snapshot").toString())
        store.accept(ns, confirmed, null)
        val receipt = event(0).getAsJsonObject("receipt").deepCopy().apply { addProperty("operation_id", wire.id) }
        store.complete(wire, OperationReceipt.parse(receipt.toString(), wire))
        val followup = store.first(ns)!!
        assertNotEquals(wire.id, followup.id); assertEquals(2L, followup.sequence)
        val op = StrictJson.parse(String(followup.bytes)).getAsJsonObject("operation")
        assertEquals("entry.quantity.adjust", op.text("type")); assertEquals("4", op.text("delta"))
        db.close(); reopen(); assertArrayEquals(followup.bytes, store.first(ns)!!.bytes)
        assertEquals("5", store.edits(ns).single().quantity)
    }
    @Test fun removalIsImmediatelyRecordedAndRepeatedRemovalDoesNotAllocateAgain() = runBlocking {
        val c = ShoppingCommands(initial); val row = c.rows("entries").first()
        store.enqueueBatch(ns, listOf(c.remove(row)), initial.version)
        val pending = store.edits(ns).single()
        assertTrue(pending.removed)
        store.changeEdit(ns, pending.id, pending.quantity, pending.unit, true)
        assertEquals(1, store.count(ns)); assertEquals(2L, store.identity(ns).nextSequence)
    }
    @Test fun localRemovalSurvivesRoomRestartAndRejectedReceiptMakesRowVisibleAgain() = runBlocking {
        val c = ShoppingCommands(initial); val row = c.rows("entries").first()
        store.enqueueBatch(ns, listOf(c.remove(row)), initial.version)
        val original = store.first(ns)!!
        assertTrue(row.text("entry_id") in pendingPlanningRemovals(store.pending(ns), store.edits(ns)))
        db.close(); reopen()
        assertTrue(row.text("entry_id") in pendingPlanningRemovals(store.pending(ns), store.edits(ns)))
        assertArrayEquals(original.bytes, store.first(ns)!!.bytes)
        val ack = initial.json.deepCopy().apply { getAsJsonObject("processed_sequences").addProperty(device, original.sequence) }
        store.accept(ns, Contract.snapshot(ack.toString()), null)
        val receipt = event(1).getAsJsonObject("receipt").deepCopy().apply {
            addProperty("operation_id", original.id); addProperty("sequence", original.sequence)
            addProperty("state_version", initial.version)
        }
        store.complete(original, OperationReceipt.parse(receipt.toString(), original))
        assertTrue(pendingPlanningRemovals(store.pending(ns), store.edits(ns)).isEmpty())
        assertEquals("VERSION_CONFLICT", store.conflicts(ns).single().code)
        assertTrue(ShoppingCommands(Contract.snapshot(store.cached(ns)!!.raw)).rows("entries").any { it.text("entry_id") == row.text("entry_id") })
    }
    @Test fun rapidEditsOfSameConfirmedRowReuseLocalWishWithoutExtraFrozenOperation() = runBlocking {
        val c = ShoppingCommands(initial); val row = c.rows("entries").first(); val unit = row.text("unit_id")
        store.enqueueBatch(ns, listOf(c.setQuantity(row, "3", unit)), initial.version)
        val first = store.first(ns)!!
        store.enqueueBatch(ns, listOf(c.setQuantity(row, "5", unit)), initial.version)
        assertEquals(1, store.count(ns)); assertEquals(2L, store.identity(ns).nextSequence)
        assertArrayEquals(first.bytes, store.first(ns)!!.bytes)
        assertEquals("5", store.edits(ns).single().quantity)
        assertEquals("3", store.edits(ns).single().sentQuantity)
    }
    @Test fun unknownServerSequenceCannotSilentlyAdvanceLocalCounter() = runBlocking {
        val changed = initial.json.deepCopy().apply { getAsJsonObject("processed_sequences").addProperty(device, 20) }
        try { store.accept(ns, Contract.snapshot(changed.toString()), null); fail() } catch (_: TestFailure) { }
        assertEquals(initial.raw, store.cached(ns)!!.raw); assertEquals(1L, store.identity(ns).nextSequence)
    }
    @Test fun boundUidIsRequiredForWriting() = runBlocking {
        assertTrue(initial.deviceApproved(device, fixture.text("actor_uid")))
        assertFalse(initial.deviceApproved(device, "other-user"))
        enqueue(0, initial.version)
        val server = Server()
        try { SyncEngine(store, server, { true }, { false }).pump(ns); fail() } catch (_: TestFailure) { }
        assertEquals(0, server.puts); assertEquals(1, store.count(ns))
    }
    @Test fun realDavAdapterAndRoomResumeAfterLostHttpReplyWithoutDuplicatePut() = runBlocking {
        val item = enqueue(0, initial.version)
        val e = event(0)
        var applied = false; var puts = 0
        val transport = NextcloudDavTransport(LoginSecret("https://cloud.example.test", "test", "alias", "synthetic"), fixture.text("actor_uid"),
            Wire { method, url, headers, body ->
                when {
                    url.endsWith("state/current.json") -> Reply(200, if (applied) e.getAsJsonObject("snapshot").toString() else initial.raw)
                    url.contains("/receipts/") -> if (applied) Reply(200, e.getAsJsonObject("receipt").toString()) else Reply(404, "")
                    method == "GET" -> Reply(404, "")
                    else -> {
                        assertEquals("PUT", method); assertEquals("*", headers["If-None-Match"])
                        assertArrayEquals(item.bytes, body!!.toByteArray()); puts++; applied = true
                        throw IOException("simulated HTTP reply lost after server accepted bytes")
                    }
                }
            })
        try { engine(transport).pump(ns); fail() } catch (_: IOException) { }
        db.close(); reopen()
        assertArrayEquals(item.bytes, store.first(ns)!!.bytes)
        engine(transport).pump(ns)
        assertEquals(1, puts); assertEquals(0, store.count(ns))
    }
    @Test fun davHttpFailuresKeepIdentitySequenceAndBytesAcrossRoomRestart() = runBlocking {
        val item = enqueue(0, initial.version)
        for (status in listOf(401, 403, 429, 503)) {
            val transport = NextcloudDavTransport(LoginSecret("https://cloud.example.test", "test", "alias", "synthetic"), fixture.text("actor_uid"),
                Wire { method, url, _, _ -> when {
                    url.endsWith("state/current.json") -> Reply(200, initial.raw)
                    method == "GET" -> Reply(404, "")
                    else -> Reply(status, "")
                } })
            try { engine(transport).pump(ns); fail() } catch (failure: HttpFailure) { assertEquals(status, failure.status) }
            db.close(); reopen()
            val restored = store.first(ns)!!
            assertEquals(item.id, restored.id); assertEquals(item.sequence, restored.sequence)
            assertArrayEquals(item.bytes, restored.bytes); assertEquals(2L, store.identity(ns).nextSequence)
        }
    }

}
