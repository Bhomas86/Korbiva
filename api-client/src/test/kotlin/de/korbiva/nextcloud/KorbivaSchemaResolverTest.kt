package de.korbiva.nextcloud

import java.math.BigDecimal
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertNull
import kotlin.test.assertTrue
import kotlin.test.assertFailsWith
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

class KorbivaSchemaResolverTest {
    private fun column(
        tableId: Int, id: Int, name: String, kind: FieldKind,
        typeOverride: String? = null, subtypeOverride: String? = null
    ): JsonObject = buildJsonObject {
        put("id", id)
        put("tableId", tableId)
        put("title", "Nicht technischer Anzeigename: " + id)
        put("technicalName", name)
        put("type", typeOverride ?: kind.apiType)
        put("subtype", subtypeOverride ?: kind.apiSubtype.orEmpty())
    }

    private fun fullColumns(tableId: Int, spec: TableSpec, startId: Int): List<JsonObject> =
        spec.fields.mapIndexed { index, field ->
            column(tableId, startId + index, field.technicalName, field.kind)
        }

    @Test
    fun mapsAllTenTablesWithoutHardcodedServerIds() {
        val tableList = KorbivaSchemaContract.tables.mapIndexed { index, spec ->
            NextcloudTables.Table(800 + index * 7, spec.title)
        }
        val specById = tableList.associate { it.id to KorbivaSchemaContract.byTitle(it.title)!! }
        val report = KorbivaSchemaResolver.inspect(tableList) { id ->
            fullColumns(id, specById.getValue(id), 1000 + id)
        }

        assertTrue(report.schemaCompatible, report.issues.toString())
        assertEquals(10, report.boundTables.size)
        val entries = report.requireCompatibleForReading().getValue("Einkaufsposten")
        assertEquals(800 + 4 * 7, entries.tableId)
        assertEquals(1000 + entries.tableId, entries.columnId("entry_uuid"))
        assertEquals(1000 + entries.tableId + 4, entries.columnId("quantity"))
        assertEquals(10, KorbivaSchemaContract.tables.size)
        assertEquals(listOf("lock_a", "lock_b"),
            KorbivaSchemaContract.optionalControlTable.fields.map { it.technicalName })
    }

    @Test
    fun missingOptionalFieldIsReportedButNotBlocking() {
        val spec = KorbivaSchemaContract.byTitle("Geschäfte")!!
        val tableId = 3
        val issues = mutableListOf<SchemaIssue>()
        val columns = fullColumns(tableId, spec, 50)
            .filterNot { (it["technicalName"] as JsonPrimitive).content == "website_url" }
        val bound = KorbivaSchemaResolver.bindTable(spec, tableId, columns, issues)
        assertTrue(bound != null)
        assertTrue(issues.any {
            it.field == "website_url" && it.severity == SchemaSeverity.WARNING
        })
        assertTrue(issues.none { it.severity == SchemaSeverity.ERROR })
    }

    @Test
    fun missingRequiredFieldFailsClosed() {
        val spec = KorbivaSchemaContract.byTitle("Artikel")!!
        val issues = mutableListOf<SchemaIssue>()
        val columns = fullColumns(10, spec, 100)
            .filterNot { (it["technicalName"] as JsonPrimitive).content == "product_uuid" }
        assertNull(KorbivaSchemaResolver.bindTable(spec, 10, columns, issues))
        assertTrue(issues.any {
            it.field == "product_uuid" && it.severity == SchemaSeverity.ERROR
        })
    }

    @Test
    fun doesNotGuessTechnicalNameFromTranslatedTitle() {
        val spec = TableSpec("Artikel", listOf(FieldSpec("product_uuid", FieldKind.TEXT)))
        val issues = mutableListOf<SchemaIssue>()
        val misleading = buildJsonObject {
            put("id", 21)
            put("tableId", 10)
            put("title", "product_uuid") // Title alone must not match.
            put("technicalName", "abc123")
            put("type", "text")
            put("subtype", "line")
        }
        assertNull(KorbivaSchemaResolver.bindTable(spec, 10, listOf(misleading), issues))
        assertTrue(issues.any { it.field == "product_uuid" })
    }

    @Test
    fun mismatchedTypeAndCheckboxSubtypeFailClosed() {
        val spec = KorbivaSchemaContract.byTitle("Artikel")!!
        val issues = mutableListOf<SchemaIssue>()
        val columns = fullColumns(10, spec, 100).map { c ->
            if ((c["technicalName"] as JsonPrimitive).content == "active") {
                column(10, 104, "active", FieldKind.CHECKBOX, subtypeOverride = "selection")
            } else c
        }
        assertNull(KorbivaSchemaResolver.bindTable(spec, 10, columns, issues))
        assertTrue(issues.any { it.field == "active" && it.reason.contains("Falscher Datentyp") })
    }

