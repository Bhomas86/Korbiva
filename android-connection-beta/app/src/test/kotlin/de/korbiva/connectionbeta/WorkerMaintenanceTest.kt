package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import java.time.Instant

class WorkerMaintenanceTest {
    private val raw="""{"schema":1,"status":"running","version":"synthetic-v1","updated_at":"2026-11-19T10:00:00Z","last_cycle_at":"2026-11-19T09:59:59Z","state_version":42,"last_error":{"at":"2026-11-18T10:00:00Z","code":"SyncError"}}"""
    @Test fun statusHasDatesAndReadableErrorAndStaleness() {
        val current=WorkerMaintenance.describe(raw,Instant.parse("2026-11-19T10:00:30Z"))
        assertTrue(current.contains("Datenstand: 42"));assertTrue(current.contains("Letzter Fehler: 2026-11-18"))
        assertTrue(current.contains("nicht bestätigt werden"));assertFalse(current.contains("Meldung veraltet"))
        assertTrue(WorkerMaintenance.describe(raw,Instant.parse("2026-11-19T10:05:00Z")).contains("Meldung veraltet"))
    }
    @Test fun unrecognizedOrUnboundedStatusDoesNotExposeArbitraryErrorText() {
        for(value in listOf(raw.replace("SyncError","PRIVATE"),raw.replace("\"schema\":1","\"schema\":2")," ".repeat(8193))) {
            try {WorkerMaintenance.describe(value);fail("must reject")}catch(_:TestFailure){}
        }
    }
    @Test fun maintenanceReadIsAuthenticatedAndOptional() {
        val secret=LoginSecret("https://example.invalid","Synthetic","alias","PRIVATE")
        val client=NextcloudClient(Wire { method,url,headers,_ ->
            assertEquals("GET",method);assertTrue(url.endsWith("/member/Synthetic/state/maintenance.json"))
            assertTrue(headers.getValue("Authorization").startsWith("Basic "));Reply(404,"")
        })
        assertNull(client.maintenance(secret,"member"))
    }
}
