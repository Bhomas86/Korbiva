package de.korbiva.connectionbeta

import kotlinx.coroutines.*
import org.junit.Test
import org.junit.Assert.*

class UndoWindowTest {
    @Test fun noOperationIsCreatedUntilWholeUndoWindowHasElapsed() = runBlocking {
        val clock = CompletableDeferred<Unit>(); var committed = 0; var requested = 0L
        val task = UndoWindow.start(this, { true }, { committed++ }, { fail() }, {}, { ms -> requested = ms; clock.await() })
        yield(); assertEquals(2_000L, requested); assertEquals(0, committed)
        clock.complete(Unit); task.join(); assertEquals(1, committed)
    }
    @Test fun undoOrNavigationCancellationCreatesNoOperation() = runBlocking {
        val clock = CompletableDeferred<Unit>(); var committed = false; var finished = false
        val task = UndoWindow.start(this, { true }, { committed = true }, { fail() }, { finished = true }, { clock.await() })
        yield(); task.cancelAndJoin(); clock.complete(Unit)
        assertFalse(committed); assertTrue(finished)
    }
    @Test fun changedSourcesOrBackgroundInvalidatesTheUnsentCheck() = runBlocking {
        var foreground = true; var revision = 1; var aborted = 0
        val clock = CompletableDeferred<Unit>()
        val task = UndoWindow.start(this, { foreground && revision == 1 }, { fail() }, { aborted++ }, {}, { clock.await() })
        yield(); foreground = false; revision = 2; clock.complete(Unit); task.join()
        assertEquals(1, aborted)
    }
}
