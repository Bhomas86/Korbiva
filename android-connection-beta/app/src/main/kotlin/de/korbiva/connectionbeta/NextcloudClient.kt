package de.korbiva.connectionbeta

import java.io.ByteArrayOutputStream
import java.util.Base64
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

data class Reply(val status: Int, val body: String, val etag: String? = null, val retryAfterMillis: Long = 0,
    val serverTimeMillis: Long? = null, val receivedAtNanos: Long = System.nanoTime())
fun interface Wire { fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply }

class HttpsWire internal constructor(private val isForeground: () -> Boolean, private val client: OkHttpClient,
    private val errorResponsesWithBody: Set<Int> = emptySet()) : Wire {
    constructor(isForeground: () -> Boolean) : this(isForeground, defaultClient())
    internal constructor(isForeground: () -> Boolean, errorResponsesWithBody: Set<Int>) :
        this(isForeground, defaultClient(), errorResponsesWithBody)

    private companion object {
        fun defaultClient() = OkHttpClient.Builder()
            .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
            .connectTimeout(12, TimeUnit.SECONDS).readTimeout(12, TimeUnit.SECONDS)
            .writeTimeout(12, TimeUnit.SECONDS).build()
    }
    override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply {
        if (!isForeground()) throw TestFailure("Die Verbindung wird beim Zurückkehren zur App fortgesetzt.")
        val builder=Request.Builder().url(url)
        if(!builder.build().url.isHttps) throw TestFailure("Die Verbindung erfordert HTTPS.")
        builder.header("User-Agent","Korbiva-T15-Beta/0.1")
        headers.forEach { (k,v) -> builder.header(k,v) }
        // WebDAV MKCOL must reach the server unchanged. HttpURLConnection rejects it.
        val payload=body?.toByteArray(Charsets.UTF_8)?.toRequestBody()
            ?: if(method in setOf("POST","PUT","PATCH")) ByteArray(0).toRequestBody() else null
        val request=builder.method(method,payload).build()
        client.newCall(request).execute().use { response ->
            val status=response.code
            val headerAt=System.nanoTime()
            val serverTime=runCatching { java.time.ZonedDateTime.parse(response.header("Date"),java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME).toInstant().toEpochMilli() }.getOrNull()
            if(status!=200 && status !in errorResponsesWithBody) {
                val retry = response.header("Retry-After")?.let { value ->
                    value.toLongOrNull()?.takeIf { it in 0..604800 }?.times(1000) ?: runCatching {
                        java.time.ZonedDateTime.parse(value, java.time.format.DateTimeFormatter.RFC_1123_DATE_TIME)
                            .toInstant().toEpochMilli() - System.currentTimeMillis()
                    }.getOrDefault(0).coerceIn(0, 604800_000)
                } ?: 0
                return Reply(status,"",retryAfterMillis=retry,serverTimeMillis=serverTime,receivedAtNanos=headerAt)
            }
            val inputBody=response.body ?: StrictJson.bad()
            val limit = if (status == 200) 4 * 1024 * 1024 else 131_072
            if(inputBody.contentLength()>limit) StrictJson.bad()
            val output=ByteArrayOutputStream()
            inputBody.byteStream().use { input ->
                val buffer=ByteArray(8192)
                while(true) {
                    val count=input.read(buffer)
                    if(count<0) break
                    if(output.size()+count>limit) StrictJson.bad()
                    output.write(buffer,0,count)
                }
            }
            val raw=Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(output.toByteArray())).toString()
            return Reply(status,raw,response.header("ETag")?.takeIf { it.length<=512 && !it.any(Char::isISOControl) },serverTimeMillis=serverTime,receivedAtNanos=headerAt)
        }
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
    fun begin(server: String, folder: String, native: Boolean = false): PendingLogin {
        val base = Addresses.base(server)
        val relative = if (native) null else Addresses.folder(folder)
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
