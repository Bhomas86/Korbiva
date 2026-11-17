package de.korbiva.connectionbeta.bench

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import de.korbiva.connectionbeta.*
import kotlinx.coroutines.*
import java.time.Instant
import java.util.ArrayDeque
import java.util.concurrent.atomic.AtomicLong

internal data class LabResponse(val method: String, val resource: String, val status: Int, val elapsedMs: Long = 0)
internal class LabHttpFailure(val response: LabResponse, val attempts: Int, val retryAfter: Long, val reason: String) : Exception() {
    fun json() = JsonObject().apply {
        addProperty("method", response.method); addProperty("resource", response.resource)
        addProperty("http_status", response.status); addProperty("attempts", attempts)
        addProperty("retry_after_ms", retryAfter); addProperty("reason", reason)
    }
}

/** Fixed resource labels only. Never keep URLs, headers, bodies or operation/device IDs. */
internal fun labResource(url: String): String = when {
    url.endsWith("state/current.json") -> "snapshot"
    url.startsWith("receipts/") -> "receipt"
    url.startsWith("inbox/") -> "inbox"
    url.endsWith("benchmark-control.json") -> "control"
    url.endsWith("benchmark-stats.json") -> "stats"
    url.endsWith("benchmark.json") -> "manifest"
    else -> "lab_other"
}

internal class LabTelemetry(private val clock: () -> Long = { System.nanoTime()/1_000_000 }) {
    private val start = clock()
    private val startedUtc = Instant.now().toString()
    private val counts = sortedMapOf<String, Long>()
    private val times = sortedMapOf<String, Long>()
    private var lastIo: JsonObject? = null
    private val recent = ArrayDeque<JsonObject>()
    private var lastResponse: JsonObject? = null
    private var lastError: JsonObject? = null
    private var lastIncident = -1L
    private var locks = 0L; private var retries = 0L; private var recovered = 0L
    private var scheduledWait = 0L; private var actualWait = 0L; private var profileAcks = 0L
    fun now() = clock()
    @Synchronized fun event(kind: String, detail: JsonObject = JsonObject()) {
        val value = detail.deepCopy()
        value.addProperty("kind", kind); value.addProperty("since_start_ms", (clock()-start).coerceAtLeast(0))
        value.addProperty("at_utc", Instant.now().toString())
        recent.addLast(value); while (recent.size > 40) recent.removeFirst()
    }
    @Synchronized fun response(value: LabResponse) {
        val key = "${value.method} ${value.resource} ${value.status}"
        counts[key] = (counts[key] ?: 0)+1
        times[key]=(times[key] ?: 0)+value.elapsedMs
        if (value.status == 423) locks++
        lastResponse = JsonObject().apply { addProperty("method",value.method);addProperty("resource",value.resource);addProperty("http_status",value.status);addProperty("client_request_ms",value.elapsedMs) }
    }
    @Synchronized fun noResponse(detail: JsonObject) { lastIo=detail.deepCopy();event("request_failed_without_response",detail) }
    @Synchronized fun error(id: Long, value: LabHttpFailure) {
        lastIncident = id; lastError = value.json().apply { addProperty("resolved",false) }
        event("http_error", value.json())
    }
    @Synchronized fun waiting(ms: Long) { scheduledWait += ms }
    @Synchronized fun waited(ms: Long) { actualWait += ms.coerceAtLeast(0) }
    @Synchronized fun retryStarted() { retries++ }
    @Synchronized fun recovered(id: Long, value: LabHttpFailure, attempts: Int) {
        recovered++
        val detail=value.json().apply { addProperty("resolved",true);addProperty("attempts",attempts) }
        if (lastIncident == id) lastError=detail.deepCopy()
        event("lock_recovered",detail)
    }
    @Synchronized fun profileConfirmed() { profileAcks++;event("worker_profile_ack_observed") }
    @Synchronized fun summary() = JsonObject().apply {
        addProperty("max_attempts_per_operation",4);addProperty("max_scheduled_wait_per_operation_ms",10000)
        addProperty("worker_profile_acknowledgements",profileAcks)
        add("observed_phone_http",JsonObject().apply {
            addProperty("scope","only-paths-touched-by-this-run-not-full-acl-proof")
            for ((label,key) in mapOf("manifest_read" to "GET manifest 200", "snapshot_read" to "GET snapshot 200", "receipt_read" to "GET receipt 200", "inbox_created" to "PUT inbox 201", "stats_read" to "GET stats 200")) addProperty(label,(counts[key] ?: 0)>0)
            addProperty("control_written",(counts["PUT control 201"] ?: 0)+(counts["PUT control 204"] ?: 0)>0)
        })
        addProperty("started_at_utc", startedUtc); addProperty("elapsed_ms", (clock()-start).coerceAtLeast(0))
        addProperty("lock_responses", locks); addProperty("retry_attempts_started", retries)
        addProperty("recovered_transport_operations", recovered); addProperty("scheduled_retry_wait_ms", scheduledWait)
        addProperty("actual_retry_wait_ms", actualWait); addProperty("recent_event_limit",40)
        add("responses", JsonObject().apply { counts.forEach { (k,v)->addProperty(k,v) } })
        add("client_request_ms_by_response",JsonObject().apply { times.forEach { (k,v)->addProperty(k,v) } })
        lastIo?.let { add("last_no_response_error",it.deepCopy()) }
        lastResponse?.let { add("last_http_response",it.deepCopy()) }
        lastError?.let { add("last_http_error",it.deepCopy()) }
        add("recent_events", JsonArray().apply { recent.forEach { add(it.deepCopy()) } })
    }
}

