package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.util.Base64

internal class NextcloudOcsApi(secret: LoginSecret, app: String, private val wire: Wire) {
    private val endpoint = Addresses.base(secret.base) + "/ocs/v2.php/apps/$app/api/v1"
    private val headers = mapOf(
        "Authorization" to "Basic " + Base64.getEncoder()
            .encodeToString("${secret.login}:${secret.password}".toByteArray(Charsets.UTF_8)),
        "OCS-APIRequest" to "true",
        "Accept" to "application/json"
    )

    fun call(path: String, body: String? = null): JsonObject {
        val requestHeaders = if (body == null) headers else headers + ("Content-Type" to "application/json")
        val reply = wire.request(if (body == null) "GET" else "POST", "$endpoint/$path?format=json", requestHeaders, body)
        if (reply.status != 200) throw HttpFailure(reply.status, reply.retryAfterMillis)
        val ocs = StrictJson.parse(reply.body, 131_072).ocsObject("ocs")
        if (StrictJson.text(ocs.ocsObject("meta"), "status") != "ok") StrictJson.bad()
        return ocs.ocsObject("data")
    }
}

internal fun JsonObject.ocsArray(key: String): JsonArray =
    get(key)?.takeIf { it.isJsonArray }?.asJsonArray ?: StrictJson.bad()

internal fun JsonObject.ocsObject(key: String): JsonObject =
    get(key)?.takeIf { it.isJsonObject }?.asJsonObject ?: StrictJson.bad()
