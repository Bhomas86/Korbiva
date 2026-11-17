package de.korbiva.connectionbeta.bench

import android.content.Context
import androidx.room.Room
import com.google.gson.JsonObject
import de.korbiva.connectionbeta.*
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.util.concurrent.Semaphore
import java.util.concurrent.atomic.AtomicLong
import kotlin.math.ceil

internal data class Lab(val folder: String, val id: String, val dataset: String, val devices: List<String>, val unit: String)
internal fun validateLab(folder: String, session: SavedSession, manifest: JsonObject, snapshot: Snapshot): Lab {
    require(folder.matches(Regex("Tempo-Test-[0-9a-f]{32}"))) { "Testordner erforderlich" }
    require(folder != session.secret.folder && snapshot.dataset != session.snapshot?.dataset) { "Bestand nicht getrennt" }
    val id = folder.removePrefix("Tempo-Test-")
    require(manifest.keySet() == setOf("schema", "test_only", "lab", "dataset", "uid", "devices", "unit"))
    require(StrictJson.integer(manifest, "schema") == 1L && manifest.get("test_only").toString() == "true" && manifest.text("lab") == id)
    require(manifest.text("dataset") == snapshot.dataset && manifest.text("uid") == session.account.uid)
    val devices = manifest.getAsJsonArray("devices").map { it.asString }
    require(devices.size == 2 && devices.distinct().size == 2 && devices.all { it.matches(Regex("[0-9a-f]{32}")) && snapshot.deviceApproved(it, session.account.uid) })
    val marker = snapshot.data.getAsJsonArray("history").map { it.asJsonObject }.single { it.nullText("record_type") == "dataset" }
    require(marker.text("benchmark_lab") == id)
    val unit = manifest.text("unit")
    require(ShoppingCommands(snapshot).rows("units").any { it.text("id") == unit })
    return Lab(folder, id, snapshot.dataset!!, devices, unit)
}

internal data class Profile(val key: String, val title: String, val parallel: Int, val batch: Boolean, val speculative: Boolean)
internal val profiles = listOf(Profile("serial", "Einzeln, revisionsgebunden", 1, false, false),
    Profile("batch", "Stapel, abhängige Käufe geordnet", 4, true, false),
    Profile("speculative", "Stapel, Käufe gleichzeitig (Konflikttest)", 4, true, true))
internal fun percentile(values: List<Long>, fraction: Double): Long = if (values.isEmpty()) 0 else values.sorted()[(ceil(values.size * fraction).toInt() - 1).coerceIn(0, values.lastIndex)]
internal fun ms(nanos: Long) = nanos / 1_000_000

/** One lab-only Wire. No URL outside the validated laboratory DAV root is allowed. */
internal class LabWire(private val root: String, private val foreground: () -> Boolean, parallel: Int, private val delegate: Wire = HttpsWire(foreground)) : Wire {
    private val slots = Semaphore(parallel)
    val calls = AtomicLong(); val controlCalls = AtomicLong(); val putNanos = AtomicLong()
    override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply = gatedRequest(method,url,headers,body) {}
    internal fun resource(url:String) = labResource(url.removePrefix(root))
    internal fun queued() = slots.hasQueuedThreads()
    internal fun gatedRequest(method: String, url: String, headers: Map<String, String>, body: String?, gate: () -> Unit): Reply {
        gate()
        require(url.startsWith(root))
        check(foreground())
        slots.acquire()
        val control = url.endsWith("benchmark-control.json") || url.endsWith("benchmark-stats.json")
        val at = System.nanoTime()
        var started=false
        try {
            gate()
            check(foreground())
            if (control) controlCalls.incrementAndGet() else calls.incrementAndGet()
            started=true
            return delegate.request(method, url, headers, body)
        } finally {
            if (started && method == "PUT" && !control) putNanos.addAndGet(System.nanoTime() - at)
            slots.release()
        }
    }
}

internal class BenchQueue(val store: SyncStore, val close: () -> Unit)
internal fun benchQueue(context: Context): BenchQueue {
    val db = Room.databaseBuilder(context, SyncDatabase::class.java, "beta-speed-lab.sqlite3")
        .addMigrations(SyncDatabase.MIGRATION_1_2, SyncDatabase.MIGRATION_2_3, SyncDatabase.MIGRATION_3_4, SyncDatabase.MIGRATION_4_5).build()
    return BenchQueue(RoomSyncStore(db), { db.close() })
}

