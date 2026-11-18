package de.korbiva.connectionbeta

import android.content.Context
import androidx.room.*
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import com.google.gson.JsonObject
import java.io.File
import java.time.Instant
import java.util.UUID

@Entity(tableName = "sync_identity")
data class SyncIdentity(@PrimaryKey val namespace: String, val device: String, val nextSequence: Long = 1)
@Entity(tableName = "confirmed_snapshot")
data class ConfirmedSnapshot(@PrimaryKey val namespace: String, val raw: String, val etag: String?)
@Entity(tableName = "outbox", indices = [Index(value = ["namespace", "sequence"], unique = true)])
data class OutboxItem(@PrimaryKey val id: String, val namespace: String, val device: String, val sequence: Long,
    val bytes: ByteArray, val status: String = "pending_upload", val receipt: String? = null)
@Entity(tableName = "sync_conflict")
data class SyncConflict(@PrimaryKey val id: String, val namespace: String, val code: String, val operation: String? = null)
@Entity(tableName = "queued_action")
data class QueuedAction(@PrimaryKey val id: String, val namespace: String, val ordinal: Long,
    val operation: String, val predecessor: String)

@Dao
interface SyncDao {
    @Query("SELECT * FROM queued_action WHERE namespace=:ns ORDER BY ordinal") suspend fun actions(ns: String): List<QueuedAction>
    @Insert(onConflict = OnConflictStrategy.ABORT) suspend fun insertAction(action: QueuedAction)
    @Query("DELETE FROM queued_action WHERE id=:id") suspend fun deleteAction(id: String)
    @Query("SELECT * FROM sync_identity WHERE namespace=:ns") suspend fun identity(ns: String): SyncIdentity?
    @Insert(onConflict = OnConflictStrategy.ABORT) suspend fun insertIdentity(value: SyncIdentity)
    @Update suspend fun updateIdentity(value: SyncIdentity)
    @Query("SELECT * FROM confirmed_snapshot WHERE namespace=:ns") suspend fun snapshot(ns: String): ConfirmedSnapshot?
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun saveSnapshot(value: ConfirmedSnapshot)
    @Query("DELETE FROM confirmed_snapshot WHERE namespace=:ns") suspend fun clearSnapshot(ns: String)
    @Insert(onConflict = OnConflictStrategy.ABORT) suspend fun insertOutbox(value: OutboxItem)
    @Query("SELECT * FROM outbox WHERE namespace=:ns ORDER BY sequence LIMIT 1") suspend fun first(ns: String): OutboxItem?
    @Query("SELECT * FROM outbox WHERE namespace=:ns ORDER BY sequence") suspend fun pending(ns: String): List<OutboxItem>
    @Query("SELECT COUNT(*) FROM outbox WHERE namespace=:ns") suspend fun count(ns: String): Int
    @Update suspend fun updateOutbox(value: OutboxItem)
    @Query("DELETE FROM outbox WHERE id=:id") suspend fun deleteOutbox(id: String)
    @Insert(onConflict = OnConflictStrategy.ABORT) suspend fun insertConflict(value: SyncConflict)
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun saveEdit(edit: PlanningEdit)
    @Query("SELECT * FROM planning_edit WHERE namespace=:ns") suspend fun edits(ns: String): List<PlanningEdit>
    @Query("SELECT * FROM planning_edit WHERE id=:id AND namespace=:ns") suspend fun edit(ns: String, id: String): PlanningEdit?
    @Query("SELECT * FROM sync_conflict WHERE namespace=:ns ORDER BY id") suspend fun conflicts(ns: String): List<SyncConflict>
    @Query("DELETE FROM sync_conflict WHERE namespace=:ns AND id IN (:ids)") suspend fun clearConflicts(ns: String, ids: List<String>)
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun saveCatalog(edit: CatalogEdit)
    @Query("SELECT * FROM catalog_edit WHERE namespace=:ns") suspend fun catalogs(ns: String): List<CatalogEdit>
    @Query("SELECT * FROM catalog_edit WHERE namespace=:ns AND family=:family AND objectId=:id") suspend fun catalog(ns: String, family: String, id: String): CatalogEdit?
}

