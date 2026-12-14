package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import java.time.Instant

class NativeCheckoutTest {
    private val dataset = "a".repeat(64)
    private val store = "b".repeat(32)
    private val another = "c".repeat(32)
    private val trip = "d".repeat(32)
    private val product = "e".repeat(32)
    private val source = "f".repeat(32)
    private val purchase = "1".repeat(32)

    @Test fun decimalDisplayPreferenceDoesNotChangeTheQuantitySentToTheServer() {
        val parts = listOf("0.5" to "l")
        assertEquals("0,5 l", nativeShoppingAmount(parts, DecimalSeparator.fromSetting(null)))
        assertEquals("0.5 l", nativeShoppingAmount(parts, DecimalSeparator.fromSetting(".")))
        assertEquals("0.5", quantityInput("0,5"))
        assertEquals("0.5", quantityInput("0.5"))
    }

    @Test fun upgradeAcceptsExtraFieldsAtTheSameVersionButRequiresUnchangedList() {
        val entry = NativeListItem(source, "Milch", null, "2", null, 2)
        val old = NativeList(dataset, 4, listOf(entry))
        val upgraded = old.copy(items = listOf(entry.copy(productId = product)), learningGeneration = "0:0")
        assertTrue(upgraded.follows(old))
        assertFalse(upgraded.copy(items = listOf(entry.copy(name = "Butter", productId = product))).follows(old))
        assertFalse(old.follows(upgraded))
        assertFalse(old.copy(version = 3).follows(old))
    }

    @Test fun serverUpgradeMayRevealTheGeneralTripAtTheSameVersion() {
        val old = NativeList(dataset, 4, emptyList(), learningGeneration = "0:0")
        val general = NativeTrip(trip, null, "Allgemeiner Einkauf", "active", 1, null, null, 0)
        val upgraded = old.copy(activeTrips = listOf(general), supportsGeneralCheckout = true)
        assertTrue(upgraded.follows(old))
        assertFalse(old.follows(upgraded))
        assertFalse(upgraded.copy(activeTrips = listOf(general.copy(storeId = store))).follows(old))
    }

    @Test fun checkoutCapabilitiesMayAppearOnAnUnchangedSnapshot() {
        val old = NativeList(dataset, 4, emptyList(), learningGeneration = "0:0", supportsGeneralCheckout = true)
        val upgraded = old.copy(supportsPartialPurchase = true, supportsCheckoutCancel = true,
            supportsEntryRemoval = true, supportsCatalogEditing = true)
        assertTrue(upgraded.follows(old))
        assertFalse(old.follows(upgraded))
    }

    @Test fun updatedAppCanReadTheDetailedLogoAtTheSameListVersion() {
        val market = NativeCatalogItem(store, "Markt")
        val cached = NativeList(dataset, 4, emptyList(), stores = listOf(market))
        val refreshed = cached.copy(supportsDetailedLogos = true,
            stores = listOf(market.copy(logo = NativeLogo("f".repeat(64), 20_000))))
        assertTrue(refreshed.follows(cached))
        assertFalse(refreshed.copy(stores = listOf(market.copy(name = "Anderer Markt"))).follows(cached))
    }

    @Test fun partialPurchaseAllocatesInOriginalUnitsAndSendsOriginalRevisions() {
        val market = NativeListItem(source, "Milch", store, "1000", null, 2)
        val general = NativeListItem(purchase, "Milch", null, "2", null, 4)
        val sources = listOf(NativePartialSource(market, "ml"), NativePartialSource(general, "l"))
        val amounts = nativeAllocatePartial(sources, "1500")
        assertEquals(linkedMapOf(source to "1000", purchase to "0.5"), amounts)
        val trip = NativeTrip(trip, store, "Markt", "active", 5, null, null, 0)
        val operation = nativeBuyPartial(trip, product, sources.associate { it.entry.id to it.entry.revision }, amounts)
        assertEquals("trip.buy_partial", operation.text("type"))
        assertEquals(5L, operation.number("expected_revision"))
        assertEquals(4L, operation.ocsObject("expected_sources").number(purchase))
        assertEquals("0.5", operation.ocsObject("source_amounts").text(purchase))
        assertThrows(TestFailure::class.java) { nativeAllocatePartial(sources, "3000.01") }
        assertThrows(TestFailure::class.java) { nativeAllocatePartial(sources, "1000.000001") }
        assertEquals(mapOf(source to "2"), nativeAllocatePartial(listOf(NativePartialSource(market.copy(quantity = "5"), null)), "2"))
    }

