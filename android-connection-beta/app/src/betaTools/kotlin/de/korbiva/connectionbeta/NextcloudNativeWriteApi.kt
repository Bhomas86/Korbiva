package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption

private val nativeId = Regex("[0-9a-f]{32}")

internal data class NativeWriteEntry(val id: String, val revision: Long, val item: NativeOpenItem)
internal data class NativeWriteSnapshot(val sourceVersion: Long, val entry: NativeWriteEntry)
internal enum class NativeWriteOutcome { CONFIRMED, REVISION_CONFLICT, ID_CONFLICT, ENTRY_MISSING }
internal data class NativeWriteReceipt(val outcome: NativeWriteOutcome, val revision: Long? = null)

internal class NativeWriteOperation private constructor(
    val body: String, val id: String, val entryId: String, val revision: Long, val quantity: String?
) {
    companion object {
        const val MAX_BYTES = 2048

        fun create(entry: NativeWriteEntry, input: String): NativeWriteOperation {
            val quantity = quantityInput(input)
            val operation = JsonObject().apply {
                addProperty("id", freshId())
                addProperty("entry_id", entry.id)
                addProperty("expected_revision", entry.revision)
                addProperty("quantity", quantity)
            }
            return parse(JsonObject().apply { add("operation", operation) }.toString())
        }

        fun parse(body: String): NativeWriteOperation {
            val root = StrictJson.parse(body, MAX_BYTES)
            val op = root.ocsObject("operation")
            if (root.keySet() != setOf("operation") || op.keySet() != setOf("id", "entry_id", "expected_revision", "quantity")) {
                StrictJson.bad()
            }
            val id = op.text("id")
            val entryId = op.text("entry_id")
            val revision = op.number("expected_revision")
            val quantity = if (op.get("quantity").isJsonNull) null else op.text("quantity")
            if (!id.matches(nativeId) || !entryId.matches(nativeId) || revision !in 1 until Long.MAX_VALUE ||
                (quantity != null && quantityInput(quantity) != quantity)) StrictJson.bad()
            return NativeWriteOperation(body, id, entryId, revision, quantity)
        }
    }
}

internal class NextcloudNativeWriteApi(secret: LoginSecret, wire: Wire) {
    private val api = NextcloudOcsApi(secret, "korbiva", wire)

    fun snapshot(): NativeWriteSnapshot {
        val data = api.call("write-test")
        return NativeWriteSnapshot(data.number("source_version"), data.ocsObject("entry").entry())
    }

    fun send(operation: NativeWriteOperation): NativeWriteReceipt {
        val (http, data) = api.exchange("write-test/quantity", operation.body, RECEIPT_ERRORS)
        if (data.text("id") != operation.id) StrictJson.bad()
        val state = data.text("status")
        return when {
            http == 200 && state == "confirmed" -> {
                val entry = data.ocsObject("entry").entry()
                if (entry.id != operation.entryId || entry.revision != operation.revision + 1 ||
                    entry.item.quantity != operation.quantity) StrictJson.bad()
                NativeWriteReceipt(NativeWriteOutcome.CONFIRMED, entry.revision)
            }
            http == 409 && state == "revision_conflict" -> {
                val entry = data.ocsObject("entry").entry()
                if (entry.id != operation.entryId || entry.revision <= operation.revision) StrictJson.bad()
                NativeWriteReceipt(NativeWriteOutcome.REVISION_CONFLICT, entry.revision)
            }
            http == 409 && state == "operation_id_conflict" -> NativeWriteReceipt(NativeWriteOutcome.ID_CONFLICT)
            http == 404 && state == "entry_not_found" -> NativeWriteReceipt(NativeWriteOutcome.ENTRY_MISSING)
            else -> StrictJson.bad()
        }
    }

    private fun JsonObject.entry(): NativeWriteEntry {
        val id = text("id")
        val revision = number("revision")
        if (!id.matches(nativeId) || revision < 1) StrictJson.bad()
        return NativeWriteEntry(id, revision, nativeOpenItem())
    }

    companion object {
        val RECEIPT_ERRORS = setOf(404, 409)
    }
}

/** One pending test operation per server and signed-in account. Stores no credentials. */
internal class NativeWriteOutbox(directory: File, base: String, uid: String) {
    private val file = File(directory, "native-write-" + sha256(Addresses.base(base) + "\u0000" + uid) + ".json")

    fun load(): NativeWriteOperation? = synchronized(lock) {
        if (!file.exists()) return@synchronized null
        if (!file.isFile || file.length() > NativeWriteOperation.MAX_BYTES) StrictJson.bad()
        NativeWriteOperation.parse(file.readText(Charsets.UTF_8))
    }

    fun reserve(operation: NativeWriteOperation): Unit = synchronized(lock) {
        check(!file.exists())
        val temp = File.createTempFile("native-write-", ".tmp", file.parentFile)
        try {
            temp.outputStream().use { output ->
                output.write(operation.body.toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE)
        } finally {
            temp.delete()
        }
    }

    fun send(api: NextcloudNativeWriteApi, operation: NativeWriteOperation): NativeWriteReceipt {
        check(load()?.body == operation.body)
        val receipt = api.send(operation)
        synchronized(lock) {
            if (load()?.body == operation.body) Files.delete(file.toPath())
        }
        return receipt
    }

    private companion object {
        val lock = Any()
    }
}
