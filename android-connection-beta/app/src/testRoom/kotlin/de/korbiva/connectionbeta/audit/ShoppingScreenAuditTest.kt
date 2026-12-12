package de.korbiva.connectionbeta

import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.MaterialTheme
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE, qualifiers = "de")
@SQLiteMode(SQLiteMode.Mode.NATIVE)
@OptIn(ExperimentalCoroutinesApi::class)
class ShoppingScreenAuditTest {
    @get:Rule val compose = createEmptyComposeRule()
    private lateinit var activity: ActivityController<ComponentActivity>
    @Before fun setup() { compose.runOnUiThread { activity = Robolectric.buildActivity(ComponentActivity::class.java).setup() } }
    @After fun cleanup() { compose.runOnUiThread { activity.pause().stop().destroy() } }
    private fun show(a: ShoppingAudit.Actor) {
        compose.runOnUiThread { activity.get().setContent { MaterialTheme { ShoppingScreen(a.model, false, {}) } } }
        compose.waitForIdle()
        compose.onNodeWithText("Fortsetzen", substring = true).performScrollTo().performClick()
        compose.waitForIdle()
        check().performScrollTo()
    }
    private fun check() = compose.onNodeWithContentDescription("Artikel Ohne Menge")
    @Test fun existingProductAddsBothMetricPartnersAndUnusedChoiceCanBeUndone() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            for(op in MetricUnits.setup(ShoppingCommands(audit.peer.database()).rows("units"))) audit.peer.foreign(op)
            val a=audit.actor();val c=a.commands();val p=c.entity("products",audit.unspecified)
            var saved:com.google.gson.JsonObject?=null
            compose.runOnUiThread { activity.get().setContent { MaterialTheme {
                ShoppingDialog(ShopDialog("product.units",row=p),a.model,c,{}, {saved=it})
            } } }
            fun checkbox(symbol:String):SemanticsNodeInteraction {
                val u=c.rows("units").single { it.text("id")==MetricUnits.setup(emptyList()).single { op -> op.text("symbol")==symbol }.text("id") }
                return compose.onNodeWithContentDescription("Einheit ${u.text("name")}").performScrollTo()
            }
            checkbox("kg").performClick();checkbox("g").assertIsOn()
            checkbox("g").performClick();checkbox("g").assertIsOff()
            checkbox("g").performClick();checkbox("kg").assertIsOn()
            checkbox("l").performClick();checkbox("ml").assertIsOn()
            compose.onNodeWithText("Speichern").performClick()
            val ids=saved!!.getAsJsonArray("unit_ids").map { it.asString }
            assertTrue(ids.containsAll(MetricUnits.setup(emptyList()).map { it.text("id") }))
            assertTrue(ids.containsAll(p.getAsJsonArray("unit_ids").map { it.asString }))
            assertEquals(p.text("default_unit_id"),saved!!.text("default_unit_id"))
        }
    }
    @Test fun androidBackFromPreparationReturnsToOverview() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a=audit.actor()
            compose.runOnUiThread { activity.get().setContent { MaterialTheme { ShoppingScreen(a.model,false,{}) } } }
            compose.onNodeWithText("Allgemeine Liste",substring=true).performScrollTo().performClick()
            compose.onNodeWithText("Vorbereiten").assertExists()
            compose.runOnUiThread { activity.get().onBackPressedDispatcher.onBackPressed() }
            compose.onNodeWithText("DEINE GESCHÄFTE").assertExists()
            assertFalse(activity.get().isFinishing)
        }
    }
    @Test fun pendingPurchaseCanFinishLocallyBeforeReceiptAndSurvivesRestart() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a=audit.actor();val trip=audit.begin(a)
            a.model.checkAfterUndo(trip,audit.unspecified);audit.expire(a)
            var queued:Boolean?=null
            a.model.finishShopping(trip) { queued=it }
            a.settle { queued!=null && !a.model.busy }
            assertEquals(true,queued)
            assertEquals(2,a.model.pendingCount)
            assertTrue(audit.peer.uploads("trip.finish").isEmpty())
            var duplicate:Boolean?=null
            a.model.finishShopping(trip) { duplicate=it };assertEquals(false,duplicate)
            val b=audit.actor(existing=a)
            audit.peer.tick();b.pulse()
            assertEquals("trip.finish",b.model.pendingOperations.single { it.text("type")!="presence.update" }.text("type"))
            // Receipt processing allocates the successor after the upload window.
            // The next foreground pump uploads it before the worker can commit.
            b.pulse()
            assertEquals(1,audit.peer.uploads("trip.finish").size)
            audit.commit(b)
            assertEquals("closed",b.commands().entity("trips",trip).text("state"))
            assertEquals(1,audit.peer.uploads("trip.finish").size)
            assertEquals(0,b.wire.backgroundCalls)
        }
    }
    @Test fun loadedMonthIsRetainedAcrossNavigationBackgroundAndForegroundResume() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            audit.peer.call("enable_v2")
            val a=audit.actor()
            a.settle { a.model.archiveMonths.isNotEmpty() }
            val month=a.model.archiveMonths.first()
            a.model.loadMonth(month)
            a.settle { a.model.archiveSnapshot != null }
            val loaded=a.model.archiveSnapshot
            val calls=a.wire.calls
            a.model.loadMonth(month); testScheduler.runCurrent()
            assertSame(loaded,a.model.archiveSnapshot); assertEquals(calls,a.wire.calls)
            a.model.stop(); a.model.loadMonth(month,force=true); testScheduler.runCurrent()
            assertSame(loaded,a.model.archiveSnapshot)
            a.start(); a.model.loadMonth(month); testScheduler.runCurrent()
            assertSame(loaded,a.model.archiveSnapshot)
            assertEquals(0,a.wire.backgroundCalls)
        }
    }
    @Test fun suggestionSelectionOnlyFillsInputAndDoesNotEnqueueOrConsumeTheChip() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val unit = ShoppingCommands(audit.peer.database()).rows("units").first().text("id")
            audit.peer.foreign(obj("product.create", "id" to "f".repeat(32), "name" to "AP14 Vorschlag", "unit_ids" to listOf(unit), "default_unit_id" to unit))
            val a = audit.actor(); a.start()
            compose.runOnUiThread { activity.get().setContent { MaterialTheme { ShoppingScreen(a.model, false, {}) } } }
            compose.onNodeWithText("Allgemeine Liste",substring=true).performScrollTo().performClick()
            compose.onNodeWithText("AP14 Vorschlag").performScrollTo().performClick()
            compose.onNode(hasSetTextAction() and hasText("AP14 Vorschlag")).assertExists()
            compose.onAllNodesWithText("AP14 Vorschlag").assertCountEquals(2)
            assertEquals(0,a.model.pendingCount)
            assertTrue(audit.peer.uploads("entry.add").isEmpty())
        }
    }
    @Test fun expiredUndoMovesPendingPurchaseIntoCartBeforeServerConfirmation() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a = audit.actor(); audit.begin(a); show(a)
            check().performClick()
            audit.expire(a); compose.waitForIdle()
            compose.onNodeWithContentDescription("Artikel Ohne Menge").assertDoesNotExist()
            compose.onNodeWithText("Einkaufswagen · 1 Artikel", substring = true).performScrollTo().performClick()
            compose.onNodeWithText("Kauf vorgemerkt · Bestätigung steht aus").assertExists()
            assertEquals(1, a.model.pendingCount)
            audit.commit(a); compose.waitForIdle()
            compose.onNodeWithText("Kauf vorgemerkt · Bestätigung steht aus").assertDoesNotExist()
            compose.onNodeWithText("Einkaufswagen · 1 Artikel", substring = true).assertExists()
        }
    }
    @Test fun archivedRestoreDialogUsesItsLoadedSnapshotInsteadOfCurrentTripRows() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a = audit.actor()
            val fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!
                .bufferedReader().use { StrictJson.parse(it.readText()) }
            val archived = Contract.snapshot(fixture.getAsJsonArray("events")[3].asJsonObject
                .getAsJsonObject("snapshot").toString())
            val archivedCommands = ShoppingCommands(archived)
            val trip = archivedCommands.rows("trips").single().text("id")
            val withoutTrips = archived.json.deepCopy().apply {
                getAsJsonObject("data").add("trips", com.google.gson.JsonArray())
                getAsJsonObject("data").add("purchased_entries", com.google.gson.JsonArray())
            }
            val current = ShoppingCommands(archived.copy(json = withoutTrips))
            compose.runOnUiThread { activity.get().setContent { MaterialTheme {
                ShoppingDialog(ShopDialog("restore", trip = trip,
                    operation = archivedCommands.restore(trip), snapshot = archived), a.model, current, {}, {})
            } } }
            compose.onNodeWithText("Einkauf wiederherstellen?").assertExists()
            compose.onNodeWithText("Wiederherstellen").assertExists()
        }
    }
    private fun settlePurchase(audit: ShoppingAudit, a: ShoppingAudit.Actor) {
        audit.expire(a); compose.waitForIdle()
        audit.commit(a); compose.waitForIdle()
    }
    @Test fun actualCheckboxUndoAndConfirmedCart() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a = audit.actor(); audit.begin(a); show(a)
            check().assertIsEnabled().performClick()
            compose.onNodeWithText("Vorgemerkt · 2 Sekunden Rückgängig").assertExists()
            check().performClick(); testScheduler.advanceTimeBy(2_001); testScheduler.runCurrent()
            compose.waitForIdle(); check().assertIsOff()
            assertTrue(audit.peer.uploads("trip.check_group").isEmpty())
            check().performClick(); settlePurchase(audit, a)
            compose.onNodeWithContentDescription("Artikel Ohne Menge").assertDoesNotExist()
            compose.onNodeWithText("Einkaufswagen · 1 Artikel", substring = true).performScrollTo().performClick()
            compose.onNodeWithText("Ohne Menge").assertExists()
            compose.onNodeWithText("Rückgängig").performScrollTo().performClick()
            a.settle { a.model.pendingCount == 1 && !a.model.busy }; audit.commit(a); compose.waitForIdle()
            check().assertIsEnabled().assertIsOff()
        }
    }
    @Test fun actualFinishAndHistoryRestoreKeepSameTripAndCart() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a = audit.actor(); val trip = audit.begin(a); show(a)
            check().performClick(); settlePurchase(audit, a)
            compose.onNodeWithText("Einkauf abschließen").performScrollTo().performClick()
            compose.onNodeWithText("Gemeinsam abschließen").performClick()
            a.settle { a.model.pendingCount == 1 && !a.model.busy }; audit.commit(a); compose.waitForIdle()
            assertEquals("closed", a.commands().entity("trips", trip).text("state"))
            compose.onNodeWithText("Verlauf").performClick()
            compose.onNodeWithText("Markt").performScrollTo().performClick()
            compose.onNodeWithText("Einkauf wiederherstellen").performScrollTo().performClick()
            compose.onNodeWithText("Wiederherstellen").performClick()
            a.settle { a.model.pendingCount == 1 && !a.model.busy }; audit.commit(a); compose.waitForIdle()
            compose.onNodeWithText("Gemeinsamen Einkauf fortsetzen").performScrollTo().performClick()
            compose.onNodeWithText("Einkaufswagen · 1 Artikel", substring = true).assertExists()
            assertEquals(trip, a.commands().tripFor(audit.storeId)!!.text("id"))
            assertEquals(1, a.commands().purchases(trip).size)
        }
    }
    @Test fun actualPartialPurchaseAndReturnDialogsPreserveAmounts() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a = audit.actor(); val trip = audit.begin(a); show(a)
            compose.onNodeWithContentDescription("Details zu Milch").performScrollTo().performClick()
            compose.onNodeWithText("Gekaufte Menge (ml)").assertExists()
            compose.onNode(hasSetTextAction()).performTextInput("1250")
            compose.onNodeWithText("Teilkauf bestätigen").performClick()
            a.settle { a.model.pendingCount == 1 && !a.model.busy }; audit.commit(a); compose.waitForIdle()
            compose.onNodeWithText("Einkaufswagen · 1 Artikel", substring = true).performScrollTo().performClick()
            compose.onNodeWithText("Teilmenge zurück").performScrollTo().performClick()
            compose.onNodeWithText("Anteil (l), höchstens 0,75").assertExists()
            val literIndex = a.commands().purchases(trip, audit.milk).indexOfFirst { it.getAsJsonObject("unit_snapshot").text("symbol") == "l" }
            compose.onAllNodes(hasSetTextAction())[literIndex].performScrollTo().performTextInput("0.25")
            compose.onNodeWithText("Zurückgeben").performClick()
            a.settle { a.model.pendingCount == 1 && !a.model.busy }; audit.commit(a); compose.waitForIdle()
            val open = a.commands().open(audit.storeId).filter { it.text("product_id") == audit.milk }
            assertEquals("1.5 l", a.commands().quantity(open))
            assertEquals(2, a.commands().purchases(trip, audit.milk).size)
        }
    }
}
