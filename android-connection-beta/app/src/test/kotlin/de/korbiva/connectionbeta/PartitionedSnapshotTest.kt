package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import org.junit.Assert.*
import org.junit.Test

class PartitionedSnapshotTest {
    private fun fixture(): JsonObject = javaClass.classLoader!!.getResourceAsStream("partitioned-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
    private fun scenario(n: Int = 0) = fixture().getAsJsonArray("scenarios")[n].asJsonObject
    private fun assemble(case: JsonObject, previous: Snapshot? = null) = PartitionedSnapshots.assemble(case.text("current"), case.getAsJsonObject("resources").text("catalog/current.json"), previous)

    @Test fun actualPythonProjectionMigratesAndRoundTripsWithoutChangingAckOrSourceGuards() {
        var previous: Snapshot? = null
        for (value in fixture().getAsJsonArray("scenarios")) {
            val case = value.asJsonObject
            val full = Contract.snapshot(case.getAsJsonObject("legacy").toString())
            val compact = assemble(case, previous ?: full)
            val restored = Contract.snapshot(compact.raw)
            assertEquals(full.version, restored.version)
            assertEquals(full.json.get("processed_sequences"), restored.json.get("processed_sequences"))
            assertEquals(compact.data, restored.data)
            assertNotNull(restored.partitionedCurrent)
            previous = restored
        }
    }
    @Test fun unchangedCatalogComesFromPersistentResourceCacheAnd304KeepsConfirmedView() {
        val case = scenario()
        val cache = MemoryResourceStore()
        val methods = mutableListOf<String>()
        var unchanged = false
        val client = NextcloudClient(Wire { _, url, _, _ ->
            methods.add(url.substringAfterLast('/'))
            if (url.endsWith("state/current.json")) {
                if (unchanged) Reply(304, "") else Reply(200, case.text("current"), "state-etag")
            } else Reply(200, case.getAsJsonObject("resources").text("catalog/current.json"))
        }, cache)
        val secret = LoginSecret("https://example.invalid", "Test", "test", "synthetic")
        val first = client.read(secret, null, null)
        client.read(secret, first.first, null)
        assertEquals(3, methods.size) // two current GETs, one catalog GET
        unchanged = true
        assertEquals(first.first, client.read(secret, first.first, first.second).first)
    }
    @Test fun mixedGenerationsRetryBoundedlyWithoutAcceptingPartialView() {
        val case = scenario()
        var currentReads = 0
        val client = NextcloudClient(Wire { _, url, _, _ ->
            if (url.endsWith("state/current.json")) { currentReads++; Reply(200, case.text("current")) }
            else Reply(200, "{}")
        })
        assertThrows(ResourceGenerationChanged::class.java) {
            client.read(LoginSecret("https://example.invalid", "Test", "test", "synthetic"), null, null)
        }
        assertEquals(3, currentReads)
    }
    @Test fun archiveHashDatasetAndPathsFailClosedAndFullMonthJoinsValidate() {
        val case = scenario(4); val compact = assemble(case)
        val resources = case.getAsJsonObject("resources")
        val index = HistoryRepository.index(resources.text("archive/index.json"), compact)
        for (ref in HistoryRepository.months(index)) {
            val month = HistoryRepository.month(resources.text(ref.path), ref, compact)
            assertNotNull(HistoryRepository.view(compact, listOf(month)))
            assertThrows(ResourceGenerationChanged::class.java) { HistoryRepository.month("{}", ref, compact) }
        }
        for (path in listOf("../state/current.json", "archive/2026-13.json", "https://example.invalid/a", "archive/0000-01.json")) {
            val ref = com.google.gson.JsonObject().apply { addProperty("path", path); addProperty("bytes", 2); addProperty("sha256", sha256("{}")) }
            assertThrows(TestFailure::class.java) { ResourceReference.parse(ref) }
        }
    }
    @Test fun weeklyLearningRetainsSuccessOnFailureAndImmediatelySuppressesInvalidatedData() {
        val cache = LearningCache(1000, "old", 10, LearningRanking(emptyList(), listOf(LearnedTrip("trip", "store", java.time.Instant.EPOCH, listOf("p")))))
        assertFalse(WeeklyLearning.due(cache, "new", 1001))
        assertTrue(WeeklyLearning.due(cache, "new", 1000 + WeeklyLearning.WEEK_MILLIS))
        assertFalse(WeeklyLearning.due(cache, "old", 1000 + WeeklyLearning.WEEK_MILLIS))
        val index = JsonObject().apply { addProperty("invalidated_at_version", 11) }
        assertTrue(WeeklyLearning.usable(cache, index).trips.isEmpty())
        val store = MemoryResourceStore(); WeeklyLearning.save(store, "k", cache)
        assertEquals(1000L, WeeklyLearning.read(store, "k")!!.succeededAt)
        assertEquals(cache.ranking.trips, WeeklyLearning.read(store, "k")!!.ranking.trips)
    }
}
