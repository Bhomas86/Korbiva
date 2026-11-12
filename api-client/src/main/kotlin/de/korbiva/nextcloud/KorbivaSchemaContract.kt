package de.korbiva.nextcloud

/**
 * Version 1 of Korbiva's PROPOSED Tables layout. This describes the domain contract, not
 * already-installed server columns. The actual IDs can only be discovered after login.
 *
 * Required means the COLUMN must exist. A cell may still contain JSON null; in particular
 * quantity and quantity_purchased must never be silently replaced with 1.
 */
enum class FieldKind(val apiType: String, val apiSubtype: String? = null) {
    TEXT("text"),
    NUMBER("number"),
    DATETIME("datetime"),
    CHECKBOX("selection", "check")
}

data class FieldSpec(
    val technicalName: String,
    val kind: FieldKind,
    val required: Boolean = true
)

data class TableSpec(
    val title: String,
    val fields: List<FieldSpec>
) {
    init {
        require(title.isNotBlank())
        require(fields.map { it.technicalName }.distinct().size == fields.size) {
            "Doppelte Feldnamen im Korbiva-Vertrag: " + title
        }
    }
}

object KorbivaSchemaContract {
    const val VERSION: Int = 1

    private fun txt(name: String, required: Boolean = true) =
        FieldSpec(name, FieldKind.TEXT, required)
    private fun num(name: String, required: Boolean = true) =
        FieldSpec(name, FieldKind.NUMBER, required)
    private fun date(name: String, required: Boolean = true) =
        FieldSpec(name, FieldKind.DATETIME, required)
    private fun flag(name: String, required: Boolean = true) =
        FieldSpec(name, FieldKind.CHECKBOX, required)

    val tables: List<TableSpec> = listOf(
        TableSpec("Geschäfte", listOf(
            txt("store_uuid"), txt("name"), txt("name_normalized"), flag("active"),
            txt("website_url", false), txt("logo_file_path", false),
            txt("logo_revision", false), txt("logo_source_url", false),
            date("logo_updated_at", false), date("created_at", false)
        )),
        TableSpec("Artikel", listOf(
            txt("product_uuid"), txt("name"), txt("name_normalized"),
            txt("aliases", false), flag("active"),
            date("created_at", false), date("updated_at", false)
        )),
        TableSpec("Einheiten", listOf(
            txt("unit_uuid"), txt("name"), txt("symbol"), txt("dimension"),
            num("base_factor", false), flag("active")
        )),
        TableSpec("Artikel-Einheiten", listOf(
            txt("product_unit_uuid"), txt("product_uuid"), txt("unit_uuid"),
            flag("is_default"), date("last_used_at", false)
        )),
        TableSpec("Einkaufsposten", listOf(
            txt("entry_uuid"), txt("product_uuid"), txt("list_type"),
            txt("store_uuid", false), num("quantity"), txt("unit_uuid"),
            txt("status"), txt("current_trip_uuid", false), num("revision"),
            date("created_at", false), date("updated_at", false),
            txt("created_by", false), txt("updated_by", false),
            txt("last_operation_uuid")
        )),
        TableSpec("Einkäufe", listOf(
            txt("trip_uuid"), txt("store_uuid"), txt("state"),
            date("started_at"), date("finished_at", false),
            date("restored_at", false), txt("finished_by", false),
            txt("operation_uuid")
        )),
        TableSpec("Einkaufspositionen", listOf(
            txt("trip_item_uuid"), txt("trip_uuid"), txt("purchase_group_uuid"),
            txt("source_entry_uuid"), txt("product_uuid"),
            txt("product_name_snapshot"), txt("source_list_type"),
            txt("source_store_uuid", false), num("quantity_purchased"),
            txt("unit_uuid"), num("check_order"), date("checked_at"),
            txt("state"), txt("last_operation_uuid")
        )),
        TableSpec("Ereignisse", listOf(
            txt("event_uuid"), txt("event_type"),
            txt("product_uuid", false), txt("store_context_uuid", false),
            txt("list_type", false), txt("trip_uuid", false),
            txt("planning_session_uuid", false), txt("actor_user_id"),
            date("occurred_at"), num("sequence_index", false),
            txt("operation_uuid"), flag("valid_for_learning", false)
        )),
        TableSpec("Operationen", listOf(
            txt("operation_uuid"), txt("action_type"), txt("target_uuid"),
            txt("state"), num("step_index"), date("created_at"),
            date("updated_at"), txt("actor_user_id"), txt("payload")
        )),
        TableSpec("Teilnahmen", listOf(
            txt("presence_uuid"), txt("trip_uuid"), txt("user_id"),
            txt("display_initials"), flag("active"), date("last_seen_at")
        ))
    )

    /** Only needed if the TWO-FLAG algorithm wins over WebDAV locking in real tests. */
    val optionalControlTable = TableSpec("Steuerung", listOf(
        num("lock_a"), num("lock_b")
    ))

    init {
        require(tables.map { it.title }.distinct().size == tables.size)
        require(tables.map { it.title } == KorbivaTableDiscovery.expectedNames) {
            "Das Fachmodell und die Tabellen-Erkennung sind nicht synchron."
        }
    }

    fun byTitle(title: String): TableSpec? =
        tables.firstOrNull { it.title == title }
}
