package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.util.Base64

internal class NextcloudOcsApi(
    secret: LoginSecret, app: String, private val wire: Wire, sample: String? = null,
    private val maxResponseBytes: Int = 131_072,
    additionalHeaders: Map<String, String> = emptyMap(),
) {
    private val query = "format=json" + (sample?.let { "&sample=${Addresses.segment(it)}" } ?: "")
    private val endpoint = Addresses.base(secret.base) + "/ocs/v2.php/apps/$app/api/v1"
    private val headers = mapOf(
        "Authorization" to "Basic " + Base64.getEncoder()
            .encodeToString("${secret.login}:${secret.password}".toByteArray(Charsets.UTF_8)),
        "OCS-APIRequest" to "true",
        "Accept" to "application/json"
    ) + additionalHeaders

    fun call(path: String, body: String? = null): JsonObject = exchange(path, body).second

    fun exchange(path: String, body: String?, expectedErrors: Set<Int> = emptySet()): Pair<Int, JsonObject> {
        val requestHeaders = if (body == null) headers else headers + ("Content-Type" to "application/json")
        val reply = wire.request(if (body == null) "GET" else "POST", "$endpoint/$path?$query", requestHeaders, body)
        if (reply.status != 200 && reply.status !in expectedErrors) throw HttpFailure(reply.status, reply.retryAfterMillis)
        val ocs = StrictJson.parse(reply.body, maxResponseBytes).ocsObject("ocs")
        val meta = ocs.ocsObject("meta")
        val expectedStatus = if (reply.status == 200) "ok" else "failure"
        if (meta.text("status") != expectedStatus) StrictJson.bad()
        if (reply.status != 200 && meta.number("statuscode") != reply.status.toLong()) StrictJson.bad()
        return reply.status to ocs.ocsObject("data")
    }
}

internal fun JsonObject.ocsArray(key: String): JsonArray =
    get(key)?.takeIf { it.isJsonArray }?.asJsonArray ?: StrictJson.bad()

internal fun JsonObject.ocsObject(key: String): JsonObject =
    get(key)?.takeIf { it.isJsonObject }?.asJsonObject ?: StrictJson.bad()
