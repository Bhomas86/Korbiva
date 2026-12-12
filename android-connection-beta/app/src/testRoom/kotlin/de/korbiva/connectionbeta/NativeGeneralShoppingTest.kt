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
@Config(sdk = [31], manifest = Config.NONE)
@OptIn(ExperimentalCoroutinesApi::class)
class NativeGeneralShoppingTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun generalListStartsAStoreTripAndBackReturnsThroughTheStorePicker() = runTest {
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
            """{"id":"$id","product_id":"$product","name":"$name","store_id":$listId,"quantity":null,"unit_id":null,"revision":1}"""
        }
        var trip: String? = null
        fun list(version: Int) = """{"dataset":"$dataset","version":$version,"items":[${entries.joinToString()}],
            "stores":[{"id":"$store","name":"Testmarkt","revision":1},{"id":"$otherStore","name":"Anderer Markt","revision":1}],
            "products":[${products.joinToString()}],"units":[],"active_trips":[${trip.orEmpty()}],
            "learning_generation":"0:0","learning_invalidations":{}}"""
        val startedStores = mutableListOf<String>()
        val secret = LoginSecret("https://example.invalid", "", "demo", "token")
        val session = SavedSession(secret, Account("demo", "demo"), null, null, null, freshId(), nativeListJson = list(1))
        fun reply(data: String) = Reply(200, """{"ocs":{"meta":{"status":"ok","statuscode":200},"data":$data}}""")
        val wire = Wire { method, url, _, body ->
            when {
                url.endsWith("/cloud/user?format=json") -> reply("""{"id":"demo"}""")
                url.endsWith("/list/planning?format=json") && method == "POST" -> {
                    val request = StrictJson.parse(requireNotNull(body))
                    val operation = request.ocsObject("operation")
                    assertEquals("trip.start", operation.text("type"))
                    startedStores += operation.text("store_id")
                    val id = request.text("id")
                    trip = """{"id":"$id","store_id":"$store","store_name_fallback":"Testmarkt","state":"active","revision":1}"""
                    reply("""{"id":"$id","status":"confirmed","version":2}""")
                }
                url.endsWith("/list/planning?format=json") -> reply(list(if (trip == null) 1 else 2))
                url.endsWith("/list/learning?format=json") -> reply("""{"dataset":"$dataset","version":1,"generation":"0:0","plans":[],"trips":[]}""")
                "/list/checkout/" in url -> reply("""{"dataset":"$dataset","version":2,"trip":$trip,"purchases":[]}""")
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
            compose.onNodeWithText("Allgemeine Liste").performScrollTo().performClick()
            compose.onNodeWithText("Einkauf starten").performScrollTo().performClick()
            compose.onNodeWithText("Geschäft auswählen").assertExists()
            assertTrue(startedStores.isEmpty())
            compose.onNodeWithContentDescription("Bei Testmarkt einkaufen").performScrollTo().assertIsEnabled().performClick()
            testScheduler.runCurrent()
            assertEquals(listOf(store), startedStores)
            compose.onNodeWithText("Milch").performScrollTo().assertExists()
            compose.onNodeWithText("Brot").performScrollTo().assertExists()
            compose.onNodeWithText("Reis").assertDoesNotExist()
            compose.runOnUiThread { activity.get().onBackPressedDispatcher.onBackPressed() }
            compose.onNodeWithText("Geschäft auswählen").assertExists()
            compose.runOnUiThread { activity.get().onBackPressedDispatcher.onBackPressed() }
            compose.onNodeWithText("Allgemeine Liste").assertExists()
        } finally {
            model.stop()
            scope.cancel()
            compose.runOnUiThread { activity.pause().stop().destroy() }
        }
    }
}
