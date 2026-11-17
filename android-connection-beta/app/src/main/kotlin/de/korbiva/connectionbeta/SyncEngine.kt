package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.sync.withPermit

data class OperationReceipt(val raw: String, val status: String, val version: Long, val code: String?) {
    companion object {
        fun parse(raw: String, item: OutboxItem): OperationReceipt = protocolResponse(ProtocolResponse.RECEIPT) {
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
            OperationReceipt(raw, status, version, code)
        }
    }
}

interface SyncTransport {
    suspend fun snapshot(previous: Snapshot?, etag: String?): Pair<Snapshot, String?>
    suspend fun inspect(item: OutboxItem): ByteArray?
    // Create-only PUT; an existing file is accepted only after byte-for-byte comparison.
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
    private suspend fun <T> parallel(items: List<OutboxItem>, action: suspend (OutboxItem) -> T): List<T> = coroutineScope {
        val slots = Semaphore(4)
        items.map { item -> async { slots.withPermit { checkForeground(); action(item) } } }.awaitAll()
    }
    private fun checkQueue(items: List<OutboxItem>, snapshot: Snapshot) {
        if (items.isEmpty()) return
        if (items.first().sequence > snapshot.ack(items.first().device) + 1 ||
            items.zipWithNext().any { (a, b) -> a.device != b.device || b.sequence != a.sequence + 1 })
            throw TestFailure("Lokale Auftragsreihenfolge ist unvollständig. Synchronisierung angehalten.")
    }
    suspend fun pump(ns: String, observed: Pair<Snapshot, String?>? = null): Snapshot = mutex.withLock {
        checkForeground()
        val cache = store.cached(ns)
        var (snapshot, etag) = observed ?: transport.snapshot(cache?.let { Contract.snapshot(it.raw) }, cache?.etag)
        store.accept(ns, snapshot, etag)
        val batch = mutableListOf<OutboxItem>()
        val justUploaded = mutableSetOf<String>()
        // Re-read between bounded windows: input reserved while a PUT is in flight
        // joins this pass. Files may arrive out of order; the worker commits only a
        // contiguous sequence. IDs, bytes and revision guards remain immutable.
        while (batch.size < 20) {
            checkForeground()
            val queued = store.pending(ns).take(20)
            checkQueue(queued, snapshot)
            val window = queued.filter { item -> batch.none { it.id == item.id } }.take(minOf(4, 20 - batch.size))
            if (window.isEmpty()) break
            val uploaded = parallel(window) { item ->
                if (item.receipt != null) OperationReceipt.parse(item.receipt, item)
                else if (snapshot.ack(item.device) < item.sequence && item.status in setOf("pending_upload", "uploading")) {
                    if (!writeAllowed(snapshot)) throw TestFailure("Dieses Gerät ist noch nicht für diesen Datenbestand freigeschaltet.")
                    // Reserve uncertainty before the request. Conditional creation in
                    // the DAV adapter resolves 403/412 without two preliminary GETs.
                    store.update(item.copy(status = "uploading"))
                    checkForeground()
                    transport.submit(item)
                    val sent = item.copy(status = "uploaded_unconfirmed")
                    store.update(sent)
                    return@parallel sent
                }
                item
            }
            justUploaded.addAll(uploaded.zip(window).filter { (sent, old) -> sent.status == "uploaded_unconfirmed" && old.status in setOf("pending_upload", "uploading") }.map { it.first.id })
            batch.addAll(uploaded)
        }
        // New uploads have priority over old receipt/inbox probes. Confirmations
        // use the same small concurrency bound, but local completion stays ordered.
        val received = parallel(batch) { item ->
            val raw = item.receipt ?: transport.receipt(item)
            if (raw != null) item to OperationReceipt.parse(raw, item)
            else {
                if (item.status == "uploaded_unconfirmed" && item.id !in justUploaded && snapshot.ack(item.device) < item.sequence) {
                    checkForeground()
                    val found = transport.inspect(item)
                    if (found != null && !found.contentEquals(item.bytes)) throw TestFailure("Widersprüchlicher Auftrag unter derselben ID. Synchronisierung angehalten.")
                    if (found == null) {
                        if (!writeAllowed(snapshot)) throw TestFailure("Dieses Gerät ist noch nicht für diesen Datenbestand freigeschaltet.")
                        checkForeground(); transport.submit(item)
                    }
                }
                item to null
            }
        }
        for ((item, receipt) in received) if (receipt != null)
            store.update(item.copy(status = "receipt_received", receipt = receipt.raw))
        val confirmations = received.takeWhile { it.second != null }.map { it.first to it.second!! }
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
