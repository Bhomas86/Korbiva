package de.korbiva.connectionbeta

import androidx.room.Entity
import androidx.room.PrimaryKey
import com.google.gson.JsonObject
import java.math.BigDecimal
import java.math.RoundingMode

@Entity(tableName = "planning_edit")
data class PlanningEdit(@PrimaryKey val id: String, val namespace: String, val source: String,
    val name: String, val quantity: String?, val unit: String, val removed: Boolean,
    val sentQuantity: String?, val sentUnit: String, val sentRemoved: Boolean,
    val wireId: String?, val entryId: String?, val revision: Long?, val status: String = "pending") {
    fun operation() = StrictJson.parse(source)
    val isAddition get() = operation().text("type") == "entry.add"
}

/** Hide a durable removal wish, not an applied server result. Rejected wishes
 * stop hiding the confirmed row; cancelling a merged addition must not hide
 * another person's remaining quantity unless an actual entry.remove is queued. */
fun pendingPlanningRemovals(items: List<OutboxItem>, edits: List<PlanningEdit>): Set<String> {
    val wishes = edits.filter { it.status == "pending" && !it.isAddition && it.removed }.mapNotNull { it.entryId }
    val removals = items.map { StrictJson.parse(String(it.bytes, Charsets.UTF_8)).getAsJsonObject("operation") }
        .filter { it.text("type") == "entry.remove" }.map { it.text("entry_id") }
    return (wishes + removals).toSet()
}

/** Translate a newer local wish into a NEW operation; never modify frozen bytes. */
fun nextPlanningOperation(edit: PlanningEdit, snapshot: Snapshot): JsonObject? {
    if (edit.quantity == edit.sentQuantity && edit.unit == edit.sentUnit && edit.removed == edit.sentRemoved) return null
    val c = ShoppingCommands(snapshot)
    val row = c.rows("entries").firstOrNull { it.text("entry_id") == edit.entryId && it.get("removed")?.asBoolean == false }
        ?: throw TestFailure("Der Posten wurde inzwischen entfernt oder gekauft.")
    val id = row.text("entry_id")
    val revision = edit.revision ?: throw TestFailure("Die Bestätigung des Postens fehlt.")
    if (!edit.isAddition) return if (edit.removed) obj("entry.remove", "entry_id" to id, "expected_revision" to revision)
        else obj("entry.quantity.set", "entry_id" to id, "expected_revision" to revision, "quantity" to edit.quantity, "unit_id" to edit.unit)
    // An addition can have merged into an existing source. Change only our added
    // amount, preserving amounts that other users already planned.
    if (edit.sentQuantity == null || (!edit.removed && edit.quantity == null)) {
        if (id != edit.operation().text("entry_id") || row.number("revision") != revision)
            throw TestFailure("Unbezifferte zusammengelegte Menge bitte im bestätigten Stand prüfen.")
        return if (edit.removed) obj("entry.remove", "entry_id" to id, "expected_revision" to revision)
            else obj("entry.quantity.set", "entry_id" to id, "expected_revision" to revision, "quantity" to edit.quantity, "unit_id" to edit.unit)
    }
    fun base(amount: String, unit: String): BigDecimal {
        val u = c.entity("units", unit); val target = c.entity("units", row.text("unit_id"))
        if (u.text("compatibility_key") != target.text("compatibility_key")) throw TestFailure("Einheiten sind nicht kompatibel.")
        return amount.toBigDecimal() * u.text("base_factor").toBigDecimal()
    }
    val before = base(edit.sentQuantity, edit.sentUnit)
    val after = if (edit.removed) BigDecimal.ZERO else base(edit.quantity!!, edit.unit)
    val factor = c.entity("units", row.text("unit_id")).text("base_factor").toBigDecimal()
    val delta = (after - before).divide(factor, 6, RoundingMode.UNNECESSARY).stripTrailingZeros()
    if (delta.signum() == 0) return null
    val current = row.nullText("quantity")?.toBigDecimal() ?: throw TestFailure("Die offene Menge ist unbeziffert.")
    if (current + delta < BigDecimal.ZERO) throw TestFailure("Die Menge wurde inzwischen geändert.")
    return if ((current + delta).signum() == 0) obj("entry.remove", "entry_id" to id, "expected_revision" to revision)
        else obj("entry.quantity.adjust", "entry_id" to id, "delta" to delta.toPlainString(), "unit_id" to row.text("unit_id"))
}
