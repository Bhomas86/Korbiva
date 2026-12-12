package de.korbiva.connectionbeta

import android.app.Application
import android.content.Context
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.util.Locale

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
class ProfileFormatTest {
    @get:Rule val compose = createEmptyComposeRule()

    @Test fun changingLanguageAndDecimalSeparatorPersistsBothChoicesIndependently() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val prefs = app.getSharedPreferences("appearance", Context.MODE_PRIVATE)
        prefs.edit().putString("language", "de").remove("decimalSeparator").commit()
        val activity = compose.runOnUiThread { Robolectric.buildActivity(MainActivity::class.java).setup() }
        try {
            compose.onNodeWithText("Dezimalzeichen: 0,5").performScrollTo().performClick()
            compose.onNodeWithText("0.5").performClick()
            compose.onNodeWithText("Sprache: Deutsch").performScrollTo().performClick()
            compose.onNodeWithText("Français").performClick()
            compose.onNodeWithText("Séparateur décimal: 0.5").performScrollTo().assertExists()
            compose.waitForIdle()
            assertEquals("fr", prefs.getString("language", null))
            assertEquals(".", prefs.getString("decimalSeparator", null))
        } finally {
            compose.runOnUiThread { activity.pause().stop().destroy() }
            prefs.edit().clear().commit()
        }
    }

    @Test fun allFiveLocalesHaveTheirOwnResources() {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val labels = mapOf("de" to "Sprache", "en" to "Language", "fr" to "Langue", "es" to "Idioma", "nl" to "Taal")
        for ((language, expected) in labels) {
            val configuration = android.content.res.Configuration(app.resources.configuration).apply {
                setLocale(Locale.forLanguageTag(language))
            }
            assertEquals(expected, app.createConfigurationContext(configuration).getString(R.string.sprache))
        }
        assertEquals(Locale.ENGLISH, AppLanguage.SYSTEM.resolve(listOf(Locale.JAPANESE)))
        assertEquals(Locale.FRENCH, AppLanguage.SYSTEM.resolve(listOf(Locale.JAPANESE, Locale.FRENCH)))
    }
}
