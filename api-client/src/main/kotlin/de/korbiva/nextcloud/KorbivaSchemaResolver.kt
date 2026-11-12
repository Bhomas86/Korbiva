package de.korbiva.nextcloud

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

data class BoundColumn(val field: FieldSpec, val id: Int)

class BoundTable(
    val title: String,
    val tableId: Int,
    val columns: Map<String, BoundColumn>
) {
    fun columnId(technicalName: String): Int =
        columns[technicalName]?.id
            ?: throw NextcloudProtocolException("Spalte nicht gebunden: " + technicalName)

    internal val columnsById: Map<Int, BoundColumn> = columns.values.associateBy { it.id }
}

enum class SchemaSeverity { ERROR, WARNING }

data class SchemaIssue(
    val table: String,
    val field: String?,
    val severity: SchemaSeverity,
    val reason: String
)

/** Schema-compatible does NOT mean the user has confirmed the intended shared dataset. */
data class KorbivaSchemaReport(
    val boundTables: Map<String, BoundTable>,
    val issues: List<SchemaIssue>
) {
    val schemaCompatible: Boolean get() =
        issues.none { it.severity == SchemaSeverity.ERROR } &&
            boundTables.size == KorbivaSchemaContract.tables.size

    /** Do not implicitly select a dataset for a write or assume both accounts see the same IDs. */
    fun requireCompatibleForReading(): Map<String, BoundTable> {
        if (!schemaCompatible) {
            throw NextcloudProtocolException("Korbiva-Tabellenschema ist nicht vollständig kompatibel")
        }
        return boundTables
    }
}

/**
 * Maps model technical names to actual Nextcloud Tables column IDs.
 *
 * Table title and exact technicalName are used for DISCOVERY only. The Android onboarding
 * screen must separately confirm ownership/which shared dataset is intended.
 */
object KorbivaSchemaResolver {

    fun inspect(api: NextcloudTables): KorbivaSchemaReport =
        inspect(api.listTables()) { tableId -> api.columns(tableId) }

    /** Deterministic pure core for mocked API responses and local validation. */
    fun inspect(
        tables: List<NextcloudTables.Table>,
        loadColumns: (tableId: Int) -> List<JsonObject>
    ): KorbivaSchemaReport {
        val found = KorbivaTableDiscovery.inspect(tables)
        val issues = mutableListOf<SchemaIssue>()
        for (name in found.missing) {
            issues += SchemaIssue(name, null, SchemaSeverity.ERROR, "Tabelle fehlt")
        }
        for ((name, ids) in found.ambiguous) {
            issues += SchemaIssue(name, null, SchemaSeverity.ERROR,
                "Mehrere Tabellen mit diesem Namen (" + ids.size + ")")
        }

        val result = mutableMapOf<String, BoundTable>()
        for (spec in KorbivaSchemaContract.tables) {
            val id = found.unique[spec.title] ?: continue
            val columns = loadColumns(id)
            val mapped = bindTable(spec, id, columns, issues)
            if (mapped != null) result[spec.title] = mapped
        }
        return KorbivaSchemaReport(result, issues)
    }

    /** Returns null if a required column is missing or a column has incompatible type/metadata. */
    internal fun bindTable(
        spec: TableSpec,
        tableId: Int,
        columns: List<JsonObject>,
        issues: MutableList<SchemaIssue>
    ): BoundTable? {
        val beforeErrors = issues.count { it.severity == SchemaSeverity.ERROR }
        val byName = mutableMapOf<String, MutableList<Pair<Int, JsonObject>>>()
        val usedIds = mutableSetOf<Int>()

        for (raw in columns) {
            val id = (raw["id"] as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
            if (id == null || id <= 0) {
                issues += SchemaIssue(spec.title, null, SchemaSeverity.ERROR,
                    "Spalte ohne gültige numerische ID")
                continue
            }
            if (!usedIds.add(id)) {
                issues += SchemaIssue(spec.title, null, SchemaSeverity.ERROR,
                    "Spalten-ID mehrfach vergeben: " + id)
            }
            val owner = (raw["tableId"] as? JsonPrimitive)?.contentOrNull?.toIntOrNull()
            if (owner != tableId) {
                issues += SchemaIssue(spec.title, null, SchemaSeverity.ERROR,
                    "Spalte " + id + " gehört nicht zur erwarteten Tabellen-ID")
                continue
            }
            val name = (raw["technicalName"] as? JsonPrimitive)?.contentOrNull
            if (name.isNullOrBlank()) continue // Titles are not a safe fallback.
            byName.getOrPut(name) { mutableListOf() }.add(id to raw)
        }

        val bindings = mutableMapOf<String, BoundColumn>()
        for (field in spec.fields) {
            val candidates = byName[field.technicalName].orEmpty()
            if (candidates.isEmpty()) {
                issues += SchemaIssue(spec.title, field.technicalName,
                    if (field.required) SchemaSeverity.ERROR else SchemaSeverity.WARNING,
                    if (field.required) "Erforderliche Spalte fehlt" else "Optionale Spalte fehlt")
                continue
            }
            if (candidates.size != 1) {
                issues += SchemaIssue(spec.title, field.technicalName,
                    SchemaSeverity.ERROR, "technicalName ist mehrdeutig")
                continue
            }

            val (id, raw) = candidates.single()
            val type = (raw["type"] as? JsonPrimitive)?.contentOrNull
            val subtype = (raw["subtype"] as? JsonPrimitive)?.contentOrNull
            val expected = field.kind
            val subtypeOk = when (expected) {
                FieldKind.CHECKBOX -> subtype == "check"
                FieldKind.DATETIME -> subtype != "date" && subtype != "time"
                FieldKind.TEXT -> subtype != "link" // Do not misread a URL column as stable UUID/text.
                FieldKind.NUMBER -> true
            }
            if (type != expected.apiType || !subtypeOk) {
                issues += SchemaIssue(spec.title, field.technicalName,
                    SchemaSeverity.ERROR,
                    "Falscher Datentyp: " + (type ?: "?") +
                        "/" + (subtype ?: "") + ", erwartet " +
                        expected.apiType + "/" + (expected.apiSubtype ?: ""))
                continue
            }
            bindings[field.technicalName] = BoundColumn(field, id)
        }

        if (issues.count { it.severity == SchemaSeverity.ERROR } != beforeErrors) return null
        return BoundTable(spec.title, tableId, bindings.toMap())
    }
}
