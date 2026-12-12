package de.korbiva.connectionbeta

import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE, qualifiers = "de")
class ShoppingStartTest {
    @get:Rule val compose = createEmptyComposeRule()
    private lateinit var activity: ActivityController<ComponentActivity>
    private val starting = mutableStateOf(false)
    private val items = mutableStateOf(true)
    private val canStart = mutableStateOf(true)
    private var starts = 0
    @Before fun setup() {
        compose.runOnUiThread {
            activity = Robolectric.buildActivity(ComponentActivity::class.java).setup()
            activity.get().setContent { MaterialTheme { Column {
                ShoppingStartPanel(starting.value, items.value, canStart.value, false) { starts++; starting.value = true }
            } } }
        }
        compose.waitForIdle()
    }
    @After fun cleanup() { compose.runOnUiThread { activity.pause().stop().destroy() } }
    @Test fun unrelatedPendingChangesDoNotPretendAStartIsPending() {
        compose.onNodeWithText("Gemeinsamer Einkauf wird vorbereitet …").assertDoesNotExist()
        compose.onNodeWithText("Einkauf starten").assertIsEnabled().performClick()
        compose.onNodeWithText("Start noch unbestätigt").assertIsNotEnabled()
        compose.runOnIdle { assertEquals(1, starts) }
    }
    @Test fun actualPendingStartCannotBeSentTwiceAndRejectionAllowsRetry() {
        compose.runOnIdle { starting.value = true }
        compose.onNodeWithText("Start noch unbestätigt").assertIsNotEnabled()
        compose.runOnIdle { starting.value = false }
        compose.onNodeWithText("Einkauf starten").assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals(1, starts) }
    }
    @Test fun noItemsAndLostWriteAccessCannotStartShopping() {
        compose.runOnIdle { canStart.value = false }
        compose.onNodeWithText("Einkauf starten").assertIsNotEnabled()
        compose.runOnIdle { items.value = false; canStart.value = true }
        compose.onNodeWithText("Einkauf starten").assertDoesNotExist()
        compose.onNodeWithText("Keine offenen Artikel für dieses Geschäft.").assertExists()
        compose.runOnIdle { assertEquals(0, starts) }
    }
}