@Database(entities = [SyncIdentity::class, ConfirmedSnapshot::class, OutboxItem::class, SyncConflict::class, PlanningEdit::class, CatalogEdit::class, QueuedAction::class], version = 5, exportSchema = true)
abstract class SyncDatabase : RoomDatabase() {
    abstract fun dao(): SyncDao
    companion object {
        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) { db.execSQL("ALTER TABLE sync_conflict ADD COLUMN operation TEXT") }
        }
        val MIGRATION_2_3 = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("CREATE TABLE IF NOT EXISTS planning_edit (id TEXT NOT NULL PRIMARY KEY, namespace TEXT NOT NULL, source TEXT NOT NULL, name TEXT NOT NULL, quantity TEXT, unit TEXT NOT NULL, removed INTEGER NOT NULL, sentQuantity TEXT, sentUnit TEXT NOT NULL, sentRemoved INTEGER NOT NULL, wireId TEXT, entryId TEXT, revision INTEGER, status TEXT NOT NULL)")
            }
        }
        val MIGRATION_3_4 = object : Migration(3, 4) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("CREATE TABLE IF NOT EXISTS catalog_edit (namespace TEXT NOT NULL, family TEXT NOT NULL, objectId TEXT NOT NULL, base TEXT NOT NULL, wish TEXT NOT NULL, sent TEXT NOT NULL, revision INTEGER NOT NULL, wireId TEXT, status TEXT NOT NULL, PRIMARY KEY(namespace, family, objectId))")
            }
        }
        val MIGRATION_4_5 = object : Migration(4, 5) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("CREATE TABLE IF NOT EXISTS queued_action (id TEXT NOT NULL PRIMARY KEY, namespace TEXT NOT NULL, ordinal INTEGER NOT NULL, operation TEXT NOT NULL, predecessor TEXT NOT NULL)")
            }
        }
        fun open(context: Context): SyncDatabase = Room.databaseBuilder(context, SyncDatabase::class.java,
            File(context.noBackupFilesDir, "native-sync.sqlite3").absolutePath).addMigrations(MIGRATION_1_2, MIGRATION_2_3, MIGRATION_3_4, MIGRATION_4_5).build()
    }
}

interface SyncStore {
    suspend fun deferred(ns: String): List<JsonObject> = emptyList()
    suspend fun attach(ns: String, preferredDevice: String, snapshot: Snapshot, etag: String?): SyncIdentity
    suspend fun identity(ns: String): SyncIdentity
    suspend fun cached(ns: String): ConfirmedSnapshot?
    suspend fun accept(ns: String, snapshot: Snapshot, etag: String?)
    suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String = UUID.randomUUID().toString().replace("-", ""), createdAt: String = Instant.now().toString()): OutboxItem
    suspend fun enqueueBatch(ns: String, operations: List<JsonObject>, draftVersion: Long) {
        for (op in operations) enqueue(ns, op, draftVersion)
    }
    suspend fun edits(ns: String): List<PlanningEdit> = emptyList()
    suspend fun catalogs(ns: String): List<CatalogEdit> = emptyList()
    suspend fun changeEdit(ns: String, id: String, quantity: String?, unit: String, removed: Boolean) { throw TestFailure("Bearbeitung nicht verfügbar.") }
    suspend fun pending(ns: String): List<OutboxItem> = listOfNotNull(first(ns))
    suspend fun first(ns: String): OutboxItem?
    suspend fun count(ns: String): Int
    suspend fun update(item: OutboxItem)
    suspend fun complete(item: OutboxItem, receipt: OperationReceipt)
    suspend fun dropCache(ns: String)
    suspend fun conflicts(ns: String): List<SyncConflict>
    suspend fun clearConflicts(ns: String, ids: List<String>)
}