internal class SpeedLab(private val context: Context, private val session: SavedSession, private val folder: String,
    private val active: () -> Boolean, progressSink: suspend (String) -> Unit,
    private val wireFactory: (String, () -> Boolean, Int) -> LabWire = { root, active, parallel -> LabWire(root, active, parallel) },
    private val queueFactory: () -> BenchQueue = { benchQueue(context) },
    private val checkpoint: (String) -> Unit = {}) {
    private val secret = session.secret.copy(folder = Addresses.folder(folder))
    private val root = Addresses.snapshot(secret.base, session.account.uid, secret.folder).removeSuffix("state/current.json")
    private lateinit var wire: LabWire
    private lateinit var lab: Lab
    private val telemetry = LabTelemetry()
    private var lastPhase: JsonObject? = null
    private var stageAt = java.time.Instant.now()
    private var phasesDone = 0
    private var phasesTotal = 15
    private val progress: suspend (String) -> Unit = { text ->
        val localTime = java.time.format.DateTimeFormatter.ofPattern("dd.MM. HH:mm:ss").withZone(java.time.ZoneId.systemDefault()).format(stageAt)
        val phase = lastPhase?.takeIf { it.text("phase") == stage }
        val operations = phase?.let { " · ${it.number("settled")}/${it.number("requested")} Aktionen geklärt" } ?: ""
        progressSink("$text\nSchritt seit $localTime · $phasesDone/$phasesTotal Messschritte erledigt$operations")
    }
    private var stage = "Labor prüfen"
        set(value) { field = value; stageAt = java.time.Instant.now(); telemetry.event("phase", JsonObject().apply { addProperty("phase", value); addProperty("started_at_utc", stageAt.toString()) }) }
    private val access = LabAccess({ wire },active,telemetry,
        { role, attempt, wait -> progress("Dateisperre ($role) · Versuch $attempt/4 nach $wait ms") },
        { progress(stage) })
    private val auth get() = mapOf("Authorization" to "Basic " + java.util.Base64.getEncoder().encodeToString((secret.login + ":" + secret.password).toByteArray()))
    private suspend fun read(name: String): JsonObject? = withContext(Dispatchers.IO) {
        currentCoroutineContext().ensureActive()
        access.call { traced ->
            val r = traced.request("GET", root + name, auth, null)
            if (r.status == 404) null else { if (r.status != 200) throw HttpFailure(r.status,r.retryAfterMillis); StrictJson.parse(r.body) }
        }
    }
    private suspend fun control(run: String, poll: Int, action: String, heartbeat: Long) = withContext(Dispatchers.IO) {
        currentCoroutineContext().ensureActive()
        val value = JsonObject().apply { addProperty("schema", 1); addProperty("lab", lab.id); addProperty("run", run)
            addProperty("poll_ms", poll); addProperty("action", action); addProperty("heartbeat", heartbeat) }
        access.call { traced ->
            val r = traced.request("PUT", root + "benchmark-control.json", auth + ("Content-Type" to "application/json"), value.toString())
            if (r.status !in listOf(200, 201, 204)) throw HttpFailure(r.status,r.retryAfterMillis)
        }
    }
    private suspend fun snapshot() = LabTransport(secret, session.account.uid, access).snapshot(null, null).first
    private fun marker(s: Snapshot) = s.data.getAsJsonArray("history").map { it.asJsonObject }.single { it.nullText("record_type") == "dataset" }

    companion object { private val runningLab = Mutex() }
    suspend fun run(count: Int, repeats: Int, poll: Int): String {
        // Four ordinary phases per profile, two ordered purchases per item,
        // and one speculative purchase batch: count the actual measured steps.
        phasesTotal = (13 + 2 * count) * repeats; phasesDone = 0
        if(runningLab.isLocked) { telemetry.event("waiting_for_previous_run");progress("Vorherige Messung wird beendet …") }
        return runningLab.withLock { runExclusive(count,repeats,poll) }
    }
    private suspend fun runExclusive(count: Int, repeats: Int, poll: Int): String = withContext(Dispatchers.IO) {
        require(count in listOf(8, 20) && repeats in 1..3 && poll in listOf(500, 1000, 3000))
        require(folder.matches(Regex("Tempo-Test-[0-9a-f]{32}")) && folder != session.secret.folder)
        val report = JsonObject().apply {
            addProperty("schema", 1); addProperty("scope", "real_webdav_isolated_lab")
            addProperty("app_version", BuildConfig.VERSION_NAME); addProperty("android_api", android.os.Build.VERSION.SDK_INT)
            addProperty("items_per_phase", count); addProperty("repeats", repeats); addProperty("worker_poll_ms", poll)
            addProperty("two_virtual_installations_same_account", true); addProperty("client_poll_ms", 1000)
            addProperty("excludes_two_second_undo_and_human_input", true); addProperty("normal_app_sync_paused", true)
        }
        val rows = com.google.gson.JsonArray()
        var handle: BenchQueue? = null
        val namespaces = mutableListOf<String>()
        suspend fun completedReport(): String {
            report.add("transport", telemetry.summary())
            lastPhase?.let { report.add("last_phase_progress",it.deepCopy()) }
            report.addProperty("worker_running_verified",false)
            val queueState = com.google.gson.JsonArray()
            withContext(NonCancellable + Dispatchers.IO) {
                for ((i, ns) in namespaces.withIndex()) {
                    val q = handle?.store ?: continue
                    try {
                    val pending = q.pending(ns)
                    queueState.add(JsonObject().apply {
                        addProperty("actor",i); addProperty("pending",pending.size)
                        fun state(item:OutboxItem) = item.status.takeIf { it in setOf("pending_upload","uploading","uploaded_unconfirmed","receipt_received") } ?: "unknown"
                        add("states",JsonObject().apply { pending.groupingBy { state(it) }.eachCount().forEach { (k,v)->addProperty(k,v) } })
                        add("waits_for",com.google.gson.JsonArray().apply { pending.map { when(state(it)) {
                            "pending_upload" -> "upload"
                            "uploading" -> "uncertain_upload_outcome"
                            "uploaded_unconfirmed" -> "receipt"
                            "receipt_received" -> "snapshot_ack_or_queue_order"
                            else -> "local_queue_validation"
                        } }.distinct().forEach { add(it) } })
                        q.cached(ns)?.let { cached ->
                            val snap = Contract.snapshot(cached.raw); val identity = q.identity(ns)
                            addProperty("snapshot_version",snap.version); addProperty("device_ack",snap.ack(identity.device))
                            addProperty("allocated_through",identity.nextSequence-1)
                        }
                    })
                    } catch (e: Exception) { queueState.add(JsonObject().apply { addProperty("actor",i);addProperty("queue_read_error_class",e.javaClass.simpleName) }) }
                }
            }
            report.add("queue_progress",queueState)
            report.add("results",rows)
            return report.toString()
        }
        try {
            wire = wireFactory(root,active,1)
            lab = validateLab(folder, session, read("benchmark.json") ?: error("Labor nicht vorbereitet"), snapshot())
            handle = queueFactory()
            val queue = handle.store
            namespaces.addAll(lab.devices.map { syncNamespace(secret,session.account.uid,lab.dataset) + ":" + it })
            stage = "Lokale Geräteidentitäten laden"
            val actors = lab.devices.map { device ->
                val ns = syncNamespace(secret, session.account.uid, lab.dataset) + ":" + device
                val current = snapshot()
                queue.attach(ns, device, current, null)
                Actor(ns, device, queue)
            }
            for (repeat in 0 until repeats) {
                val order = profiles.drop(repeat % profiles.size) + profiles.take(repeat % profiles.size)
                for (profile in order) withTimeout(600_000) {
                    report.addProperty("last_profile",profile.key);report.addProperty("last_repeat",repeat+1)
                    stage="Ausstehende Laboraufträge klären"
                    progress("Durchlauf ${repeat + 1}/$repeats · ${profile.title}")
                    wire = wireFactory(root, active, profile.parallel)
                    // Resolve an interrupted run's frozen queue before creating any new work.
                    for (actor in actors) actor.drain()
                    for (actor in actors) actor.clear()
                    rows.add(runProfile(profile, actors, count, poll, repeat + 1))
                }
            }
            report.addProperty("status", "completed")
            report.add("results", rows)
            report.addProperty("all_intents_completed", rows.all { it.asJsonObject.get("purchases_complete").asBoolean })
            report.addProperty("note", "Spekulative Käufe sind absichtlich konfliktanfällig. Keine automatische Siegerwahl. Serverwerte enthalten Labor-Steuerung, nicht nur Nutzoperationen. Nicht als Zwei-Benutzer-ACL-Nachweis verwenden.")
            completedReport().also { runCatching { checkpoint(it) } }
        } catch (cancel: CancellationException) {
            telemetry.event(if(cancel is TimeoutCancellationException) "time_limit" else "cancelled",JsonObject().apply { addProperty("stage",stage) })
            report.addProperty("status", if (cancel is TimeoutCancellationException) "failed" else "cancelled")
            report.addProperty("stage",stage)
            report.addProperty("reason", if (cancel is TimeoutCancellationException) "time_limit" else if (!active()) "app_or_profile_inactive" else "cancelled")
            withContext(NonCancellable + Dispatchers.IO) { val value=completedReport();runCatching { checkpoint(value) } }
            if (cancel is TimeoutCancellationException && currentCoroutineContext().isActive) completedReport() else throw cancel
        } catch (e: Exception) {
            report.addProperty("status", "failed"); report.addProperty("error_class", if(e is LabHttpFailure) "HttpFailure" else e.javaClass.simpleName)
            report.addProperty("stage", stage)
            if (e is LabHttpFailure) report.add("failure",e.json())
            completedReport().also { runCatching { checkpoint(it) } }
        } finally { handle?.close() }
    }

    private inner class Actor(val ns: String, val device: String, val queue: SyncStore) {
        private fun pump() = SyncEngine(queue, LabTransport(secret, session.account.uid, access), active) {
            it.dataset == lab.dataset && marker(it).text("benchmark_lab") == lab.id && it.deviceApproved(device, session.account.uid)
        }
        suspend fun enqueue(op: JsonObject, snap: Snapshot): OutboxItem {
            // Profile control and the other installation can advance the server.
            // Preserve Room's confirmed-cache/sequence guards before reservation.
            queue.accept(ns, snap, null)
            return queue.enqueue(ns, op, snap.version)
        }
        suspend fun clear() { queue.clearConflicts(ns, queue.conflicts(ns).map { it.id }) }
        suspend fun drain(onComplete: suspend (String) -> Unit = {}) = withTimeout(150_000) {
            var pending = queue.pending(ns).map { it.id }.toSet()
            while (pending.isNotEmpty()) {
                currentCoroutineContext().ensureActive()
                pump().pump(ns)
                val next = queue.pending(ns).map { it.id }.toSet()
                for (id in pending - next) onComplete(id)
                pending = next
                if (pending.isNotEmpty()) {
                    progress("${pending.size} Laboraufträge warten auf Upload, Receipt oder bestätigten Datenstand; Workerstatus nicht prüfbar")
                    delay(1000)
                }
            }
        }
        suspend fun setup(op: JsonObject) {
            stage = "Vorbereitung: " + op.text("type")
            clear(); enqueue(op, snapshot()); drain()
            check(queue.conflicts(ns).isEmpty()) { "Laborvorbereitung abgewiesen" }
        }
    }

    private suspend fun phase(name: String, actor: Actor, operations: List<JsonObject>, batch: Boolean): JsonObject {
        stage = name
        val phaseState=JsonObject().apply { addProperty("phase",name);addProperty("started_at_utc",stageAt.toString());addProperty("requested",operations.size);addProperty("reserved",0);addProperty("settled",0);addProperty("finished",false) }
        lastPhase=phaseState
        progress(name)
        actor.clear()
        val http = wire.calls.get(); val puts = wire.putNanos.get(); val controls = wire.controlCalls.get()
        val transportBefore = telemetry.summary()
        val begin = System.nanoTime(); var enqueueNanos = 0L
        val latencies = mutableListOf<Long>(); val reserved = mutableMapOf<String, Long>()
        suspend fun reserve(op: JsonObject, snap: Snapshot) {
            val at = System.nanoTime(); val item = actor.enqueue(op, snap)
            enqueueNanos += System.nanoTime() - at; reserved[item.id] = at
            phaseState.addProperty("reserved",reserved.size)
        }
        suspend fun completed(id: String) {
            latencies.add(ms(System.nanoTime() - reserved.getValue(id)));phaseState.addProperty("settled",latencies.size)
            phaseState.addProperty("last_progress_at_utc",java.time.Instant.now().toString()); progress(name)
        }
        if (batch) {
            val snap = snapshot()
            for (op in operations) reserve(op, snap)
            actor.drain(::completed)
        } else for (op in operations) { reserve(op, snapshot()); actor.drain(::completed) }
        val errors = actor.queue.conflicts(actor.ns)
        phaseState.addProperty("finished",true);phaseState.addProperty("rejected",errors.size)
        phasesDone++; progress(name)
        return JsonObject().apply {
            addProperty("phase", name); addProperty("operations", operations.size); addProperty("confirmed", operations.size - errors.size)
            addProperty("rejected", errors.size); addProperty("elapsed_ms", ms(System.nanoTime() - begin))
            add("rejection_codes", JsonObject().apply { errors.groupingBy { it.code }.eachCount().forEach { (code, n) -> addProperty(code, n) } })
            addProperty("local_reservation_ms", ms(enqueueNanos)); addProperty("sum_put_ms", ms(wire.putNanos.get() - puts))
            addProperty("http_requests", wire.calls.get() - http); addProperty("control_requests", wire.controlCalls.get() - controls)
            for (key in listOf("lock_responses","retry_attempts_started","scheduled_retry_wait_ms","actual_retry_wait_ms")) addProperty(key,telemetry.summary().number(key)-transportBefore.number(key))
            addProperty("p50_completion_ms", percentile(latencies, .5)); addProperty("p95_completion_ms", percentile(latencies, .95))
        }
    }

    private suspend fun runProfile(profile: Profile, actors: List<Actor>, count: Int, poll: Int, repetition: Int): JsonObject = coroutineScope {
        stage="Workerprofil bestätigen"
        val run = freshId(); val beat = AtomicLong()
        control(run, poll, "run", beat.get())
        val heartbeat = launch { while (isActive) { delay(30_000); control(run, poll, "run", beat.incrementAndGet()) } }
        try {
            withTimeout(30_000) {
                while (true) {
                    val m = marker(snapshot())
                    if (m.nullText("benchmark_run_id") == run && m.number("benchmark_poll_ms") == poll.toLong()) { telemetry.profileConfirmed();break }
                    delay(500)
                }
            }
            val a = actors[0]; val b = actors[1]
            val store = freshId(); val products = List(count) { freshId() }; var entries = List(count) { freshId() }
            val suffix = run.take(12)
            a.setup(obj("store.create", "id" to store, "name" to "Tempo-Testgeschäft $suffix"))
            val results = com.google.gson.JsonArray()
            results.add(phase("Produkte erstellen", a, products.mapIndexed { i, id -> obj("product.create", "id" to id, "name" to "Tempoartikel $suffix ${i+1}", "unit_ids" to listOf(lab.unit), "default_unit_id" to lab.unit) }, profile.batch))
            check(results.last().asJsonObject.number("rejected") == 0L)
            fun additions() = entries.mapIndexed { i, id -> obj("entry.add", "entry_id" to id, "product_id" to products[i], "list_scope" to "store", "store_id" to store, "quantity" to "2", "unit_id" to lab.unit) }
            results.add(phase("Artikel hinzufügen", a, additions(), profile.batch))
            check(results.last().asJsonObject.number("rejected") == 0L)
            var commands = ShoppingCommands(snapshot())
            results.add(phase("Mengen ändern", a, entries.map { id -> commands.setQuantity(commands.rows("entries").single { it.text("entry_id") == id }, "3", lab.unit) }, profile.batch))
            check(results.last().asJsonObject.number("rejected") == 0L)
            commands = ShoppingCommands(snapshot())
            check(entries.all { id -> commands.rows("entries").single { it.text("entry_id") == id }.text("quantity") == "3" })
            results.add(phase("Artikel entfernen", a, entries.map { id -> commands.remove(commands.rows("entries").single { it.text("entry_id") == id }) }, profile.batch))
            check(results.last().asJsonObject.number("rejected") == 0L)
            commands = ShoppingCommands(snapshot())
            check(entries.all { id -> commands.rows("entries").single { it.text("entry_id") == id }.get("removed").asBoolean })
            entries = List(count) { freshId() }
            // Separate setup, not part of purchase latency.
            for (op in additions()) a.enqueue(op, snapshot())
            a.drain(); check(a.queue.conflicts(a.ns).isEmpty())
            a.setup(ShoppingCommands(snapshot()).start(store))
            commands = ShoppingCommands(snapshot()); val trip = commands.tripFor(store)!!.text("id")
            val purchaseResults = if (profile.speculative) phase("Abhaken gleichzeitig", a, products.map { commands.check(trip, it) }, true)
                else {
                    val collected = com.google.gson.JsonArray()
                    // The shared trip revision requires dependent intents to be formed after confirmation.
                    for (product in products) collected.add(phase("Abhaken geordnet", a, listOf(ShoppingCommands(snapshot()).check(trip, product)), false))
                    JsonObject().apply {
                        addProperty("phase", "Abhaken geordnet"); addProperty("operations", count)
                        for (key in listOf("confirmed", "rejected", "elapsed_ms", "local_reservation_ms", "sum_put_ms", "http_requests", "control_requests", "lock_responses", "retry_attempts_started", "scheduled_retry_wait_ms", "actual_retry_wait_ms")) addProperty(key, collected.sumOf { it.asJsonObject.number(key) })
                        val times = collected.map { it.asJsonObject.number("p50_completion_ms") }
                        addProperty("p50_completion_ms", percentile(times, .5)); addProperty("p95_completion_ms", percentile(times, .95))
                    }
                }
            results.add(purchaseResults)
            commands = ShoppingCommands(snapshot())
            val bought = commands.purchases(trip)
            val expected = if (profile.speculative) 1 else count
            if (profile.speculative) check(a.queue.conflicts(a.ns).size == count - 1 && a.queue.conflicts(a.ns).all { it.code == "VERSION_CONFLICT" })
            check(bought.size == expected && bought.map { it.text("source_entry_id") }.distinct().size == expected && bought.all { it.text("quantity") == "2" })
            check(commands.open(store).size == count - expected)
            // Two concurrent installations deliberately use the same stale revision.
            val conflictProduct = freshId(); val conflictEntry = freshId()
            a.setup(obj("product.create", "id" to conflictProduct, "name" to "Tempo-Konfliktartikel $suffix", "unit_ids" to listOf(lab.unit), "default_unit_id" to lab.unit))
            a.setup(obj("entry.add", "entry_id" to conflictEntry, "product_id" to conflictProduct, "list_scope" to "store", "store_id" to store, "quantity" to "2", "unit_id" to lab.unit))
            stage="Konfliktfall zweier Installationen"
            val before = snapshot(); commands = ShoppingCommands(before)
            val source = commands.rows("entries").single { it.text("entry_id") == conflictEntry }
            a.clear(); b.clear()
            val at = System.nanoTime()
            a.enqueue(commands.setQuantity(source, "4", lab.unit), before); b.enqueue(commands.setQuantity(source, "5", lab.unit), before)
            awaitAll(async { a.drain() }, async { b.drain() })
            val conflicts = a.queue.conflicts(a.ns) + b.queue.conflicts(b.ns)
            check(conflicts.size == 1 && conflicts.single().code == "VERSION_CONFLICT")
            val after = ShoppingCommands(snapshot()).rows("entries").single { it.text("entry_id") == conflictEntry }
            check(after.text("quantity") in listOf("4", "5"))
            val conflictMillis = ms(System.nanoTime() - at)
            heartbeat.cancelAndJoin()
            stage="Servermesswerte abholen"
            control(run, poll, "report", beat.incrementAndGet())
            var stats: JsonObject? = null
            withTimeout(30_000) { while (true) { val r = read("benchmark-stats.json"); if (r?.nullText("run") == run) { stats = r; break }; delay(500) } }
            JsonObject().apply {
                addProperty("profile", profile.key); addProperty("repeat", repetition); add("phases", results)
                addProperty("purchases_complete", expected == count); addProperty("data_safety_checks_passed", true)
                addProperty("concurrent_revision_conflicts", conflicts.size); addProperty("conflict_case_ms", conflictMillis)
                val safeStats = JsonObject()
                for (key in listOf("poll_ms", "cpu_ms", "elapsed_ms", "http_requests", "http_ms", "cycles", "applied", "rejected", "gaps", "duplicate")) {
                    val value = stats!!.get(key)
                    require(value?.isJsonPrimitive == true && value.asJsonPrimitive.isNumber && value.asDouble.isFinite() && value.asDouble >= 0)
                    safeStats.add(key, value)
                }
                add("server_profile_totals_including_control", safeStats)
            }
        } finally { heartbeat.cancel() }
    }
}
