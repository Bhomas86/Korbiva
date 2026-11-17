package de.korbiva.connectionbeta

import org.junit.Test
import org.junit.Assert.*

@OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
class SyncDiagnosticsTest {
    @Test fun actualModelRetainsHttpFailureAfterRecovery() = kotlinx.coroutines.test.runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { audit ->
            val a = audit.actor(); audit.begin(a)
            a.wire.failNextSnapshot = 503; a.pulse()
            assertTrue(a.model.diagnostics.contains("HTTP 503"))
            a.pulse(); assertTrue(a.model.online)
            assertTrue(a.model.diagnostics.contains("HTTP 503"))
            assertFalse(a.model.diagnostics.contains("artificial-token"))
        }
    }

    private fun item(status: String, type: String = "trip.check_group") = OutboxItem("private-id", "private-account", "private-device", 7,
        """{"operation":{"type":"$type","name":"private-product","password":"private-token"}}""".toByteArray(), status)
    @Test fun uploadUncertaintyAndReceiptWaitStayDistinct() {
        assertTrue(diagnosticWork(item("uploading")).state.contains("unklar"))
        assertTrue(diagnosticWork(item("uploaded_unconfirmed")).state.contains("Worker-"))
        assertTrue(diagnosticWork(item("receipt_received")).state.contains("Snapshot/ACK"))
    }
    @Test fun payloadAndUnknownTypesNeverEnterExport() {
        val row = diagnosticWork(item("private-status", "private-operation"))
        val text = report(listOf(row))
        listOf("private-id", "private-account", "private-device", "private-product", "private-token", "private-status", "private-operation").forEach { assertFalse(text.contains(it)) }
    }
    @Test fun reportKeepsLastFailureAfterRecoveryAndExplainsServerLimit() {
        val text = report(listOf(diagnosticWork(item("uploaded_unconfirmed"))), "2026-11-17T00:00:00Z · HTTP 503")
        assertTrue(text.contains("HTTP 503")); assertTrue(text.contains("Verbindung: bestätigt"))
        assertTrue(text.contains("nicht feststellen, ob der Server-Worker läuft"))
        assertTrue(text.contains("#7 · Kauf"))
    }
    @Test fun exportIsBounded() {
        val row = diagnosticWork(item("pending_upload"))
        assertTrue(report(List(25) { row }).contains("Weitere 5 Aufträge"))
    }
    private fun report(work: List<DiagnosticWork>, error: String? = null) = diagnosticReport("Lesen", true, true, false, 10, 6, null, work, 0, false, error, null, null)
}
