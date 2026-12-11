package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.util.UUID

internal data class NativeListItem(val id: String, val name: String)
internal data class NativeList(val dataset: String, val version: Long, val items: List<NativeListItem>)
internal data class NativeListReceipt(val status: String, val version: Long?)

internal class NextcloudListApi(secret: LoginSecret, wire: Wire) {
    private val api = NextcloudOcsApi(secret, "korbiva", wire, maxResponseBytes = 1_048_576)

    fun read(): NativeList {
        val data = api.call("list")
        val dataset = data.text("dataset").also { if (!it.matches(datasetPattern)) StrictJson.bad() }
        val version = data.number("version")
        val rows = data.ocsArray("items")
        if (rows.size() > 500) StrictJson.bad()
        val items = rows.map {
            if (!it.isJsonObject) StrictJson.bad()
            val item = it.asJsonObject
            val id = item.text("id")
            val name = item.text("name")
            if (!id.matches(idPattern) || !validName(name)) StrictJson.bad()
            NativeListItem(id, name)
        }
        if (items.map { it.id }.toSet().size != items.size) StrictJson.bad()
        return NativeList(dataset, version, items)
    }

    fun add(body: String): NativeListReceipt {
        val id = StrictJson.parse(body, 2048).text("id")
        if (!id.matches(idPattern)) StrictJson.bad()
        val (http, data) = api.exchange("list/items", body, setOf(409))
        if (data.text("id") != id) StrictJson.bad()
        val status = data.text("status")
        return when {
            http == 200 && status == "confirmed" -> NativeListReceipt(status, data.number("version"))
            http == 409 && status in setOf("dataset_changed", "operation_conflict", "list_full") -> NativeListReceipt(status, null)
            else -> StrictJson.bad()
        }
    }

    companion object {
        private val datasetPattern = Regex("[0-9a-f]{64}")
        private val idPattern = Regex("[0-9a-f]{32}")

        fun validName(name: String): Boolean =
            name.isNotBlank() && name == name.trim() && name.codePointCount(0, name.length) <= 120 && name.none(Char::isISOControl)

        fun addition(dataset: String, name: String): String {
            require(dataset.matches(datasetPattern) && validName(name))
            return JsonObject().apply {
                addProperty("dataset", dataset)
                addProperty("id", UUID.randomUUID().toString().replace("-", ""))
                addProperty("name", name)
            }.toString()
        }
    }
}