    @Test fun batchSendsOriginalSourceRevisionsAndDecodesConflictReceipt() {
        val current = NativeTrip(trip, store, "Markt", "active", 5, null, null, 0)
        val body = NextcloudListApi.command(dataset, nativeCheck(current, linkedMapOf(product to mapOf(source to 4), store to mapOf(purchase to 10))))
        val command = StrictJson.parse(body)
        val op = command.ocsObject("operation")
        assertEquals(5L, op.number("expected_revision"))
        val groups = op.ocsArray("groups")
        assertEquals(product, groups[0].asJsonObject.text("product_id"))
        assertEquals(4L, groups[0].asJsonObject.ocsObject("expected_sources").number(source))
        val api = NextcloudListApi(LoginSecret("https://example.invalid", "", "demo", "token"), Wire { method, url, _, posted ->
            assertEquals("POST", method)
            assertTrue(url.endsWith("/list/planning?format=json"))
            assertEquals(body, posted)
            Reply(409, """{"ocs":{"meta":{"status":"failure","statuscode":409},"data":{"id":"${command.text("id")}","status":"checkout_conflict","code":"GROUP_CHANGED"}}}""")
        })
        assertEquals(NativeListReceipt("checkout_conflict", null, "GROUP_CHANGED"), api.add(body))
    }

    @Test fun detailKeepsArchivedAmountsWithUnitSnapshotsAndAllowsNoQuantity() {
        val raw = StrictJson.parse("""{
            "dataset":"$dataset","version":22,"trip":{"id":"$trip","store_id":"$store","store_name_fallback":"Markt",
                 "revision":4,"state":"closed","product_count":1,"finished_at":"2026-12-12T10:00:00+00:00"},
            "purchases":[{"id":"$purchase","product_id":"$product","product_name_fallback":"Milch","quantity":"0.5",
                 "unit_snapshot":{"symbol":"l"},"revision":2},
                {"id":"$source","product_id":"$product","product_name_fallback":"Milch","quantity":null,"unit_snapshot":null,"revision":1}]
        }""")
        val detail = NativeCheckoutProtocol.detail(raw, dataset, trip)
        assertEquals("0,5 l + ohne Menge", nativeShoppingAmount(detail.purchases.map { it.quantity to it.unit }))
        assertEquals("1,3 kg + 2 Stk", nativeShoppingAmount(listOf("0.8" to "kg", "500" to "g", "2" to "Stk")))
        assertEquals("", nativeShoppingAmount(listOf(null to "Stk")))
        assertThrows(ProtocolFormatFailure::class.java) { NativeCheckoutProtocol.detail(raw, "f".repeat(64), trip) }
        assertThrows(ProtocolFormatFailure::class.java) { NativeCheckoutProtocol.detail(raw, dataset, another) }
    }

    @Test fun weeklyLearningUsesPriorRulesAndDropsRestoredStoreImmediately() {
        val at = Instant.parse("2026-12-12T10:00:00Z")
        val trips = listOf(store, another).flatMap { market ->
            (1..10).map { LearnedTrip("$market-$it", market, at, listOf(product, source)) }
        }
        val cache = LearningCache(0, "1:5", 9, LearningRanking(emptyList(), trips))
        val list = NativeList(dataset, 10, emptyList(), learningGeneration = "1:10", learningInvalidations = mapOf(store to 10))
        assertFalse(WeeklyLearning.due(cache, "1:10", WeeklyLearning.WEEK_MILLIS - 1))
        assertTrue(WeeklyLearning.due(cache, "1:10", WeeklyLearning.WEEK_MILLIS))
        assertEquals(emptyList<String>(), nativeVerifiedRanking(cache, list).purchaseOrder(store))
        assertEquals(listOf(product, source), nativeVerifiedRanking(cache, list).purchaseOrder(another))
        assertEquals(listOf(product, source), nativeVerifiedRanking(cache.copy(version = 10), list).purchaseOrder(store))
    }
}
