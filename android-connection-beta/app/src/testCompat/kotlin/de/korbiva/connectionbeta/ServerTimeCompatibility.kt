package de.korbiva.connectionbeta

import java.io.File
import java.time.format.DateTimeParseException

/** Runs with an actual Java 11 VM, not the host VM used by Robolectric. */
fun main(args: Array<String>) {
    check(System.getProperty("java.version").startsWith("11.0.13"))
    val withOffset = "2026-11-17T05:37:40.123456+00:00"
    try { java.time.Instant.parse(withOffset); error("Legacy control unexpectedly accepted offset") }
    catch (_: DateTimeParseException) { }
    check(parseServerInstant(withOffset) == parseServerInstant("2026-11-17T05:37:40.123456Z"))
    check(parseServerInstant("2026-11-17T01:30:00+02:00") == parseServerInstant("2026-11-16T23:30:00Z"))
    for (bad in listOf("2026-11-17T05:37:40", "2026-02-30T05:37:40Z", "2026-11-17T05:37:40.1234567890Z")) {
        try { parseServerInstant(bad); error("Invalid timestamp accepted") } catch (_: DateTimeParseException) { }
    }
    var previous: Snapshot? = null
    for (name in listOf("started", "presence", "purchased", "closed", "restored", "expired")) {
        val snap = Contract.snapshot(File(args.single(), "$name.json").readText(), previous)
        previous = snap
        val commands = ShoppingCommands(snap)
        val ranking = LearningRanking.from(commands)
        check(ranking.plans.size == 1) { "Planning timestamps silently dropped" }
        if (name == "presence") {
            val row = snap.data.getAsJsonArray("presence").single().asJsonObject
            check(parseServerInstant(row.text("expires_at")) > parseServerInstant(row.text("last_seen_at")))
        }
        if (name == "closed") check(ranking.trips.size == 1) { "Finished trip timestamp silently dropped" }
        if (name == "restored") check(commands.rows("trips").single().text("state") == "active")
        println("Java11: $name snapshot and dependent time paths passed")
    }
}
