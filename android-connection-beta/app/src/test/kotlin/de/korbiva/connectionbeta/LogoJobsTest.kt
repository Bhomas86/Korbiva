package de.korbiva.connectionbeta

import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class LogoJobsTest {
    @Test fun immediateCancellationCallbacksCannotInvalidateRegistryIterationOrKeepTokens() = runTest {
        val jobs=mutableMapOf<String,Job>();val tokens=mutableMapOf<String,Any>();val finished=mutableSetOf<String>()
        for (id in listOf("a","b","c")) {
            tokens[id]=Any()
            jobs[id]=launch(UnconfinedTestDispatcher(testScheduler)) {
                try { awaitCancellation() }
                finally { jobs.remove(id);finished.add(id) }
            }
        }
        val original=jobs.values.toList()
        cancelLogoJobs(jobs,tokens)
        assertTrue(jobs.isEmpty()); assertTrue(tokens.isEmpty())
        assertEquals(setOf("a","b","c"),finished)
        assertTrue(original.all { it.isCancelled })
    }
}
