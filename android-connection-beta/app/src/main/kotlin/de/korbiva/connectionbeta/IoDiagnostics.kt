package de.korbiva.connectionbeta

import java.io.IOException
import java.net.URI

/** Fixed classes/roles only. Never export exception messages, URLs or file paths. */
enum class IoKind(val label: String) {
    TIMEOUT("Zeitüberschreitung"), TLS("TLS-Verbindung"), DNS("Namensauflösung"),
    CONNECT("Verbindungsaufbau"), SOCKET("Netzwerkverbindung"), END_OF_STREAM("Verbindung vorzeitig beendet"),
    FILE_MISSING("Dateizugriff"), ATOMIC_MOVE("Atomare Dateiübernahme"), FILE_SYSTEM("Dateisystem"),
    SYNC("Dateisynchronisierung"), ENCODING("Zeichenkodierung"), OTHER("Ein-/Ausgabe");
    companion object {
        fun of(error: IOException): IoKind = when(error) {
            is java.net.SocketTimeoutException -> TIMEOUT
            is javax.net.ssl.SSLException -> TLS
            is java.net.UnknownHostException -> DNS
            is java.net.ConnectException -> CONNECT
            is java.net.SocketException -> SOCKET
            is java.io.EOFException -> END_OF_STREAM
            is java.io.FileNotFoundException -> FILE_MISSING
            is java.nio.file.AtomicMoveNotSupportedException -> ATOMIC_MOVE
            is java.nio.file.FileSystemException -> FILE_SYSTEM
            is java.io.SyncFailedException -> SYNC
            is java.nio.charset.CharacterCodingException -> ENCODING
            else -> OTHER
        }
    }
}

enum class RequestRole(val label: String) {
    ACCOUNT("Konto prüfen"), STATE("Serverstand lesen"), CATALOG("Stammdaten lesen"),
    ARCHIVE("Archiv lesen"), RECEIPT("Auftragsbestätigung lesen"), INBOX("Auftrag übertragen oder prüfen"),
    ENROLLMENT("Geräteanmeldung"), MAINTENANCE("Workerstatus lesen"), LOGIN("Nextcloud-Anmeldung"), OTHER("Serveranfrage");
    companion object {
        fun of(url: String): RequestRole {
            val path=runCatching { URI(url).path }.getOrNull() ?: return OTHER
            return when {
                path.endsWith("/state/maintenance.json") -> MAINTENANCE
                path.endsWith("/state/current.json") -> STATE
                path.endsWith("/catalog/current.json") -> CATALOG
                path.contains("/archive/") -> ARCHIVE
                path.contains("/receipts/") -> RECEIPT
                path.contains("/inbox/") -> INBOX
                path.contains("/Korbiva-Anmeldung/") || path.endsWith("/Korbiva-Anmeldung") -> ENROLLMENT
                path.endsWith("/cloud/user") -> ACCOUNT
                path.contains("/login/") -> LOGIN
                else -> OTHER
            }
        }
    }
}
class TransportIoFailure(val role: RequestRole, val kind: IoKind) : IOException("${role.label} · ${kind.label}")

class DiagnosticWire(private val delegate: Wire) : Wire {
    override fun request(method: String,url: String,headers: Map<String,String>,body: String?): Reply = try {
        delegate.request(method,url,headers,body)
    } catch(e: TransportIoFailure) { throw e }
    catch(e: IOException) { throw TransportIoFailure(RequestRole.of(url),IoKind.of(e)) }
}
internal fun Wire.diagnosed(): Wire = if(this is DiagnosticWire) this else DiagnosticWire(this)
