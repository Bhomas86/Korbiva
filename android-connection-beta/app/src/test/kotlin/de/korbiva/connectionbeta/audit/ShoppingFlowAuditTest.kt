package de.korbiva.connectionbeta

import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class ShoppingFlowAuditTest {
    @Test fun malformedReceiptRecoveryCycle() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.malformedReceiptRecoveryCycle(it) }
    }
    @Test fun malformedSnapshotRecoveryCycle() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.malformedSnapshotRecoveryCycle(it) }
    }
    @Test fun unspecified() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.unspecified(it) }
    }
    @Test fun undoBeforeDeadline() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.undoBeforeDeadline(it) }
    }
    @Test fun completeCycle() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.completeCycle(it) }
    }
    @Test fun groupUndoAndStaleGuard() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.groupUndoAndStaleGuard(it) }
    }
    @Test fun workerPause() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.workerPause(it) }
    }
    @Test fun publicationCrash() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.publicationCrash(it) }
    }
    @Test fun staleSnapshot() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.staleSnapshot(it) }
    }
    @Test fun delayedReceipt() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.delayedReceipt(it) }
    }
    @Test fun manualRetryAfterLostReply() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.manualRetryAfterLostReply(it) }
    }
    @Test fun backgroundBeforeDeadline() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.backgroundBeforeDeadline(it) }
    }
    @Test fun backgroundAfterReservation() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.backgroundAfterReservation(it) }
    }
    @Test fun concurrentStart() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.concurrentStart(it) }
    }
    @Test fun concurrentPurchase() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.concurrentPurchase(it) }
    }
    @Test fun foreignPurchaseDuringUndo() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.foreignPurchaseDuringUndo(it) }
    }
    @Test fun foreignQuantityDuringUndo() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.foreignQuantityDuringUndo(it) }
    }
    @Test fun foreignFinishDuringUndo() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.foreignFinishDuringUndo(it) }
    }
    @Test fun latePresenceAfterFinish() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.latePresenceAfterFinish(it) }
    }
    @Test fun serverRetryAfterIsHonored() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.serverRetryAfterIsHonored(it) }
    }

    @Test fun lateBusinessAfterFinishRemainsAConflict() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.lateBusinessAfterFinishRemainsAConflict(it) }
    }

    @Test fun appRecreationRestoresFrozenPurchase() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.appRecreationRestoresFrozenPurchase(it) }
    }

    @Test fun protectedSaveFailureAfterCommitIsRecoverable() = runTest {
        ShoppingAudit(testScheduler, ShoppingAudit.headlessApplication()).use { ShoppingAuditCases.protectedSaveFailureAfterCommitIsRecoverable(it) }
    }

}
