package de.korbiva.connectionbeta

import kotlinx.coroutines.runBlocking
import org.junit.Test
import org.junit.Assert.*

class DavTransportTest {
    private val secret = LoginSecret("https://cloud.example.test", "Test Shared/Sync", "login-alias", "artificial-password")
    private val item = OutboxItem("a".repeat(32), "scope", "b".repeat(32), 7, "{\"immutable\":true}".toByteArray())
    @Test fun uploadIsCreateOnlyAndNeverUsesLoginAliasForDavPath() = runBlocking {
        val transport = NextcloudDavTransport(secret, "verified-uid", Wire { method, url, headers, body ->
            assertEquals("PUT", method)
            assertTrue(url.contains("/files/verified-uid/Test%20Shared/Sync/inbox/"))
            assertTrue(url.endsWith("/000000000007_${item.id}.json"))
            assertEquals("*", headers["If-None-Match"]); assertEquals(String(item.bytes), body)
            Reply(201, "")
        })
        transport.submit(item)
    }
    @Test fun preconditionFailureIsAcceptedOnlyForIdenticalExistingBytes() = runBlocking {
        val calls = mutableListOf<String>()
        val transport = NextcloudDavTransport(secret, "uid", Wire { method, _, _, _ ->
            calls.add(method); if (method == "PUT") Reply(412, "") else Reply(200, String(item.bytes))
        })
        transport.submit(item); assertEquals(listOf("PUT", "GET"), calls)
        val wrong = NextcloudDavTransport(secret, "uid", Wire { method, _, _, _ -> if (method == "PUT") Reply(412, "") else Reply(200, "other bytes") })
        try { wrong.submit(item); fail() } catch (_: TestFailure) { }
    }
    @Test fun overwriteStatusIsNotAValidCreationAndUncertaintyKeepsOriginalBytes() = runBlocking {
        for (status in listOf(200, 204, 302, 401, 429, 503)) {
            val original = item.bytes.copyOf()
            val transport = NextcloudDavTransport(secret, "uid", Wire { _, _, _, _ -> Reply(status, "") })
            try { transport.submit(item); fail("HTTP $status must not confirm a new upload") } catch (e: HttpFailure) { assertEquals(status, e.status) }
            assertArrayEquals(original, item.bytes)
        }
    }
    @Test fun receipt404IsPendingAndForeignIdsCannotEscapeTheirDirectories() = runBlocking {
        var requests = 0
        val transport = NextcloudDavTransport(secret, "uid", Wire { method, url, _, _ -> requests++; assertEquals("GET", method); assertTrue(url.contains("/receipts/")); Reply(404, "") })
        assertNull(transport.receipt(item)); assertEquals(1, requests)
        try { transport.receipt(item.copy(device = "../other")); fail() } catch (_: TestFailure) { }
        assertEquals(1, requests)
    }
    @Test fun accessDenialMustNotBeTreatedAsAnEmptyReceipt() = runBlocking {
        val transport = NextcloudDavTransport(secret, "uid", Wire { _, _, _, _ -> Reply(403, "") })
        try { transport.receipt(item); fail() } catch (e: HttpFailure) { assertEquals(403, e.status) }
    }
}
