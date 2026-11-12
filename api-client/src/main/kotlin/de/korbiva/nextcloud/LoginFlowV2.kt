package de.korbiva.nextcloud

import java.net.URI
import java.net.URLEncoder
import java.time.Clock
import kotlinx.serialization.json.JsonObject

/**
 * Login Flow v2 uses the default browser. The Android UI owns browser launching and foreground
 * polling; this class never launches a WebView, never stores a password and never polls in background.
 */
class LoginFlowV2(
    private val endpoint: NextcloudEndpoint,
    private val transport: HttpTransport,
    private val clock: Clock = Clock.systemUTC()
) {
    class Session internal constructor(
        val browserUrl: String,
        val pollUrl: String,
        val pollToken: String,
        val startedAtMillis: Long
    ) {
        override fun toString() = "LoginFlowSession(REDACTED)"
    }

    sealed interface PollResult {
        data object Pending : PollResult
        class Authorized(val credentials: NextcloudCredentials) : PollResult {
            override fun toString() = "Authorized(REDACTED)"
        }
    }

    fun begin(): Session {
        val response = transport.execute(
            WireRequest(
                method = "POST",
                url = endpoint.url("index.php/login/v2"),
                headers = mapOf(
                    "Accept" to "application/json",
                    "Content-Type" to "application/x-www-form-urlencoded",
                    "User-Agent" to "Korbiva Android"
                ),
                body = ""
            )
        )
        val root = parseJson(response).asObject()
        val loginUrl = root.requiredString("login")
        val poll = (root["poll"] as? JsonObject)
            ?: throw NextcloudProtocolException("Nextcloud Login Flow: poll fehlt")
        val pollUrl = poll.requiredString("endpoint")
        val token = poll.requiredString("token")
        require(endpoint.sameOriginAndPrefix(loginUrl) && endpoint.sameOriginAndPrefix(pollUrl)) {
            "Nextcloud hat eine Anmeldung außerhalb der Serveradresse zurückgegeben."
        }
        require(URI(pollUrl).path.endsWith("/login/v2/poll") && URI(pollUrl).query == null) {
            "Unerwarteter Poll-Endpunkt"
        }
        return Session(loginUrl, pollUrl, token, clock.millis())
    }

    /** Call only while login UI is open; a 404 is normal until the browser authorizes access. */
    fun poll(session: Session): PollResult {
        if (clock.millis() - session.startedAtMillis >= 20L * 60L * 1000L) {
            throw NextcloudProtocolException("Anmeldung abgelaufen; bitte erneut beginnen.")
        }
        require(endpoint.sameOriginAndPrefix(session.pollUrl)) { "Unbekannter Login-Endpunkt" }
        val body = "token=" + URLEncoder.encode(session.pollToken, "UTF-8")
        val response = transport.execute(
            WireRequest(
                method = "POST",
                url = session.pollUrl,
                headers = mapOf(
                    "Content-Type" to "application/x-www-form-urlencoded",
                    "Accept" to "application/json",
                    "User-Agent" to "Korbiva Android"
                ),
                body = body
            )
        )
        if (response.status == 404) return PollResult.Pending
        val payload = parseJson(response).asObject()
        val server = NextcloudEndpoint.parse(payload.requiredString("server"))
        require(server.baseUrl == endpoint.baseUrl) { "Unerwarteter Nextcloud-Server" }
        return PollResult.Authorized(
            NextcloudCredentials(
                endpoint = server,
                loginName = payload.requiredString("loginName"),
                appPassword = payload.requiredString("appPassword")
            )
        )
    }
}
