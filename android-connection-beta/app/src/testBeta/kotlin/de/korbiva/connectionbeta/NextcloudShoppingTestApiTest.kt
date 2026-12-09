package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class NextcloudShoppingTestApiTest {
    @get:Rule val folder = TemporaryFolder()

    private val secret = LoginSecret("https://example.invalid", "folder", "account", "token")
    private val trip = "a".repeat(32)
    private val product = "b".repeat(32)
    private val general = "c".repeat(32)
    private val store = "d".repeat(32)

    private fun response(data: String, http: Int = 200): Reply {
        val status = if (http == 200) "ok" else "failure"
        val android = StrictJson.parse(data).apply { addProperty("sample", "android") }
        return Reply(http, """{"ocs":{"meta":{"status":"$status","statuscode":$http},"data":$android}}""")
    }

    private fun snapshot(revision: Int): String {
        val state = if (revision == 1) "closed" else "active"
        val status = if (revision == 1) "archived" else "checked"
        val amount = if (revision == 3) "0.9" else "2.1"
        val extra = if (revision == 3) "" else """,
            {"entry_id":"$store","product_id":"$product","revision":1,"list_scope":"store","quantity":"1"}"""
        return """{"trip":{"id":"$trip","revision":$revision,"state":"$state"},
            "open_entries":[{"entry_id":"$general","product_id":"$product","revision":1,"list_scope":"general","quantity":"$amount"}$extra],
            "cart":[{"id":"${"e".repeat(32)}","trip_id":"$trip","status":"$status","quantity":"1",
                "product_name_fallback":"Testartikel","unit_snapshot":{"symbol":"Stk"}}]}"""
    }

    @Test fun restoreAndPartialUseTheAndroidSampleAndPreserveSourceRevisions() {
        var revision = 1
        val api = NextcloudShoppingTestApi(secret, Wire { method, url, _, body ->
            assertTrue(url.endsWith("/shopping-test?format=json&sample=android"))
            if (method == "GET") return@Wire response(snapshot(revision))
            val op = StrictJson.parse(body!!).ocsObject("operation")
            assertEquals(trip, op.text("trip_id"))
            assertEquals(revision.toLong(), op.number("expected_revision"))
            if (revision == 1) assertEquals("restore", op.text("action")) else {
                assertEquals("partial_purchase", op.text("action"))
                assertEquals(product, op.text("product_id"))
                assertEquals(setOf(general, store), op.ocsObject("expected_sources").keySet())
                assertEquals("1.2", op.ocsObject("amounts").text(general))
                assertEquals("1", op.ocsObject("amounts").text(store))
            }
            revision++
            response("""{"id":"${op.text("id")}","status":"confirmed","snapshot":${snapshot(revision)}}""")
        })
        val initial = api.snapshot()
        val restored = api.send(ShoppingTestCommand.restore(initial)).snapshot!!
        assertEquals(initial.cart.single().id, restored.cart.single().id)
        assertTrue(restored.active)
        val bought = api.send(ShoppingTestCommand.partial(restored)).snapshot!!
        assertEquals("0.9", bought.entries.single().quantity)
        assertNull(bought.partialSources())
    }

    @Test fun onlyACorrelatedReceiptClearsTheSavedCommand() {
        val wire = NextcloudShoppingTestApi(secret, Wire { _, _, _, _ -> response(snapshot(1)) })
        val command = ShoppingTestCommand.restore(wire.snapshot())
        val pending = NativePendingRequest(folder.root, secret.base, "account", "native-shopping-test-", 4096)
        pending.reserve(command.body)
        val malformed = NextcloudShoppingTestApi(secret, Wire { _, _, _, _ ->
            response("""{"id":"${command.id}","status":"confirmed","snapshot":${snapshot(3)}}""")
        })
        assertThrows(ProtocolFormatFailure::class.java) {
            pending.send(command.body) { malformed.send(command) }
        }
        val reopened = NativePendingRequest(folder.root, secret.base, "account", "native-shopping-test-", 4096)
        val retry = ShoppingTestCommand.parse(reopened.load()!!)
        val conflict = NextcloudShoppingTestApi(secret, Wire { _, _, _, body ->
            assertEquals(command.body, body)
            response("""{"id":"${command.id}","status":"rejected","code":"VERSION_CONFLICT"}""", 409)
        })
        assertEquals("VERSION_CONFLICT", reopened.send(retry.body) { conflict.send(retry) }.rejection)
        assertNull(reopened.load())
    }

    @Test fun anOlderServerCannotSupplyTheTerminalSampleToAndroid() {
        val api = NextcloudShoppingTestApi(secret, Wire { _, _, _, _ ->
            Reply(200, """{"ocs":{"meta":{"status":"ok"},"data":${snapshot(1)}}}""")
        })
        assertThrows(ProtocolFormatFailure::class.java) { api.snapshot() }
    }
}
