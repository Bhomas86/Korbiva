package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption

private val nativeId = Regex("[0-9a-f]{32}")

internal data class NativeWriteEntry(val id: String, val revision: Long, val item: NativeOpenItem)
internal data class NativeWriteSnapshot(val sourceVersion: Long, val entry: NativeWriteEntry)
internal enum class NativeWriteOutcome(val httpStatus: Int, val status: String) {
    CONFIRMED(200, "confirmed"),
    REVISION_CONFLICT(409, "revision_conflict"),
    ID_CONFLICT(409, "operation_id_conflict"),
    ENTRY_MISSING(404, "entry_not_found")
}
internal data class NativeWriteReceipt(val outcome: NativeWriteOutcome, val revision: Long? = null)

internal sealed interface NativeWritePayload {
    val body: String
    val operations: List<NativeWriteOperation>
}

internal class NativeWriteOperation private constructor(
    override val body: String, val id: String, val entryId: String, val revision: Long, val quantity: String?
) : NativeWritePayload {
    override val operations get() = listOf(this)

    fun json(): JsonObject = StrictJson.parse(body, MAX_BYTES).ocsObject("operation")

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
            return fromJson(operation)
        }

        fun fromJson(operation: JsonObject): NativeWriteOperation =
            parse(JsonObject().apply { add("operation", operation) }.toString())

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

internal class NativeWriteBatch private constructor(
    override val body: String,
    override val operations: List<NativeWriteOperation>
) : NativeWritePayload {
    companion object {
        const val MAX_BYTES = 16_384

        fun create(operations: List<NativeWriteOperation>): NativeWriteBatch {
            val array = JsonArray().apply { operations.forEach { add(it.json()) } }
            return parse(JsonObject().apply { add("operations", array) }.toString())
        }

        fun parse(body: String): NativeWriteBatch {
            val root = StrictJson.parse(body, MAX_BYTES)
            val array = root.ocsArray("operations")
            if (root.keySet() != setOf("operations") || array.size() !in 1..32) StrictJson.bad()
            val operations = array.map {
                if (!it.isJsonObject) StrictJson.bad()
                NativeWriteOperation.fromJson(it.asJsonObject)
            }
            if (operations.map { it.id }.toSet().size != operations.size) StrictJson.bad()
            return NativeWriteBatch(body, operations)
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
        val receipt = data.receipt(operation)
        if (receipt.outcome.httpStatus != http) StrictJson.bad()
        return receipt
    }

    fun batchEntries(): List<NativeWriteEntry> {
        val data = api.call(BATCH_PATH)
        data.number("source_version")
        val array = data.ocsArray("entries")
        if (array.size() != 8) StrictJson.bad()
        val entries = array.map {
            if (!it.isJsonObject) StrictJson.bad()
            it.asJsonObject.entry()
        }
        if (entries.map { it.id }.toSet().size != entries.size) StrictJson.bad()
        return entries
    }

    fun send(batch: NativeWriteBatch): List<NativeWriteReceipt> {
        val results = api.call(BATCH_PATH, batch.body).ocsArray("results")
        if (results.size() != batch.operations.size) StrictJson.bad()
        return batch.operations.mapIndexed { index, operation ->
            val result = results[index]
            if (!result.isJsonObject) StrictJson.bad()
            result.asJsonObject.receipt(operation)
        }
    }

    private fun JsonObject.receipt(operation: NativeWriteOperation): NativeWriteReceipt {
        if (text("id") != operation.id) StrictJson.bad()
        val status = text("status")
        val outcome = NativeWriteOutcome.entries.firstOrNull { it.status == status } ?: StrictJson.bad()
        val revision = when (outcome) {
            NativeWriteOutcome.CONFIRMED -> {
                val entry = ocsObject("entry").entry()
                if (entry.id != operation.entryId || entry.revision != operation.revision + 1 ||
                    entry.item.quantity != operation.quantity) StrictJson.bad()
                entry.revision
            }
            NativeWriteOutcome.REVISION_CONFLICT -> {
                val entry = ocsObject("entry").entry()
                if (entry.id != operation.entryId || entry.revision <= operation.revision) StrictJson.bad()
                entry.revision
            }
            NativeWriteOutcome.ID_CONFLICT, NativeWriteOutcome.ENTRY_MISSING -> null
        }
        return NativeWriteReceipt(outcome, revision)
    }

    private fun JsonObject.entry(): NativeWriteEntry {
        val id = text("id")
        val revision = number("revision")
        if (!id.matches(nativeId) || revision < 1) StrictJson.bad()
        return NativeWriteEntry(id, revision, nativeOpenItem())
    }

    companion object {
        private const val BATCH_PATH = "write-test/batch"
        val RECEIPT_ERRORS = setOf(404, 409)
    }
}

internal enum class NativeWriteMode(val filePrefix: String, val maxBytes: Int) {
    SINGLE("native-write-", NativeWriteOperation.MAX_BYTES),
    BATCH("native-write-batch-", NativeWriteBatch.MAX_BYTES)
}

/** One pending request per test, server and account. Stores no credentials. */
internal class NativeWriteOutbox(directory: File, base: String, uid: String, private val mode: NativeWriteMode) {
    private val file = File(directory, mode.filePrefix + sha256(Addresses.base(base) + "\u0000" + uid) + ".json")

    fun load(): NativeWritePayload? = synchronized(lock) {
        if (!file.exists()) return@synchronized null
        if (!file.isFile || file.length() > mode.maxBytes) StrictJson.bad()
        val body = file.readText(Charsets.UTF_8)
        when (mode) {
            NativeWriteMode.SINGLE -> NativeWriteOperation.parse(body)
            NativeWriteMode.BATCH -> NativeWriteBatch.parse(body)
        }
    }

    fun reserve(payload: NativeWritePayload): Unit = synchronized(lock) {
        check((mode == NativeWriteMode.SINGLE) == (payload is NativeWriteOperation))
        check(!file.exists())
        val temp = File.createTempFile(mode.filePrefix, ".tmp", file.parentFile)
        try {
            temp.outputStream().use { output ->
                output.write(payload.body.toByteArray(Charsets.UTF_8))
                output.fd.sync()
            }
            Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE)
        } finally {
            temp.delete()
        }
    }

    fun send(api: NextcloudNativeWriteApi, payload: NativeWritePayload): List<NativeWriteReceipt> {
        check(load()?.body == payload.body)
        val receipts = when (payload) {
            is NativeWriteOperation -> listOf(api.send(payload))
            is NativeWriteBatch -> api.send(payload)
        }
        synchronized(lock) {
            if (load()?.body == payload.body) Files.delete(file.toPath())
        }
        return receipts
    }

    private companion object {
        val lock = Any()
    }
}
