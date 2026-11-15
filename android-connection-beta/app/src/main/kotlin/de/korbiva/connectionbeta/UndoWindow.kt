package de.korbiva.connectionbeta

import kotlinx.coroutines.*

object UndoWindow {
    const val MILLIS = 2_000L
    fun start(scope: CoroutineScope, stillValid: () -> Boolean, commit: () -> Unit, aborted: () -> Unit,
        finished: () -> Unit, wait: suspend (Long) -> Unit = { delay(it) }): Job = scope.launch {
        try {
            wait(MILLIS)
            currentCoroutineContext().ensureActive()
            if (stillValid()) commit() else aborted()
        } finally { finished() }
    }
}
