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

    @Test fun browserLoginCompletesWithoutSyncFolderInNativeMode() {
        val replies = listOf(
            Reply(200, """{"poll":{"token":"poll-token","endpoint":"https://example.invalid/login/v2/poll"},"login":"https://example.invalid/login/v2/flow"}"""),
            Reply(404, ""),
            Reply(200, """{"server":"https://example.invalid","loginName":"sample-account","appPassword":"token"}"""),
        ).iterator()
        val requests = mutableListOf<Pair<String, String?>>()
        val client = NextcloudClient(Wire { method, url, _, body ->
            assertEquals("POST", method)
            requests += url to body
            replies.next()
        })

        val pending = client.begin(secret.base, "", native = true)
        assertEquals("https://example.invalid/login/v2/flow", pending.browser)
        assertEquals("", pending.folder)
        assertNull(client.poll(pending))
        val authorized = requireNotNull(client.poll(pending))
        assertEquals(secret, authorized)
        assertTrue(authorized.isNative)
        assertEquals(listOf(
            "https://example.invalid/index.php/login/v2" to "",
            "https://example.invalid/login/v2/poll" to "token=poll-token",
            "https://example.invalid/login/v2/poll" to "token=poll-token",
        ), requests)
    }

    @Test fun loginWithSyncFolderStillRequiresAValidFolder() {
        val client = NextcloudClient(Wire { _, _, _, _ -> error("Folder must be validated before the request") })
        assertThrows(TestFailure::class.java) { client.begin(secret.base, "") }
        assertThrows(TestFailure::class.java) { client.begin(secret.base, "../invalid") }
    }

    @Test fun listUsesNativeEndpointWithoutSyncFolder() {
        val api = NextcloudListApi(secret, Wire { method, url, headers, body ->
            assertEquals("GET", method)
            assertEquals("https://example.invalid/ocs/v2.php/apps/korbiva/api/v1/list/planning?format=json", url)
            assertEquals("true", headers["OCS-APIRequest"])
            assertNull(body)
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":{"dataset":"$dataset","version":0,"items":[],"stores":[],"products":[],"units":[]}}}""")
        })
        assertEquals(NativeList(dataset, 0, emptyList()), api.read())
    }

    @Test fun lostResponseReusesIdenticalRequestAndValidatesReceiptBeforeClearing() {
        val file = NativePendingRequest(folder.root, secret.base, "sample-account", "native-list-", 2048)
        val body = NextcloudListApi.command(dataset, obj("entry.add", "name" to "Äpfel", "quantity" to "0.5"))
        val id = StrictJson.parse(body).text("id")
        file.reserve(body)
        val lost = NextcloudListApi(secret, Wire { _, _, _, _ -> throw IOException("Uncertain") })
        assertThrows(IOException::class.java) { file.send(body) { lost.add(body) } }
        assertEquals(body, file.load())

        val reopened = NativePendingRequest(folder.root, secret.base, "sample-account", "native-list-", 2048)
        val confirmed = NextcloudListApi(secret, Wire { method, url, headers, posted ->
            assertEquals("POST", method)
            assertTrue(url.endsWith("/list/planning?format=json"))
            assertEquals("application/json", headers["Content-Type"])
            assertEquals(body, posted)
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":{"id":"$id","status":"confirmed","version":1}}}""")
        })
        assertEquals(NativeListReceipt("confirmed", 1), reopened.send(body) { confirmed.add(body) })
        assertNull(reopened.load())
    }
    @Test fun previousPendingItemStillUsesOriginalEndpoint() {
        val id = "b".repeat(32)
        val old = """{"dataset":"$dataset","id":"$id","name":"Äpfel"}"""
        val api = NextcloudListApi(secret, Wire { _, url, _, posted ->
            assertTrue(url.endsWith("/list/items?format=json"))
            assertEquals(old, posted)
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":{"id":"$id","status":"confirmed","version":1}}}""")
        })
        assertEquals(NativeListReceipt("confirmed", 1), api.add(old))
    }

    @Test fun logoReadUsesAuthenticatedStoreAndDigestAndRejectsChangedBytes() {
        val raw = byteArrayOf(1, 2, 3)
        val digest = java.security.MessageDigest.getInstance("SHA-256").digest(raw).joinToString("") { "%02x".format(it) }
        val ref = NativeLogo(digest, 3)
        val id = "b".repeat(32)
        assertArrayEquals(raw, ref.decode("AQID"))
        val api = NextcloudListApi(secret, Wire { method, url, headers, _ ->
            assertEquals("GET", method)
            assertTrue(url.endsWith("/list/logos/$id/$digest?format=json"))
            assertTrue(headers.containsKey("Authorization"))
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":{"sha256":"$digest","bytes":3,"png_base64":"AQIE"}}}""")
        })
        assertThrows(ProtocolFormatFailure::class.java) { api.logo(id, ref) }
    }

    @Test fun suggestionsFindUmlautsWithoutChangingCatalogueNames() {
        val products = listOf(NativeCatalogItem("a", "Äpfel"), NativeCatalogItem("b", "Brötchen"))
        assertEquals(listOf(products[0]), searchProductsByName(products, "Apfel") { it.name })
        assertEquals(listOf(products[1]), searchProductsByName(products, "Brot") { it.name })
        assertTrue(searchProductsByName(products, "Birne") { it.name }.isEmpty())
    }

    @Test fun cachedListRestoresStoreLogoMetadataWithoutAServerRequest() {
        val id = "b".repeat(32)
        val digest = "c".repeat(64)
        val raw = """{"dataset":"$dataset","version":2,"items":[],"products":[],"units":[],"stores":[{"id":"$id","name":"Markt","revision":2,"logo":{"sha256":"$digest","bytes":123}}]}"""
        val api = NextcloudListApi(secret, Wire { _, _, _, _ ->
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":$raw}}""")
        })
        val (online, saved) = api.readConfirmed()
        val offline = NextcloudListApi.cached(saved)
        assertEquals(online, offline)
        assertEquals(NativeLogo(digest, 123), offline.stores.single().logo)
    }

}
