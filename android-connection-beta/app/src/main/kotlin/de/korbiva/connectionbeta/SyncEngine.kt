package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock

data class OperationReceipt(val raw: String, val status: String, val version: Long, val code: String?) {
    companion object {
        fun parse(raw: String, item: OutboxItem): OperationReceipt {
            val j = StrictJson.parse(raw)
            if (j.keySet() != setOf("schema_version", "operation_id", "device_id", "sequence", "status", "state_version", "object_revision", "code", "message")) StrictJson.bad()
            if (StrictJson.integer(j, "schema_version") != 1L || StrictJson.text(j, "operation_id") != item.id ||
                StrictJson.text(j, "device_id") != item.device || StrictJson.integer(j, "sequence") != item.sequence) StrictJson.bad()
            val status = StrictJson.text(j, "status")
            if (status !in listOf("applied", "rejected")) StrictJson.bad()
            val code = j.get("code")?.takeUnless { it.isJsonNull }?.let {
                if (!it.isJsonPrimitive || !it.asJsonPrimitive.isString || !it.asString.matches(Regex("[A-Z_]{1,80}"))) StrictJson.bad()
                it.asString
            }
            if (status == "applied" && code != null || status == "rejected" && code == null) StrictJson.bad()
            j.get("object_revision")?.takeUnless { it.isJsonNull }?.let { if (StrictJson.integer(j, "object_revision") < 1) StrictJson.bad() }
            j.get("message")?.takeUnless { it.isJsonNull }?.let { if (!it.isJsonPrimitive || !it.asJsonPrimitive.isString || it.asString.length > 4096) StrictJson.bad() }
            val version = StrictJson.integer(j, "state_version")
            if (status == "applied" && version < 1) StrictJson.bad()
            return OperationReceipt(raw, status, version, code)
        }
    }
}

interface SyncTransport {
    suspend fun snapshot(previous: Snapshot?, etag: String?): Pair<Snapshot, String?>
    suspend fun inspect(item: OutboxItem): ByteArray?
    suspend fun submit(item: OutboxItem)
    suspend fun receipt(item: OutboxItem): String?
}

/** One serial foreground pump. Unclear uploads never change ID, sequence, guards or bytes. */
class SyncEngine(private val store: SyncStore, private val transport: SyncTransport, private val active: () -> Boolean,
    private val writeAllowed: (Snapshot) -> Boolean) {
    private val mutex = Mutex()
    private suspend fun checkForeground() {
        currentCoroutineContext().ensureActive()
        if (!active()) throw TestFailure("Synchronisierung wird bei aktiver App fortgesetzt.")
    }
    suspend fun pump(ns: String): Snapshot = mutex.withLock {
        checkForeground()
        val cache = store.cached(ns)
        var (snapshot, etag) = transport.snapshot(cache?.let { Contract.snapshot(it.raw) }, cache?.etag)
        store.accept(ns, snapshot, etag)
        // Pipeline immutable files in sequence; the worker commits each one independently.
        // A missing receipt must not turn five queued entries into five polling cycles.
        val batch = store.pending(ns).take(20)
        if (batch.isEmpty()) return@withLock snapshot
        if (batch.first().sequence > snapshot.ack(batch.first().device) + 1 ||
            batch.zipWithNext().any { (a, b) -> a.device != b.device || b.sequence != a.sequence + 1 })
            throw TestFailure("Lokale Auftragsreihenfolge ist unvollständig. Synchronisierung angehalten.")
        val sent = mutableListOf<OutboxItem>()
        for (item in batch) {
            checkForeground()
            val receipt = item.receipt ?: transport.receipt(item)
            if (receipt == null) {
                if (snapshot.ack(item.device) < item.sequence) {
                    if (!writeAllowed(snapshot)) throw TestFailure("Dieses Gerät ist noch nicht für diesen Datenbestand freigeschaltet.")
                    checkForeground()
                    val found = transport.inspect(item)
                    if (found != null && !found.contentEquals(item.bytes)) throw TestFailure("Widersprüchlicher Auftrag unter derselben ID. Synchronisierung angehalten.")
                    if (found == null) { checkForeground(); transport.submit(item) }
                    store.update(item.copy(status = "uploaded_unconfirmed"))
                }
                sent.add(item)
            } else {
                OperationReceipt.parse(receipt, item)
                val received = item.copy(status = "receipt_received", receipt = receipt)
                store.update(received)
                sent.add(received)
            }
        }
        val confirmations = mutableListOf<Pair<OutboxItem, OperationReceipt>>()
        for (item in sent) {
            checkForeground()
            val receipt = item.receipt ?: transport.receipt(item) ?: break
            val confirmed = OperationReceipt.parse(receipt, item)
            store.update(item.copy(status = "receipt_received", receipt = receipt))
            confirmations.add(item to confirmed)
        }
        if (confirmations.isEmpty()) return@withLock snapshot
        if (confirmations.any { (item, receipt) -> snapshot.version < receipt.version || snapshot.ack(item.device) < item.sequence }) {
            checkForeground()
            val updated = transport.snapshot(snapshot, etag)
            snapshot = updated.first; etag = updated.second
            store.accept(ns, snapshot, etag)
        }
        for ((item, confirmed) in confirmations) {
            checkForeground()
            if (snapshot.version < confirmed.version || snapshot.ack(item.device) < item.sequence) break
            store.complete(item, confirmed)
        }
        snapshot
    }
}

fun Snapshot.deviceApproved(device: String, uid: String): Boolean {
    val marker = data.getAsJsonArray("history").firstOrNull {
        it.isJsonObject && it.asJsonObject.get("record_type")?.asString == "dataset"
    }?.asJsonObject ?: return false
    if (marker.get("client_protocol")?.toString() != "1") return false
    val owners = marker.get("device_owners")?.takeIf { it.isJsonObject }?.asJsonObject ?: return false
    val owner = owners.get(device) ?: return false
    return owner.isJsonPrimitive && owner.asJsonPrimitive.isString && owner.asString == uid
}
