package de.korbiva.connectionbeta

import android.app.Application
import androidx.lifecycle.ViewModelStore
import com.google.gson.*
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import java.io.File
import java.io.IOException
import java.util.Base64
import java.util.concurrent.TimeUnit

@OptIn(ExperimentalCoroutinesApi::class)
internal class AuditPeer : AutoCloseable {
    val root = generateSequence(File(requireNotNull(System.getProperty("user.dir"))).absoluteFile) { it.parentFile }
        .first { File(it, "tools/tests/shopping_flow_worker.py").isFile }
    private val process = ProcessBuilder("python3", File(root, "tools/tests/shopping_flow_worker.py").path)
        .directory(root).redirectError(ProcessBuilder.Redirect.INHERIT).start()
    private val input = process.inputStream.bufferedReader()
    private val output = process.outputStream.bufferedWriter()
    @Synchronized fun call(action: String, vararg fields: Pair<String, Any?>): JsonObject {
        val request = obj(action, *fields).apply { remove("type"); addProperty("action", action) }
        output.write(request.toString()); output.newLine(); output.flush()
        val reply = StrictJson.parse(input.readLine() ?: error("Artificial worker exited"))
        check(reply.get("ok").asBoolean) { "Artificial worker error: $reply" }
        return reply.getAsJsonObject("result")
    }
    fun cloud(): Snapshot {
        val value = call("state")
        val cloud = value.getAsJsonObject("cloud")
        return if (cloud.number("schema_version") == 2L)
            PartitionedSnapshots.assemble(cloud.toString(), value.getAsJsonObject("resources").text("catalog/current.json"))
        else Contract.snapshot(cloud.toString())
    }
    fun database() = Contract.snapshot(call("state").getAsJsonObject("database").toString())
    fun tick(failOn: String? = null) = call("tick", "fail_on" to failOn)
    fun uploads(type: String) = call("state").getAsJsonArray("uploads").map { it.asJsonObject }
        .filter { it.getAsJsonObject("operation").text("type") == type }
    fun foreign(operation: JsonObject) {
        val device = "0000000000000000000000000000005d"
        val snap = database(); val seq = snap.ack(device) + 1; val id = freshId()
        val request = obj("unused", "schema_version" to 1, "operation_id" to id, "device_id" to device,
            "sequence" to seq, "client_created_at" to "2026-11-16T00:00:00Z", "base_state_version" to snap.version,
            "operation" to operation).apply { remove("type") }
        assertEquals(201L, call("http", "method" to "PUT", "path" to "inbox/$device/${"%012d".format(seq)}_$id.json",
            "device" to device, "create_only" to true, "body" to request.toString()).number("status"))
        tick()
    }
    override fun close() {
        output.close()
        if (!process.waitFor(5, TimeUnit.SECONDS)) process.destroyForcibly()
        input.close()
    }
}

internal class AuditSessions(var value: SavedSession?) : SessionStorage {
    var failNextSave = false
    override fun load() = value
    override fun save(s: SavedSession) {
        if (failNextSave) { failNextSave = false; throw IllegalStateException("Artificial protected-store failure") }
        value = s
    }
    override fun clear() { value = null }
}

/** Local model tests use this queue; the same scenarios run with actual Room too. */
internal class AuditMemoryQueue : SyncStore {
    // Both simulated installations share this store and can pump on different threads.
    private val lock = Any()
    private val identities = mutableMapOf<String, SyncIdentity>()
    private val snapshots = mutableMapOf<String, ConfirmedSnapshot>()
    private val outbox = mutableListOf<OutboxItem>()
    private val errors = mutableListOf<SyncConflict>()
    val items: List<OutboxItem> get() = synchronized(lock) { outbox.toList() }

