package de.korbiva.connectionbeta

import java.io.ByteArrayOutputStream
import java.net.URL
import java.util.Base64
import javax.net.ssl.HttpsURLConnection

data class Reply(val status: Int, val body: String, val etag: String? = null, val retryAfterMillis: Long = 0,
    val serverTimeMillis: Long? = null, val receivedAtNanos: Long = System.nanoTime())
fun interface Wire { fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply }

class HttpsWire(private val isForeground: () -> Boolean) : Wire {
    override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply {
        if (!isForeground()) throw TestFailure("Die Verbindung wird beim Zurückkehren zur App fortgesetzt.")
        val connection = URL(url).openConnection() as HttpsURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 12_000
            connection.readTimeout = 12_000
            connection.requestMethod = method
            connection.useCaches = false
            connection.setRequestProperty("User-Agent", "Korbiva-T15-Beta/0.1")
            headers.forEach { (k, v) -> connection.setRequestProperty(k, v) }
            if (body != null) {
                val bytes = body.toByteArray(Charsets.UTF_8)
                connection.doOutput = true
                connection.setFixedLengthStreamingMode(bytes.size)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            val headerAt = System.nanoTime()
            val serverTime = runCatching { java.time.ZonedDateTime.parse(connection.getHeaderField("Date"), java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME).toInstant().toEpochMilli() }.getOrNull()
            // Error bodies can contain private data or HTML. Never display/log/persist them.
            if (status != 200) {
                val retry = connection.getHeaderField("Retry-After")?.let { value ->
                    value.toLongOrNull()?.takeIf { it in 0..604800 }?.times(1000) ?: runCatching {
                        java.time.ZonedDateTime.parse(value, java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME)
                            .toInstant().toEpochMilli() - System.currentTimeMillis()
                    }.getOrDefault(0).coerceIn(0, 604800_000)
                } ?: 0
                return Reply(status, "", retryAfterMillis = retry, serverTimeMillis = serverTime, receivedAtNanos = headerAt)
            }
            val length = connection.contentLengthLong
            if (length > 4 * 1024 * 1024) StrictJson.bad()
            val output = ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    if (output.size() + count > 4 * 1024 * 1024) StrictJson.bad()
                    output.write(buffer, 0, count)
                }
            }
            val raw = Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(output.toByteArray())).toString()
            return Reply(status, raw, connection.getHeaderField("ETag")?.takeIf { it.length <= 512 && !it.any(Char::isISOControl) }, serverTimeMillis = serverTime, receivedAtNanos = headerAt)
        } finally { connection.disconnect() }
    }
}

