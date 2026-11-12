package de.korbiva.nextcloud

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import kotlin.test.assertFailsWith

private class QueueTransport(vararg replies: WireResponse) : HttpTransport {
    val requests = mutableListOf<WireRequest>()
    val pending = ArrayDeque(replies.toList())
    override fun execute(request: WireRequest): WireResponse {
        requests += request
        return pending.removeFirstOrNull()
            ?: error("No fake response for " + request.method)
    }
}

class NextcloudApiTest {
    private fun credentials() = NextcloudCredentials(
        NextcloudEndpoint.parse("https://cloud.example.test/nextcloud"),
        "second.user", "SENSITIVE_TEST_ONLY"
    )

    @Test
    fun validatesHttpsAndCanonicalBasePath() {
        assertEquals(
            "https://cloud.example.test/nextcloud",
            NextcloudEndpoint.parse("https://cloud.example.test/nextcloud/index.php").baseUrl
        )
        val endpoint = NextcloudEndpoint.parse("https://cloud.example.test/nc")
        assertEquals("https://cloud.example.test/nc/apps/tables/api/1/tables",
            endpoint.url("apps/tables/api/1/tables"))
        assertTrue(endpoint.sameOriginAndPrefix("https://cloud.example.test/nc/login/v2/poll"))
        assertFalse(endpoint.sameOriginAndPrefix("https://malicious.test/nc/login/v2/poll"))
        assertFalse(endpoint.sameOriginAndPrefix("https://cloud.example.test/not-nc/login/v2/poll"))
        assertFailsWith<IllegalArgumentException> {
            NextcloudEndpoint.parse("http://cloud.example.test")
        }
        assertFailsWith<IllegalArgumentException> {
            NextcloudEndpoint.parse("https://user:pw@cloud.example.test/")
        }
        assertFailsWith<IllegalArgumentException> {
            NextcloudEndpoint.parse("https://cloud.example.test/?token=hidden")
        }
    }

    @Test
    fun loginUsesUncredentialedPostAndTreats404AsPending() {
        val transport = QueueTransport(
            WireResponse(200, """
                {"login":"https://cloud.example.test/nextcloud/login/v2/flow/abc",
                 "poll":{"endpoint":"https://cloud.example.test/nextcloud/login/v2/poll",
                         "token":"SENSITIVE_TOKEN"}}
                """.trimIndent()),
            WireResponse(404, ""),
            WireResponse(200, """
                {"server":"https://cloud.example.test/nextcloud",
                 "loginName":"second.user","appPassword":"SENSITIVE_TEST_ONLY"}
                """.trimIndent())
        )
        val flow = LoginFlowV2(credentials().endpoint, transport)
        val session = flow.begin()
        assertEquals("POST", transport.requests.first().method)
        assertEquals("https://cloud.example.test/nextcloud/index.php/login/v2",
            transport.requests.first().url)
        assertFalse(transport.requests.first().headers.containsKey("Authorization"))
        assertTrue(flow.poll(session) is LoginFlowV2.PollResult.Pending)
        val completed = flow.poll(session) as LoginFlowV2.PollResult.Authorized
        assertEquals("second.user", completed.credentials.loginName)
        assertEquals("SENSITIVE_TEST_ONLY", completed.credentials.appPassword)
        assertTrue(transport.requests[1].body!!.startsWith("token="))
        assertTrue(transport.requests.all { "Authorization" !in it.headers })
        assertFalse(transport.requests[1].toString().contains("SENSITIVE_TOKEN"))
        assertFalse(completed.credentials.toString().contains("SENSITIVE_TEST_ONLY"))
    }

    @Test
    fun rejectsUntrustedPollHost() {
        val t = QueueTransport(WireResponse(200, """
            {"login":"https://cloud.example.test/nextcloud/login/v2/flow/abc",
             "poll":{"endpoint":"https://evil.test/login/v2/poll","token":"secret"}}
            """.trimIndent()))
        assertFailsWith<IllegalArgumentException> {
            LoginFlowV2(credentials().endpoint, t).begin()
        }
    }

    @Test
    fun discoversLegacyIndexPhpRoutesAndLoadsPagedRows() {
        val t = QueueTransport(
            WireResponse(404, ""),
            WireResponse(200, """[{"id":12,"title":"Artikel"},{"id":13,"title":"Geschäfte"}]"""),
            WireResponse(200, """[{"id":501,"data":[{"columnId":90,"value":"Milch"}]}]""")
        )
        val tables = NextcloudTables(credentials(), t)
        assertEquals(2, tables.listTables().size)
        assertEquals(1, tables.rows(12, 1, 0).size)
        assertEquals("GET", t.requests[0].method)
        assertTrue(t.requests[1].url.endsWith("/index.php/apps/tables/api/1/tables"))
        assertTrue(t.requests[2].url.contains("/index.php/apps/tables/api/1/tables/12/rows?limit=1&offset=0"))
        assertTrue(t.requests.all { it.headers["Authorization"]?.startsWith("Basic ") == true })
        assertTrue(t.requests.all { it.headers["OCS-APIRequest"] == "true" })
        assertTrue(t.requests.all { it.method == "GET" })
    }

    @Test
    fun unauthorizedIsNotMistakenForPrettyUrlFallback() {
        val t = QueueTransport(WireResponse(401, ""))
        assertFailsWith<NextcloudHttpException> {
            NextcloudTables(credentials(), t).listTables()
        }
        assertEquals(1, t.requests.size)
    }

    @Test
    fun ocsWrappedArraysAndMalformedResponse() {
        val wrapped = WireResponse(200, """
            {"ocs":{"meta":{"status":"ok","statuscode":200},"data":[{"id":1}]}}
            """.trimIndent())
        assertEquals(1, expectArray(parseJson(wrapped), "rows").size)
        assertFailsWith<NextcloudProtocolException> {
            expectArray(parseJson(WireResponse(200, """{"error":"not a list"}""")), "rows")
        }
        assertFailsWith<NextcloudProtocolException> {
            parseJson(WireResponse(200, "<html>proxy error</html>"))
        }
    }

    @Test
    fun duplicateTableTitlesMustNotBeSelectedSilently() {
        val discovery = KorbivaTableDiscovery.inspect(
            listOf(
                NextcloudTables.Table(1, "Artikel"),
                NextcloudTables.Table(2, "Artikel"),
                NextcloudTables.Table(3, "Geschäfte")
            )
        )
        assertEquals(listOf(1, 2), discovery.ambiguous["Artikel"])
        assertTrue("Einheiten" in discovery.missing)
        assertFalse(discovery.completeAndUnambiguous)
    }

    @Test
    fun noWritesAreExposedOrSentByTablesReads() {
        val t = QueueTransport(
            WireResponse(200, """[{"id":12,"title":"Artikel"}]"""),
            WireResponse(200, """[{"id":90,"title":"name"}]""")
        )
        val tables = NextcloudTables(credentials(), t)
        tables.listTables()
        tables.columns(12)
        assertTrue(t.requests.all { it.method == "GET" })
    }
}
