package de.korbiva.connectionbeta

import com.google.gson.*
import com.google.gson.stream.JsonReader
import com.google.gson.stream.JsonToken
import java.io.StringReader
import java.net.URI
import java.net.URLEncoder
import java.security.MessageDigest

open class TestFailure(val safeMessage: String) : Exception(safeMessage)
class HttpFailure(val status: Int, val retryAfterMillis: Long = 0) : Exception("HTTP $status")

enum class ProtocolResponse(val label: String) {
    ACCOUNT("Kontoantwort"), SNAPSHOT("Datenstand"), RECEIPT("Auftragsbestätigung")
}
class ProtocolFormatFailure(val response: ProtocolResponse? = null) : TestFailure(
    "Antwortformat ungültig oder nicht unterstützt" + (response?.let { " (${it.label})" } ?: "") +
        ". Der zuletzt angezeigte Stand bleibt erhalten; offene Aufträge werden nicht verworfen.")

/** Fixed labels only: never put response bodies, account names or URLs in errors. */
internal inline fun <T> protocolResponse(source: ProtocolResponse, read: () -> T): T = try {
    read()
} catch (e: ProtocolFormatFailure) {
    if (e.response != null) throw e
    throw ProtocolFormatFailure(source)
}

object Addresses {
    fun base(input: String): String {
        val u = try { URI(input.trim()) } catch (_: Exception) { fail() }
        if (u.scheme != "https" || u.host.isNullOrBlank() || u.rawUserInfo != null ||
            u.rawQuery != null || u.rawFragment != null || u.port == 0 || u.port < -1 ||
            u.port > 65535 || u.normalize() != u || u.rawPath.contains('%') ||
            u.rawPath.contains('\\')) fail()
        return u.toASCIIString().trimEnd('/')
    }
    fun sameServer(base: String, target: String): String {
        val b = URI(base)
        val t = try { URI(target) } catch (_: Exception) { fail() }
        val root = b.path.trimEnd('/')
        if (t.scheme != "https" || !t.host.orEmpty().equals(b.host, true) ||
            port(t) != port(b) || t.rawUserInfo != null || t.rawFragment != null ||
            t.normalize() != t || (root.isNotEmpty() && !t.path.startsWith("$root/"))) fail()
        return t.toASCIIString()
    }
    private fun port(uri: URI) = if (uri.port == -1) 443 else uri.port
    fun folder(input: String): String {
        val p = input.trim().trim('/')
        if (p.isEmpty() || p.length > 1024 || p.split('/').any {
                it.isBlank() || it == "." || it == ".." || it.any { c -> c == '%' || c == '\\' || c.isISOControl() }
            }) throw TestFailure("Bitte einen relativen Syncordner ohne Punktsegmente oder URL-Kodierung eingeben.")
        return p
    }
    fun segment(s: String) = URLEncoder.encode(s, "UTF-8").replace("+", "%20")
    fun snapshot(base: String, login: String, folder: String): String =
        base + "/remote.php/dav/files/" + segment(login) + "/" +
            folder(folder).split('/').joinToString("/") { segment(it) } + "/state/current.json"
    private fun fail(): Nothing = throw TestFailure("Ungültige oder abweichende HTTPS-Adresse. Bitte die Nextcloud-Basisadresse ohne Loginpfad eingeben.")
}

