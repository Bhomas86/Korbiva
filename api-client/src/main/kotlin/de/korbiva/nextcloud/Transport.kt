package de.korbiva.nextcloud

import java.net.URL
import javax.net.ssl.HttpsURLConnection

data class WireRequest(
    val method: String,
    val url: String,
    val headers: Map<String, String> = emptyMap(),
    val body: String? = null
)

data class WireResponse(val status: Int, val body: String)

/** Inject a fake in unit tests. HTTP redirects are disabled: never forward Basic Auth. */
fun interface HttpTransport {
    fun execute(request: WireRequest): WireResponse
}

class UrlConnectionTransport(
    private val connectTimeoutMs: Int = 10_000,
    private val readTimeoutMs: Int = 15_000
) : HttpTransport {
    override fun execute(request: WireRequest): WireResponse {
        require(request.url.startsWith("https://", ignoreCase = true))
        require(request.method == "GET" || request.method == "POST") {
            "Schreibmethoden sind in der API-Vorbereitung nicht aktiviert."
        }
        val connection = URL(request.url).openConnection() as HttpsURLConnection
        connection.instanceFollowRedirects = false
        connection.requestMethod = request.method
        connection.connectTimeout = connectTimeoutMs
        connection.readTimeout = readTimeoutMs
        connection.useCaches = false
        for ((name, value) in request.headers) connection.setRequestProperty(name, value)
        try {
            if (request.body != null) {
                require(request.method == "POST")
                connection.doOutput = true
                val bytes = request.body.toByteArray(Charsets.UTF_8)
                connection.outputStream.use { it.write(bytes) }
            }
            val status = connection.responseCode
            if (status !in 200..299) return WireResponse(status, "")
            val body = connection.inputStream.use { stream ->
                val maxBytes = 2_097_152
                val bytes = stream.readNBytes(maxBytes + 1)
                if (bytes.size > maxBytes) throw NextcloudProtocolException("Serverantwort ist zu groß")
                bytes.toString(Charsets.UTF_8)
            }
            return WireResponse(status, body)
        } finally {
            connection.disconnect()
        }
    }
}
