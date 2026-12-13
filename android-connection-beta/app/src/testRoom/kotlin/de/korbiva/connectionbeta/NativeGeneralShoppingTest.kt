package de.korbiva.connectionbeta

import android.app.Application
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE, qualifiers = "de")
@OptIn(ExperimentalCoroutinesApi::class)
class NativeGeneralShoppingTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun generalListStartsAStoreTripAndBackReturnsThroughTheStorePicker() = checkout(withoutStore = false)

    @Test fun generalCheckoutStartsWithoutAStoreAndOmitsMarketItems() = checkout(withoutStore = true)

    @Test fun olderServerStillAllowsAShopToBeSelected() = checkout(withoutStore = false, supportsGeneral = false)

    @Test fun partialPurchaseUsesTheArticleMenuAndCanBeUndoneDuringGracePeriod() = checkout(withoutStore = true, testPartial = true)

    @Test fun cancellingAnEmptyCheckoutRequiresConfirmationAndEndsTheTrip() = checkout(withoutStore = true, testCancel = true)

    @Test fun storeRowPreparesTheListWhileItsCartStartsShopping() = checkout(withoutStore = false, fromHome = true)

    @Test fun removingAnOpenArticleRequiresConfirmationAndUsesItsRevision() = checkout(withoutStore = true, testRemove = true)

    private fun checkout(
        withoutStore: Boolean, supportsGeneral: Boolean = true,
        testPartial: Boolean = false, testCancel: Boolean = false, fromHome: Boolean = false, testRemove: Boolean = false,
    ) = runTest {
        val dataset = "a".repeat(64)
        val store = "b".repeat(32)
        val otherStore = "c".repeat(32)
        val productNames = listOf("Milch", "Brot", "Reis")
        val products = productNames.mapIndexed { index, name ->
            val id = (index + 1).toString().repeat(32)
            """{"id":"$id","name":"$name"}"""
        }
        val entries = listOf(null, store, otherStore).mapIndexed { index, entryStore ->
            val id = (index + 4).toString().repeat(32)
            val product = (index + 1).toString().repeat(32)
            val name = productNames[index]
            val listId = entryStore?.let { "\"$it\"" } ?: "null"
            val quantity = if (testPartial && entryStore == null) "\"5\"" else "null"
            """{"id":"$id","product_id":"$product","name":"$name","store_id":$listId,"quantity":$quantity,"unit_id":null,"revision":1}"""
        }
        var trip: String? = null
        var cancelled = false
        var cancellation: com.google.gson.JsonObject? = null
        var removed = false
        fun list(version: Int) = """{"dataset":"$dataset","version":$version,"items":[${entries.drop(if (removed) 1 else 0).joinToString()}],
            "stores":[{"id":"$store","name":"Testmarkt","revision":1},{"id":"$otherStore","name":"Anderer Markt","revision":1}],
            "products":[${products.joinToString()}],"units":[],"active_trips":[${if (cancelled) "" else trip.orEmpty()}],
            "learning_generation":"0:0","learning_invalidations":{},"general_checkout":$supportsGeneral,
            "partial_purchase":$testPartial,"cancel_checkout":$testCancel,"entry_removal":$testRemove}"""
        fun version() = when {
            cancelled -> 3
            trip != null || removed -> 2
            else -> 1
        }
        val startedStores = mutableListOf<String?>()
        val secret = LoginSecret("https://example.invalid", "", "demo", "token")
        val session = SavedSession(secret, Account("demo", "demo"), null, null, null, freshId(), nativeListJson = list(1))
        fun reply(data: String) = Reply(200, """{"ocs":{"meta":{"status":"ok","statuscode":200},"data":$data}}""")
        val wire = Wire { method, url, headers, body ->
            when {
                url.endsWith("/cloud/user?format=json") -> reply("""{"id":"demo"}""")
                url.endsWith("/list/planning?format=json") && method == "POST" -> {
                    val request = StrictJson.parse(requireNotNull(body))
                    val operation = request.ocsObject("operation")
                    val id = request.text("id")
                    when (operation.text("type")) {
                        "trip.start" -> {
                            assertTrue(operation.has("store_id"))
                            val chosen = operation.nullText("store_id")
                            startedStores += chosen
                            val tripStore = chosen?.let { "\"$it\"" } ?: "null"
                            val name = if (chosen == null) "Allgemeiner Einkauf" else "Testmarkt"
                            trip = """{"id":"$id","store_id":$tripStore,"store_name_fallback":"$name","state":"active","revision":1}"""
                        }
                        "trip.cancel" -> {
                            assertTrue(testCancel)
                            assertEquals(StrictJson.parse(requireNotNull(trip)).text("id"), operation.text("trip_id"))
                            trip = """{"id":"${operation.text("trip_id")}","store_id":null,"store_name_fallback":"Allgemeiner Einkauf",
                                "state":"cancelled","revision":2,"finished_at":"2026-12-12T12:00:00+00:00","finished_by":"demo"}"""
                            cancelled = true
                            cancellation = operation
                        }
                        "entry.remove" -> {
                            assertTrue(testRemove)
                            assertEquals("4".repeat(32), operation.text("entry_id"))
                            assertEquals(1L, operation.number("expected_revision"))
                            removed = true
                        }
                        else -> error("Unexpected operation")
                    }
                    reply("""{"id":"$id","status":"confirmed","version":${version()}}""")
                }
                url.endsWith("/list/planning?format=json") -> {
                    assertEquals("1", headers["X-Korbiva-General-Checkout"])
                    reply(list(version()))
                }
                url.endsWith("/list/learning?format=json") -> reply("""{"dataset":"$dataset","version":1,"generation":"0:0","plans":[],"trips":[]}""")
                "/list/checkout/" in url -> reply("""{"dataset":"$dataset","version":${version()},"trip":$trip,"purchases":[]}""")
                else -> error("Unexpected route")
            }
        }
        val dispatcher = StandardTestDispatcher(testScheduler)
        val scope = CoroutineScope(SupervisorJob() + dispatcher)
        val app = ApplicationProvider.getApplicationContext<Application>()
        val model = ConnectionModel(app, ConnectionDependencies(AuditSessions(session), AuditMemoryQueue(), scope, { wire }, dispatcher))
        val activity = compose.runOnUiThread { Robolectric.buildActivity(ComponentActivity::class.java).setup() }
        try {
            model.start()
            testScheduler.runCurrent()
            assertTrue(model.online)
            compose.runOnUiThread {
                activity.get().setContent { MaterialTheme { NativeListScreen(model, false, {}) } }
            }
            val goBack = { compose.runOnUiThread { activity.get().onBackPressedDispatcher.onBackPressed() } }
            if (testRemove) {
                compose.onNodeWithText("Allgemeine Liste").performScrollTo().performClick()
                val removeMilk = hasContentDescription("Milch aus der Liste entfernen")
                compose.onNode(hasScrollToIndexAction()).performScrollToNode(removeMilk)
                val remove = compose.onNode(removeMilk)
                remove.assertIsEnabled().performClick()
                compose.onNodeWithText("Abbrechen").performClick()
                testScheduler.runCurrent()
                assertFalse(removed)
                remove.performClick()
                compose.onNodeWithText("Entfernen", substring = false).performClick()
                testScheduler.runCurrent()
                assertTrue(removed)
                remove.assertDoesNotExist()
                assertEquals(listOf("Brot", "Reis"), model.nativeList?.items?.map { it.name })
                return@runTest
            }
            if (fromHome) {
                compose.onNodeWithText("Testmarkt").performScrollTo().performClick()
                compose.onNodeWithText("Vorbereiten").assertExists()
                assertTrue(startedStores.isEmpty())
                compose.onNodeWithContentDescription("Zurück").assertIsEnabled().performClick()
                compose.onNodeWithContentDescription("Bei Testmarkt einkaufen").performScrollTo().assertIsEnabled().performClick()
            } else {
                compose.onNodeWithText("Allgemeine Liste").performScrollTo().performClick()
                if (withoutStore) {
                    compose.onNodeWithText("Allgemeinen Einkauf starten").performScrollTo().performClick()
                } else {
                    val chooseStore = if (supportsGeneral) "Geschäft auswählen" else "Einkauf starten"
                    compose.onNodeWithText(chooseStore).performScrollTo().performClick()
                    compose.onNodeWithText("Geschäft auswählen").assertExists()
                    assertTrue(startedStores.isEmpty())
                    compose.onNodeWithContentDescription("Bei Testmarkt einkaufen").performScrollTo().assertIsEnabled().performClick()
                }
            }
            testScheduler.runCurrent()
            assertEquals(listOf(if (withoutStore) null else store), startedStores)
            compose.onNodeWithText("Milch").performScrollTo().assertExists()
            if (withoutStore) {
                compose.onNodeWithText("Allgemeiner Einkauf").assertExists()
                compose.onNodeWithText("Brot").assertDoesNotExist()
            } else {
                compose.onNodeWithText("Brot").performScrollTo().assertExists()
            }
            compose.onNodeWithText("Reis").assertDoesNotExist()
            if (testPartial) {
                compose.onNodeWithContentDescription("Artikeloptionen für Milch").assertIsEnabled().performClick()
                compose.onNodeWithText("Teilmenge gekauft").performClick()
                compose.onNodeWithText("Teilkauf bestätigen").performClick()
                compose.onNodeWithText("Bitte eine Menge eingeben.").assertExists()
                compose.onNode(hasSetTextAction()).performTextInput("2")
                compose.onNodeWithText("Teilkauf bestätigen").performClick()
                compose.onNodeWithText("Teilmenge vorgemerkt · Rückgängig").assertExists().performClick()
                compose.onNodeWithText("Teilmenge vorgemerkt · Rückgängig").assertDoesNotExist()
                assertEquals(1, startedStores.size)
            }
            if (testCancel) {
                testScheduler.runCurrent()
                compose.onNodeWithText("Einkauf abbrechen").performScrollTo().assertIsEnabled().performClick()
                compose.onNodeWithText("Weiter einkaufen").performClick()
                assertNull(cancellation)
                compose.onNodeWithText("Einkauf abbrechen").performClick()
                compose.onNodeWithText("Einkauf verwerfen").performClick()
                testScheduler.runCurrent()
                assertEquals(1L, cancellation?.number("expected_revision"))
                assertEquals(1L, cancellation?.ocsObject("expected_sources")?.number("4".repeat(32)))
                assertTrue(requireNotNull(cancellation).ocsObject("expected_purchases").keySet().isEmpty())
                compose.waitForIdle()
                testScheduler.runCurrent()
                compose.onNodeWithText("Einkauf abgebrochen.").assertExists()
            }
            goBack()
            if (fromHome) {
                compose.onNodeWithText("Fortsetzen").performScrollTo().performClick()
                testScheduler.runCurrent()
                compose.onNodeWithText("Brot").performScrollTo().assertExists()
                assertEquals(listOf(store), startedStores)
                goBack()
                compose.onNodeWithText("Listen").assertIsSelected()
            } else {
                if (!withoutStore) {
                    compose.onNodeWithText("Geschäft auswählen").assertExists()
                    goBack()
                }
                compose.onNodeWithText("Allgemeine Liste").assertExists()
            }
        } finally {
            model.stop()
            scope.cancel()
            compose.runOnUiThread { activity.pause().stop().destroy() }
        }
    }
}
