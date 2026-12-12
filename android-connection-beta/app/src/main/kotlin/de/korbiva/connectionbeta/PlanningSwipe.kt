package de.korbiva.connectionbeta

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp


/** Hold removal locally during Undo; only afterwards reserve an immutable guarded command.
 * Leaving the screen cancels the timer. A later snapshot must not silently renew its guard. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable fun PlanningSwipe(enabled: Boolean, label: String, remove: () -> Unit,
    removalPending: Boolean = false,
    content: @Composable () -> Unit) {
    val labels = appStrings()
    if (removalPending) return
    var staged by remember { mutableStateOf<(() -> Unit)?>(null) }
    val currentlyEnabled by rememberUpdatedState(enabled)
    val currentRemove by rememberUpdatedState(remove)
    val scope = rememberCoroutineScope()
    LaunchedEffect(enabled) { if (!enabled) staged = null }
    DisposableEffect(staged, enabled) {
        val captured = staged?.takeIf { enabled }
        val timer = captured?.let { UndoWindow.start(scope, { currentlyEnabled }, it, {}, { staged = null }) }
        onDispose { timer?.cancel() }
    }
    if (staged != null) Card {
        Row(Modifier.fillMaxWidth().padding(12.dp)) {
            Text(labels.text(R.string.entfernung_vorgemerkt_2, label), Modifier.weight(1f))
            TextButton({ staged = null }) { Text(labels.text(R.string.ruckgangig)) }
        }
    } else if (!enabled) {
        Box(Modifier.fillMaxWidth()) { content() }
    } else {
        // Dispose the drag state during Undo/read-only mode. Reusing it can preserve a
        // cancelled offset when connectivity or a local reservation disables gestures.
        val state = rememberSwipeToDismissBoxState(confirmValueChange = { value ->
            if (value == SwipeToDismissBoxValue.EndToStart && currentlyEnabled && staged == null) staged = currentRemove
            false
        })
        SwipeToDismissBox(state, modifier = Modifier.clip(CardDefaults.shape), enableDismissFromStartToEnd = false,
            backgroundContent = {
                if (state.dismissDirection != SwipeToDismissBoxValue.Settled)
                    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.errorContainer).padding(16.dp)) { Text(labels.text(R.string.entfernen)) }
            }) {
            Box(Modifier.fillMaxWidth()) { content() }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable fun SuggestionSwipe(hide: () -> Unit, content: @Composable () -> Unit) {
    val labels = appStrings()
    val state = rememberSwipeToDismissBoxState(confirmValueChange = {
        if (it == SwipeToDismissBoxValue.EndToStart) hide()
        false
    })
    SwipeToDismissBox(state, enableDismissFromStartToEnd = false,
        modifier = Modifier.clip(CardDefaults.shape),
        backgroundContent = { Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceVariant).padding(16.dp)) { Text(labels.text(R.string.ausblenden)) } }) {
        Box(Modifier.fillMaxWidth()) { content() }
    }
}
