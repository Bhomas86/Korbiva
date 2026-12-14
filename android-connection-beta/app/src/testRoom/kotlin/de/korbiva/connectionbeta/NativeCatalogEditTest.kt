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
class NativeCatalogEditTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun editsCatalogAndPrefillsTheDefaultUnitOfANewProduct() = runTest {
        val dataset = "a".repeat(64)
        val store = "b".repeat(32)
        val product = "c".repeat(32)
        val unit = "e".repeat(32)
        var storeName = "Testmarkt"
        var productName = "Apfel"
        var defaultUnit = "null"
        var storeRevision = 1
        var productRevision = 1
        var newProduct = ""
        fun version() = storeRevision + productRevision - 1 + if (newProduct.isEmpty()) 0 else 1
        fun snapshot() = """{"dataset":"$dataset","version":${version()},"items":[],
            "stores":[{"id":"$store","name":"$storeName","revision":$storeRevision}],
            "products":[{"id":"$product","name":"$productName","revision":$productRevision,"default_unit_id":$defaultUnit}$newProduct],
            "units":[{"id":"$unit","name":"Kilogramm","symbol":"kg"}],
            "catalog_editing":true,"product_creation_unit":true,"learning_generation":"0:0","learning_invalidations":{},"active_trips":[]}"""
        fun reply(data: String) = Reply(200, """{"ocs":{"meta":{"status":"ok","statuscode":200},"data":$data}}""")
        val wire = Wire { method, url, _, body ->
            when {
                url.endsWith("/cloud/user?format=json") -> reply("""{"id":"demo"}""")
                url.endsWith("/list/planning?format=json") && method == "POST" -> {
                    val request = StrictJson.parse(requireNotNull(body))
                    val operation = request.ocsObject("operation")
                    when (operation.text("type")) {
                        "store.rename" -> {
                            assertEquals(1L, operation.number("expected_revision"))
                            assertEquals(store, operation.text("store_id"))
                            storeName = operation.text("name")
                            storeRevision++
                        }
                        "product.update" -> {
                            assertEquals(1L, operation.number("expected_revision"))
                            assertEquals(product, operation.text("product_id"))
                            assertEquals(unit, operation.text("default_unit_id"))
                            productName = operation.text("name")
                            defaultUnit = "\"$unit\""
                            productRevision++
                        }
                        "product.create" -> {
                            assertEquals("Birne", operation.text("name"))
                            assertEquals(unit, operation.text("default_unit_id"))
                            newProduct = """,{"id":"${"d".repeat(32)}","name":"Birne","revision":1,"default_unit_id":"$unit"}"""
                        }
                        else -> error("Unexpected catalog operation")
                    }
                    reply("""{"id":"${request.text("id")}","status":"confirmed","version":${version()}}""")
                }
                url.endsWith("/list/planning?format=json") -> reply(snapshot())
                url.endsWith("/list/learning?format=json") -> reply("""{"dataset":"$dataset","version":1,"generation":"0:0","plans":[],"trips":[]}""")
                else -> error("Unexpected route")
            }
        }
        val dispatcher = StandardTestDispatcher(testScheduler)
        val scope = CoroutineScope(SupervisorJob() + dispatcher)
        val session = SavedSession(LoginSecret("https://example.invalid", "", "demo", "token"),
            Account("demo", "demo"), null, null, null, freshId(), nativeListJson = snapshot())
        val app = ApplicationProvider.getApplicationContext<Application>()
        val model = ConnectionModel(app, ConnectionDependencies(AuditSessions(session), AuditMemoryQueue(), scope, { wire }, dispatcher))
        val activity = compose.runOnUiThread { Robolectric.buildActivity(ComponentActivity::class.java).setup() }
        try {
            model.start()
            testScheduler.runCurrent()
            compose.runOnUiThread {
                activity.get().setContent { MaterialTheme { NativeListScreen(model, false, {}) } }
            }
            val list = compose.onNode(hasScrollToIndexAction())
            list.performScrollToNode(hasText("Verwalten"))
            compose.onNodeWithText("Verwalten").performClick()

            list.performScrollToNode(hasContentDescription("Testmarkt bearbeiten"))
            compose.onNodeWithContentDescription("Testmarkt bearbeiten").performClick()
            compose.onNode(hasSetTextAction()).performTextReplacement("Dorfmarkt")
            compose.onNodeWithText("Speichern").performClick()
            testScheduler.runCurrent()
            assertEquals("Dorfmarkt", model.nativeList?.stores?.single()?.name)

            list.performScrollToNode(hasContentDescription("Apfel bearbeiten"))
            compose.onNodeWithContentDescription("Apfel bearbeiten").performClick()
            compose.onNode(hasSetTextAction()).performTextReplacement("Apfel neu")
            compose.onNodeWithText("Standardeinheit: Ohne Einheit").performClick()
            compose.onNodeWithText("Kilogramm").performClick()
            compose.onNodeWithText("Speichern").performClick()
            testScheduler.runCurrent()
            val saved = requireNotNull(model.nativeList).products.single()
            assertEquals("Apfel neu", saved.name)
            assertEquals(unit, saved.defaultUnitId)
            assertEquals(2L, saved.revision)

            list.performScrollToNode(hasText("Artikel anlegen"))
            compose.onNodeWithText("Artikel anlegen").performClick()
            compose.onNode(hasSetTextAction()).performTextInput("Birne")
            compose.onNodeWithText("Standardeinheit: Ohne Einheit").performClick()
            compose.onNode(hasText("Kilogramm") and hasClickAction()).performClick()
            compose.onNodeWithText("Speichern").performClick()
            testScheduler.runCurrent()
            assertEquals(unit, model.nativeList?.products?.single { it.name == "Birne" }?.defaultUnitId)

            compose.onNodeWithContentDescription("Zurück").performClick()
            compose.onNodeWithText("Allgemeine Liste").performScrollTo().performClick()
            compose.onNode(hasSetTextAction() and hasText("Artikel")).performScrollTo().performTextInput("Birne")
            compose.onNodeWithText("Einheit: kg").assertExists()
        } finally {
            model.stop()
            scope.cancel()
            compose.runOnUiThread { activity.pause().stop().destroy() }
        }
    }
}
