package de.korbiva.connectionbeta

import android.content.Context
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.google.gson.JsonArray
import com.google.gson.JsonNull
import com.google.gson.JsonObject
import kotlinx.coroutines.runBlocking
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode
import java.io.File
import java.nio.file.Files

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class CatalogQueueTest {
    private lateinit var directory: File
    private lateinit var db: SyncDatabase
    private lateinit var store: RoomSyncStore
    private lateinit var initial: Snapshot
    private lateinit var device: String
    private val ns = "artificial-catalog-queue"
    private val context get() = ApplicationProvider.getApplicationContext<Context>()
    @Before fun setup() = runBlocking {
        val fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        initial = Contract.snapshot(fixture.getAsJsonObject("initial").toString())
        device = fixture.text("device_id")
        directory = Files.createTempDirectory("korbiva-catalog-test").toFile()
        reopen()
        store.attach(ns, device, initial, "initial-etag")
        Unit
    }
    private fun reopen() {
        db = Room.databaseBuilder(context, SyncDatabase::class.java, File(directory, "queue.sqlite3").absolutePath).build()
        store = RoomSyncStore(db)
    }
    @After fun cleanup() { db.close(); directory.deleteRecursively() }
    private val product get() = ShoppingCommands(initial).rows("products").first()
    private val market get() = ShoppingCommands(initial).rows("stores").first()
    private fun rename(row: JsonObject, name: String, family: String = "product") = obj("$family.rename", "id" to row.text("id"), "expected_revision" to row.number("revision"), "name" to name)
    private suspend fun queue(op: JsonObject) = store.enqueueBatch(ns, listOf(op), Contract.snapshot(store.cached(ns)!!.raw).version)
    private fun operation(item: OutboxItem) = outboxOperations(listOf(item)).single()
    /** Artificial confirmed commit: valid snapshot plus exact operation-bound receipt. */
    private suspend fun commit(item: OutboxItem, rejected: Boolean = false, foreignRevision: Boolean = false) {
        val op = operation(item)
        val raw = StrictJson.parse(store.cached(ns)!!.raw)
        val version = raw.number("state_version") + 1
        var revision: Long? = null
        if (!rejected) {
            val table = catalogFamily(op)!! + "s"
            val rows = raw.getAsJsonObject("data").getAsJsonArray(table)
            val row = rows.map { it.asJsonObject }.firstOrNull { it.text("id") == op.text("id") }
                ?: rows.first().asJsonObject.deepCopy().apply { addProperty("id", op.text("id")); addProperty("revision", 0); rows.add(this) }
            revision = row.number("revision") + 1
            for ((key, value) in catalogFields(op).entrySet()) row.add(key, value.deepCopy())
            row.addProperty("revision", revision)
            if (foreignRevision) { row.addProperty("revision", revision + 1); row.addProperty("name", "Foreign") }
        }
        raw.addProperty("state_version", version)
        raw.getAsJsonObject("processed_sequences").addProperty(device, item.sequence)
        store.accept(ns, Contract.snapshot(raw.toString()), "etag-$version")
        val receipt = JsonObject().apply {
            addProperty("schema_version", 1); addProperty("operation_id", item.id); addProperty("device_id", device)
            addProperty("sequence", item.sequence); addProperty("status", if (rejected) "rejected" else "applied")
            addProperty("state_version", version)
            if (revision == null) add("object_revision", JsonNull.INSTANCE) else addProperty("object_revision", revision)
            if (rejected) addProperty("code", "VERSION_CONFLICT") else add("code", JsonNull.INSTANCE)
            add("message", JsonNull.INSTANCE)
        }
        store.complete(item, OperationReceipt.parse(receipt.toString(), item))
    }
    @Test fun independentEditsAndStartsReserveConsecutiveSequencesWithoutServerWait() = runBlocking {
        queue(rename(product, "Product A")); queue(rename(market, "Store A", "store"))
        queue(ShoppingCommands(initial).start(market.text("id")))
        queue(ShoppingCommands(initial).start(market.text("id")))
        assertEquals(listOf(1L, 2L, 3L), store.pending(ns).map { it.sequence })
        assertEquals(4L, store.identity(ns).nextSequence)
        assertEquals(setOf(market.text("id")), pendingStartStores(outboxOperations(store.pending(ns))))
        val projected = catalogRows(initial, store.catalogs(ns), "products")
        assertEquals("Product A", projected.first().text("name"))
        assertNotEquals("Product A", product.text("name"))
    }
    @Test fun sameObjectWishSurvivesRestartWithoutChangingFrozenBytes() = runBlocking {
        queue(rename(product, "First")); val wire = store.first(ns)!!
        queue(rename(product, "Middle")); queue(rename(product, "Last"))
        assertEquals(1, store.count(ns)); assertEquals(2L, store.identity(ns).nextSequence)
        db.close(); reopen()
        assertArrayEquals(wire.bytes, store.first(ns)!!.bytes)
        assertEquals("Last", catalogRows(initial, store.catalogs(ns), "products").first().text("name"))
        commit(wire)
        val followup = store.first(ns)!!
        assertNotEquals(wire.id, followup.id); assertEquals(2L, followup.sequence)
        assertEquals("Last", operation(followup).text("name")); assertEquals(2L, operation(followup).number("expected_revision"))
        commit(followup)
        assertEquals(0, store.count(ns)); assertEquals("confirmed", store.catalogs(ns).single().status)
        assertEquals("Last", ShoppingCommands(Contract.snapshot(store.cached(ns)!!.raw)).rows("products").first().text("name"))
    }
    @Test fun creationCanBeRenamedAndUnitsEditedBeforeFirstConfirmation() = runBlocking {
        val u = product.text("default_unit_id"); val id = freshId()
        queue(obj("product.create", "id" to id, "name" to "New", "unit_ids" to listOf(u), "default_unit_id" to u))
        val created = catalogRows(initial, store.catalogs(ns), "products").single { it.text("id") == id }
        assertEquals(0L, created.number("revision"))
        queue(rename(created, "Renamed"))
        // Same unit selection is intentionally a no-op after the create receipt.
        queue(obj("product.units.set", "id" to id, "expected_revision" to 0, "unit_ids" to listOf(u), "default_unit_id" to u))
        commit(store.first(ns)!!)
        assertEquals("product.rename", operation(store.first(ns)!!).text("type"))
        commit(store.first(ns)!!)
        assertEquals(0, store.count(ns))
        assertEquals("Renamed", ShoppingCommands(Contract.snapshot(store.cached(ns)!!.raw)).entity("products", id).text("name"))
    }
    @Test fun multipleCreationsCanBeQueuedBeforeAnyConfirmation() = runBlocking {
        val u = product.text("default_unit_id")
        repeat(4) { n -> queue(obj("product.create", "id" to freshId(), "name" to "New $n", "unit_ids" to listOf(u), "default_unit_id" to u)) }
        repeat(3) { n -> queue(obj("store.create", "id" to freshId(), "name" to "Market $n")) }
        queue(obj("unit.create", "id" to freshId(), "name" to "Pack", "symbol" to "Pk", "compatibility_key" to freshId(), "base_factor" to "1"))
        assertEquals((1L..8L).toList(), store.pending(ns).map { it.sequence })
        val bytes = store.pending(ns).map { it.bytes }
        db.close(); reopen()
        store.pending(ns).zip(bytes).forEach { (item, before) -> assertArrayEquals(before, item.bytes) }
        while (store.count(ns) > 0) commit(store.first(ns)!!)
        assertEquals(9L, store.identity(ns).nextSequence)
        assertEquals(8, store.catalogs(ns).count { it.status == "confirmed" })
    }
    @Test fun renameAndActualUnitChangeContinueInOwnRevisionOrder() = runBlocking {
        val extra = ShoppingCommands(initial).rows("units").first().deepCopy().apply { addProperty("id", freshId()); addProperty("name", "Other") }
        val raw = initial.json.deepCopy().apply {
            addProperty("state_version", initial.version + 1)
            getAsJsonObject("data").getAsJsonArray("units").add(extra)
        }
        store.accept(ns, Contract.snapshot(raw.toString()), null)
        queue(rename(product, "First")); queue(rename(product, "Last"))
        queue(obj("product.units.set", "id" to product.text("id"), "expected_revision" to 1,
            "unit_ids" to listOf(product.text("default_unit_id"), extra.text("id")), "default_unit_id" to extra.text("id")))
        commit(store.first(ns)!!)
        assertEquals("product.rename", operation(store.first(ns)!!).text("type"))
        commit(store.first(ns)!!)
        assertEquals("product.units.set", operation(store.first(ns)!!).text("type"))
        assertEquals(3L, operation(store.first(ns)!!).number("expected_revision"))
        commit(store.first(ns)!!)
        val confirmed = ShoppingCommands(Contract.snapshot(store.cached(ns)!!.raw)).entity("products", product.text("id"))
        assertEquals("Last", confirmed.text("name")); assertEquals(extra.text("id"), confirmed.text("default_unit_id"))
        assertEquals(0, store.count(ns))
    }
    @Test fun foreignRevisionKeepsUnsentWishAsConflictAndDoesNotOverwrite() = runBlocking {
        queue(rename(product, "First")); queue(rename(product, "Last"))
        commit(store.first(ns)!!, foreignRevision = true)
        assertEquals(0, store.count(ns))
        assertEquals("conflict", store.catalogs(ns).single().status)
        assertEquals("Last", StrictJson.parse(store.catalogs(ns).single().wish).text("name"))
        assertEquals("LOCAL_DEPENDENCY_CONFLICT", store.conflicts(ns).single().code)
        assertEquals("Foreign", catalogRows(Contract.snapshot(store.cached(ns)!!.raw), store.catalogs(ns), "products").first().text("name"))
    }
    @Test fun rejectedEditPreservesLaterWishAndDoesNotBlockOtherObject() = runBlocking {
        queue(rename(product, "First")); queue(rename(product, "Last")); queue(rename(market, "Store", "store"))
        commit(store.first(ns)!!, rejected = true)
        assertEquals("store.rename", operation(store.first(ns)!!).text("type"))
        assertEquals(setOf("VERSION_CONFLICT", "LOCAL_DEPENDENCY_CONFLICT"), store.conflicts(ns).map { it.code }.toSet())
        commit(store.first(ns)!!)
        assertEquals(0, store.count(ns))
    }
    @Test fun singleRejectedWishHasOneConflictAndCanBeExplicitlyRetried() = runBlocking {
        queue(rename(product, "First")); commit(store.first(ns)!!, rejected = true)
        assertEquals(1, store.conflicts(ns).size)
        queue(rename(product, "Retry")); commit(store.first(ns)!!)
        assertEquals(0, store.count(ns)); assertEquals("confirmed", store.catalogs(ns).single().status)
    }
    @Test fun schemaThreeMigrationKeepsIdentityCachePlanningAndImmutableCatalogRequest() = runBlocking {
        val op = rename(product, "Legacy pending")
        val wire = store.enqueue(ns, op, initial.version)
        db.close()
        val file = File(directory, "legacy.sqlite3")
        val schema = javaClass.classLoader!!.getResourceAsStream("de.korbiva.connectionbeta.SyncDatabase/3.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }.getAsJsonObject("database")
        val old = android.database.sqlite.SQLiteDatabase.openOrCreateDatabase(file, null)
        for (e in schema.getAsJsonArray("entities")) {
            old.execSQL(e.asJsonObject.text("createSql").replace("\${TABLE_NAME}", e.asJsonObject.text("tableName")))
            for (index in (e.asJsonObject.getAsJsonArray("indices") ?: JsonArray())) old.execSQL(index.asJsonObject.text("createSql").replace("\${TABLE_NAME}", e.asJsonObject.text("tableName")))
        }
        for (q in schema.getAsJsonArray("setupQueries")) old.execSQL(q.asString)
        old.execSQL("INSERT INTO sync_identity VALUES (?,?,?)", arrayOf<Any?>(ns, device, 2))
        old.execSQL("INSERT INTO confirmed_snapshot VALUES (?,?,?)", arrayOf(ns, initial.raw, "legacy-etag"))
        old.execSQL("INSERT INTO outbox VALUES (?,?,?,?,?,?,?)", arrayOf(wire.id, ns, device, 1, wire.bytes, "uploaded_unconfirmed", null))
        old.execSQL("INSERT INTO planning_edit VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", arrayOf<Any?>("draft", ns, "{}", "Kept", "3", product.text("default_unit_id"), 0, "2", product.text("default_unit_id"), 0, null, null, null, "confirmed"))
        old.version = 3; old.close()
        db = Room.databaseBuilder(context, SyncDatabase::class.java, file.absolutePath).addMigrations(SyncDatabase.MIGRATION_3_4, SyncDatabase.MIGRATION_4_5).build()
        store = RoomSyncStore(db)
        assertArrayEquals(wire.bytes, store.first(ns)!!.bytes); assertEquals(wire.id, store.first(ns)!!.id)
        assertEquals(2L, store.identity(ns).nextSequence); assertEquals(device, store.identity(ns).device)
        assertEquals(initial.raw, store.cached(ns)!!.raw); assertEquals("3", store.edits(ns).single().quantity)
        assertEquals("Legacy pending", StrictJson.parse(store.catalogs(ns).single().wish).text("name"))
        queue(rename(product, "After update"))
        assertArrayEquals(wire.bytes, store.first(ns)!!.bytes); assertEquals(2L, store.identity(ns).nextSequence)
        commit(wire); assertEquals("After update", operation(store.first(ns)!!).text("name"))
    }
}