    override suspend fun identity(ns: String) = synchronized(lock) { identities.getValue(ns) }
    override suspend fun attach(ns: String, preferredDevice: String, snapshot: Snapshot, etag: String?): SyncIdentity = synchronized(lock) {
        val id = identities.getOrPut(ns) { SyncIdentity(ns, preferredDevice) }
        acceptLocked(ns, snapshot, etag)
        id
    }
    override suspend fun cached(ns: String) = synchronized(lock) { snapshots[ns] }
    override suspend fun accept(ns: String, snapshot: Snapshot, etag: String?) = synchronized(lock) {
        acceptLocked(ns, snapshot, etag)
    }
    private fun acceptLocked(ns: String, snapshot: Snapshot, etag: String?) {
        snapshots[ns]?.let { Contract.snapshot(snapshot.raw, Contract.snapshot(it.raw)) }
        val identity = identities.getValue(ns)
        check(snapshot.ack(identity.device) < identity.nextSequence)
        snapshots[ns] = ConfirmedSnapshot(ns, snapshot.raw, etag)
    }
    override suspend fun enqueue(ns: String, operation: JsonObject, draftVersion: Long, operationId: String, createdAt: String): OutboxItem = synchronized(lock) {
        val id = identities.getValue(ns)
        check(draftVersion >= 0 && draftVersion <= Contract.snapshot(snapshots.getValue(ns).raw).version)
        val raw = obj("unused", "schema_version" to 1, "operation_id" to operationId, "device_id" to id.device,
            "sequence" to id.nextSequence, "client_created_at" to createdAt, "base_state_version" to draftVersion,
            "operation" to operation).apply { remove("type") }.toString().toByteArray()
        OutboxItem(operationId, ns, id.device, id.nextSequence, raw).also {
            outbox.add(it)
            identities[ns] = id.copy(nextSequence = id.nextSequence + 1)
        }
    }
    private fun firstLocked(ns: String) = outbox.asSequence().filter { it.namespace == ns }.minByOrNull { it.sequence }
    override suspend fun first(ns: String) = synchronized(lock) { firstLocked(ns) }
    override suspend fun pending(ns: String) = synchronized(lock) { outbox.filter { it.namespace == ns }.sortedBy { it.sequence } }
    override suspend fun count(ns: String) = synchronized(lock) { outbox.count { it.namespace == ns } }
    override suspend fun update(item: OutboxItem) = synchronized(lock) {
        val index = outbox.indexOfFirst { it.id == item.id }
        check(index >= 0)
        outbox[index] = item
    }
    override suspend fun complete(item: OutboxItem, receipt: OperationReceipt) {
        synchronized(lock) {
            check(firstLocked(item.namespace)?.id == item.id)
            val snapshot = Contract.snapshot(snapshots.getValue(item.namespace).raw)
            check(snapshot.version >= receipt.version && snapshot.ack(item.device) >= item.sequence)
            if (receipt.status == "rejected" && !receipt.isObsoletePresence(item)) {
                errors.add(SyncConflict(item.id, item.namespace, receipt.code!!, String(item.bytes)))
            }
            outbox.removeAll { it.id == item.id }
        }
    }
    override suspend fun dropCache(ns: String) {
        synchronized(lock) { snapshots.remove(ns) }
    }
    override suspend fun conflicts(ns: String) = synchronized(lock) { errors.filter { it.namespace == ns } }
    override suspend fun clearConflicts(ns: String, ids: List<String>) {
        synchronized(lock) { errors.removeAll { it.namespace == ns && it.id in ids } }
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
internal class AuditWire(val peer: AuditPeer, val uid: String, val device: String, val scheduler: TestCoroutineScheduler) : Wire {
    var active: () -> Boolean = { false }
    var hideReceipts = false
    var staleSnapshot: Snapshot? = null
    var losePutReply = false
    var failNextSnapshot: Int? = null
    var retryAfterMillisNext = 0L
    var malformedSnapshot = false
    var malformedReceipt = false
    var calls = 0
    var backgroundCalls = 0
    var puts = 0
    override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply {
        calls++
        if (!active()) { backgroundCalls++; throw TestFailure("Artificial request after background") }
        if (url.endsWith("/ocs/v2.php/cloud/user?format=json")) return Reply(200,
            """{"ocs":{"meta":{"statuscode":100},"data":{"id":"$uid","display-name":"Audit Person"}}}""")
        if (method == "DELETE" && url.endsWith("/ocs/v2.php/core/apppassword")) return Reply(204, "")
        val root = "https://cloud.example.invalid/remote.php/dav/files/$uid/Artificial/"
        check(url.startsWith(root)) { "Unexpected artificial URL" }
        check(headers["Authorization"] == "Basic " + Base64.getEncoder().encodeToString("$uid:artificial-token".toByteArray()))
        val path = url.removePrefix(root)
        if (malformedSnapshot && path == "state/current.json" || malformedReceipt && path.startsWith("receipts/"))
            return Reply(200, """{"private":"artificial-body-must-not-appear-in-error"}""")
        if (path == "state/current.json") {
            failNextSnapshot?.let { failNextSnapshot = null; val retry = retryAfterMillisNext; retryAfterMillisNext = 0; return Reply(it, "", retryAfterMillis = retry) }
            staleSnapshot?.let { return Reply(200, it.raw, "stale", serverTimeMillis = System.currentTimeMillis(), receivedAtNanos = 60_000_000_000L + scheduler.currentTime * 1_000_000) }
        }
        if (hideReceipts && path.startsWith("receipts/")) return Reply(404, "")
        val r = peer.call("http", "method" to method, "path" to path, "device" to device,
            "create_only" to (headers["If-None-Match"] == "*"), "etag" to headers["If-None-Match"], "body" to (body ?: ""))
        if (method == "PUT") {
            puts++
            if (losePutReply && r.number("status") == 201L) { losePutReply = false; throw IOException("Artificial lost PUT reply") }
        }
        return Reply(r.number("status").toInt(), r.text("body"), r.text("etag"),
            serverTimeMillis = r.number("now_ms"), receivedAtNanos = 60_000_000_000L + scheduler.currentTime * 1_000_000)
    }
}

internal class AuditQueueHandle(val queue: SyncStore, val release: () -> Unit, val destroy: () -> Unit,
    val reopen: () -> AuditQueueHandle) {
    companion object {
        fun memory(queue: AuditMemoryQueue = AuditMemoryQueue()): AuditQueueHandle =
            AuditQueueHandle(queue, {}, {}, { memory(queue) })
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
internal class ShoppingAudit(
    val scheduler: TestCoroutineScheduler,
    private val application: Application,
    private val queues: () -> AuditQueueHandle = { AuditQueueHandle.memory() }
) : AutoCloseable {
    val peer = AuditPeer()
    val actors = mutableListOf<Actor>()
    val storeId = "00000000000000000000000000000003"
    val milk = "00000000000000000000000000000002"
    val unspecified = "00000000000000000000000000000007"
    val remains = "00000000000000000000000000000008"
    inner class Actor(val device: String, val uid: String, val handle: AuditQueueHandle, val sessions: AuditSessions) : AutoCloseable {
        val queue get() = handle.queue
        val scope = CoroutineScope(SupervisorJob() + StandardTestDispatcher(scheduler))
        val wire = AuditWire(peer, uid, device, scheduler)
        val model = ConnectionModel(application, ConnectionDependencies(sessions, queue, scope,
            wire = { foreground -> wire.active = foreground; wire }, io = StandardTestDispatcher(scheduler),
            nanoTime = { 60_000_000_000L + scheduler.currentTime * 1_000_000 }, close = handle.release))
        val holder = ViewModelStore().apply { put("audit", model) }
        val namespace = syncNamespace(sessions.value!!.secret, uid, peer.cloud().dataset!!)
        fun outbox(): List<OutboxItem> = runBlocking { queue.pending(namespace) }
        fun commands() = ShoppingCommands(model.session!!.snapshot!!)
        fun pulse() {
            // A native Room callback can still belong to the preceding poll.
            // Finish it before asking for the snapshot caused by this test event.
            settle { !model.busy }
            model.refresh(); settle { !model.busy }
        }
        fun settle(predicate: () -> Boolean) {
            val deadline = System.nanoTime() + 10_000_000_000L
            do {
                scheduler.runCurrent()
                if (predicate()) return
                Thread.sleep(2)
            } while (System.nanoTime() < deadline)
            error("App flow did not settle: online=${model.online}, busy=${model.busy}, pending=${model.pendingCount}, undo=${model.undoProduct}, message=${model.message}")
        }
        fun start() { model.start(); settle { model.online && !model.busy } }
        fun submit(operation: JsonObject) {
            var queued: Boolean? = null
            model.submit(operation) { queued = it }
            settle { queued != null && !model.busy }
            check(queued == true) { model.message }
        }
        override fun close() { model.stop(); holder.clear(); scheduler.runCurrent() }
    }
    fun actor(second: Boolean = false, existing: Actor? = null): Actor {
        val device = if (second) "0000000000000000000000000000005d" else "0000000000000000000000000000005c"
        val uid = if (second) "audit-b" else "audit-a"
        val handle = existing?.let { it.close(); it.handle.reopen() } ?: queues()
        val sessions = existing?.sessions ?: AuditSessions(SavedSession(LoginSecret("https://cloud.example.invalid", "Artificial", uid, "artificial-token"), Account(uid, "Audit Person"), peer.cloud(), null, null, device))
        return Actor(device, uid, handle, sessions).also { actors.add(it); it.start() }
    }
    fun begin(actor: Actor): String {
        actor.model.startShopping(storeId)
        actor.settle { actor.model.pendingCount == 1 && !actor.model.busy }
        peer.tick(); actor.pulse()
        val trip = actor.commands().tripFor(storeId)!!.text("id")
        actor.model.enterTrip(trip); actor.pulse()
        assertTrue(actor.model.canEdit)
        return trip
    }
    fun expire(actor: Actor) {
        scheduler.advanceTimeBy(2_001); scheduler.runCurrent()
        actor.settle { actor.model.undoProduct == null && actor.model.pendingCount == 1 && !actor.model.busy }
    }
    fun commit(actor: Actor) { peer.tick(); actor.pulse(); assertEquals(0, actor.model.pendingCount); assertTrue(actor.model.online) }
    override fun close() { actors.asReversed().forEach { it.close() }; actors.forEach { it.handle.destroy() }; peer.close() }
    companion object {
        /** No Android services are used in local orchestration tests; Room/UI use a real Application. */
        fun headlessApplication(): Application {
            val type = Class.forName("sun.misc.Unsafe")
            val field = type.getDeclaredField("theUnsafe").apply { isAccessible = true }
            return type.getMethod("allocateInstance", Class::class.java).invoke(field.get(null), Application::class.java) as Application
        }
    }
}
