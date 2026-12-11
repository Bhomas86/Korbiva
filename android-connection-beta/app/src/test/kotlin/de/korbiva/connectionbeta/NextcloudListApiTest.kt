package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.Rule
import java.io.IOException

class NextcloudListApiTest {
    @get:Rule val folder = TemporaryFolder()
    private val secret = LoginSecret("https://example.invalid", "", "sample-account", "token")
    private val dataset = "a".repeat(64)

    @Test fun listUsesNativeEndpointWithoutSyncFolder() {
        val api = NextcloudListApi(secret, Wire { method, url, headers, body ->
            assertEquals("GET", method)
            assertEquals("https://example.invalid/ocs/v2.php/apps/korbiva/api/v1/list?format=json", url)
            assertEquals("true", headers["OCS-APIRequest"])
            assertNull(body)
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":{"dataset":"$dataset","version":0,"items":[]}}}""")
        })
        assertEquals(NativeList(dataset, 0, emptyList()), api.read())
    }

    @Test fun lostResponseReusesIdenticalRequestAndValidatesReceiptBeforeClearing() {
        val file = NativePendingRequest(folder.root, secret.base, "sample-account", "native-list-", 2048)
        val body = NextcloudListApi.addition(dataset, "Äpfel")
        val id = StrictJson.parse(body).text("id")
        file.reserve(body)
        val lost = NextcloudListApi(secret, Wire { _, _, _, _ -> throw IOException("Uncertain") })
        assertThrows(IOException::class.java) { file.send(body) { lost.add(body) } }
        assertEquals(body, file.load())

        val reopened = NativePendingRequest(folder.root, secret.base, "sample-account", "native-list-", 2048)
        val confirmed = NextcloudListApi(secret, Wire { method, url, headers, posted ->
            assertEquals("POST", method)
            assertTrue(url.endsWith("/list/items?format=json"))
            assertEquals("application/json", headers["Content-Type"])
            assertEquals(body, posted)
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":{"id":"$id","status":"confirmed","version":1}}}""")
        })
        assertEquals(NativeListReceipt("confirmed", 1), reopened.send(body) { confirmed.add(body) })
        assertNull(reopened.load())
    }
}
