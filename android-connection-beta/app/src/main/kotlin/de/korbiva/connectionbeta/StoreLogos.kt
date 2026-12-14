package de.korbiva.connectionbeta

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import com.google.gson.JsonObject
import java.io.ByteArrayOutputStream
import java.net.InetAddress
import java.net.URI
import okhttp3.Dns
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit

/** A separate unauthenticated client, used only by the explicit logo action. */
object LogoWeb {
    fun publicAddress(address: InetAddress): Boolean {
        if (address.isAnyLocalAddress || address.isLoopbackAddress || address.isLinkLocalAddress ||
            address.isSiteLocalAddress || address.isMulticastAddress) return false
        val b = address.address.map { it.toInt() and 255 }
        return when (b.size) {
            4 -> !(b[0] == 0 || b[0] >= 224 || b[0] == 100 && b[1] in 64..127 ||
                b[0] == 192 && b[1] == 0 && b[2] in setOf(0,2) ||
                b[0] == 192 && b[1] == 88 && b[2] == 99 ||
                b[0] == 198 && b[1] in 18..19 || b[0] == 198 && b[1] == 51 && b[2] == 100 ||
                b[0] == 203 && b[1] == 0 && b[2] == 113)
            // Global unicast only; reject IPv4 mappings, ULA, documentation,
            // transition/tunnel ranges and all non-global address families.
            16 -> b[0] in 0x20..0x3f && !(b[0] == 0x20 && b[1] == 1 && (b[2] == 0 || b[2] == 0x0d && b[3] == 0xb8)) && !(b[0] == 0x20 && b[1] == 2)
            else -> false
        }
    }
    fun address(text: String): URI {
        return LogoReference.website(text)
    }
    private val client = OkHttpClient.Builder().dns(object : Dns {
        override fun lookup(hostname: String): List<InetAddress> = InetAddress.getAllByName(hostname).toList().also { addresses ->
            if (addresses.isEmpty() || addresses.any { !publicAddress(it) }) throw java.io.IOException("Non-public address")
        }
    }).proxy(java.net.Proxy.NO_PROXY).followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
        .connectTimeout(10, TimeUnit.SECONDS).readTimeout(10, TimeUnit.SECONDS).callTimeout(15, TimeUnit.SECONDS).build()

    data class Page(val url: String, val bytes: ByteArray)
    fun fetch(text: String, limit: Int, active: () -> Boolean): ByteArray = fetchResource(text, limit, false, active).bytes
    fun page(text: String, limit: Int, active: () -> Boolean): Page = fetchResource(text, limit, true, active)
    private fun fetchResource(text: String, limit: Int, prefix: Boolean, active: () -> Boolean): Page {
        var uri = address(text)
        repeat(4) { attempt ->
            if (!active()) throw java.util.concurrent.CancellationException()
            client.newCall(Request.Builder().url(uri.toASCIIString()).header("User-Agent", "Korbiva-Logo/1").build()).execute().use { response ->
                if (response.code in listOf(301,302,303,307,308)) {
                    if (attempt == 3) throw TestFailure("Zu viele Website-Weiterleitungen.")
                    uri = address(uri.resolve(response.header("Location") ?: throw TestFailure("Weiterleitung ohne Ziel.")).toASCIIString())
                } else {
                    if (response.code != 200) throw TestFailure("Logoquelle nicht erreichbar.")
                    val body = response.body ?: throw TestFailure("Leere Logoquelle.")
                    if (!prefix && body.contentLength() > limit) throw TestFailure("Logoquelle ist zu groß.")
                    val out = ByteArrayOutputStream()
                    body.byteStream().use { input ->
                        val buf = ByteArray(4096)
                        while (true) {
                            if (!active()) throw java.util.concurrent.CancellationException()
                            val count = input.read(buf); if (count < 0) break
                            if (!prefix && out.size() + count > limit) throw TestFailure("Logoquelle ist zu groß.")
                            out.write(buf, 0, minOf(count, limit - out.size()))
                            if (prefix && out.size() == limit) break
                        }
                    }
                    return Page(uri.toASCIIString(), out.toByteArray())
                }
            }
        }
        throw TestFailure("Logoquelle nicht erreichbar.")
    }
}