class RoomSyncStore(private val db: SyncDatabase) : SyncStore {
    private val dao get() = db.dao()
    override suspend fun identity(ns: String) = dao.identity(ns) ?: throw TestFailure("Lokale Geräteidentität fehlt.")
    override suspend fun cached(ns: String) = dao.snapshot(ns)
    override suspend fun edits(ns: String) = dao.edits(ns)
    override suspend fun catalogs(ns: String) = db.withTransaction { adoptCatalogs(ns); dao.catalogs(ns) }
    override suspend fun changeEdit(ns: String, id: String, quantity: String?, unit: String, removed: Boolean) = db.withTransaction {
        val old = dao.edit(ns, id) ?: throw TestFailure("Der lokale Posten fehlt.")
        if (old.status == "conflict") throw TestFailure("Bitte zuerst den Konflikt prüfen.")
        val next = old.copy(quantity = quantity, unit = unit, removed = removed, status = "pending")
        dao.saveEdit(next)
        if (next.wireId == null) resolveEdit(next)
    }
    override suspend fun pending(ns: String) = dao.pending(ns)
    override suspend fun first(ns: String) = dao.first(ns)
    override suspend fun count(ns: String) = dao.count(ns) + dao.actions(ns).size
    override suspend fun deferred(ns: String) = dao.actions(ns).map { StrictJson.parse(it.operation) }
    override suspend fun conflicts(ns: String) = dao.conflicts(ns)
    override suspend fun clearConflicts(ns: String, ids: List<String>) = dao.clearConflicts(ns, ids)
    override suspend fun update(item: OutboxItem) = dao.updateOutbox(item)
    override suspend fun dropCache(ns: String) = dao.clearSnapshot(ns) // Unclear operations/sequence survive lost access.

    override suspend fun attach(ns: String, preferredDevice: String, snapshot: Snapshot, etag: String?): SyncIdentity = db.withTransaction {
        if (!preferredDevice.matches(Regex("[0-9a-f]{32}"))) StrictJson.bad()
        val identity = dao.identity(ns) ?: SyncIdentity(ns, preferredDevice).also {
            if (snapshot.ack(it.device) != 0L) throw TestFailure("Lokaler Sequenzstand fehlt. Dieses Gerät muss vor weiteren Änderungen geklärt werden.")
            dao.insertIdentity(it)
        }
        acceptInside(identity, snapshot, etag)
        identity
    }
    private suspend fun acceptInside(id: SyncIdentity, snapshot: Snapshot, etag: String?) {
        dao.snapshot(id.namespace)?.let { Contract.snapshot(snapshot.raw, Contract.snapshot(it.raw)) }
        if (snapshot.ack(id.device) >= id.nextSequence) throw TestFailure("Der Server kennt unbekannte Aufträge dieser Gerätekennung. Schreiben bleibt gesperrt.")
        dao.saveSnapshot(ConfirmedSnapshot(id.namespace, snapshot.raw, etag))
    }
    override suspend fun accept(ns: String, snapshot: Snapshot, etag: String?) = db.withTransaction { acceptInside(identity(ns), snapshot, etag) }