/** Strict, bounded parser: duplicate keys, trailing values, deep nesting and NaN fail closed. */
object StrictJson {
    fun parse(raw: String, maxBytes: Int = 4 * 1024 * 1024): JsonObject {
        if (raw.toByteArray(Charsets.UTF_8).size > maxBytes) bad()
        val reader = JsonReader(StringReader(raw)).apply { strictness = Strictness.STRICT }
        var nodes = 0
        fun read(depth: Int): JsonElement {
            if (depth > 40 || ++nodes > 200_000) bad()
            return when (reader.peek()) {
                JsonToken.BEGIN_OBJECT -> JsonObject().also { obj ->
                    reader.beginObject()
                    while (reader.hasNext()) {
                        val key = reader.nextName()
                        if (obj.has(key)) bad()
                        obj.add(key, read(depth + 1))
                    }
                    reader.endObject()
                }
                JsonToken.BEGIN_ARRAY -> JsonArray().also { arr ->
                    reader.beginArray()
                    while (reader.hasNext()) arr.add(read(depth + 1))
                    reader.endArray()
                }
                JsonToken.STRING -> JsonPrimitive(reader.nextString())
                JsonToken.NUMBER -> JsonParser.parseString(reader.nextString())
                JsonToken.BOOLEAN -> JsonPrimitive(reader.nextBoolean())
                JsonToken.NULL -> { reader.nextNull(); JsonNull.INSTANCE }
                else -> bad()
            }
        }
        try {
            val value = read(0)
            if (reader.peek() != JsonToken.END_DOCUMENT || !value.isJsonObject) bad()
            return value.asJsonObject
        } catch (e: TestFailure) { throw e }
        catch (_: Exception) { bad() }
        finally { reader.close() }
    }
    fun text(obj: JsonObject, key: String): String {
        val p = obj.get(key) ?: bad()
        if (!p.isJsonPrimitive || !p.asJsonPrimitive.isString) bad()
        return p.asString
    }
    fun integer(obj: JsonObject, key: String): Long {
        val p = obj.get(key) ?: bad()
        if (!p.isJsonPrimitive || !p.asJsonPrimitive.isNumber || !p.toString().matches(Regex("0|[1-9][0-9]*"))) bad()
        return p.toString().toLongOrNull() ?: bad()
    }
    fun bad(): Nothing = throw ProtocolFormatFailure()
}