    @Test
    fun ambiguousNameWrongTableAndDuplicateIdAreErrors() {
        val spec = TableSpec("Artikel", listOf(FieldSpec("product_uuid", FieldKind.TEXT)))
        val source = column(2, 17, "product_uuid", FieldKind.TEXT)
        val wrongTable = column(3, 19, "product_uuid", FieldKind.TEXT)
        val issues1 = mutableListOf<SchemaIssue>()
        assertNull(KorbivaSchemaResolver.bindTable(spec, 2,
            listOf(source, wrongTable), issues1))
        assertTrue(issues1.any { it.reason.contains("gehört nicht") })

        val issues2 = mutableListOf<SchemaIssue>()
        assertNull(KorbivaSchemaResolver.bindTable(spec, 2,
            listOf(source, column(2, 18, "product_uuid", FieldKind.TEXT)), issues2))
        assertTrue(issues2.any { it.reason.contains("mehrdeutig") })

        val issues3 = mutableListOf<SchemaIssue>()
        assertNull(KorbivaSchemaResolver.bindTable(spec, 2,
            listOf(source, column(2, 17, "something_else", FieldKind.TEXT)), issues3))
        assertTrue(issues3.any { it.reason.contains("mehrfach vergeben") })
    }

    @Test
    fun duplicateTablesAreRejectedWithoutLoadingTheirColumns() {
        val requested = mutableListOf<Int>()
        val report = KorbivaSchemaResolver.inspect(
            listOf(
                NextcloudTables.Table(5, "Artikel"),
                NextcloudTables.Table(6, "Artikel")
            )
        ) { id -> requested += id; emptyList() }
        assertFalse(report.schemaCompatible)
        assertTrue(report.issues.any {
            it.table == "Artikel" && it.reason.contains("Mehrere Tabellen")
        })
        assertTrue(requested.isEmpty())
    }

    @Test
    fun mapsRowByNumericColumnIdPreservingNullQuantities() {
        val spec = TableSpec("Einkaufsposten", listOf(
            FieldSpec("product_uuid", FieldKind.TEXT),
            FieldSpec("quantity", FieldKind.NUMBER),
            FieldSpec("active", FieldKind.CHECKBOX)
        ))
        val errors = mutableListOf<SchemaIssue>()
        val bound = KorbivaSchemaResolver.bindTable(spec, 90, fullColumns(90, spec, 500), errors)!!
        val row = buildJsonObject {
            put("id", 888)
            put("tableId", 90)
            put("data", buildJsonArray {
                add(buildJsonObject { put("columnId", 500); put("value", "milk-uuid") })
                add(buildJsonObject { put("columnId", 501); put("value", JsonNull) })
                add(buildJsonObject { put("columnId", 502); put("value", JsonPrimitive(true)) })
                add(buildJsonObject { put("columnId", 999); put("value", "extra") })
            })
        }
        val result = KorbivaRowDecoder.decode(bound, row)
        assertEquals("milk-uuid", result.text("product_uuid"))
        assertTrue(result.hasValue("quantity"))
        assertEquals(JsonNull, result.raw("quantity"))
        assertNull(result.decimal("quantity"))  // No default quantity=1.
        assertEquals(true, result.checkbox("active"))
        assertEquals(888, result.rowId)
    }

    @Test
    fun decimalPrecisionAndMissingValueArePreserved() {
        val spec = TableSpec("T", listOf(FieldSpec("quantity", FieldKind.NUMBER)))
        val issues = mutableListOf<SchemaIssue>()
        val bound = KorbivaSchemaResolver.bindTable(spec, 44, fullColumns(44, spec, 100), issues)!!
        val row = buildJsonObject {
            put("id", 123)
            put("tableId", 44)
            put("data", buildJsonArray {
                add(buildJsonObject { put("columnId", 100); put("value", JsonPrimitive("2.50")) })
            })
        }
        val decoded = KorbivaRowDecoder.decode(bound, row)
        assertEquals(BigDecimal("2.50"), decoded.decimal("quantity"))
        val emptyRow = buildJsonObject {
            put("id", 124)
            put("tableId", 44)
            put("data", buildJsonArray { })
        }
        val missing = KorbivaRowDecoder.decode(bound, emptyRow)
        assertFalse(missing.hasValue("quantity"))
        assertNull(missing.decimal("quantity"))
    }

    @Test
    fun wrongRowTableAndDuplicateCellFailClosed() {
        val spec = TableSpec("T", listOf(FieldSpec("quantity", FieldKind.NUMBER)))
        val issues = mutableListOf<SchemaIssue>()
        val bound = KorbivaSchemaResolver.bindTable(spec, 44, fullColumns(44, spec, 100), issues)!!
        val wrong = buildJsonObject {
            put("id", 4)
            put("tableId", 45)
            put("data", buildJsonArray { })
        }
        assertFailsWith<NextcloudProtocolException> {
            KorbivaRowDecoder.decode(bound, wrong)
        }
        val duplicate = buildJsonObject {
            put("id", 4)
            put("tableId", 44)
            put("data", buildJsonArray {
                repeat(2) { add(buildJsonObject {
                    put("columnId", 100)
                    put("value", "3")
                }) }
            })
        }
        assertFailsWith<NextcloudProtocolException> {
            KorbivaRowDecoder.decode(bound, duplicate)
        }
    }
}
