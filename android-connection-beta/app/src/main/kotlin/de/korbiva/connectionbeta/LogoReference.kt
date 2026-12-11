package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.net.URI

/** Pure contract validation, also compiled by the actual Java11 regression. */
object LogoReference {
    const val MAX_BYTES = 8192
    fun valid(ref: JsonObject): Boolean = ref.keySet() == setOf("path", "bytes", "sha256") &&
        ref.text("sha256").matches(Regex("[0-9a-f]{64}")) && ref.text("path") == "catalog/logo-${ref.text("sha256")}.png" && ref.number("bytes") in 1..MAX_BYTES
    fun website(text: String): URI {
        val input = text.trim()
        val address = if (Regex("^[a-zA-Z][a-zA-Z0-9+.-]*://").containsMatchIn(input)) input else "https://$input"
        val uri = runCatching { URI(address) }.getOrElse { throw TestFailure("Bitte eine öffentliche HTTPS-Website eingeben.") }
        if (uri.scheme != "https" || uri.host.isNullOrBlank() || uri.rawUserInfo != null ||
            uri.port !in listOf(-1,443) || uri.fragment != null || uri.toASCIIString().length > 512 ||
            uri.host.contains(':') || uri.host.matches(Regex("[0-9.]+")) || !uri.host.contains('.'))
            throw TestFailure("Bitte eine öffentliche HTTPS-Website ohne Zugangsdaten eingeben.")
        return uri
    }
}
