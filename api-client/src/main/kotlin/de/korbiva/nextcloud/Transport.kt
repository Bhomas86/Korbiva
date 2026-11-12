package de.korbiva.nextcloud

import java.net.URL
import java.io.ByteArrayOutputStream
import javax.net.ssl.HttpsURLConnection

class WireRequest(
    val method: String,
    val url: String,
    val headers: Map<String, String> = emptyMap(),
    val body: String? = null
) {
    override fun toString(): String = "WireRequest(REDACTED)"
}

class WireResponse(val status: Int, val body: String) {
    override fun toString(): String = "WireResponse(status=" + status + ", body=REDACTED)"
}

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
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(8192)
                var size = 0
                while (true) {
                    val read = stream.read(buffer)
                    if (read < 0) break
                    size += read
                    if (size > maxBytes) throw NextcloudProtocolException("Serverantwort ist zu groß")
                    output.write(buffer, 0, read)
                }
                output.toString("UTF-8")
            }
            return WireResponse(status, body)
        } finally {
            connection.disconnect()
        }
    }
}
