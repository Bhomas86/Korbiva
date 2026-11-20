package de.korbiva.connectionbeta

import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class EnrollmentModelTest {
    @Test fun forgedReadyStatusDoesNotAuthorizeWritesWithoutConfirmedSnapshot() = runTest {
        val device="a".repeat(32)
        val session=SavedSession(LoginSecret("https://example.invalid","Synthetic","alias","PRIVATE"),Account("member","Synthetic"),null,null,null,device,true)
        val storage=object:SessionStorage {
            var saved:SavedSession?=session
            override fun load()=saved
            override fun save(s:SavedSession){saved=s}
            override fun clear(){saved=null}
        }
        val scope=CoroutineScope(SupervisorJob()+StandardTestDispatcher(testScheduler))
        var calls=0
        val wire=Wire { method,url,_,_ ->
            calls++
            when {
                url.contains("/ocs/")->Reply(200,"""{"ocs":{"meta":{"statuscode":100},"data":{"id":"member","display-name":"Synthetic"}}}""")
                url.endsWith("/state/current.json")->Reply(404,"")
                method=="MKCOL"->Reply(405,"")
                method=="PUT"->Reply(201,"")
                else->Reply(200,"""{"schema":1,"device_id":"$device","request_id":"$device","stage":"ready","updated_at":"2026-11-19T10:00:00Z","state_version":42}""")
            }
        }
        val model=ConnectionModel(ShoppingAudit.headlessApplication(),ConnectionDependencies(storage,AuditMemoryQueue(),scope,wire={wire},io=StandardTestDispatcher(testScheduler)))
        try {
            model.start();testScheduler.runCurrent()
            assertEquals(4,model.enrollmentProgress?.step)
            assertFalse(model.online);assertFalse(model.canPlan)
            assertNull(model.session!!.snapshot)
            val before=calls;model.stop();testScheduler.advanceTimeBy(5_000);testScheduler.runCurrent()
            assertEquals(before,calls)
        } finally {model.stop();scope.cancel()}
    }
}
