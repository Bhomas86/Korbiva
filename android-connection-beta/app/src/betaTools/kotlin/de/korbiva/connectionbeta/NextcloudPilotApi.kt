package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.util.Base64
import java.util.UUID

internal data class PilotItem(val id: Int, val name: String, val checked: Boolean, val revision: Long)
internal data class PilotSnapshot(val version: Long, val items: List<PilotItem>)
internal data class PilotOperation(val id: String, val item: Int, val revision: Long, val checked: Boolean) {
    companion object {
        fun toggle(item: PilotItem) = PilotOperation(
            UUID.randomUUID().toString().replace("-", ""), item.id, item.revision, !item.checked
        )
    }
}
internal data class PilotReceipt(val id: String, val status: String)
internal data class PilotBatch(val body: String, val operations: List<PilotOperation>) {
    companion object {
        fun of(operations: List<PilotOperation>): PilotBatch {
            val body = JsonObject().apply {
                add("operations", JsonArray().apply {
                    operations.forEach { operation ->
                        add(JsonObject().apply {
                            addProperty("id", operation.id)
                            addProperty("item", operation.item)
                            addProperty("expected_revision", operation.revision)
                            addProperty("checked", operation.checked)
                        })
                    }
                })
            }
            return parse(body.toString())
        }

        fun parse(body: String): PilotBatch {
            val root = StrictJson.parse(body, 16_384)
            if (root.keySet() != setOf("operations")) StrictJson.bad()
            val operations = root.array("operations").map { value ->
                if (!value.isJsonObject) StrictJson.bad()
                val operation = value.asJsonObject
                if (operation.keySet() != setOf("id", "item", "expected_revision", "checked")) StrictJson.bad()
                val id = StrictJson.text(operation, "id")
                val item = StrictJson.integer(operation, "item")
                val revision = StrictJson.integer(operation, "expected_revision")
                if (!id.matches(Regex("[0-9a-f]{32}")) || item !in 1..8 || revision > 512) StrictJson.bad()
                PilotOperation(id, item.toInt(), revision, operation.flag("checked"))
            }
            if (operations.size !in 1..8 || operations.map { it.id }.toSet().size != operations.size ||
                operations.map { it.item }.toSet().size != operations.size) StrictJson.bad()
            return PilotBatch(body, operations)
        }
    }
}

internal class NextcloudPilotApi(secret: LoginSecret, private val wire: Wire) {
    private val endpoint = Addresses.base(secret.base) + "/ocs/v2.php/apps/korbiva_pilot/api/v1"
    private val headers = mapOf(
        "Authorization" to "Basic " + Base64.getEncoder().encodeToString("${secret.login}:${secret.password}".toByteArray()),
        "OCS-APIRequest" to "true",
        "Accept" to "application/json"
    )

    fun version(): Long = StrictJson.integer(call("version"), "version")

    fun snapshot(): PilotSnapshot {
        val data = call("list")
        val version = StrictJson.integer(data, "version")
        val values = data.array("items")
        if (values.size() != 8) StrictJson.bad()
        val items = values.map { value ->
            if (!value.isJsonObject) StrictJson.bad()
            val item = value.asJsonObject
            val id = StrictJson.integer(item, "id")
            val name = StrictJson.text(item, "name")
            val revision = StrictJson.integer(item, "revision")
            if (id !in 1..8 || name.length !in 1..80 || name.any(Char::isISOControl) || revision > version) StrictJson.bad()
            PilotItem(id.toInt(), name, item.flag("checked"), revision)
        }
        if (items.map { it.id }.toSet().size != 8) StrictJson.bad()
        return PilotSnapshot(version, items)
    }

    fun send(batch: PilotBatch): List<PilotReceipt> {
        val data = call("checks", batch.body)
        val version = StrictJson.integer(data, "version")
        val results = data.array("results")
        if (results.size() != batch.operations.size) StrictJson.bad()
        return results.mapIndexed { index, value ->
            if (!value.isJsonObject) StrictJson.bad()
            val entry = value.asJsonObject
            val id = StrictJson.text(entry, "id")
            val status = StrictJson.text(entry, "status")
            val operation = batch.operations[index]
            if (id != operation.id || status !in setOf("confirmed", "revision_conflict", "operation_id_conflict")) StrictJson.bad()
            if (status != "operation_id_conflict") {
                val item = entry.child("item")
                val revision = StrictJson.integer(item, "revision")
                if (StrictJson.integer(item, "id") != operation.item.toLong() || revision > version) StrictJson.bad()
                val checked = item.flag("checked")
                if (status == "confirmed" && (checked != operation.checked || revision !in operation.revision..operation.revision + 1)) {
                    StrictJson.bad()
                }
            }
            PilotReceipt(id, status)
        }
    }

    private fun call(path: String, body: String? = null): JsonObject {
        val requestHeaders = if (body == null) headers else headers + ("Content-Type" to "application/json")
        val reply = wire.request(if (body == null) "GET" else "POST", "$endpoint/$path?format=json", requestHeaders, body)
        if (reply.status != 200) throw HttpFailure(reply.status, reply.retryAfterMillis)
        val ocs = StrictJson.parse(reply.body, 131_072).child("ocs")
        if (StrictJson.text(ocs.child("meta"), "status") != "ok") StrictJson.bad()
        return ocs.child("data")
    }
}

private fun JsonObject.flag(key: String): Boolean {
    val value = get(key) ?: StrictJson.bad()
    if (!value.isJsonPrimitive || !value.asJsonPrimitive.isBoolean) StrictJson.bad()
    return value.asBoolean
}

private fun JsonObject.array(key: String): JsonArray =
    get(key)?.takeIf { it.isJsonArray }?.asJsonArray ?: StrictJson.bad()

private fun JsonObject.child(key: String): JsonObject =
    get(key)?.takeIf { it.isJsonObject }?.asJsonObject ?: StrictJson.bad()
