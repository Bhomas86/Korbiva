package de.korbiva.connectionbeta

import com.google.gson.JsonObject

/** Allocate new immutable wire bytes only after the previous action's receipt.
 * Only the trip revision advances. Changed sources/purchases or an intervening
 * foreign trip revision produce a visible dependency conflict, never a rebase.
 */
fun confirmedTripSuccessor(wish: JsonObject, snapshot: Snapshot, predecessorRevision: Long): JsonObject {
    val commands = ShoppingCommands(snapshot)
    val trip = wish.text("trip_id")
    if (commands.entity("trips", trip).number("revision") != predecessorRevision)
        throw TestFailure("Der gemeinsame Einkauf wurde zwischenzeitlich geändert.")
    val next = when (wish.text("type")) {
        "trip.finish.request" -> {
            val finish = commands.finish(trip)
            if (finish.get("open_source_revisions") != wish.get("open_source_revisions"))
                throw TestFailure("Die offenen Posten wurden zwischenzeitlich geändert.")
            return finish
        }
        "trip.check_group" -> commands.check(trip, wish.text("product_id"))
        "trip.buy_partial" -> commands.partial(trip, wish.text("product_id"), wish.getAsJsonObject("source_amounts"))
        "trip.undo_group" -> commands.undo(trip, wish.text("product_id"))
        "trip.return_partial" -> commands.returnPartial(trip, wish.getAsJsonObject("source_amounts"))
        "trip.finish" -> commands.finish(trip)
        "trip.restore" -> commands.restore(trip)
        "trip.end_empty" -> obj("trip.end_empty", "trip_id" to trip, "expected_revision" to predecessorRevision)
        else -> throw TestFailure("Diese Folgeaktion wird nicht unterstützt.")
    }
    val original = wish.deepCopy().apply { remove("expected_revision") }
    val checked = next.deepCopy().apply { remove("expected_revision") }
    if (original != checked) throw TestFailure("Quellposten oder Kaufanteile haben sich geändert.")
    return next
}
