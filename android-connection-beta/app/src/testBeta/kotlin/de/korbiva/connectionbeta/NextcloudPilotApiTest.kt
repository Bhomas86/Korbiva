package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test

class NextcloudPilotApiTest {
    private val secret = LoginSecret("https://example.invalid/cloud", "existing", "account", "token")
    private fun envelope(data: String) = """{"ocs":{"meta":{"status":"ok"},"data":$data}}"""
    private fun batch() = PilotBatch.of((1..8).map { PilotOperation("%032x".format(it), it, 0, true) })

    @Test fun eightOperationsUseOneScopedPostAndPersistTheExactRetryBody() {
        val batch = batch()
        val restored = PilotBatch.parse(batch.body)
        var sends = 0
        val api = NextcloudPilotApi(secret, Wire { method, url, headers, body ->
            sends++
            assertEquals("POST", method)
            assertEquals("https://example.invalid/cloud/ocs/v2.php/apps/korbiva_pilot/api/v1/checks?format=json", url)
            assertEquals("true", headers["OCS-APIRequest"])
            assertEquals("application/json", headers["Content-Type"])
            assertEquals("Basic YWNjb3VudDp0b2tlbg==", headers["Authorization"])
            assertEquals(batch.body, body)
            val results = batch.operations.joinToString(",") {
                """{"id":"${it.id}","status":"confirmed","item":{"id":${it.item},"checked":true,"revision":1}}"""
            }
            Reply(200, envelope("""{"version":8,"results":[$results]}"""))
        })
        val first = api.send(batch)
        assertEquals(8, first.count { it.status == "confirmed" })
        assertEquals(1, sends)
        assertEquals(first, api.send(restored))
        assertEquals(2, sends)
    }

    @Test fun unboundReceiptCannotBeCountedAsAConfirmation() {
        val batch = PilotBatch.of(listOf(PilotOperation("a".repeat(32), 1, 0, true)))
        val api = NextcloudPilotApi(secret, Wire { _, _, _, _ ->
            Reply(200, envelope("""{"version":1,"results":[{"id":"${"b".repeat(32)}","status":"confirmed","item":{"id":1,"checked":true,"revision":1}}]}"""))
        })
        assertThrows(ProtocolFormatFailure::class.java) { api.send(batch) }
    }

    @Test fun serverDenialRemainsAnHttpErrorAndDoesNotInterpretErrorBody() {
        val api = NextcloudPilotApi(secret, Wire { _, _, _, _ -> Reply(403, "PRIVATE") })
        val error = assertThrows(HttpFailure::class.java) { api.snapshot() }
        assertEquals(403, error.status)
        assertFalse(error.toString().contains("PRIVATE"))
    }

    @Test fun listAndVersionAreSeparateReads() {
        val paths = mutableListOf<String>()
        val api = NextcloudPilotApi(secret, Wire { method, url, _, _ ->
            assertEquals("GET", method)
            paths += url.substringAfter("/api/v1/")
            val items = (1..8).joinToString(",") { """{"id":$it,"name":"Test $it","checked":false,"revision":0}""" }
            Reply(200, envelope(if (url.endsWith("version?format=json")) """{"version":12}""" else """{"version":12,"items":[$items]}"""))
        })
        assertEquals(12L, api.version())
        assertEquals(8, api.snapshot().items.size)
        assertEquals(listOf("version?format=json", "list?format=json"), paths)
    }
}
