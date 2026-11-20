package de.korbiva.connectionbeta

import java.util.Base64
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext

class NextcloudDavTransport(private val secret: LoginSecret, private val uid: String, wire: Wire,
    private val io: CoroutineDispatcher = Dispatchers.IO, resources: ResourceStore = MemoryResourceStore()) : SyncTransport {
    private val wire=wire.diagnosed()
    private val client = NextcloudClient(wire, resources)
    private val root = Addresses.snapshot(secret.base, uid, secret.folder).removeSuffix("state/current.json")
    private val auth = mapOf("Authorization" to "Basic " + Base64.getEncoder().encodeToString((secret.login + ":" + secret.password).toByteArray(Charsets.UTF_8)))
    private fun path(area: String, item: OutboxItem): String {
        if (!item.device.matches(Regex("[0-9a-f]{32}")) || !item.id.matches(Regex("[0-9a-f]{32}")) || item.sequence !in 1..999_999_999_999L) StrictJson.bad()
        return root + area + "/" + item.device + "/" + "%012d".format(java.util.Locale.ROOT, item.sequence) + "_" + item.id + ".json"
    }
    private suspend fun request(method: String, path: String, headers: Map<String, String> = emptyMap(), body: String? = null): Reply = withContext(io) {
        currentCoroutineContext().ensureActive()
        wire.request(method, path, auth + headers, body)
    }
    override suspend fun snapshot(previous: Snapshot?, etag: String?) = withContext(io) {
        currentCoroutineContext().ensureActive(); client.read(secret, previous, etag, uid)
    }
    override suspend fun inspect(item: OutboxItem): ByteArray? {
        val r = request("GET", path("inbox", item))
        if (r.status == 404) return null
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        return r.body.toByteArray(Charsets.UTF_8)
    }
    override suspend fun submit(item: OutboxItem) {
        val r = request("PUT", path("inbox", item), mapOf("If-None-Match" to "*", "Content-Type" to "application/json; charset=utf-8"), String(item.bytes, Charsets.UTF_8))
        if (r.status == 201) return
        // Nextcloud create-only ACLs may return 403 instead of evaluating the condition.
        if (r.status == 412 || r.status == 403) {
            val existing = inspect(item)
            if (existing != null && existing.contentEquals(item.bytes)) return
            if (existing != null) throw TestFailure("Vorhandene Datei enthält andere Auftragsdaten. Kein Überschreiben.")
        }
        throw HttpFailure(r.status, r.retryAfterMillis)
    }
    override suspend fun receipt(item: OutboxItem): String? {
        val r = request("GET", path("receipts", item))
        if (r.status == 404) return null
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        return r.body
    }
}