data class PendingLogin(val base: String, val folder: String, val endpoint: String, val token: String, val browser: String) {
    override fun toString() = "PendingLogin(redacted)"
}
data class LoginSecret(val base: String, val folder: String, val login: String, val password: String) {
    val isNative get() = folder.isEmpty()
    override fun toString() = "LoginSecret(redacted)"
}
data class Account(val uid: String, val displayName: String)
data class Snapshot(val raw: String, val json: JsonObject, val version: Long, val dataset: String?, val digest: String) {
    override fun toString() = "Snapshot(version=$version)"
    val isModelOne get() = dataset != null
    val data: JsonObject get() = json.getAsJsonObject("data")
    val partitionedCurrent: JsonObject? by lazy {
        json.getAsJsonObject("partitioned_cache")?.let { PartitionedSnapshots.manifest(it.text("current")) }
    }
}
object Contract {
    private val hex = Regex("[0-9a-f]{32}")
    private val arrays = listOf("stores", "products", "units", "entries", "trips", "purchased_entries", "history", "presence")
    fun login(base: String, folder: String?, raw: String): PendingLogin {
        val j = StrictJson.parse(raw)
        val poll = j.getAsJsonObject("poll") ?: StrictJson.bad()
        val token = StrictJson.text(poll, "token")
        if (token.isBlank() || token.length > 4096) StrictJson.bad()
        return PendingLogin(base, folder?.let(Addresses::folder).orEmpty(), Addresses.sameServer(base, StrictJson.text(poll, "endpoint")), token,
            Addresses.sameServer(base, StrictJson.text(j, "login")))
    }
    fun secret(pending: PendingLogin, raw: String): LoginSecret {
        val j = StrictJson.parse(raw)
        if (Addresses.base(StrictJson.text(j, "server")) != pending.base) StrictJson.bad()
        val name = StrictJson.text(j, "loginName")
        val password = StrictJson.text(j, "appPassword")
        if (name.isBlank() || name.length > 256 || name.contains(':') || name.any { it.isISOControl() } ||
            password.isBlank() || password.length > 4096 || password.any { it.isISOControl() }) StrictJson.bad()
        return LoginSecret(pending.base, pending.folder, name, password)
    }
    fun account(raw: String): Account {
        val ocs = StrictJson.parse(raw).getAsJsonObject("ocs") ?: StrictJson.bad()
        val meta = ocs.getAsJsonObject("meta") ?: StrictJson.bad()
        val code = StrictJson.integer(meta, "statuscode")
        if (code == 401L || code == 403L) throw HttpFailure(code.toInt())
        if (code !in listOf(100L, 200L)) StrictJson.bad()
        val data = ocs.getAsJsonObject("data") ?: StrictJson.bad()
        val uid = StrictJson.text(data, "id")
        val display = data.get("display-name")?.takeIf { it.isJsonPrimitive && it.asJsonPrimitive.isString }?.asString ?: uid
        if (uid.isBlank() || uid.length > 256) StrictJson.bad()
        return Account(uid, display)
    }
    fun snapshot(raw: String, previous: Snapshot? = null, validatePartitionedCache: Boolean = true): Snapshot {
        // A local v2 envelope includes both bounded wire resources. HTTP still
        // enforces 4 MiB per response; this limit is only for the local envelope.
        val j = StrictJson.parse(raw, 12 * 1024 * 1024)
        if (validatePartitionedCache && j.has("partitioned_cache"))
            return PartitionedSnapshots.restore(j.getAsJsonObject("partitioned_cache"), previous)
        if (validatePartitionedCache && raw.toByteArray(Charsets.UTF_8).size > 4 * 1024 * 1024) StrictJson.bad()
        if (StrictJson.integer(j, "schema_version") != 1L) StrictJson.bad()
        val version = StrictJson.integer(j, "state_version")
        try { parseServerInstant(StrictJson.text(j, "generated_at")) } catch (_: Exception) { StrictJson.bad() }
        val acks = j.getAsJsonObject("processed_sequences") ?: StrictJson.bad()
        for ((key, _) in acks.entrySet()) {
            if (!hex.matches(key)) StrictJson.bad()
            StrictJson.integer(acks, key)
        }
        val data = j.getAsJsonObject("data") ?: StrictJson.bad()
        for (key in arrays) if (data.get(key)?.isJsonArray != true) StrictJson.bad()
        val markers = data.getAsJsonArray("history").filter {
            it.isJsonObject && it.asJsonObject.get("record_type")?.let { t -> t.isJsonPrimitive && t.asString == "dataset" } == true
        }
        if (markers.size > 1) StrictJson.bad()
        val dataset = markers.singleOrNull()?.asJsonObject?.let {
            if (StrictJson.integer(it, "model_version") != 1L) StrictJson.bad()
            StrictJson.text(it, "id").also { id -> if (!hex.matches(id)) StrictJson.bad() }
        }
        if (dataset != null) {
            try { DomainContract.validate(data) } catch (e: TestFailure) { throw e } catch (_: Exception) { StrictJson.bad() }
        }
        if (previous != null) {
            if (version < previous.version || dataset != previous.dataset) throw TestFailure("Dataset oder Versionsfolge hat sich unerwartet geändert. Bitte den Testbestand prüfen.")
            val old = previous.json.getAsJsonObject("processed_sequences")
            if (old.entrySet().any { (key, _) -> !acks.has(key) || StrictJson.integer(acks, key) < StrictJson.integer(old, key) }) StrictJson.bad()
            if (version == previous.version && !PartitionedSnapshots.sameVersion(j, previous.json)) StrictJson.bad()
        }
        val digest = MessageDigest.getInstance("SHA-256").digest(raw.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
        return Snapshot(raw, j, version, dataset, digest)
    }
}

fun syncNamespace(secret: LoginSecret, uid: String, dataset: String): String = MessageDigest.getInstance("SHA-256")
    .digest(listOf(secret.base, uid, secret.folder, dataset).joinToString("\u0000").toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }
