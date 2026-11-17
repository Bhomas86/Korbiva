package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

internal fun sha256(raw: String): String = MessageDigest.getInstance("SHA-256")
    .digest(raw.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }

/** Only verified public dataset resources, never credentials or outbox data. */
interface ResourceStore {
    fun get(key: String): String?
    fun put(key: String, raw: String)
}
class MemoryResourceStore : ResourceStore {
    private val values = java.util.concurrent.ConcurrentHashMap<String, String>()
    override fun get(key: String) = values[key]
    override fun put(key: String, raw: String) { values[key] = raw }
}
class FileResourceStore(private val directory: File) : ResourceStore {
    private fun file(key: String): File {
        if (!key.matches(Regex("[0-9a-f]{64}"))) StrictJson.bad()
        return File(directory, key)
    }
    override fun get(key: String): String? {
        val source = file(key)
        if (!source.isFile || source.length() > 4 * 1024 * 1024) return null
        return source.readText(Charsets.UTF_8).also { source.setLastModified(System.currentTimeMillis()) }
    }
    override fun put(key: String, raw: String) {
        if (raw.toByteArray(Charsets.UTF_8).size > 4 * 1024 * 1024) StrictJson.bad()
        directory.mkdirs()
        val target = file(key)
        val temp = File.createTempFile("resource-", ".tmp", directory)
        try {
            temp.outputStream().use { out -> out.write(raw.toByteArray(Charsets.UTF_8)); out.fd.sync() }
            Files.move(temp.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            val files = directory.listFiles()?.filter { it.name.matches(Regex("[0-9a-f]{64}")) }?.sortedBy { it.lastModified() }.orEmpty()
            var total = files.sumOf { it.length() }
            for (old in files) {
                if (total <= 128L * 1024 * 1024) break
                val size = old.length()
                if (old != target && old.delete()) total -= size
            }
        } finally { temp.delete() }
    }
}

data class ResourceReference(val path: String, val bytes: Int, val digest: String) {
    fun verify(raw: String): Boolean = raw.toByteArray(Charsets.UTF_8).size == bytes && sha256(raw) == digest
    companion object {
        fun parse(value: JsonObject, role: String? = null): ResourceReference {
            if (value.keySet() != setOf("path", "bytes", "sha256")) StrictJson.bad()
            val path = value.text("path")
            if (path !in setOf("catalog/current.json", "archive/index.json") &&
                !path.matches(Regex("archive/(?!0000)[0-9]{4}-(0[1-9]|1[0-2])\\.json"))) StrictJson.bad()
            if (role != null && path != role) StrictJson.bad()
            val size = value.number("bytes")
            if (size !in 1..4L * 1024 * 1024 || !value.text("sha256").matches(Regex("[0-9a-f]{64}"))) StrictJson.bad()
            return ResourceReference(path, size.toInt(), value.text("sha256"))
        }
    }
}

/** The wire manifest and catalog are kept inside the local cache envelope.
 * Parsing that envelope re-verifies their hash and reconstructs the view; a
 * partially fetched generation can never replace Room's confirmed snapshot.
 */
object PartitionedSnapshots {
    fun manifest(raw: String): JsonObject {
        val value = StrictJson.parse(raw, 1024 * 1024)
        if (value.keySet() != setOf("schema_version", "dataset", "state_version", "generated_at", "processed_sequences", "data", "resources") ||
            value.number("schema_version") != 2L || !value.text("dataset").matches(Regex("[0-9a-f]{32}"))) StrictJson.bad()
        val resources = value.getAsJsonObject("resources") ?: StrictJson.bad()
        if (resources.keySet() != setOf("catalog", "archive_index")) StrictJson.bad()
        ResourceReference.parse(resources.getAsJsonObject("catalog"), "catalog/current.json")
        ResourceReference.parse(resources.getAsJsonObject("archive_index"), "archive/index.json")
        if (value.getAsJsonObject("data")?.keySet() != setOf("entries", "trips", "purchased_entries", "history", "presence")) StrictJson.bad()
        return value
    }
    fun reference(manifest: JsonObject, role: String): ResourceReference =
        ResourceReference.parse(manifest.getAsJsonObject("resources").getAsJsonObject(role),
            if (role == "catalog") "catalog/current.json" else "archive/index.json")

    fun resource(raw: String, ref: ResourceReference, dataset: String): JsonObject {
        if (!ref.verify(raw)) throw ResourceGenerationChanged()
        val value = StrictJson.parse(raw)
        if (value.number("schema_version") != 2L || value.text("dataset") != dataset) StrictJson.bad()
        return value
    }
    fun assemble(wire: String, catalog: String, previous: Snapshot? = null): Snapshot {
        val manifest = manifest(wire)
        val catalogJson = resource(catalog, reference(manifest, "catalog"), manifest.text("dataset"))
        if (catalogJson.keySet() != setOf("schema_version", "dataset", "data") ||
            catalogJson.getAsJsonObject("data")?.keySet() != setOf("stores", "products", "units")) StrictJson.bad()
        val combined = manifest.deepCopy().apply {
            addProperty("schema_version", 1)
            remove("dataset"); remove("resources")
            catalogJson.getAsJsonObject("data").entrySet().forEach { (k,v) -> getAsJsonObject("data").add(k, v.deepCopy()) }
            add("partitioned_cache", JsonObject().apply { addProperty("current", wire); addProperty("catalog", catalog) })
        }
        return Contract.snapshot(combined.toString(), previous, validatePartitionedCache = false).let {
            if (it.dataset != manifest.text("dataset")) StrictJson.bad()
            // Persist the source resources once, reconstruct the validated view.
            val persisted = JsonObject().apply { add("partitioned_cache", combined.get("partitioned_cache")) }.toString()
            it.copy(raw = persisted, digest = sha256(persisted))
        }
    }
    fun restore(cache: JsonObject, previous: Snapshot?): Snapshot =
        assemble(cache.text("current"), cache.text("catalog"), previous)

    fun sameVersion(next: JsonObject, old: JsonObject): Boolean {
        val n = next.getAsJsonObject("partitioned_cache")
        val o = old.getAsJsonObject("partitioned_cache")
        if (n == null) return o == null && next.get("data") == old.get("data")
        if (o != null) {
            val a = manifest(n.text("current")); val b = manifest(o.text("current"))
            return a.get("data") == b.get("data") && a.get("resources") == b.get("resources")
        }
        // Coordinated v1 -> v2 upgrade at the same version: all retained objects
        // and all catalog objects must be identical to the old full projection.
        val data = next.getAsJsonObject("data"); val previous = old.getAsJsonObject("data")
        return data.entrySet().all { (key, values) ->
            if (key in listOf("stores", "products", "units")) values == previous.get(key)
            else values.asJsonArray.all { it in previous.getAsJsonArray(key) }
        }
    }
}
class ResourceGenerationChanged : TestFailure("Der Datenbestand wird gerade veröffentlicht. Der bestätigte Stand bleibt erhalten.")
val Snapshot.partitionedCurrent: JsonObject? get() = json.getAsJsonObject("partitioned_cache")?.let { PartitionedSnapshots.manifest(it.text("current")) }
