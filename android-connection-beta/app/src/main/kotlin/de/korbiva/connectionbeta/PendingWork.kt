package de.korbiva.connectionbeta

import com.google.gson.JsonObject

/** Presence uses the durable sequence too, but never locks business editing. */
class PendingWork private constructor(val operations: List<JsonObject>) {
    val totalCount: Int get() = operations.size
    val changeCount: Int get() = operations.count { it.text("type") != "presence.update" }

    companion object {
        fun from(items: List<OutboxItem>) = PendingWork(outboxOperations(items))
        fun empty() = PendingWork(emptyList())
    }
}
