package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class IoDiagnosticsTest {
    @Test fun networkFailureNamesRoleAndWhitelistedKindWithoutPrivateValues() {
        val wire=DiagnosticWire(Wire {_,_,_,_->throw java.net.SocketTimeoutException("https://private.invalid SECRET PATH")})
        try {
            wire.request("GET","https://private.invalid/remote.php/dav/files/private/Synthetic/catalog/current.json",mapOf("Authorization" to "PRIVATE"),null)
            fail("expected")
        } catch(e:TransportIoFailure) {
            assertEquals(RequestRole.CATALOG,e.role);assertEquals(IoKind.TIMEOUT,e.kind)
            assertFalse(e.toString().contains("private.invalid"));assertFalse(e.toString().contains("SECRET"))
            assertNull(e.cause)
        }
    }
    @Test fun responseStatusesAndRetryAfterRemainUnchanged() {
        val reply=Reply(423,"",retryAfterMillis=5_000)
        assertSame(reply,DiagnosticWire(Wire {_,_,_,_->reply}).request("GET","https://example.invalid/state/current.json",emptyMap(),null))
    }
    @Test fun cacheWarningContainsNoKeyPathOrPayloadAndProtocolErrorsStillFailClosed() {
        val raw=object:ResourceStore {
            override fun get(key:String):String?=throw java.io.FileNotFoundException("PRIVATE PATH")
            override fun put(key:String,raw:String) {throw java.io.SyncFailedException("PRIVATE TOKEN")}
        }
        val cache=raw.resilient()
        assertNull(cache.get("PRIVATE KEY"));assertEquals(CacheAction.READ,cache.warning!!.action)
        cache.put("PRIVATE KEY","PRIVATE PAYLOAD");assertEquals(IoKind.SYNC,cache.warning!!.kind)
        assertFalse(cache.warning!!.describe().contains("PRIVATE"))
        cache.clearWarning();assertNull(cache.warning)
        val invalid=object:ResourceStore {
            override fun get(key:String):String?=throw ProtocolFormatFailure()
            override fun put(key:String,raw:String) {}
        }
        assertThrows(ProtocolFormatFailure::class.java) {invalid.resilient().get("key")}
    }
}
