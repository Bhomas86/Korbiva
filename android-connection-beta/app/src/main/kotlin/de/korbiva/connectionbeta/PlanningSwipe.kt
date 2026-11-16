package de.korbiva.connectionbeta

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp


/** Hold removal locally during Undo; only afterwards reserve an immutable guarded command.
 * Leaving the screen cancels the timer. A later snapshot must not silently renew its guard. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable fun PlanningSwipe(enabled: Boolean, label: String, remove: () -> Unit,
    content: @Composable () -> Unit) {
    var staged by remember { mutableStateOf<(() -> Unit)?>(null) }
    val currentlyEnabled by rememberUpdatedState(enabled)
    val scope = rememberCoroutineScope()
    DisposableEffect(staged) {
        val captured = staged
        val timer = captured?.let { UndoWindow.start(scope, { currentlyEnabled }, it, {}, { staged = null }) }
        onDispose { timer?.cancel() }
    }
    val state = rememberSwipeToDismissBoxState(confirmValueChange = { value ->
        if (value == SwipeToDismissBoxValue.EndToStart && enabled && staged == null) staged = remove
        false
    })
    if (staged != null) Card {
        Row(Modifier.fillMaxWidth().padding(12.dp)) {
            Text("$label · Entfernung vorgemerkt", Modifier.weight(1f))
            TextButton({ staged = null }) { Text("Rückgängig") }
        }
    } else SwipeToDismissBox(state, enableDismissFromStartToEnd = false,
        enableDismissFromEndToStart = enabled,
        backgroundContent = { Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.errorContainer).padding(16.dp)) { Text("Entfernen") } }) {
        Box(Modifier.fillMaxWidth()) { content() }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable fun SuggestionSwipe(hide: () -> Unit, content: @Composable () -> Unit) {
    val state = rememberSwipeToDismissBoxState(confirmValueChange = {
        if (it == SwipeToDismissBoxValue.EndToStart) hide()
        false
    })
    SwipeToDismissBox(state, enableDismissFromStartToEnd = false,
        backgroundContent = { Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceVariant).padding(16.dp)) { Text("Ausblenden") } }) {
        Box(Modifier.fillMaxWidth()) { content() }
    }
}
