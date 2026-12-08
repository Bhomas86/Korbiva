package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import java.time.Instant

class NextcloudNativeApiTest {
    private val secret = LoginSecret("https://example.invalid/cloud", "shared-folder", "account", "token")
    private val data = """
        {"version":1482,"stores_count":6,"open_count":1,"closed_count":1,
         "open_items":[{"name":"Äpfel","quantity":"2.1","unit":"kg","store":null}],
         "recent_trips":[{"store":"Markt","finished_at":"2026-12-07T08:13:52.123456+00:00"}]}
    """.trimIndent()

    private fun envelope(data: String) = """{"ocs":{"meta":{"status":"ok"},"data":$data}}"""

    @Test fun overviewUsesExistingCredentialsAndReadsNativeShoppingData() {
        var requests = 0
        val api = NextcloudNativeApi(secret, Wire { method, url, headers, body ->
            requests++
            assertEquals("GET", method)
            assertEquals("https://example.invalid/cloud/ocs/v2.php/apps/korbiva/api/v1/overview?format=json", url)
            assertEquals("Basic YWNjb3VudDp0b2tlbg==", headers["Authorization"])
            assertEquals("true", headers["OCS-APIRequest"])
            assertNull(body)
            Reply(200, envelope(data))
        })
        val result = api.overview()
        assertEquals(1, requests)
        assertEquals(1482L, result.version)
        assertEquals(6L, result.storesCount)
        assertEquals(listOf(NativeOpenItem("Äpfel", "2.1", "kg", null)), result.openItems)
        assertEquals(listOf(NativeClosedTrip("Markt", Instant.parse("2026-12-07T08:13:52.123456Z"))), result.recentTrips)
    }

    @Test fun groupDenialDoesNotExposeTheResponseBody() {
        val api = NextcloudNativeApi(secret, Wire { _, _, _, _ -> Reply(403, "Private Inhalte") })
        val error = assertThrows(HttpFailure::class.java) { api.overview() }
        assertEquals(403, error.status)
        assertFalse(error.toString().contains("Private Inhalte"))
    }

    @Test fun malformedItemAndInconsistentCountsAreRejected() {
        for (invalid in listOf(
            data.replace("\"2.1\"", "\"NaN\""),
            data.replace("\"store\":null", "\"store\":12"),
            data.replace("\"closed_count\":1", "\"closed_count\":2"),
            data.replace("2026-12-07T08:13:52.123456+00:00", "falsch")
        )) {
            val api = NextcloudNativeApi(secret, Wire { _, _, _, _ -> Reply(200, envelope(invalid)) })
            assertThrows(ProtocolFormatFailure::class.java) { api.overview() }
        }
    }
}
