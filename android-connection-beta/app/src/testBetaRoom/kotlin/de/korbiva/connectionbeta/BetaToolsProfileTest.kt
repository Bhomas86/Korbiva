package de.korbiva.connectionbeta

import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import de.korbiva.connectionbeta.bench.BenchPeer
import kotlinx.coroutines.awaitCancellation
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
class BetaToolsProfileTest {
    @get:Rule val compose = createEmptyComposeRule()
    @Test fun validatedStartAndCancelPauseAndResumeNormalSync() {
        lateinit var activity: ActivityController<ComponentActivity>
        compose.runOnUiThread { activity = Robolectric.buildActivity(ComponentActivity::class.java).setup() }
        var pauses = 0; var resumes = 0; var cancelled = false
        try {
            BenchPeer().use { peer ->
                compose.runOnUiThread {
                    activity.get().setContent { MaterialTheme { Column(Modifier.verticalScroll(rememberScrollState())) {
                        BetaToolsCard(peer.session, { pauses++ }, { resumes++ }) { _, _, _, _, _, active, _ ->
                            assertTrue(active())
                            try { awaitCancellation() } finally { cancelled = true }
                        }
                    } } }
                }
                compose.onNodeWithText("Messbereich öffnen").performClick()
                compose.onNodeWithText("Drei Varianten vergleichen").performScrollTo().assertIsNotEnabled()
                compose.onNode(hasSetTextAction()).performTextReplacement(peer.folder)
                compose.onNodeWithText("Drei Varianten vergleichen").performScrollTo().assertIsEnabled().performClick()
                compose.waitForIdle()
                assertEquals(1, pauses)
                compose.onNodeWithText("Messung abbrechen").performScrollTo().performClick()
                compose.waitForIdle()
                assertTrue(cancelled); assertEquals(1, resumes)
            }
        } finally { compose.runOnUiThread { activity.pause().stop().destroy() } }
    }

    @Test fun leavingProfileCancelsLabAndResumesForegroundNormalSync() {
        lateinit var activity: ActivityController<ComponentActivity>
        compose.runOnUiThread { activity = Robolectric.buildActivity(ComponentActivity::class.java).setup() }
        val visible = mutableStateOf(true)
        var resumes = 0; var cancelled = false
        try {
            BenchPeer().use { peer ->
                compose.runOnUiThread {
                    activity.get().setContent { MaterialTheme { Column(Modifier.verticalScroll(rememberScrollState())) {
                        if (visible.value) BetaToolsCard(peer.session, {}, { resumes++ }) { _, _, _, _, _, _, _ ->
                            try { awaitCancellation() } finally { cancelled = true }
                        }
                    } } }
                }
                compose.onNodeWithText("Messbereich öffnen").performClick()
                compose.onNode(hasSetTextAction()).performTextReplacement(peer.folder)
                compose.onNodeWithText("Drei Varianten vergleichen").performScrollTo().performClick()
                compose.waitForIdle()
                compose.runOnUiThread { visible.value = false }
                compose.waitForIdle()
                assertTrue(cancelled); assertEquals(1, resumes)
            }
        } finally { compose.runOnUiThread { activity.pause().stop().destroy() } }
    }
    @Test fun diagnosticSummaryDetailsAndClipboardContainSameReport() {
        lateinit var activity: ActivityController<ComponentActivity>
        compose.runOnUiThread { activity = Robolectric.buildActivity(ComponentActivity::class.java).setup() }
        val report="""{"schema":1,"status":"failed","app_version":"0.2.1-beta.9","transport":{"lock_responses":4,"retry_attempts_started":3,"actual_retry_wait_ms":3500},"failure":{"http_status":423,"resource":"snapshot","attempts":4,"reason":"attempt_limit"}}"""
        try {
            BenchPeer().use { peer ->
                compose.runOnUiThread {
                    activity.get().setContent { MaterialTheme { Column(Modifier.verticalScroll(rememberScrollState())) {
                        BetaToolsCard(peer.session, {}, {}) { _, _, _, _, _, _, _ -> report }
                    } } }
                }
                compose.onNodeWithText("Messbereich öffnen").performClick()
                compose.onNode(hasSetTextAction()).performTextReplacement(peer.folder)
                compose.onNodeWithText("Drei Varianten vergleichen").performScrollTo().performClick()
                compose.waitForIdle()
                compose.onNodeWithText("4 Sperrantworten",substring=true).assertExists()
                compose.onNodeWithText("HTTP 423 bei snapshot",substring=true).assertExists()
                compose.onNodeWithText("Bericht: 0.2.1-beta.9",substring=true).assertExists()
                compose.onNodeWithText(report).assertDoesNotExist()
                compose.onNodeWithText("Berichtsdetails anzeigen").performScrollTo().performClick()
                compose.onNodeWithText(report).assertExists()
                compose.onNodeWithText("Messbericht kopieren").performScrollTo().performClick()
                compose.runOnUiThread {
                    val clipboard=activity.get().getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                    assertEquals(report,clipboard.primaryClip?.getItemAt(0)?.text?.toString())
                }
            }
        } finally { compose.runOnUiThread { activity.pause().stop().destroy() } }
    }

}