object StoreLogos {
    const val LIMIT = 8192
    internal const val DETAILED_LIMIT = 45 * 1024
    internal const val DETAILED_EDGE = 192
    data class Candidate(val source: String, val png: ByteArray)
    fun supported(snapshot: Snapshot): Boolean = snapshot.data.getAsJsonArray("history").any { value ->
        value.asJsonObject.nullText("record_type") == "dataset" &&
            value.asJsonObject.getAsJsonArray("capabilities")?.any { it.asString == "store.logo.v1" } == true
    }
    fun candidates(
        site: String, page: ((String, Int) -> LogoWeb.Page)? = null, detailed: Boolean = false,
        fetch: (String, Int) -> ByteArray,
    ): List<Candidate> {
        var root = LogoWeb.address(site)
        val html = attempt {
            val response = page?.invoke(root.toASCIIString(), 256*1024) ?: LogoWeb.Page(root.toASCIIString(), fetch(root.toASCIIString(),256*1024))
            root = LogoWeb.address(response.url)
            String(response.bytes, Charsets.UTF_8)
        } ?: ""
        val links = Regex("<link\\b[^>]{0,4096}>", RegexOption.IGNORE_CASE).findAll(html).mapNotNull { tag ->
            val attrs = Regex("([a-zA-Z-]+)\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+))").findAll(tag.value)
                .associate { it.groupValues[1].lowercase() to (it.groupValues.drop(2).firstOrNull { v -> v.isNotEmpty() } ?: "") }
            val relations = attrs["rel"].orEmpty().lowercase().split(Regex("\\s+"))
            val touchIcon = relations.any { it == "apple-touch-icon" || it == "apple-touch-icon-precomposed" }
            if (!touchIcon && "icon" !in relations) return@mapNotNull null
            val href = attrs["href"] ?: return@mapNotNull null
            val url = attempt { LogoWeb.address(root.resolve(href.replace("&amp;", "&")).toASCIIString()).toASCIIString() }
                ?: return@mapNotNull null
            val size = attrs["sizes"].orEmpty().lowercase().split(Regex("\\s+")).mapNotNull { token ->
                val width = token.substringBefore('x').toIntOrNull()
                width?.takeIf { it in 1..1024 && token.substringAfter('x', "").toIntOrNull() == it }
            }.maxOrNull() ?: if (touchIcon) 180 else 0
            url to size
        }
        val ranked = if (detailed) links.sortedByDescending { it.second } else links
        val defaults = if (detailed) listOf("/apple-touch-icon.png", "/favicon.ico", "/favicon.png")
            else listOf("/favicon.ico", "/apple-touch-icon.png", "/favicon.png")
        val urls = ranked.map { it.first }.distinct().take(7).toList() + defaults.map { root.resolve(it).toASCIIString() }
        return urls.asSequence().distinct().mapNotNull { url -> attempt { Candidate(url, normalize(fetch(url, 256*1024), detailed)) } }
            .distinctBy { sha256(Base64.encodeToString(it.png, Base64.NO_WRAP)) }.take(4).toList()
    }
    private fun <T> attempt(block: () -> T): T? = try { block() }
        catch (e: java.util.concurrent.CancellationException) { throw e }
        catch (_: Exception) { null }
    fun normalize(raw: ByteArray, detailed: Boolean = false): ByteArray {
        if (raw.size > 256*1024) throw TestFailure("Bild ist zu groß.")
        val image = IconImage.decode(raw)
        return normalizeBitmap(image, detailed)
    }
    internal fun normalizeFile(raw: ByteArray, detailed: Boolean): ByteArray = normalizeBitmap(IconImage.decodeFile(raw), detailed)

    private fun normalizeBitmap(bitmap: Bitmap, detailed: Boolean = false): ByteArray {
        val limit = if (detailed) DETAILED_LIMIT else LIMIT
        try {
            val edges = if (detailed) listOf(DETAILED_EDGE, 160, 128, 96).map { minOf(it, bitmap.width) }.distinct()
                else listOf(32)
            for (edge in edges) {
                val scaled = Bitmap.createScaledBitmap(bitmap, edge, edge, true)
                try {
                    val rgba = scaled.copy(Bitmap.Config.ARGB_8888, false) ?: throw TestFailure("Bild konnte nicht umgewandelt werden.")
                    try {
                        val out = ByteArrayOutputStream()
                        if (!rgba.compress(Bitmap.CompressFormat.PNG, 100, out)) throw TestFailure("Bild konnte nicht umgewandelt werden.")
                        if (out.size() <= limit) return out.toByteArray()
                    } finally { if (rgba !== scaled) rgba.recycle() }
                } finally { if (scaled !== bitmap) scaled.recycle() }
            }
            throw TestFailure("Logo ist zu groß.")
        } finally { bitmap.recycle() }
    }
    fun operation(store: JsonObject, website: String?, png: ByteArray?) = obj("store.logo.set", "id" to store.text("id"),
        "expected_revision" to store.number("revision"), "website" to website?.let { LogoWeb.address(it).toASCIIString() },
        "png_base64" to png?.let { Base64.encodeToString(it, Base64.NO_WRAP) })
    fun reference(store: JsonObject): JsonObject? = store.get("logo")?.takeUnless { it.isJsonNull }?.asJsonObject
    fun validReference(ref: JsonObject): Boolean = LogoReference.valid(ref)
    fun verify(ref: JsonObject, bytes: ByteArray): Boolean = ref.keySet() == setOf("path", "bytes", "sha256") &&
        ref.text("sha256").matches(Regex("[0-9a-f]{64}")) && ref.text("path") == "catalog/logo-${ref.text("sha256")}.png" &&
        ref.number("bytes") in 1..LIMIT && ref.number("bytes") == bytes.size.toLong() &&
        java.security.MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) } == ref.text("sha256")
}