    override suspend fun enqueueBatch(ns: String, operations: List<JsonObject>, draftVersion: Long) = db.withTransaction {
        if (operations.isEmpty() || operations.size > 100) throw TestFailure("Ein Stapel muss 1 bis 100 Aktionen enthalten.")
        if (dao.pending(ns).size + dao.actions(ns).size + operations.size > 100)
            throw TestFailure("Bitte zuerst die vorgemerkten Aktionen bestätigen lassen (höchstens 100).")
        adoptCatalogs(ns)
        for (op in operations) {
            if (op.text("type").startsWith("trip.") && op.text("type") != "trip.start") {
                val trip = op.text("trip_id")
                val actions = dao.actions(ns)
                val finishTypes = setOf("trip.finish", "trip.finish.request")
                if (op.text("type") in finishTypes &&
                    (outboxOperations(dao.pending(ns)) + actions.map { StrictJson.parse(it.operation) }).any {
                        it.nullText("trip_id") == trip && it.text("type") in finishTypes
                    }) throw TestFailure("Der Abschluss ist bereits vorgemerkt.")
                val predecessor = actions.lastOrNull { StrictJson.parse(it.operation).nullText("trip_id") == trip }?.id
                    ?: dao.pending(ns).lastOrNull { outboxOperations(listOf(it)).single().nullText("trip_id") == trip &&
                        outboxOperations(listOf(it)).single().text("type") != "presence.update" }?.id
                if (predecessor != null) {
                    dao.insertAction(QueuedAction(freshId(), ns, (actions.maxOfOrNull { it.ordinal } ?: 0) + 1, op.toString(), predecessor))
                    continue
                }
                if (op.text("type") == "trip.finish.request") throw TestFailure("Abschluss bitte mit dem aktuellen Stand erneut vormerken.")
            }
            val family = catalogFamily(op)
            if (family != null) {
                val existing = dao.catalog(ns, family, op.text("id"))
                if (existing?.status == "pending" && existing.wireId != null) {
                    if (op.text("type").endsWith(".create") || op.number("expected_revision") != existing.revision)
                        throw TestFailure("Der Entwurf hat sich geändert. Bitte den aktuellen Stand öffnen.")
                    dao.saveCatalog(existing.copy(wish = mergeCatalogWish(existing.wish, op)))
                } else {
                    if (dao.pending(ns).any { item -> outboxOperations(listOf(item)).any { catalogFamily(it) == family && it.text("id") == op.text("id") } })
                        throw TestFailure("Vorhandene Änderungen dieses Eintrags müssen zuerst geklärt werden.")
                    val item = enqueue(ns, op, draftVersion, UUID.randomUUID().toString().replace("-", ""), Instant.now().toString())
                    dao.saveCatalog(catalogDraft(ns, item, op))
                }
                continue
            }
            if (op.text("type") == "trip.start" && op.text("store_id") in pendingStartStores(outboxOperations(dao.pending(ns)))) continue
            if (op.text("type") in setOf("entry.quantity.set", "entry.remove")) {
                val existing = dao.edits(ns).lastOrNull { !it.isAddition && it.entryId == op.text("entry_id") && it.status == "pending" }
                if (existing != null) {
                    changeEdit(ns, existing.id, if (op.has("quantity")) op.nullText("quantity") else existing.quantity,
                        op.nullText("unit_id") ?: existing.unit, op.text("type") == "entry.remove")
                    continue
                }
            }
            val item = enqueue(ns, op, draftVersion, UUID.randomUUID().toString().replace("-", ""), Instant.now().toString())
            if (op.text("type") in setOf("entry.add", "entry.quantity.set", "entry.remove")) {
                val snapshot = Contract.snapshot(dao.snapshot(ns)!!.raw)
                val product = op.nullText("product_id") ?: snapshot.data.getAsJsonArray("entries").map { it.asJsonObject }.firstOrNull { it.text("entry_id") == op.text("entry_id") }?.text("product_id")
                val created = operations.firstOrNull { it.text("type") == "product.create" && it.text("id") == product }
                val name = created?.text("name") ?: ShoppingCommands(snapshot).name("products", product)
                val sourceRow = snapshot.data.getAsJsonArray("entries").map { it.asJsonObject }.firstOrNull { it.text("entry_id") == op.text("entry_id") }
                val unit = op.nullText("unit_id") ?: sourceRow?.text("unit_id") ?: throw TestFailure("Die Einheit fehlt.")
                val amount = if (op.has("quantity")) op.nullText("quantity") else sourceRow?.nullText("quantity")
                val removed = op.text("type") == "entry.remove"
                dao.saveEdit(PlanningEdit(item.id, ns, op.toString(), name, amount, unit, removed,
                    amount, unit, removed, item.id, op.text("entry_id"), null))
            }
        }
    }
    private suspend fun catalogDraft(ns: String, item: OutboxItem, op: JsonObject): CatalogEdit {
        val family = catalogFamily(op) ?: StrictJson.bad()
        val creating = op.text("type").endsWith(".create")
        val fields = catalogFields(op).toString()
        val snapshot = Contract.snapshot(dao.snapshot(ns)?.raw ?: StrictJson.bad())
        val base = snapshot.data.getAsJsonArray(family + "s").map { it.asJsonObject }.firstOrNull { it.text("id") == op.text("id") }
            ?: if (creating) catalogFields(op).apply { addProperty("id", op.text("id")); addProperty("revision", 0) } else StrictJson.bad()
        val revision = if (creating) 0 else op.number("expected_revision").also { if (it < 1) StrictJson.bad() }
        return CatalogEdit(ns, family, op.text("id"), base.toString(), fields, fields, revision, item.id)
    }
    private suspend fun adoptCatalogs(ns: String) {
        val pending = dao.pending(ns)
        val catalogItems = pending.map { it to outboxOperations(listOf(it)).single() }.filter { catalogFamily(it.second) != null }
        for ((item, op) in catalogItems) {
            val family = catalogFamily(op)!!
            if (dao.catalog(ns, family, op.text("id")) == null && catalogItems.count { catalogFamily(it.second) == family && it.second.text("id") == op.text("id") } == 1)
                dao.saveCatalog(catalogDraft(ns, item, op))
        }
    }
    private suspend fun catalogConflict(edit: CatalogEdit) {
        dao.saveCatalog(edit.copy(wireId = null, status = "conflict"))
        val wish = StrictJson.parse(edit.wish)
        dao.insertConflict(SyncConflict(UUID.randomUUID().toString(), edit.namespace, "LOCAL_DEPENDENCY_CONFLICT",
            obj("local", "operation" to obj("local.catalog.edit", "name" to (wish.nullText("name") ?: StrictJson.parse(edit.base).nullText("name")),
                "id" to edit.objectId, "desired" to wish)).toString()))
    }
    private suspend fun completeCatalog(edit: CatalogEdit, receipt: OperationReceipt, snapshot: Snapshot) {
        if (receipt.status == "rejected") {
            // The original rejection already retains the immutable request.
            // An additional conflict is needed only for a later, unsent wish.
            if (remainingCatalogWish(edit).size() > 0) catalogConflict(edit)
            else dao.saveCatalog(edit.copy(wireId = null, status = "conflict"))
            return
        }
        if (remainingCatalogWish(edit).size() == 0) { dao.saveCatalog(edit.copy(wireId = null, status = "confirmed")); return }
        try {
            val revision = StrictJson.parse(receipt.raw).get("object_revision")?.takeUnless { it.isJsonNull }?.asLong ?: StrictJson.bad()
            val row = snapshot.data.getAsJsonArray(edit.family + "s").map { it.asJsonObject }.firstOrNull { it.text("id") == edit.objectId } ?: StrictJson.bad()
            val settled = edit.copy(wireId = null, revision = revision)
            val operation = nextCatalogOperation(settled, row) ?: StrictJson.bad()
            val item = enqueue(edit.namespace, operation, snapshot.version, UUID.randomUUID().toString().replace("-", ""), Instant.now().toString())
            dao.saveCatalog(settled.copy(base = row.toString(), wish = remainingCatalogWish(edit).toString(), sent = catalogFields(operation).toString(), wireId = item.id))
        } catch (e: TestFailure) { catalogConflict(edit) }
    }
    override suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String, createdAt: String): OutboxItem = db.withTransaction {
        val id = identity(ns)
        if (id.nextSequence > 999_999_999_999L) throw TestFailure("Gerätesequenz erschöpft.")
        if (!operationId.matches(Regex("[0-9a-f]{32}"))) StrictJson.bad()
        val cache = dao.snapshot(ns) ?: throw TestFailure("Kein bestätigter Datenstand vorhanden.")
        val snapshot = Contract.snapshot(cache.raw)
        if (draftVersion < 0 || draftVersion > snapshot.version) throw TestFailure("Der Datenstand hat sich geändert. Bitte die Eingabe anhand des aktuellen Stands prüfen.")
        val envelope = JsonObject().apply {
            addProperty("schema_version", 1); addProperty("operation_id", operationId)
            addProperty("device_id", id.device); addProperty("sequence", id.nextSequence)
            addProperty("client_created_at", createdAt); addProperty("base_state_version", draftVersion)
            add("operation", operation.deepCopy())
        }
        val bytes = envelope.toString().toByteArray(Charsets.UTF_8)
        if (bytes.size > 16384) throw TestFailure("Dieser Auftrag ist zu groß.")
        val item = OutboxItem(operationId, ns, id.device, id.nextSequence, bytes)
        dao.insertOutbox(item)
        dao.updateIdentity(id.copy(nextSequence = id.nextSequence + 1))
        item
    }
    private suspend fun resolveEdit(edit: PlanningEdit) {
        try {
            val snapshot = Contract.snapshot(dao.snapshot(edit.namespace)!!.raw)
            val operation = nextPlanningOperation(edit, snapshot)
            if (operation == null) { dao.saveEdit(edit.copy(status = "confirmed")); return }
            val item = enqueue(edit.namespace, operation, snapshot.version, UUID.randomUUID().toString().replace("-", ""), Instant.now().toString())
            dao.saveEdit(edit.copy(wireId = item.id, sentQuantity = edit.quantity, sentUnit = edit.unit, sentRemoved = edit.removed))
        } catch (e: Exception) {
            if (e !is TestFailure && e !is ArithmeticException) throw e
            dao.saveEdit(edit.copy(status = "conflict", wireId = null))
            dao.insertConflict(SyncConflict(UUID.randomUUID().toString(), edit.namespace, "LOCAL_DEPENDENCY_CONFLICT", obj("local", "operation" to obj("local.pending.edit", "name" to edit.name, "quantity" to edit.quantity, "unit_id" to edit.unit, "removed" to edit.removed)).toString()))
        }
    }
    override suspend fun complete(item: OutboxItem, receipt: OperationReceipt) = db.withTransaction {
        val actual = dao.first(item.namespace) ?: throw TestFailure("Offener Auftrag fehlt.")
        if (actual.id != item.id || !actual.bytes.contentEquals(item.bytes)) StrictJson.bad()
        val snapshot = dao.snapshot(item.namespace)?.let { Contract.snapshot(it.raw) } ?: StrictJson.bad()
        if (snapshot.version < receipt.version || snapshot.ack(item.device) < item.sequence) throw TestFailure("Fachliche Bestätigung steht noch aus.")
        adoptCatalogs(item.namespace)
        if (receipt.status == "rejected" && !receipt.isObsoletePresence(item))
            dao.insertConflict(SyncConflict(item.id, item.namespace, receipt.code!!, String(item.bytes, Charsets.UTF_8)))
        val edit = dao.edits(item.namespace).firstOrNull { it.wireId == item.id }
        if (edit != null) {
            if (receipt.status == "rejected") dao.saveEdit(edit.copy(wireId = null, status = "conflict"))
            else {
                val op = edit.operation()
                val c = ShoppingCommands(snapshot)
                val row = c.rows("entries").firstOrNull { it.text("entry_id") == edit.entryId }
                    ?: if (edit.isAddition) c.rows("entries").singleOrNull { it.text("product_id") == op.text("product_id") && it.nullText("store_id") == op.nullText("store_id") && it.get("removed")?.asBoolean == false } else null
                val raw = StrictJson.parse(receipt.raw)
                val settled = edit.copy(wireId = null, entryId = row?.text("entry_id"), revision = raw.get("object_revision")?.takeUnless { it.isJsonNull }?.asLong)
                dao.saveEdit(settled); resolveEdit(settled)
            }
        }
        dao.catalogs(item.namespace).firstOrNull { it.status == "pending" && it.wireId == item.id }?.let { completeCatalog(it, receipt, snapshot) }
        dao.deleteOutbox(item.id)
        advanceTripQueue(item, receipt, snapshot)
    }
    private suspend fun advanceTripQueue(item: OutboxItem, receipt: OperationReceipt, snapshot: Snapshot) {
        val next = dao.actions(item.namespace).singleOrNull { it.predecessor == item.id } ?: return
        try {
            if (receipt.status != "applied") throw TestFailure("Vorherige Aktion wurde abgelehnt.")
            val expected = StrictJson.parse(receipt.raw).number("object_revision")
            val operation = confirmedTripSuccessor(StrictJson.parse(next.operation), snapshot, expected)
            enqueue(item.namespace, operation, snapshot.version, next.id, Instant.now().toString())
            dao.deleteAction(next.id)
        } catch (e: TestFailure) {
            var predecessor = item.id
            while (true) {
                val blocked = dao.actions(item.namespace).singleOrNull { it.predecessor == predecessor } ?: break
                dao.insertConflict(SyncConflict(blocked.id, blocked.namespace, "LOCAL_DEPENDENCY_CONFLICT", blocked.operation))
                dao.deleteAction(blocked.id)
                predecessor = blocked.id
            }
        }
    }
}

fun Snapshot.ack(device: String): Long = json.getAsJsonObject("processed_sequences").let { if (it.has(device)) StrictJson.integer(it, device) else 0 }
