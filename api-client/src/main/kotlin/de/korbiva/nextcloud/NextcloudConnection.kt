package de.korbiva.nextcloud

import java.net.URI
import java.util.Base64

/** Base URL including an optional Nextcloud installation prefix. Never hardcode a private server. */
class NextcloudEndpoint private constructor(val baseUrl: String) {
    private val uri = URI(baseUrl)

    companion object {
        fun parse(value: String): NextcloudEndpoint {
            val input = value.trim()
            val parsed = try { URI(input) } catch (_: Exception) {
                throw IllegalArgumentException("Ungültige Nextcloud-Adresse")
            }
            require(parsed.scheme.equals("https", true) && parsed.host != null &&
                parsed.userInfo == null && parsed.query == null && parsed.fragment == null) {
                "Eine gültige HTTPS-Nextcloud-Adresse ohne Zugangsdaten ist erforderlich."
            }
            val rawPath = parsed.rawPath.orEmpty().trimEnd('/')
            require(!rawPath.split('/').any { it == "." || it == ".." } && !rawPath.contains("//")) {
                "Ungültiger Serverpfad"
            }
            val prefix = if (rawPath.endsWith("/index.php")) rawPath.removeSuffix("/index.php") else rawPath
            val canonical = "https://" + parsed.rawAuthority + prefix
            return NextcloudEndpoint(canonical)
        }
    }

    fun url(relativePath: String): String {
        require(relativePath.isNotBlank() && !relativePath.startsWith('/') &&
            !relativePath.contains("..") && !relativePath.contains('?') &&
            !relativePath.contains('#')) { "Ungültiger API-Pfad" }
        return baseUrl + "/" + relativePath
    }

    fun sameOriginAndPrefix(url: String): Boolean {
        val other = try { URI(url) } catch (_: Exception) { return false }
        if (!other.scheme.equals("https", true) || !other.host.equals(uri.host, true) ||
            (if (other.port < 0) 443 else other.port) != (if (uri.port < 0) 443 else uri.port) ||
            other.userInfo != null || other.fragment != null) return false
        val basePath = uri.rawPath.orEmpty().trimEnd('/')
        val otherPath = other.rawPath.orEmpty()
        return basePath.isEmpty() || otherPath.startsWith(basePath + "/")
    }
}

/** This object must never be logged or stored in plaintext. Android must supply a Keystore-backed store. */
class NextcloudCredentials(
    val endpoint: NextcloudEndpoint,
    val loginName: String,
    val appPassword: String
) {
    init {
        require(loginName.isNotBlank() && !loginName.contains(':'))
        require(appPassword.isNotBlank())
    }

    fun authorizationHeader(): String {
        val encoded = Base64.getEncoder()
            .encodeToString((loginName + ":" + appPassword).toByteArray(Charsets.UTF_8))
        return "Basic " + encoded
    }

    override fun toString() = "NextcloudCredentials(REDACTED)"
}

/** Platform adapter: Android implementation must use Keystore-backed encryption and disable credential backups. */
interface CredentialsStore {
    fun load(): NextcloudCredentials?
    fun save(credentials: NextcloudCredentials)
    fun clear()
}

/** No token or response payload included in exception messages. */
class NextcloudHttpException(val status: Int, reason: String) :
    RuntimeException("Nextcloud HTTP " + status + ": " + reason)

class NextcloudProtocolException(message: String) : RuntimeException(message)
