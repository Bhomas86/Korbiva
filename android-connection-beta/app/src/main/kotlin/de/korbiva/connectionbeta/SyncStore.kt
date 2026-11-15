package de.korbiva.connectionbeta

import android.content.Context
import androidx.room.*
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import com.google.gson.JsonObject
import java.io.File
import java.security.MessageDigest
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

@Dao
interface SyncDao {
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
    @Query("SELECT * FROM sync_conflict WHERE namespace=:ns ORDER BY id") suspend fun conflicts(ns: String): List<SyncConflict>
    @Query("DELETE FROM sync_conflict WHERE namespace=:ns AND id IN (:ids)") suspend fun clearConflicts(ns: String, ids: List<String>)
}

@Database(entities = [SyncIdentity::class, ConfirmedSnapshot::class, OutboxItem::class, SyncConflict::class], version = 2, exportSchema = true)
abstract class SyncDatabase : RoomDatabase() {
    abstract fun dao(): SyncDao
    companion object {
        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) { db.execSQL("ALTER TABLE sync_conflict ADD COLUMN operation TEXT") }
        }
        fun open(context: Context): SyncDatabase = Room.databaseBuilder(context, SyncDatabase::class.java,
            File(context.noBackupFilesDir, "native-sync.sqlite3").absolutePath).addMigrations(MIGRATION_1_2).build()
    }
}

interface SyncStore {
    suspend fun attach(ns: String, preferredDevice: String, snapshot: Snapshot, etag: String?): SyncIdentity
    suspend fun identity(ns: String): SyncIdentity
    suspend fun cached(ns: String): ConfirmedSnapshot?
    suspend fun accept(ns: String, snapshot: Snapshot, etag: String?)
    suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String = UUID.randomUUID().toString().replace("-", ""), createdAt: String = Instant.now().toString()): OutboxItem
    suspend fun enqueueBatch(ns: String, operations: List<JsonObject>, draftVersion: Long) {
        for (op in operations) enqueue(ns, op, draftVersion)
    }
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
    override suspend fun pending(ns: String) = dao.pending(ns)
    override suspend fun first(ns: String) = dao.first(ns)
    override suspend fun count(ns: String) = dao.count(ns)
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
        if (operations.isEmpty() || operations.size > 2) throw TestFailure("Ungültige zusammengehörige Eingabe.")
        for (op in operations) enqueue(ns, op, draftVersion, UUID.randomUUID().toString().replace("-", ""), Instant.now().toString())
    }
    override suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String, createdAt: String): OutboxItem = db.withTransaction {
        val id = identity(ns)
        if (id.nextSequence > 999_999_999_999L) throw TestFailure("Gerätesequenz erschöpft.")
        if (!operationId.matches(Regex("[0-9a-f]{32}"))) StrictJson.bad()
        val cache = dao.snapshot(ns) ?: throw TestFailure("Kein bestätigter Datenstand vorhanden.")
        val snapshot = Contract.snapshot(cache.raw)
        if (snapshot.version != draftVersion) throw TestFailure("Der Datenstand hat sich geändert. Bitte die Eingabe anhand des aktuellen Stands prüfen.")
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
    override suspend fun complete(item: OutboxItem, receipt: OperationReceipt) = db.withTransaction {
        val actual = dao.first(item.namespace) ?: throw TestFailure("Offener Auftrag fehlt.")
        if (actual.id != item.id || !actual.bytes.contentEquals(item.bytes)) StrictJson.bad()
        val snapshot = dao.snapshot(item.namespace)?.let { Contract.snapshot(it.raw) } ?: StrictJson.bad()
        if (snapshot.version < receipt.version || snapshot.ack(item.device) < item.sequence) throw TestFailure("Fachliche Bestätigung steht noch aus.")
        if (receipt.status == "rejected") dao.insertConflict(SyncConflict(item.id, item.namespace, receipt.code!!, String(item.bytes, Charsets.UTF_8)))
        dao.deleteOutbox(item.id)
    }
}

fun Snapshot.ack(device: String): Long = json.getAsJsonObject("processed_sequences").let { if (it.has(device)) StrictJson.integer(it, device) else 0 }
fun syncNamespace(secret: LoginSecret, uid: String, dataset: String): String = MessageDigest.getInstance("SHA-256")
    .digest(listOf(secret.base, uid, secret.folder, dataset).joinToString("\u0000").toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
