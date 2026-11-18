package de.korbiva.connectionbeta

import kotlinx.coroutines.Job

/** Cancellation can immediately run a finally block which mutates the registry. */
internal fun cancelLogoJobs(jobs: MutableMap<String, Job>, tokens: MutableMap<String, Any>) {
    val pending = jobs.values.toList()
    jobs.clear(); tokens.clear()
    pending.forEach { it.cancel() }
}
