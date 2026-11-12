package de.korbiva.nextcloud

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

internal val apiJson = Json { ignoreUnknownKeys = true }

internal fun parseJson(response: WireResponse): JsonElement {
    if (response.status !in 200..299) {
        val reason = when (response.status) {
            401 -> "Anmeldung ungültig"
            403 -> "Keine Berechtigung"
            404 -> "Endpunkt oder Objekt nicht gefunden"
            in 300..399 -> "Unerwartete Weiterleitung"
            else -> "Anfrage fehlgeschlagen"
        }
        throw NextcloudHttpException(response.status, reason)
    }
    return try {
        apiJson.parseToJsonElement(response.body)
    } catch (_: Exception) {
        throw NextcloudProtocolException("Ungültiges JSON der Nextcloud-API")
    }
}

internal fun JsonElement.asObject(): JsonObject =
    this as? JsonObject ?: throw NextcloudProtocolException("JSON-Objekt erwartet")

internal fun JsonObject.requiredString(key: String): String {
    val value = (get(key) as? JsonPrimitive)?.contentOrNull
    if (value.isNullOrBlank()) throw NextcloudProtocolException("Pflichtfeld fehlt: " + key)
    return value
}

/** API v1 normally returns raw JSON; some OCS endpoints wrap it in ocs.data. */
internal fun unwrapOcs(element: JsonElement): JsonElement {
    val wrapper = element as? JsonObject ?: return element
    val ocs = wrapper["ocs"] as? JsonObject ?: return element
    val meta = ocs["meta"] as? JsonObject
    val code = (meta?.get("statuscode") as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
    if (code != null && code !in 100..299) throw NextcloudProtocolException("OCS meldet Fehler")
    return ocs["data"] ?: throw NextcloudProtocolException("OCS-Daten fehlen")
}

internal fun expectArray(element: JsonElement, key: String): JsonArray {
    val root = unwrapOcs(element)
    if (root is JsonArray) return root
    val obj = root as? JsonObject ?: throw NextcloudProtocolException("Listenantwort erwartet")
    return (obj[key] as? JsonArray) ?: (obj["data"] as? JsonArray)
        ?: throw NextcloudProtocolException("Feld " + key + " fehlt")
}
