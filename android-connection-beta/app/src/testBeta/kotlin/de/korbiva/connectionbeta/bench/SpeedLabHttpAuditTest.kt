package de.korbiva.connectionbeta.bench

import de.korbiva.connectionbeta.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

/** Characterization of Beta8's failure, NOT acceptance of a fixed retry policy. */
class SpeedLabHttpAuditTest {
    private fun exercise(fault: String, status: Int) = runBlocking {
        BenchPeer().use { peer ->
            val queue = AuditMemoryQueue()
            var injected = false; var snapshots = 0
            val writes = mutableMapOf<String, MutableList<String>>()
            fun factory(root: String, active: () -> Boolean, parallel: Int) = LabWire(root, active, parallel, object : Wire {
                override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply {
                    val path = url.removePrefix(root)
                    if (method == "GET" && path == "state/current.json") snapshots++
                    val selected = method == "GET" && (if (fault == "receipt") path.startsWith("receipts/") else path == "state/current.json" && snapshots == 2)
                    if (selected && !injected) { injected = true; return Reply(status, "private-response-must-not-be-exported") }
                    if (method == "PUT" && path.startsWith("inbox/")) synchronized(writes) { writes.getOrPut(path) { mutableListOf() }.add(body!!) }
                    return peer.http(method, path, body, headers)
                }
            })
            fun lab() = SpeedLab(ShoppingAudit.headlessApplication(), peer.session, peer.folder, { true }, {}, ::factory, { BenchQueue(queue, {}) })
            val failed = StrictJson.parse(lab().run(8, 1, 3000))
            assertTrue(injected)
            assertEquals("failed", failed.text("status"))
            assertEquals("HttpFailure", failed.text("error_class"))
            assertFalse(failed.toString().contains("private-response"))
            val frozen = queue.items.map { it.copy(bytes=it.bytes.copyOf()) }
            if (fault == "receipt") assertEquals(1, frozen.size) else assertTrue(frozen.isEmpty())
            val resumed = StrictJson.parse(lab().run(8, 1, 3000))
            assertEquals(resumed.toString(), "completed", resumed.text("status"))
            assertTrue(queue.items.isEmpty())
            for (item in frozen) {
                val original = String(item.bytes)
                assertTrue(writes.values.any { it.contains(original) })
                assertTrue(writes.values.filter { it.contains(original) }.all { it.distinct().size == 1 })
            }
            assertTrue(writes.values.all { it.distinct().size == 1 })
        }
    }
    @Test(timeout=60000) fun receipt423FailureAndExplicitResumePreserveFrozenOperations() { exercise("receipt", 423) }
    @Test(timeout=60000) fun snapshot423FailureAndExplicitResumePreserveCounters() { exercise("snapshot", 423) }
    @Test(timeout=60000) fun receipt403IsReportedWithoutAutomaticRetryOrOperationReplacement() { exercise("receipt", 403) }
}
