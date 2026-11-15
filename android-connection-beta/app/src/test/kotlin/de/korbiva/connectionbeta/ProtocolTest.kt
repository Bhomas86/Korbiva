package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import com.google.gson.JsonObject
import org.junit.Assert.*
import org.junit.Test

class ProtocolTest {
    private val server = "https://cloud.example.test/nextcloud"
    private val device = "aaaaaaaaaaaa4aaa8aaaaaaaaaaaaaaa"
    private val dataset = "bbbbbbbbbbbb4bbb8bbbbbbbbbbbbbbb"
    private fun state(version: Long = 1, sequence: Long = 1, model: Int? = 1): String = JsonObject().apply {
        addProperty("schema_version", 1); addProperty("state_version", version)
        addProperty("generated_at", "2026-11-15T12:00:00Z")
        add("processed_sequences", JsonObject().apply { addProperty(device, sequence) })
        add("data", JsonObject().apply {
            for (k in listOf("stores", "products", "units", "entries", "trips", "purchased_entries", "history", "presence")) add(k, JsonArray())
            if (model != null) getAsJsonArray("history").add(JsonObject().apply {
                addProperty("record_type", "dataset"); addProperty("model_version", model); addProperty("id", dataset)
            })
        })
    }.toString()
    private fun rejects(block: () -> Unit) { assertThrows(TestFailure::class.java, block) }

