package de.korbiva.connectionbeta

import android.util.Base64
import com.google.gson.JsonObject
import java.io.ByteArrayOutputStream
import java.net.URL
import javax.net.ssl.HttpsURLConnection

/** Authenticated reads only, exact content-addressed catalog path, no redirects. */
object LogoFiles {
    fun read(secret: LoginSecret, uid: String, dataset: String, ref: JsonObject,
             resources: ResourceStore, active: () -> Boolean): ByteArray {
        val digest = ref.text("sha256")
        if (!digest.matches(Regex("[0-9a-f]{64}")) || ref.text("path") != "catalog/logo-$digest.png" || ref.number("bytes") !in 1..StoreLogos.LIMIT)
            throw TestFailure("Ungültige Logoreferenz.")
        val key = sha256(listOf(secret.base, uid, secret.folder, dataset, ref.text("path"), digest).joinToString("\u0000"))
        resources.get(key)?.let { encoded ->
            runCatching { if (encoded.length > 10924) throw TestFailure("Logocache ist zu groß."); Base64.decode(encoded, Base64.NO_WRAP) }.getOrNull()?.let { cached ->
                if (StoreLogos.verify(ref, cached)) return cached
            }
        }
        if (!active()) throw java.util.concurrent.CancellationException()
        val root = Addresses.snapshot(secret.base, uid, secret.folder).removeSuffix("state/current.json")
        val connection = URL(root + ref.text("path")).openConnection() as HttpsURLConnection
        try {
            connection.instanceFollowRedirects = false; connection.useCaches = false
            connection.connectTimeout = 12_000; connection.readTimeout = 12_000
            connection.setRequestProperty("Authorization", "Basic " + Base64.encodeToString(
                "${secret.login}:${secret.password}".toByteArray(Charsets.UTF_8), Base64.NO_WRAP))
            connection.setRequestProperty("Accept", "image/png")
            if (connection.responseCode != 200 || connection.contentLengthLong > StoreLogos.LIMIT) throw TestFailure("Logo nicht verfügbar.")
            val out = ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(1024)
                while (true) {
                    if (!active()) throw java.util.concurrent.CancellationException()
                    val n = input.read(buffer); if (n < 0) break
                    if (out.size()+n > StoreLogos.LIMIT) throw TestFailure("Logo ist zu groß.")
                    out.write(buffer, 0, n)
                }
            }
            val raw = out.toByteArray()
            if (!StoreLogos.verify(ref, raw)) throw TestFailure("Logoprüfsumme stimmt nicht überein.")
            resources.put(key, Base64.encodeToString(raw, Base64.NO_WRAP))
            return raw
        } finally { connection.disconnect() }
    }
}
