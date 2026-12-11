package de.korbiva.connectionbeta

import android.app.Application
import kotlinx.coroutines.*

/** Ports for exercising the actual app orchestration without accounts or live DAV. */
internal class ConnectionDependencies(
    val sessions: SessionStorage,
    val queue: SyncStore,
    val scope: CoroutineScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate),
    val wire: (() -> Boolean) -> Wire = { HttpsWire(it) },
    val io: CoroutineDispatcher = Dispatchers.IO,
    val undoWait: suspend (Long) -> Unit = { delay(it) },
    val nanoTime: () -> Long = System::nanoTime,
    val close: () -> Unit = {},
    val resources: ResourceStore = MemoryResourceStore(),
    val nativeWire: (() -> Boolean) -> Wire = wire
) {
    companion object {
        fun production(application: Application): ConnectionDependencies {
            val db = SyncDatabase.open(application)
            return ConnectionDependencies(EncryptedStore(application), RoomSyncStore(db), close = { db.close() },
                resources = FileResourceStore(java.io.File(application.noBackupFilesDir, "snapshot-resources")).resilient(),
                nativeWire = { HttpsWire(it, setOf(409)) })
        }
    }
}
