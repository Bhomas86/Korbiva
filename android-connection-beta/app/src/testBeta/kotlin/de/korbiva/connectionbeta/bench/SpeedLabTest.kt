package de.korbiva.connectionbeta.bench

import de.korbiva.connectionbeta.*
import com.google.gson.JsonObject
import kotlinx.coroutines.runBlocking
import org.junit.Test
import org.junit.Assert.*
import java.io.File
import java.util.concurrent.TimeUnit

internal class BenchPeer : AutoCloseable {
    private val root = generateSequence(File(requireNotNull(System.getProperty("user.dir"))).absoluteFile) { it.parentFile }.first { File(it, "tools/tests/beta_speed_peer.py").exists() }
    private val process = ProcessBuilder("python3", File(root, "tools/tests/beta_speed_peer.py").path).directory(root).redirectError(ProcessBuilder.Redirect.INHERIT).start()
    private val output = process.outputStream.bufferedWriter(); private val input = process.inputStream.bufferedReader()
    @Synchronized fun http(method: String, path: String, body: String?, headers: Map<String, String>): Reply {
        val device = path.split('/').getOrNull(1)?.takeIf { it.matches(Regex("[0-9a-f]{32}")) } ?: "0000000000000000000000000000005c"
        val r = obj("unused", "action" to "http", "method" to method, "path" to path, "device" to device, "body" to (body ?: ""),
            "create_only" to (headers["If-None-Match"] == "*"), "etag" to headers["If-None-Match"]).apply { remove("type") }
        output.write(r.toString()); output.newLine(); output.flush()
        val result = StrictJson.parse(input.readLine() ?: error("Peer exited"))
        check(result.get("ok").asBoolean)
        val v = result.getAsJsonObject("result")
        return Reply(v.number("status").toInt(), v.text("body"), v.text("etag"))
    }
    val session = SavedSession(LoginSecret("https://cloud.example.invalid", "OrdinaryLists", "audit-a", "artificial-token"), Account("audit-a", "Artificial"), null, null, null, "f2".repeat(16))
    val folder = "Tempo-Test-" + "f0".repeat(16)
    fun factory(root: String, active: () -> Boolean, parallel: Int) = LabWire(root, active, parallel, object : Wire {
        override fun request(method: String, url: String, headers: Map<String, String>, body: String?) = http(method, url.removePrefix(root), body, headers)
    })
    override fun close() { output.close(); if (!process.waitFor(5, TimeUnit.SECONDS)) process.destroyForcibly(); input.close() }
}

class SpeedLabTest {
    @Test(timeout = 60000) fun lostLocalCountersFailClosedWithoutNewOperations() = runBlocking {
        BenchPeer().use { peer ->
            fun fresh() = SpeedLab(ShoppingAudit.headlessApplication(), peer.session, peer.folder, { true }, {}, peer::factory,
                { BenchQueue(AuditMemoryQueue(), {}) })
            assertEquals("completed", StrictJson.parse(fresh().run(8, 1, 1000)).text("status"))
            val failed = StrictJson.parse(fresh().run(8, 1, 1000))
            assertEquals("failed", failed.text("status"))
            assertEquals("Lokale Geräteidentitäten laden", failed.text("stage"))
            assertEquals(0, failed.getAsJsonArray("results").size())
        }
    }
    @Test(timeout = 60000) fun actualQueueTransportAndWorkerCompareAllProfiles() = runBlocking {
        BenchPeer().use { peer ->
            val progress = mutableListOf<String>()
            val lab = SpeedLab(ShoppingAudit.headlessApplication(), peer.session, peer.folder, { true }, { progress.add(it) }, peer::factory,
                { BenchQueue(AuditMemoryQueue(), {}) })
            val report = StrictJson.parse(lab.run(8, 1, 500))
            assertEquals(report.toString(), "completed", report.text("status"))
            val rows = report.getAsJsonArray("results").map { it.asJsonObject }
            assertEquals(3, rows.size)
            assertTrue(progress.any { it.contains("29/29 Messschritte erledigt") && it.contains("Schritt seit ") })
            val counts = progress.mapNotNull { Regex("([0-9]+)/29 Messschritte erledigt").find(it)?.groupValues?.get(1)?.toInt() }
            assertTrue(counts.isNotEmpty() && counts.all { it in 0..29 })
            assertEquals(0,report.getAsJsonObject("transport").number("retry_attempts_started"))
            assertTrue(rows.all { it.get("data_safety_checks_passed").asBoolean && it.number("concurrent_revision_conflicts") == 1L })
            assertEquals(2, rows.count { it.get("purchases_complete").asBoolean })
            val speculative = rows.single { it.text("profile") == "speculative" }
            val phase = speculative.getAsJsonArray("phases").last().asJsonObject
            assertEquals(1, phase.number("confirmed")); assertEquals(7, phase.number("rejected"))
            assertEquals(7, phase.getAsJsonObject("rejection_codes").number("VERSION_CONFLICT"))
            assertFalse(report.toString().contains("artificial-token")); assertFalse(report.toString().contains("cloud.example"))
            assertFalse(report.toString().contains("audit-a"))
        }
    }
    @Test fun percentilesKeepTailAndEmptyCases() {
        assertEquals(0, percentile(emptyList(), .95)); assertEquals(20, percentile((1L..20L).toList(), 1.0))
        assertEquals(19, percentile((1L..20L).toList(), .95)); assertEquals(10, percentile((1L..20L).toList(), .5))
    }
    @Test fun laboratoryCannotBeTheNormalFolderOrDataset() {
        BenchPeer().use { peer ->
            val m = StrictJson.parse(peer.http("GET", "benchmark.json", null, emptyMap()).body)
            val s = Contract.snapshot(peer.http("GET", "state/current.json", null, emptyMap()).body)
            validateLab(peer.folder, peer.session, m, s)
            for ((folder, session) in listOf("OrdinaryLists" to peer.session, peer.folder to peer.session.copy(snapshot=s), peer.folder to peer.session.copy(secret=peer.session.secret.copy(folder=peer.folder)))) {
                try { validateLab(folder, session, m, s); fail("Nonisolated laboratory accepted") } catch (_: IllegalArgumentException) { }
            }
        }
    }
    @Test fun foreignRequestsAndBackgroundAreRejectedBeforeNetwork() {
        var calls = 0
        val fake = object : Wire { override fun request(method: String, url: String, headers: Map<String, String>, body: String?): Reply { calls++; return Reply(200, "") } }
        val root = "https://cloud.example.invalid/lab/"
        try { LabWire(root, { true }, 1, fake).request("PUT", "https://cloud.example.invalid/real/state", emptyMap(), ""); fail() } catch (_: IllegalArgumentException) { }
        try { LabWire(root, { false }, 1, fake).request("GET", root+"state", emptyMap(), null); fail() } catch (_: IllegalStateException) { }
        assertEquals(0, calls)
    }
}
