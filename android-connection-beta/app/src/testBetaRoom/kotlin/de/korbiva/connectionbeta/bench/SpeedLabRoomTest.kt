package de.korbiva.connectionbeta.bench

import android.app.Application
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import de.korbiva.connectionbeta.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.SQLiteMode
import java.io.File
import java.nio.file.Files

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [31], manifest = Config.NONE)
@SQLiteMode(SQLiteMode.Mode.NATIVE)
class SpeedLabRoomTest {
    private fun recovery(cancel: Boolean) = runBlocking {
        val context=ApplicationProvider.getApplicationContext<Application>()
        val directory=Files.createTempDirectory("korbiva-lock-recovery-room").toFile()
        try {
            LabRecoveryCases.durableReceiptRecovery(context,{
                val db=Room.databaseBuilder(context,SyncDatabase::class.java,File(directory,"queue.sqlite3").absolutePath).build()
                BenchQueue(RoomSyncStore(db),{db.close()})
            },cancel)
        } finally { directory.deleteRecursively() }
    }
    @Test(timeout=120000) fun permanent423KeepsFrozenOperationsAcrossRoomReopen() { recovery(false) }
    @Test(timeout=120000) fun cancelled423WaitKeepsReportAndQueueAcrossRoomReopen() { recovery(true) }

    @Test(timeout = 120000) fun realRoomCountersSurviveTwoFullComparisonsAndReopen() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Application>()
        val directory = Files.createTempDirectory("korbiva-speed-room").toFile()
        try {
            BenchPeer().use { peer ->
                repeat(2) {
                    val test = SpeedLab(context, peer.session, peer.folder, { true }, {}, peer::factory, {
                        val db = Room.databaseBuilder(context, SyncDatabase::class.java, File(directory, "benchmark.sqlite3").absolutePath).build()
                        BenchQueue(RoomSyncStore(db), { db.close() })
                    })
                    val report = StrictJson.parse(test.run(8, 1, 500))
                    assertEquals(report.toString(), "completed", report.text("status"))
                    assertEquals(3, report.getAsJsonArray("results").size())
                }
            }
        } finally { directory.deleteRecursively() }
    }
}
