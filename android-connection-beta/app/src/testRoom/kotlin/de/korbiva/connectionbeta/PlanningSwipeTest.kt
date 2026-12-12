package de.korbiva.connectionbeta

import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.unit.dp
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE, qualifiers = "de")
class PlanningSwipeTest {
    @get:Rule val compose = createEmptyComposeRule()
    private lateinit var activity: ActivityController<ComponentActivity>
    private val enabled = mutableStateOf(true)
    private val removalPending = mutableStateOf(false)
    private var hideOnCommit = false
    private var removed = 0
    @Before fun setup() {
        compose.runOnUiThread {
            activity = Robolectric.buildActivity(ComponentActivity::class.java).setup()
            activity.get().setContent {
                MaterialTheme {
                    Box(Modifier.width(320.dp)) {
                        PlanningSwipe(enabled.value, "Testartikel", { removed++; if (hideOnCommit) removalPending.value = true }, removalPending = removalPending.value) {
                            Card(Modifier.fillMaxWidth().height(100.dp).testTag("row")) { Text("Testartikel") }
                        }
                    }
                }
            }
        }
        compose.waitForIdle()
    }
    @After fun cleanup() { compose.runOnUiThread { activity.pause().stop().destroy() } }
    private fun row() = compose.onNodeWithTag("row")
    private fun assertCentred() {
        assertEquals(0f, row().fetchSemanticsNode().boundsInRoot.left, 1f)
        assertEquals(0, removed)
    }
    @Test fun shortSwipeAndCancelledTouchReturnToRestWithoutRemoval() {
        row().performTouchInput { swipe(center, center + Offset(-width * .2f, 0f), 600) }
        compose.waitForIdle(); assertCentred()
        row().performTouchInput { down(center); moveBy(Offset(-width * .2f, 0f)); cancel() }
        compose.waitForIdle(); assertCentred()
    }
    @Test fun readOnlyTransitionDuringDragDisposesOffsetAndRestoresCentredRow() {
        row().performTouchInput { down(center); moveBy(Offset(-width * .3f, 0f)) }
        compose.runOnIdle { enabled.value = false }
        compose.waitForIdle(); assertCentred()
        row().performTouchInput { cancel() }
        compose.runOnIdle { enabled.value = true }
        compose.waitForIdle(); assertCentred()
    }
    @Test fun fullSwipeUndoRecreatesCentredRowAndNeverSendsRemoval() {
        row().performTouchInput { swipeLeft(durationMillis = 600) }
        compose.onNodeWithText("Rückgängig").performClick()
        compose.waitForIdle(); assertCentred()
        compose.mainClock.advanceTimeBy(3_000)
        compose.runOnIdle { assertEquals(0, removed) }
    }
    @Test fun losingWriteAccessCancelsStagedRemovalEvenAfterConnectionReturns() {
        row().performTouchInput { swipeLeft(durationMillis = 600) }
        compose.onNodeWithText("Rückgängig").assertExists()
        compose.runOnIdle { enabled.value = false }
        compose.waitForIdle(); assertCentred()
        compose.runOnIdle { enabled.value = true }
        compose.mainClock.advanceTimeBy(3_000)
        compose.waitForIdle(); assertCentred()
    }
    @Test fun expiredUndoHidesDurablyQueuedRemovalWithoutWaitingForServer() {
        hideOnCommit = true
        row().performTouchInput { swipeLeft(durationMillis = 600) }
        compose.onNodeWithText("Rückgängig").assertExists()
        compose.mainClock.advanceTimeBy(2_100)
        compose.waitForIdle()
        row().assertDoesNotExist()
        compose.runOnIdle { assertEquals(1, removed) }
        compose.runOnIdle { enabled.value = false }
        row().assertDoesNotExist()
        compose.runOnIdle { removalPending.value = false }
        row().assertExists()
    }
    @Test fun restoredPendingRemovalStaysHiddenWhileOfflineAndReturnsAfterRejection() {
        compose.runOnIdle { removalPending.value = true; enabled.value = false }
        row().assertDoesNotExist()
        compose.runOnIdle { enabled.value = true }
        row().assertDoesNotExist()
        compose.runOnIdle { removalPending.value = false }
        compose.waitForIdle(); assertCentred()
    }
}
