package de.korbiva.nextcloud

import java.math.BigDecimal
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * Read-only logical row. Values are bound via server columnId, NOT column display titles.
 * A missing value is null; an explicit JSON null is preserved as JsonNull.
 */
class KorbivaMappedRow internal constructor(
    val rowId: Int,
    val table: BoundTable,
    private val values: Map<String, JsonElement>
) {
    fun raw(technicalName: String): JsonElement? {
        require(table.columns.containsKey(technicalName)) {
            "Spalte ist im aktiven Schema nicht gebunden: " + technicalName
        }
        return values[technicalName]
    }

    fun hasValue(technicalName: String): Boolean {
        require(table.columns.containsKey(technicalName))
        return values.containsKey(technicalName)
    }

    fun text(technicalName: String): String? {
        require(table.columns[technicalName]?.field?.kind == FieldKind.TEXT)
        val value = raw(technicalName)
        if (value == null || value == JsonNull) return null
        val primitive = value as? JsonPrimitive
            ?: throw NextcloudProtocolException("Ungültiger Textwert für " + technicalName)
        return primitive.contentOrNull
    }

    /**
     * Uses decimal arithmetic, not floating point. No implicit 1 and no conversion of
     * a missing/null amount into zero.
     */
    fun decimal(technicalName: String): BigDecimal? {
        require(table.columns[technicalName]?.field?.kind == FieldKind.NUMBER)
        val value = raw(technicalName)
        if (value == null || value == JsonNull) return null
        val primitive = value as? JsonPrimitive
            ?: throw NextcloudProtocolException("Ungültiger Zahlenwert für " + technicalName)
        return try {
            primitive.contentOrNull?.let { BigDecimal(it) }
        } catch (_: NumberFormatException) {
            throw NextcloudProtocolException("Ungültiger Zahlenwert für " + technicalName)
        }
    }

    fun checkbox(technicalName: String): Boolean? {
        require(table.columns[technicalName]?.field?.kind == FieldKind.CHECKBOX)
        val value = raw(technicalName)
        if (value == null || value == JsonNull) return null
        return when ((value as? JsonPrimitive)?.contentOrNull?.lowercase()) {
            "true", "1", "yes" -> true
            "false", "0", "no" -> false
            else -> throw NextcloudProtocolException("Ungültiger Checkboxwert für " + technicalName)
        }
    }
}

object KorbivaRowDecoder {
    fun decode(table: BoundTable, row: JsonObject): KorbivaMappedRow {
        val rowId = (row["id"] as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
            ?: throw NextcloudProtocolException("Ungültige Tabellenzeilen-ID")
        val tableId = (row["tableId"] as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
            ?: throw NextcloudProtocolException("Tabellen-ID in Zeile fehlt")
        if (rowId <= 0 || tableId != table.tableId) {
            throw NextcloudProtocolException("Zeile gehört nicht zur erwarteten Tabelle")
        }
        val cells = row["data"] as? JsonArray
            ?: throw NextcloudProtocolException("Tables-Zelleinträge fehlen")
        val seen = mutableSetOf<Int>()
        val mapped = mutableMapOf<String, JsonElement>()
        for (entry in cells) {
            val item = entry as? JsonObject
                ?: throw NextcloudProtocolException("Ungültige Tabellenzelle")
            val id = (item["columnId"] as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
                ?: throw NextcloudProtocolException("Ungültige Spalten-ID der Tabellenzelle")
            if (!seen.add(id)) {
                throw NextcloudProtocolException("Spalten-ID einer Tabellenzeile mehrfach vorhanden")
            }
            val value = item["value"] ?: throw NextcloudProtocolException("Zellenwert fehlt")
            val name = table.columnsById[id]?.field?.technicalName ?: continue
            mapped[name] = value
        }
        return KorbivaMappedRow(rowId, table, mapped.toMap())
    }
}
