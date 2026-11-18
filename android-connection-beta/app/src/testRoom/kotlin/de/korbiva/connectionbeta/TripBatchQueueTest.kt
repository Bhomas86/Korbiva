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
import java.nio.file.Files

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class TripBatchQueueTest {
    private lateinit var db: SyncDatabase
    private lateinit var store: RoomSyncStore
    private lateinit var dir: java.io.File
    private lateinit var fixture: JsonObject
    private lateinit var device: String
    private lateinit var initial: Snapshot
    private val ns = "synthetic-trip-batch"
    private val secondProduct = "a".repeat(32)
    private val secondEntry = "b".repeat(32)
    private fun reopen(migrate: Boolean = false) {
        val builder = Room.databaseBuilder(ApplicationProvider.getApplicationContext<Context>(), SyncDatabase::class.java, java.io.File(dir, "queue.sqlite3").absolutePath)
        if (migrate) builder.addMigrations(SyncDatabase.MIGRATION_4_5)
        db = builder.build(); store = RoomSyncStore(db)
    }
    private fun augmented(raw: JsonObject): Snapshot = Contract.snapshot(raw.deepCopy().apply {
        val data = getAsJsonObject("data")
        data.getAsJsonArray("products").add(data.getAsJsonArray("products")[0].asJsonObject.deepCopy().apply { addProperty("id", secondProduct); addProperty("name", "Zweiter Artikel") })
        data.getAsJsonArray("entries").add(fixture.getAsJsonObject("initial").getAsJsonObject("data").getAsJsonArray("entries")[0].asJsonObject.deepCopy().apply {
            addProperty("entry_id", secondEntry); addProperty("product_id", secondProduct)
        })
    }.toString())
    @Before fun setup() = runBlocking {
        fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        device = fixture.text("device_id")
        initial = augmented(fixture.getAsJsonArray("events")[1].asJsonObject.getAsJsonObject("snapshot"))
        dir = Files.createTempDirectory("trip-batch").toFile(); reopen()
        db.dao().insertIdentity(SyncIdentity(ns, device, 3))
        store.attach(ns, device, initial, null)
        Unit
    }
    @After fun cleanup() { db.close(); dir.deleteRecursively() }
    private suspend fun queueTwo(): String {
        val c = ShoppingCommands(initial); val trip = c.rows("trips").single().text("id")
        store.enqueueBatch(ns, listOf(c.check(trip, c.rows("products").first().text("id")), c.check(trip, secondProduct)), initial.version)
        return trip
    }
    private suspend fun settle(rejected: Boolean = false, foreignChange: Boolean = false) {
        val item = store.first(ns)!!
        val event = fixture.getAsJsonArray("events")[2].asJsonObject
        val raw = event.getAsJsonObject("snapshot").deepCopy()
        if (foreignChange) raw.getAsJsonObject("data").getAsJsonArray("trips")[0].asJsonObject.addProperty("revision", 3)
        val snapshot = augmented(raw)
        store.accept(ns, snapshot, null)
        val receipt = event.getAsJsonObject("receipt").deepCopy().apply {
            addProperty("operation_id", item.id); addProperty("sequence", item.sequence)
            if (rejected) { addProperty("status", "rejected"); addProperty("code", "VERSION_CONFLICT"); add("object_revision", com.google.gson.JsonNull.INSTANCE) }
        }
        store.complete(item, OperationReceipt.parse(receipt.toString(), item))
    }
    @Test fun localFinishSurvivesRestartAndOnlyCreatesFinalWireAfterOwnReceipt() = runBlocking {
        val c=ShoppingCommands(initial); val trip=c.rows("trips").single().text("id")
        val buy=c.check(trip,c.rows("products").first().text("id"))
        val view=ShoppingPreview.from(c,trip,listOf(buy))
        val wish=obj("trip.finish.request","trip_id" to trip,"expected_revision" to 1,
            "open_source_revisions" to c.guards(view.open,"entry_id"))
        store.enqueueBatch(ns,listOf(buy,wish),initial.version)
        assertEquals(1,store.pending(ns).size)
        assertEquals("trip.finish.request",store.deferred(ns).single().text("type"))
        db.close();reopen()
        settle()
        val wire=outboxOperations(store.pending(ns)).single()
        assertEquals("trip.finish",wire.text("type"))
        assertEquals(2L,wire.number("expected_revision"))
        assertEquals(2,wire.getAsJsonObject("purchase_revisions").size())
        assertTrue(store.deferred(ns).isEmpty())
    }
    @Test fun localFinishNeverGoesOnWireWithoutPredecessor() = runBlocking {
        assertThrows(TestFailure::class.java) { runBlocking {
            store.enqueueBatch(ns,listOf(obj("trip.finish.request","trip_id" to ShoppingCommands(initial).rows("trips").single().text("id"))),initial.version)
        } }
        assertTrue(store.pending(ns).isEmpty())
    }
    @Test fun orderedPurchasesSurviveReopenAllocateOnlyAfterReceiptAndNeverRewriteFirstBytes() = runBlocking {
        queueTwo()
        val first = store.first(ns)!!; val immutable = first.bytes.copyOf()
        assertEquals(1, store.pending(ns).size); assertEquals(1, store.deferred(ns).size)
        assertEquals(4L, store.identity(ns).nextSequence)
        db.close(); reopen()
        assertArrayEquals(immutable, store.first(ns)!!.bytes)
        settle()
        val second = store.first(ns)!!
        assertEquals(4L, second.sequence); assertEquals(2L, outboxOperations(listOf(second)).single().number("expected_revision"))
        assertEquals(secondProduct, outboxOperations(listOf(second)).single().text("product_id"))
        assertTrue(store.deferred(ns).isEmpty())
    }
    @Test fun rejectionAndInterveningForeignRevisionStopDependentActionsVisibly() = runBlocking {
        queueTwo(); settle(rejected = true)
        assertNull(store.first(ns)); assertTrue(store.deferred(ns).isEmpty())
        assertTrue(store.conflicts(ns).any { it.code == "LOCAL_DEPENDENCY_CONFLICT" })
    }
    @Test fun foreignRevisionDoesNotGetSilentlyRebased() = runBlocking {
        queueTwo(); settle(foreignChange = true)
        assertNull(store.first(ns)); assertEquals("LOCAL_DEPENDENCY_CONFLICT", store.conflicts(ns).single().code)
    }
    @Test fun manyIndependentStoreNamesAreReservedTogetherAndOversizedBatchRollsBack() = runBlocking {
        store.enqueueBatch(ns, (1..8).map { obj("store.create", "id" to freshId(), "name" to "Markt $it") }, initial.version)
        assertEquals(8, store.pending(ns).size)
        val next = store.identity(ns).nextSequence
        assertThrows(TestFailure::class.java) { runBlocking { store.enqueueBatch(ns, (1..101).map { obj("store.create", "id" to freshId(), "name" to "Zu viel $it") }, initial.version) } }
        assertEquals(next, store.identity(ns).nextSequence)
    }
    @Test fun versionFourMigrationKeepsUnclearBytesAndSequence() = runBlocking {
        queueTwo()
        // A genuine v4 DB has no deferred table. Keep the original unclear wire
        // operation while removing only the v5 addition for the migration case.
        db.openHelper.writableDatabase.execSQL("DROP TABLE queued_action")
        db.openHelper.writableDatabase.version = 4
        val original = store.first(ns)!!
        db.close(); reopen(migrate = true)
        assertArrayEquals(original.bytes, store.first(ns)!!.bytes)
        assertEquals(4L, store.identity(ns).nextSequence)
        assertTrue(store.deferred(ns).isEmpty())
    }
}