/** Per operation: at most four attempts and 10s scheduled retry wait. HTTP time is additional. */
internal class LabAccess(private val wire: () -> LabWire, private val active: () -> Boolean,
    private val telemetry: LabTelemetry, private val onWait: suspend (String,Int,Long) -> Unit = {_,_,_->},
    private val onRecovered: suspend () -> Unit = {}, private val pause: suspend (Long) -> Unit = { delay(it) }) {
    private val serial = AtomicLong()
    private suspend fun foreground() {
        currentCoroutineContext().ensureActive()
        if (!active()) throw CancellationException("lab inactive")
    }
    suspend fun <T> call(action: suspend (Wire) -> T): T {
        val id = serial.incrementAndGet()
        var spent = 0L
        var priorFailure: LabHttpFailure? = null
        val job = currentCoroutineContext()[Job]
        for (attempt in 1..4) {
            foreground()
            if(attempt>1) telemetry.retryStarted()
            val replies = ArrayDeque<LabResponse>()
            val selected = wire()
            val traced = Wire { method, url, headers, body ->
                val at=telemetry.now()
                val reply = try { selected.gatedRequest(method,url,headers,body) {
                    job?.ensureActive()
                    if (!active()) throw CancellationException("lab inactive")
                } } catch(e:Exception) {
                    job?.ensureActive()
                    if(e is CancellationException) throw e
                    telemetry.noResponse(JsonObject().apply { addProperty("method",method);addProperty("resource",selected.resource(url));addProperty("error_class",e.javaClass.simpleName);addProperty("client_request_ms",(telemetry.now()-at).coerceAtLeast(0)) })
                    throw e
                }
                val value = LabResponse(method, selected.resource(url), reply.status,(telemetry.now()-at).coerceAtLeast(0))
                synchronized(replies) { replies.addLast(value); while(replies.size>4) replies.removeFirst() }
                telemetry.response(value)
                reply
            }
            try {
                val result = action(traced)
                if (attempt > 1) { telemetry.recovered(id,priorFailure!!,attempt); onRecovered() }
                return result
            } catch (e: HttpFailure) {
                val last = synchronized(replies) { replies.lastOrNull { it.status == e.status } }
                    ?: LabResponse("unknown", "lab_other", e.status)
                val wait = maxOf(listOf(500L,1000L,2000L)[(attempt-1).coerceAtMost(2)], e.retryAfterMillis.coerceAtLeast(0))
                val reason = when {
                    e.status != 423 -> "http_not_retryable"
                    attempt == 4 -> "attempt_limit"
                    wait > 10_000-spent -> "retry_after_exceeds_wait_budget"
                    else -> "temporary_lock"
                }
                val failure = LabHttpFailure(last,attempt,e.retryAfterMillis.coerceAtLeast(0),reason)
                priorFailure=failure
                telemetry.error(id,failure)
                if (reason != "temporary_lock") throw failure
                foreground()
                telemetry.waiting(wait)
                val detail=failure.json().apply { addProperty("next_attempt",attempt+1);addProperty("scheduled_wait_ms",wait) }
                telemetry.event("retry_wait_started",detail)
                val at = telemetry.now()
                try { onWait(last.resource, attempt+1, wait); pause(wait) } finally {
                    val actual=(telemetry.now()-at).coerceAtLeast(0)
                    telemetry.waited(actual)
                    telemetry.event("retry_wait_finished",detail.deepCopy().apply {addProperty("actual_wait_ms",actual)})
                }
                foreground(); spent += wait
            }
        }
        error("unreachable")
    }
}

/** A retry reuses the same frozen OutboxItem. Conditional PUT and inspect remain unchanged. */
internal class LabTransport(private val secret: LoginSecret, private val uid: String, private val access: LabAccess) : SyncTransport {
    override suspend fun snapshot(previous: Snapshot?, etag: String?) = access.call { NextcloudDavTransport(secret,uid,it).snapshot(previous,etag) }
    override suspend fun inspect(item: OutboxItem) = access.call { NextcloudDavTransport(secret,uid,it).inspect(item) }
    override suspend fun submit(item: OutboxItem) = access.call { NextcloudDavTransport(secret,uid,it).submit(item) }
    override suspend fun receipt(item: OutboxItem) = access.call { NextcloudDavTransport(secret,uid,it).receipt(item) }
}