/** Business reads plus a bounded personal enrollment mailbox; no shared inbox writes here. */
class NextcloudClient(wire: Wire, resources: ResourceStore = MemoryResourceStore()) {
    private val wire=wire.diagnosed()
    private val resources=resources.resilient()
    val cacheWarning:CacheWarning? get()=resources.warning
    fun clearCacheWarning() = resources.clearWarning()
    @Volatile var serverClock: Pair<Long, Long>? = null
        private set
    private val jsonHeaders = mapOf("Accept" to "application/json", "OCS-APIRequest" to "true")
    private fun auth(s: LoginSecret) = jsonHeaders + ("Authorization" to "Basic " +
        Base64.getEncoder().encodeToString((s.login + ":" + s.password).toByteArray(Charsets.UTF_8)))
    fun begin(server: String, folder: String): PendingLogin {
        val base = Addresses.base(server)
        val relative = Addresses.folder(folder)
        val r = wire.request("POST", "$base/index.php/login/v2", jsonHeaders, "")
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        return Contract.login(base, relative, r.body)
    }
    fun poll(p: PendingLogin): LoginSecret? {
        val r = wire.request("POST", Addresses.sameServer(p.base, p.endpoint),
            jsonHeaders + ("Content-Type" to "application/x-www-form-urlencoded"), "token=" + Addresses.segment(p.token))
        if (r.status == 404) return null
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        return Contract.secret(p, r.body)
    }
    fun account(s: LoginSecret): Account = protocolResponse(ProtocolResponse.ACCOUNT) {
        val r = wire.request("GET", s.base + "/ocs/v2.php/cloud/user?format=json", auth(s), null)
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        Contract.account(r.body)
    }
    fun read(s: LoginSecret, previous: Snapshot?, etag: String?, davUser: String = s.login): Pair<Snapshot, String?> = protocolResponse(ProtocolResponse.SNAPSHOT) {
        var r = wire.request("GET", Addresses.snapshot(s.base, davUser, s.folder),
            auth(s) + if (etag != null && previous != null) mapOf("If-None-Match" to etag) else emptyMap(), null)
        serverClock = r.serverTimeMillis?.let { it to r.receivedAtNanos }
        if (r.status == 304 && previous != null) return@protocolResponse previous to etag
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        repeat(3) { attempt ->
            try {
                val schema = StrictJson.parse(r.body).number("schema_version")
                if (schema == 1L) return@protocolResponse Contract.snapshot(r.body, previous) to r.etag
                val manifest = PartitionedSnapshots.manifest(r.body)
                val catalog = readResource(s, davUser, manifest.text("dataset"), PartitionedSnapshots.reference(manifest, "catalog"))
                return@protocolResponse PartitionedSnapshots.assemble(r.body, catalog, previous) to r.etag
            } catch (e: ResourceGenerationChanged) {
                if (attempt == 2) throw e
                r = wire.request("GET", Addresses.snapshot(s.base, davUser, s.folder), auth(s), null)
                if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
            }
        }
        StrictJson.bad()
    }
    fun maintenance(s: LoginSecret, davUser: String): String? {
        val url=Addresses.snapshot(s.base,davUser,s.folder).removeSuffix("current.json")+"maintenance.json"
        val r=wire.request("GET",url,auth(s),null)
        if(r.status==404) return null
        if(r.status!=200) throw HttpFailure(r.status,r.retryAfterMillis)
        return WorkerMaintenance.describe(r.body)
    }
    fun enroll(s: LoginSecret, account: Account, device: String): EnrollmentProgress {
        val root=s.base+"/remote.php/dav/files/"+Addresses.segment(account.uid)+"/Korbiva-Anmeldung"
        for(path in listOf(root, "$root/requests", "$root/status")) {
            val reply=wire.request("MKCOL",path,auth(s),null)
            if(reply.status !in listOf(201,405)) throw HttpFailure(reply.status,reply.retryAfterMillis)
        }
        val request=Enrollment.request(device,s.folder)
        val url="$root/requests/$device.json"
        val sent=wire.request("PUT",url,auth(s)+mapOf("If-None-Match" to "*","Content-Type" to "application/json"),request)
        if(sent.status==412) {
            val existing=wire.request("GET",url,auth(s),null)
            if(existing.status!=200 || existing.body!=request) throw TestFailure("Die vorhandene Geräteanfrage passt nicht zu dieser Anmeldung.")
        } else if(sent.status !in listOf(201,204)) throw HttpFailure(sent.status,sent.retryAfterMillis)
        val state=wire.request("GET","$root/status/$device.json",auth(s),null)
        if(state.status==404) return EnrollmentProgress(2,"Warte auf die Rückmeldung des Workers")
        if(state.status!=200) throw HttpFailure(state.status,state.retryAfterMillis)
        return Enrollment.status(state.body,device)
    }
    fun readResource(s: LoginSecret, davUser: String, dataset: String, ref: ResourceReference): String {
        val key = sha256(listOf(s.base, davUser, s.folder, dataset, ref.path, ref.digest).joinToString("\u0000"))
        resources.get(key)?.let { cached ->
            if (ref.verify(cached)) { PartitionedSnapshots.resource(cached, ref, dataset); return cached }
        }
        val root = Addresses.snapshot(s.base, davUser, s.folder).removeSuffix("state/current.json")
        val r = wire.request("GET", root + ref.path, auth(s), null)
        if (r.status == 404) throw ResourceGenerationChanged()
        if (r.status != 200) throw HttpFailure(r.status, r.retryAfterMillis)
        PartitionedSnapshots.resource(r.body, ref, dataset)
        resources.put(key, r.body)
        return r.body
    }
    fun revoke(s: LoginSecret): Boolean {
        val r = wire.request("DELETE", s.base + "/ocs/v2.php/core/apppassword", auth(s), null)
        if (r.status == 204) return true
        if (r.status != 200) return false
        val meta = StrictJson.parse(r.body).getAsJsonObject("ocs")?.getAsJsonObject("meta") ?: return false
        return StrictJson.integer(meta, "statuscode") in listOf(100L, 200L)
    }
}
