package de.korbiva.nextcloud

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/** Only read operations. No raw write API is deliberately exposed until lock and recovery tests pass. */
class NextcloudTables(
    private val credentials: NextcloudCredentials,
    private val transport: HttpTransport
) {
    private var prefix = "apps/tables/api/1"
    private var prefixResolved = false

    data class Table(val id: Int, val title: String)

    private fun read(path: String, headers: Map<String, String> = emptyMap()): WireResponse {
        return transport.execute(
            WireRequest(
                method = "GET",
                url = credentials.endpoint.url(path),
                headers = mapOf(
                    "Accept" to "application/json",
                    "OCS-APIRequest" to "true",
                    "Authorization" to credentials.authorizationHeader(),
                    "User-Agent" to "Korbiva Android"
                ) + headers
            )
        )
    }

    /** Probe pretty URL first. Fall back to index.php only on 404, never on auth errors. */
    @Synchronized
    fun listTables(): List<Table> {
        var response = read(prefix + "/tables")
        if (response.status == 404 && !prefixResolved) {
            val alt = "index.php/" + prefix
            val altResponse = read(alt + "/tables")
            if (altResponse.status != 404) {
                prefix = alt
                response = altResponse
            }
        }
        val entries = expectArray(parseJson(response), "tables")
        prefixResolved = true
        return entries.map { e ->
            val obj = e.asObject()
            val id = (obj["id"] as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
                ?: throw NextcloudProtocolException("Tabellen-ID fehlt")
            require(id > 0) { "Ungültige Tabellen-ID" }
            Table(id, obj.requiredString("title"))
        }
    }

    private fun route(path: String): String {
        if (!prefixResolved) listTables()
        return prefix + "/" + path
    }

    fun table(tableId: Int): JsonObject {
        require(tableId > 0)
        return unwrapOcs(parseJson(read(route("tables/" + tableId)))).asObject()
    }

    fun schema(tableId: Int): JsonElement {
        require(tableId > 0)
        return unwrapOcs(parseJson(read(route("tables/" + tableId + "/scheme"))))
    }

    fun columns(tableId: Int): List<JsonObject> {
        require(tableId > 0)
        return expectArray(parseJson(read(route("tables/" + tableId + "/columns"))), "columns")
            .map { it.asObject() }
    }

    /** Verify dynamic table and column IDs before domain-level reads. Does not select a dataset automatically. */
    fun inspectKorbivaSchema(): KorbivaSchemaReport = KorbivaSchemaResolver.inspect(this)

    /** Read actual row values using a previously validated Tables column binding. */
    fun mappedRows(table: BoundTable, limit: Int = 50, offset: Int = 0): List<KorbivaMappedRow> =
        rows(table.tableId, limit, offset).map { KorbivaRowDecoder.decode(table, it) }

    /** Always bounded: the history is not polled as a whole every 3–5 seconds. */
    fun rows(tableId: Int, limit: Int = 50, offset: Int = 0): List<JsonObject> {
        require(tableId > 0 && limit in 1..200 && offset >= 0)
        return expectArray(
            parseJson(read(route("tables/" + tableId + "/rows?limit=" + limit + "&offset=" + offset))),
            "rows"
        ).map { it.asObject() }
    }

    fun row(rowId: Int): JsonObject {
        require(rowId > 0)
        return unwrapOcs(parseJson(read(route("rows/" + rowId)))).asObject()
    }

    /** May require MANAGE permission; 403 here does not mean row READ is denied. */
    fun shares(tableId: Int): List<JsonObject> {
        require(tableId > 0)
        return expectArray(parseJson(read(route("tables/" + tableId + "/shares"))), "shares")
            .map { it.asObject() }
    }

    fun capabilities(): JsonObject {
        return unwrapOcs(parseJson(read("ocs/v2.php/cloud/capabilities?format=json"))).asObject()
    }

    fun currentUser(): JsonObject {
        return unwrapOcs(parseJson(read("ocs/v2.php/cloud/user?format=json"))).asObject()
    }
}
