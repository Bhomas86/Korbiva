package de.korbiva.connectionbeta

import com.google.gson.JsonObject

/** Presence uses the durable sequence too, but never locks business editing. */
class PendingWork private constructor(val operations: List<JsonObject>) {
    val totalCount: Int get() = operations.size
    val changeCount: Int get() = operations.count { it.text("type") != "presence.update" }

    companion object {
        fun from(items: List<OutboxItem>, deferred: List<JsonObject> = emptyList()) = PendingWork(outboxOperations(items) + deferred)
        fun empty() = PendingWork(emptyList())
    }
}

/** The closed trip already supersedes its advisory lease; no purchase was lost. */
fun OperationReceipt.isObsoletePresence(item: OutboxItem): Boolean = status == "rejected" &&
    code == "TRIP_NOT_ACTIVE" && outboxOperations(listOf(item)).single().text("type") == "presence.update"
