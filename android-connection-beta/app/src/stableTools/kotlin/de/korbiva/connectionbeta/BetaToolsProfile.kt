package de.korbiva.connectionbeta

import androidx.compose.runtime.Composable

/** Stable bridge: no benchmark classes, controls or network code in this source set. */
@Suppress("UNUSED_PARAMETER")
@Composable fun BetaToolsProfile(session: SavedSession?, pauseSync: () -> Unit, resumeSync: () -> Unit) = Unit
