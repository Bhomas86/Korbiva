package de.korbiva.connectionbeta

import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.nio.file.Files

@OptIn(ExperimentalCoroutinesApi::class)
class EnrollmentCacheModelTest {
    @Test fun brokenRealDiskCacheStillReachesPersonalEnrollmentWithoutGrantingWrites() = runTest {
        val fixture=javaClass.classLoader!!.getResourceAsStream("partitioned-worker-scenarios.json")!!.bufferedReader().use {
            StrictJson.parse(it.readText()).getAsJsonArray("scenarios")[0].asJsonObject
        }
        val device="e".repeat(32)
        val storage=AuditSessions(SavedSession(LoginSecret("https://example.invalid","Synthetic","alias","PRIVATE"),Account("member","Synthetic"),null,null,null,device,true))
        val root=Files.createTempDirectory("broken-local-cache").toFile()
        val blocked=File(root,"blocked").apply {writeText("not a directory")}
        var enrollmentPuts=0;var calls=0
        val wire=Wire {method,url,_,_ ->
            calls++
            when {
                url.contains("/ocs/")->Reply(200,"""{"ocs":{"meta":{"statuscode":100},"data":{"id":"member","display-name":"Synthetic"}}}""")
                url.endsWith("/state/current.json")->Reply(200,fixture.text("current"))
                url.endsWith("/catalog/current.json")->Reply(200,fixture.getAsJsonObject("resources").text("catalog/current.json"))
                method=="MKCOL"->Reply(201,"")
                method=="PUT"->{enrollmentPuts++;Reply(201,"")}
                else->Reply(404,"")
            }
        }
        val scope=CoroutineScope(SupervisorJob()+StandardTestDispatcher(testScheduler))
        val model=ConnectionModel(ShoppingAudit.headlessApplication(),ConnectionDependencies(storage,AuditMemoryQueue(),scope,wire={wire},io=StandardTestDispatcher(testScheduler),resources=FileResourceStore(blocked)))
        try {
            model.start();testScheduler.runCurrent()
            assertEquals(1,enrollmentPuts);assertEquals(2,model.enrollmentProgress!!.step)
            assertFalse(model.canPlan);assertFalse(model.online);assertEquals(0,model.pendingCount)
            assertTrue(model.diagnostics.contains("Lokaler Lesecache übersprungen"))
            assertFalse(model.diagnostics.contains("PRIVATE"));assertFalse(model.diagnostics.contains(root.path))
            val before=calls;model.stop();testScheduler.advanceTimeBy(5_000);testScheduler.runCurrent();assertEquals(before,calls)
        } finally {model.stop();scope.cancel();root.deleteRecursively()}
    }
    @Test fun transportTimeoutShowsSecondStepAndResourceRoleRatherThanStaleLoginStep() = runTest {
        val device="f".repeat(32)
        val storage=AuditSessions(SavedSession(LoginSecret("https://example.invalid","Synthetic","alias","PRIVATE"),Account("member","Synthetic"),null,null,null,device,true))
        val scope=CoroutineScope(SupervisorJob()+StandardTestDispatcher(testScheduler))
        val wire=Wire {_,url,_,_->if(url.contains("/ocs/")) Reply(200,"""{"ocs":{"meta":{"statuscode":100},"data":{"id":"member","display-name":"Synthetic"}}}""") else throw java.net.SocketTimeoutException("PRIVATE")}
        val model=ConnectionModel(ShoppingAudit.headlessApplication(),ConnectionDependencies(storage,AuditMemoryQueue(),scope,wire={wire},io=StandardTestDispatcher(testScheduler)))
        try {
            model.start();testScheduler.runCurrent()
            assertEquals(2,model.enrollmentProgress!!.step)
            assertTrue(model.message.contains("Serverstand lesen"));assertTrue(model.message.contains("Zeitüberschreitung"))
            assertFalse(model.diagnostics.contains("PRIVATE"));assertFalse(model.canPlan)
        } finally {model.stop();scope.cancel()}
    }
}