    @Test fun serverRejectsCredentialsCleartextQueryFragmentAndTraversal() {
        for (s in listOf("http://cloud.example.test", "https://user:pass@cloud.example.test", "https://cloud.example.test?q=1",
            "https://cloud.example.test/#x", "https://cloud.example.test/a/../b", "https://cloud.example.test/%2e%2e", "file:///tmp", "https://cloud.example.test:99999")) rejects { Addresses.base(s) }
        assertEquals(server, Addresses.base("$server/"))
    }
    @Test fun pathsEncodeEachSegmentWithoutAllowingTraversal() {
        assertEquals("$server/remote.php/dav/files/user%40test/Unsere%20Listen/Sync/state/current.json", Addresses.snapshot(server, "user@test", "Unsere Listen/Sync"))
        for (p in listOf("", "a/../b", "a//b", "a/%2f", "a\\b", "a/./b")) rejects { Addresses.folder(p) }
    }
    @Test fun loginEndpointsCannotLeaveServerOrInstallation() {
        for (p in listOf("https://evil.example.test/poll", "http://cloud.example.test/poll", "https://cloud.example.test:444/nextcloud/poll", "https://cloud.example.test/outside")) rejects { Addresses.sameServer(server, p) }
        assertEquals("$server/login", Addresses.sameServer(server, "$server/login"))
    }
    @Test fun strictJsonRejectsAmbiguousOrTrailingOrExcessivelyNestedData() {
        for (s in listOf("{\"x\":1,\"x\":2}", "{\"a\":1}{}", "{\"a\":NaN}", "{\"a\":01}", "{\"a\":1,}", "[]", "{\"a\":" + "[".repeat(50) + "0" + "]".repeat(50) + "}")) rejects { StrictJson.parse(s) }
    }
    @Test fun versionAndSequenceMustBeNonnegativeIntegers() {
        for (v in listOf("-1", "1.0", "1e1", "\"1\"", "true", "99999999999999999999999999")) {
            rejects { Contract.snapshot(state().replace("\"state_version\":1", "\"state_version\":$v")) }
        }
        rejects { Contract.snapshot(state().replace("\"schema_version\":1", "\"schema_version\":2")) }
    }
    @Test fun completeSnapshotAndTimestampAreRequired() {
        rejects { Contract.snapshot(state().replace("\"units\":[],", "")) }
        rejects { Contract.snapshot(state().replace("2026-11-15T12:00:00Z", "yesterday")) }
        rejects { Contract.snapshot(state().replace(device, "unknown-device")) }
    }
    @Test fun legacyIsReadableOnlyAsMetadataAndUnknownModelsFailClosed() {
        assertFalse(Contract.snapshot(state(model = null)).isModelOne)
        assertTrue(Contract.snapshot(state()).isModelOne)
        rejects { Contract.snapshot(state(model = 2)) }
    }
    @Test fun snapshotRollbackAndAckRollbackAreRejected() {
        val previous = Contract.snapshot(state(version = 3, sequence = 7))
        rejects { Contract.snapshot(state(version = 2, sequence = 8), previous) }
        rejects { Contract.snapshot(state(version = 4, sequence = 6), previous) }
        assertEquals(3, Contract.snapshot(state(version = 3, sequence = 8), previous).version)
    }
    @Test fun sameVersionCannotReplaceDomainDataOrDataset() {
        val previous = Contract.snapshot(state())
        rejects { Contract.snapshot(state().replace("\"stores\":[]", "\"stores\":[{\"name\":\"Other\"}]"), previous) }
        rejects { Contract.snapshot(state().replace(dataset, device), previous) }
        rejects { Contract.snapshot(state(model = null), previous) }
    }
    @Test fun datasetMarkerCannotBeDuplicated() {
        val j = StrictJson.parse(state())
        val history = j.getAsJsonObject("data").getAsJsonArray("history")
        history.add(history[0].deepCopy())
        rejects { Contract.snapshot(j.toString()) }
    }
    @Test fun receiptUploadOrAckDoesNotImplySnapshotSuccess() {
        rejects { Contract.snapshot("{\"status\":\"applied\",\"state_version\":1}") }
        assertEquals(64, Contract.snapshot(state()).digest.length)
    }
    @Test fun loginResponseBindsSecretToConfiguredServer() {
        val p = PendingLogin(server, "Sync", "$server/poll", "test-poll-token", "$server/login")
        rejects { Contract.secret(p, """{"server":"https://other.example.test","loginName":"a","appPassword":"p"}""") }
        val s = Contract.secret(p, """{"server":"$server","loginName":"a","appPassword":"p"}""")
        assertEquals("a", s.login)
        assertEquals("LoginSecret(redacted)", s.toString())
        assertEquals("PendingLogin(redacted)", p.toString())
    }
    @Test fun ocsIdentityIsRequiredAndMetaFailureCannotLookSuccessful() {
        assertEquals("a", Contract.account("""{"ocs":{"meta":{"statuscode":100},"data":{"id":"a","display-name":"Test A"}}}""").uid)
        assertThrows(HttpFailure::class.java) { Contract.account("""{"ocs":{"meta":{"statuscode":403},"data":{"id":"a"}}}""") }
        rejects { Contract.account("""{"ocs":{"meta":{"statuscode":100},"data":{"id":""}}}""") }
    }
    @Test fun readUsesEtagAnd304OnlyWithConfirmedCache() {
        val previous = Contract.snapshot(state())
        val c = NextcloudClient(Wire { method, url, headers, body ->
            assertEquals("GET", method); assertTrue(url.endsWith("/state/current.json"))
            assertEquals("\"v1\"", headers["If-None-Match"]); assertNull(body)
            Reply(304, "")
        })
        assertSame(previous, c.read(LoginSecret(server, "Sync", "a", "p"), previous, "\"v1\"").first)
    }
    @Test fun redirectsAreFailuresAndNeverResentWithCredentials() {
        var requests = 0
        val c = NextcloudClient(Wire { _, _, _, _ -> requests++; Reply(302, "") })
        val e = assertThrows(HttpFailure::class.java) { c.account(LoginSecret(server, "Sync", "a", "p")) }
        assertEquals(302, e.status); assertEquals(1, requests)
    }
    @Test fun pollingPendingDoesNotTreat404AsAuthenticationFailure() {
        val c = NextcloudClient(Wire { method, _, _, body ->
            assertEquals("POST", method); assertEquals("token=a%2Bb", body); Reply(404, "")
        })
        assertNull(c.poll(PendingLogin(server, "Sync", "$server/poll", "a+b", "$server/login")))
    }
    @Test fun revokeIsOnlyForOwnDeviceTokenNotDav() {
        val c = NextcloudClient(Wire { method, url, headers, body ->
            assertEquals("DELETE", method); assertEquals("$server/ocs/v2.php/core/apppassword", url)
            assertTrue(headers.getValue("Authorization").startsWith("Basic ")); assertNull(body)
            Reply(200, """{"ocs":{"meta":{"statuscode":100}}}""")
        })
        assertTrue(c.revoke(LoginSecret(server, "Sync", "a", "p")))
    }
    @Test fun noNetworkRequestCanStartWhileBackgrounded() {
        rejects { HttpsWire { false }.request("GET", "$server/anything", emptyMap(), null) }
    }
    @Test fun rateLimitCarriesRetryAfterToForegroundLoop() {
        val c = NextcloudClient(Wire { _, _, _, _ -> Reply(429, "", retryAfterMillis = 120_000) })
        val e = assertThrows(HttpFailure::class.java) { c.account(LoginSecret(server, "Sync", "a", "p")) }
        assertEquals(120_000, e.retryAfterMillis)
    }
    @Test fun davPathUsesVerifiedUidRatherThanEmailLoginAlias() {
        val c = NextcloudClient(Wire { _, url, _, _ ->
            assertTrue(url.contains("/files/actual-uid/")); Reply(200, state())
        })
        c.read(LoginSecret(server, "Sync", "login@example.test", "p"), null, null, "actual-uid")
    }
    @Test fun http200CannotFalselyConfirmRejectedTokenRevocation() {
        val c = NextcloudClient(Wire { _, _, _, _ -> Reply(200, """{"ocs":{"meta":{"statuscode":403}}}""") })
        assertFalse(c.revoke(LoginSecret(server, "Sync", "a", "p")))
    }
}
