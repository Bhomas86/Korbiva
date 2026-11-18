package de.korbiva.connectionbeta

import android.app.Application
import androidx.room.Room
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.ViewModelStore
import androidx.lifecycle.ViewModelStoreOwner
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.runTest
import org.junit.Test
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode
import java.io.File
import java.nio.file.Files

internal fun nativeAuditQueue(): AuditQueueHandle {
    val directory = Files.createTempDirectory("korbiva-full-shopping-room").toFile()
    fun open(): AuditQueueHandle {
        val db = Room.databaseBuilder(ApplicationProvider.getApplicationContext<Application>(), SyncDatabase::class.java,
            File(directory, "queue.sqlite3").absolutePath).build()
        return AuditQueueHandle(RoomSyncStore(db), { db.close() }, { directory.deleteRecursively() }, ::open)
    }
    return open()
}

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
@OptIn(ExperimentalCoroutinesApi::class)
class ShoppingFlowRoomAuditTest {
    @Test fun ap13OrderedMultiCheckThroughActualRoomModelDavAndPythonWorker() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { audit ->
            val a = audit.actor(); val trip = audit.begin(a)
            audit.peer.call("enable_v2"); a.pulse()
            assertNotNull(a.model.session!!.snapshot!!.partitionedCurrent)
            a.model.checkAfterUndo(trip, audit.milk)
            a.model.checkAfterUndo(trip, audit.unspecified)
            assertEquals(setOf(audit.milk, audit.unspecified), a.model.undoProducts)
            testScheduler.advanceTimeBy(2_001); testScheduler.runCurrent()
            a.settle { a.model.undoProducts.isEmpty() && a.model.pendingCount == 2 && !a.model.busy }
            assertEquals(1, audit.peer.uploads("trip.check_group").size)
            audit.peer.tick(); a.pulse(); a.pulse()
            assertEquals(2, audit.peer.uploads("trip.check_group").size)
            audit.peer.tick(); a.pulse()
            assertEquals(0, a.model.pendingCount); assertTrue(a.model.conflicts.isEmpty())
            assertEquals(setOf(audit.milk, audit.unspecified), a.commands().purchases(trip).map { it.text("product_id") }.toSet())
            a.submit(a.commands().finish(trip)); audit.commit(a)
            a.settle { a.model.archiveMonths.isNotEmpty() }
            a.model.loadMonth(a.model.archiveMonths.first())
            a.settle { a.model.archiveSnapshot != null }
            assertEquals("closed", ShoppingCommands(a.model.archiveSnapshot!!).entity("trips", trip).text("state"))
            assertEquals(0, a.wire.backgroundCalls)
        }
    }
    @Test fun malformedReceiptRecoveryCycle() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.malformedReceiptRecoveryCycle(it) }
    }
    @Test fun malformedSnapshotRecoveryCycle() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.malformedSnapshotRecoveryCycle(it) }
    }
    @Test fun unspecified() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.unspecified(it) }
    }
    @Test fun undoBeforeDeadline() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.undoBeforeDeadline(it) }
    }
    @Test fun completeCycle() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.completeCycle(it) }
    }
    @Test fun groupUndoAndStaleGuard() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.groupUndoAndStaleGuard(it) }
    }
    @Test fun workerPause() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.workerPause(it) }
    }
    @Test fun publicationCrash() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.publicationCrash(it) }
    }
    @Test fun staleSnapshot() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.staleSnapshot(it) }
    }
    @Test fun delayedReceipt() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.delayedReceipt(it) }
    }
    @Test fun manualRetryAfterLostReply() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.manualRetryAfterLostReply(it) }
    }
    @Test fun backgroundBeforeDeadline() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.backgroundBeforeDeadline(it) }
    }
    @Test fun backgroundAfterReservation() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.backgroundAfterReservation(it) }
    }
    @Test fun concurrentStart() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.concurrentStart(it) }
    }
    @Test fun concurrentPurchase() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.concurrentPurchase(it) }
    }
    @Test fun foreignPurchaseDuringUndo() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.foreignPurchaseDuringUndo(it) }
    }
    @Test fun foreignQuantityDuringUndo() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.foreignQuantityDuringUndo(it) }
    }
    @Test fun foreignFinishDuringUndo() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.foreignFinishDuringUndo(it) }
    }
    @Test fun latePresenceAfterFinish() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.latePresenceAfterFinish(it) }
    }
    @Test fun serverRetryAfterIsHonored() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.serverRetryAfterIsHonored(it) }
    }

    @Test fun lateBusinessAfterFinishRemainsAConflict() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.lateBusinessAfterFinishRemainsAConflict(it) }
    }

    @Test fun appRecreationRestoresFrozenPurchase() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.appRecreationRestoresFrozenPurchase(it) }
    }

    @Test fun protectedSaveFailureAfterCommitIsRecoverable() = runTest {
        ShoppingAudit(testScheduler, ApplicationProvider.getApplicationContext(), ::nativeAuditQueue).use { ShoppingAuditCases.protectedSaveFailureAfterCommitIsRecoverable(it) }
    }

    @Test fun productionViewModelFactoryKeepsItsApplicationConstructor() {
        val holder = ViewModelStore()
        val owner = object : ViewModelStoreOwner { override val viewModelStore = holder }
        val app = ApplicationProvider.getApplicationContext<Application>()
        val model = ViewModelProvider(owner, ViewModelProvider.AndroidViewModelFactory.getInstance(app))[ConnectionModel::class.java]
        assertNull(model.session); assertFalse(model.canPlan)
        model.start(); model.stop(); holder.clear()
    }

}
