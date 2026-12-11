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

    private fun response(data: String, http: Int = 200, sample: String = "android"): Reply {
        val status = if (http == 200) "ok" else "failure"
        val android = StrictJson.parse(data).apply { addProperty("sample", sample) }
        return Reply(http, """{"ocs":{"meta":{"status":"$status","statuscode":$http},"data":$android}}""")
    }

    private fun snapshot(revision: Int): String {
        val closed = revision == 1 || revision == 4
        val state = if (closed) "closed" else "active"
        val status = if (closed) "archived" else "checked"
        val amount = if (revision >= 3) "0.9" else "2.1"
        val extra = if (revision >= 3) "" else """,
            {"entry_id":"$store","product_id":"$product","revision":1,"list_scope":"store","quantity":"1"}"""
        return """{"trip":{"id":"$trip","revision":$revision,"state":"$state"},
            "open_entries":[{"entry_id":"$general","product_id":"$product","revision":1,"list_scope":"general","quantity":"$amount"}$extra],
            "cart":[{"id":"${"e".repeat(32)}","trip_id":"$trip","source_entry_id":"$general","status":"$status","quantity":"1","revision":$revision,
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

    @Test fun aStartReceiptCanConfirmTheOtherAccountsCanonicalSession() {
        val shop = "f".repeat(32)
        val blank = """"store":{"id":"$shop","name":"Testgeschäft"},"open_entries":[],"cart":[]"""
        val api = NextcloudShoppingTestApi(secret, Wire { method, url, _, body ->
            assertTrue(url.endsWith("/shopping-test?format=json&sample=android-start"))
            if (method == "GET") return@Wire response("""{"trip":null,$blank}""", sample = "android-start")
            val sent = StrictJson.parse(body!!).ocsObject("operation")
            assertEquals("start", sent.text("action"))
            assertEquals(shop, sent.text("store_id"))
            assertFalse(sent.has("expected_revision"))
            val canonical = if (sent.text("trip_id") == trip) product else trip
            val current = """{"trip":{"id":"$canonical","store_id":"$shop","revision":1,"state":"active"},$blank}"""
            response("""{"id":"${sent.text("id")}","status":"confirmed","snapshot":$current}""", sample = "android-start")
        }, ShoppingTestMode.START)
        val initial = api.snapshot()
        assertNull(initial.tripId)
        assertEquals("Testgeschäft", initial.storeName)
        val command = ShoppingTestCommand.start(initial)
        val current = api.send(command).snapshot!!
        assertNotEquals(command.trip, current.tripId)
        assertEquals(shop, current.storeId)
        assertTrue(current.active)
        assertTrue(current.cart.isEmpty())
    }

    @Test fun aGroupedCheckRequiresAConfirmedSourceInTheConfirmedCartForEachOpenPost() {
        val shop = "f".repeat(32)
        val shopJson = """"store":{"id":"$shop","name":"Testgeschäft"}"""
        val tripJson = """"trip":{"id":"$trip","store_id":"$shop","revision":1,"state":"active"}"""
        val before = StrictJson.parse(snapshot(2)).ocsArray("open_entries")
        val open = """{$shopJson,$tripJson,"open_entries":$before,"cart":[]}"""
        val checked = tripJson.replace(""""revision":1""", """"revision":2""")
        fun purchase(id: String, source: String, quantity: String) =
            """{"id":"$id","trip_id":"$trip","source_entry_id":"$source","status":"checked",
                "quantity":"$quantity","revision":1,"product_name_fallback":"Testartikel","unit_snapshot":{"symbol":"Stk"}}"""
        val generalPurchase = purchase("e".repeat(32), general, "2.1")
        val storePurchase = purchase("1".repeat(32), store, "1")
        var omitStore = true
        val api = NextcloudShoppingTestApi(secret, Wire { method, _, _, body ->
            if (method == "GET") return@Wire response(open, sample = "android-start")
            val sent = StrictJson.parse(body!!).ocsObject("operation")
            assertEquals("check_group", sent.text("action"))
            assertEquals(product, sent.text("product_id"))
            assertEquals(setOf(general, store), sent.ocsObject("expected_sources").keySet())
            assertFalse(sent.has("amounts"))
            val cart = if (omitStore) generalPurchase else "$generalPurchase,$storePurchase"
            val result = """{$shopJson,$checked,"open_entries":[],"cart":[$cart]}"""
            response("""{"id":"${sent.text("id")}","status":"confirmed","snapshot":$result}""", sample = "android-start")
        }, ShoppingTestMode.START)
        val command = ShoppingTestCommand.checkGroup(api.snapshot())
        assertThrows(ProtocolFormatFailure::class.java) { api.send(command) }
        omitStore = false
        val end = api.send(command).snapshot!!
        assertTrue(end.entries.isEmpty())
        assertEquals(listOf(general, store), end.cart.map(ShoppingTestPurchase::sourceEntryId))
    }

    @Test fun finishBindsOpenSourcesAndPurchasesAndRequiresAClosedReceipt() {
        val api = NextcloudShoppingTestApi(secret, Wire { _, _, _, _ -> response(snapshot(3)) })
        val active = api.snapshot()
        val command = ShoppingTestCommand.finish(active)
        val archived = NextcloudShoppingTestApi(secret, Wire { method, _, _, body ->
            assertEquals("POST", method)
            val sent = StrictJson.parse(body!!).ocsObject("operation")
            assertEquals("finish", sent.text("action"))
            assertEquals(1L, sent.ocsObject("expected_sources").number(general))
            assertEquals(3L, sent.ocsObject("expected_purchases").number(active.cart.single().id))
            response("""{"id":"${command.id}","status":"confirmed","snapshot":${snapshot(4)}}""")
        }).send(command).snapshot!!
        assertFalse(archived.active)
        assertEquals(active.entries, archived.entries)
        assertEquals(active.cart.single().id, archived.cart.single().id)
        val stillActive = NextcloudShoppingTestApi(secret, Wire { _, _, _, _ ->
            val invalid = snapshot(4).replace("closed", "active").replace("archived", "checked")
            response("""{"id":"${command.id}","status":"confirmed","snapshot":$invalid}""")
        })
        assertThrows(ProtocolFormatFailure::class.java) { stillActive.send(command) }
    }

    @Test fun returningAPartialQuantityUsesTheOriginalSourceAndThePurchaseRevision() {
        val active = snapshot(3).replace(""""quantity":"1"""", """"quantity":"1.2"""")
        val api = NextcloudShoppingTestApi(secret, Wire { method, _, _, body ->
            if (method == "GET") return@Wire response(active)
            val sent = StrictJson.parse(body!!).ocsObject("operation")
            assertEquals("return_partial", sent.text("action"))
            assertEquals("e".repeat(32), sent.text("purchase_id"))
            assertEquals(3L, sent.number("expected_purchase_revision"))
            assertEquals(1L, sent.ocsObject("expected_sources").number(general))
            assertEquals("0.4", sent.text("quantity"))
            val after = active.replace("0.9", "1.3").replace("1.2", "0.8").replace(""""revision":3""", """"revision":4""")
            response("""{"id":"${sent.text("id")}","status":"confirmed","snapshot":$after}""")
        })
        val confirmed = api.send(ShoppingTestCommand.returnPartial(api.snapshot())).snapshot!!
        assertEquals("1.3", confirmed.entries.single().quantity)
        assertEquals("0.8", confirmed.cart.single().quantity)
        assertNull(confirmed.returnCandidate())
    }
}
