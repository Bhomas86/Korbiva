package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.IOException

class NextcloudNativeWriteApiTest {
    @get:Rule val directory = TemporaryFolder()

    private val secret = LoginSecret("https://example.invalid/cloud", "shared-folder", "account", "token")
    private val id = "a".repeat(32)
    private val entry = NativeWriteEntry(id, 7, NativeOpenItem("Wasser", "2500", "ml", "Markt"))

    private fun envelope(data: String, status: Int = 200): Reply {
        val label = if (status == 200) "ok" else "failure"
        return Reply(status, """{"ocs":{"meta":{"status":"$label","statuscode":$status},"data":$data}}""")
    }

    private fun item(revision: Long, quantity: String?) =
        """{"id":"$id","revision":$revision,"name":"Wasser","quantity":${quantity?.let { "\"$it\"" } ?: "null"},"unit":"ml","store":"Markt"}"""

    @Test fun readAndWriteUseTheExistingLoginAndOneCanonicalOperation() {
        val operation = NativeWriteOperation.create(entry, "2600,5")
        val wire = Wire { method, url, headers, body ->
            assertEquals("Basic YWNjb3VudDp0b2tlbg==", headers["Authorization"])
            assertTrue(url.startsWith("https://example.invalid/cloud/ocs/v2.php/apps/korbiva/api/v1/write-test"))
            if (method == "GET") {
                assertEquals("https://example.invalid/cloud/ocs/v2.php/apps/korbiva/api/v1/write-test?format=json", url)
                assertNull(body)
                envelope("""{"source_version":1482,"entry":${item(7, "2500")}}""")
            } else {
                assertEquals("POST", method)
                assertTrue(url.endsWith("/write-test/quantity?format=json"))
                assertEquals("application/json", headers["Content-Type"])
                val sent = StrictJson.parse(body!!).ocsObject("operation")
                assertEquals("2600.5", sent.text("quantity"))
                assertEquals(id, sent.text("entry_id"))
                assertEquals(7, sent.number("expected_revision"))
                envelope("""{"id":"${operation.id}","status":"confirmed","entry":${item(8, "2600.5")}}""")
            }
        }
        val api = NextcloudNativeWriteApi(secret, wire)
        assertEquals(NativeWriteSnapshot(1482, entry), api.snapshot())
        assertEquals(NativeWriteReceipt(NativeWriteOutcome.CONFIRMED, 8), api.send(operation))
    }

    @Test fun anUnclearResultSurvivesReopeningAndIsRetriedWithIdenticalBytes() {
        val directory = directory.newFolder()
        val outbox = NativeWriteOutbox(directory, secret.base, "account")
        val operation = NativeWriteOperation.create(entry, "")
        val retry = NextcloudNativeWriteApi(secret, Wire { _, _, _, body ->
            assertEquals(operation.body, outbox.load()?.body)
            assertEquals(operation.body, body)
            throw IOException("Artificial lost response")
        })
        outbox.reserve(operation)
        assertThrows(IllegalStateException::class.java) { outbox.reserve(NativeWriteOperation.create(entry, "1")) }
        assertThrows(IOException::class.java) { outbox.send(retry, operation) }
        assertNull(NativeWriteOutbox(directory, secret.base, "other-account").load())
        assertNull(NativeWriteOutbox(directory, "https://other.invalid", "account").load())

        val reopened = NativeWriteOutbox(directory, secret.base, "account")
        val saved = reopened.load()!!
        assertEquals(operation.id, saved.id)
        assertEquals(operation.body, saved.body)
        val api = NextcloudNativeWriteApi(secret, Wire { _, _, _, body ->
            assertEquals(operation.body, body)
            envelope("""{"id":"${operation.id}","status":"confirmed","entry":${item(8, null)}}""")
        })
        assertEquals(NativeWriteReceipt(NativeWriteOutcome.CONFIRMED, 8), reopened.send(api, saved))
        assertNull(reopened.load())
    }

    @Test fun aCorrelatedConflictClearsThePendingOperationButAProxyOrForeignReplyDoesNot() {
        val outbox = NativeWriteOutbox(directory.newFolder(), secret.base, "account")
        val operation = NativeWriteOperation.create(entry, "2600")
        outbox.reserve(operation)
        for (invalid in listOf(
            Reply(409, "<html>proxy conflict</html>"),
            envelope("""{"id":"${"b".repeat(32)}","status":"revision_conflict","entry":${item(8, "2700")}}""", 409),
            envelope("""{"id":"${operation.id}","status":"confirmed","entry":${item(8, "2700")}}""")
        )) {
            val api = NextcloudNativeWriteApi(secret, Wire { _, _, _, _ -> invalid })
            assertThrows(ProtocolFormatFailure::class.java) { outbox.send(api, operation) }
            assertEquals(operation.body, outbox.load()?.body)
        }
        val conflict = NextcloudNativeWriteApi(secret, Wire { _, _, _, _ ->
            envelope("""{"id":"${operation.id}","status":"revision_conflict","entry":${item(8, "2700")}}""", 409)
        })
        assertEquals(NativeWriteReceipt(NativeWriteOutcome.REVISION_CONFLICT, 8), outbox.send(conflict, operation))
        assertNull(outbox.load())
    }

    @Test fun deniedAccessPreservesThePendingOperation() {
        val outbox = NativeWriteOutbox(directory.newFolder(), secret.base, "account")
        val operation = NativeWriteOperation.create(entry, "2600")
        outbox.reserve(operation)
        val api = NextcloudNativeWriteApi(secret, Wire { _, _, _, _ -> Reply(403, "Ignored") })
        assertEquals(403, assertThrows(HttpFailure::class.java) { outbox.send(api, operation) }.status)
        assertEquals(operation.body, outbox.load()?.body)
    }
}
