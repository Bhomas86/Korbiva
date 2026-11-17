package de.korbiva.connectionbeta.bench

import de.korbiva.connectionbeta.*
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

@OptIn(ExperimentalCoroutinesApi::class)
class LabHttpTest {
    private val root = "https://cloud.example.invalid/lab/"
    private suspend fun read(access: LabAccess): Reply = access.call { wire ->
        wire.request("GET",root+"state/current.json",emptyMap(),null).also { if(it.status!=200) throw HttpFailure(it.status,it.retryAfterMillis) }
    }
    @Test fun permanent423StopsAtFourAttemptsAndReportsWaits() = runTest {
        var calls=0
        val telemetry=LabTelemetry { testScheduler.currentTime }
        val wire=LabWire(root,{true},1,Wire {_,_,_,_-> calls++;Reply(423,"") })
        try { read(LabAccess({wire},{true},telemetry));fail() }
        catch(e:LabHttpFailure) { assertEquals(4,e.attempts);assertEquals("attempt_limit",e.reason);assertEquals("snapshot",e.response.resource) }
        assertEquals(4,calls)
        val report=telemetry.summary()
        assertEquals(3500,report.number("actual_retry_wait_ms"));assertEquals(3,report.number("retry_attempts_started"))
    }
    @Test fun retryAfterIsHonoredAndTotalWaitBudgetIsBounded() = runTest {
        var calls=0
        val telemetry=LabTelemetry { testScheduler.currentTime }
        val wire=LabWire(root,{true},1,Wire {_,_,_,_-> calls++;Reply(423,"",retryAfterMillis=8000) })
        try { read(LabAccess({wire},{true},telemetry));fail() }
        catch(e:LabHttpFailure) { assertEquals("retry_after_exceeds_wait_budget",e.reason);assertEquals(2,e.attempts) }
        assertEquals(8000,testScheduler.currentTime);assertEquals(2,calls)
    }
    @Test fun veryLongRetryAfterDoesNotRetryEarlierThanServerAllows() = runTest {
        val telemetry=LabTelemetry { testScheduler.currentTime }
        val wire=LabWire(root,{true},1,Wire {_,_,_,_-> Reply(423,"",retryAfterMillis=60000) })
        try { read(LabAccess({wire},{true},telemetry));fail() }
        catch(e:LabHttpFailure) { assertEquals(1,e.attempts);assertEquals(60000,e.retryAfter) }
        assertEquals(0,testScheduler.currentTime)
    }
    @Test fun authAndOtherHttpErrorsAreNotRetried() = runTest {
        for(status in listOf(401,403,429,500)) {
            var calls=0
            val wire=LabWire(root,{true},1,Wire {_,_,_,_->calls++;Reply(status,"private-body")})
            try { read(LabAccess({wire},{true},LabTelemetry()));fail() }
            catch(e:LabHttpFailure) { assertEquals(status,e.response.status);assertEquals("http_not_retryable",e.reason) }
            assertEquals(1,calls)
        }
    }
    @Test fun cancellationDuringWaitStartsNoFurtherRequest() = runTest {
        var calls=0
        val telemetry=LabTelemetry { testScheduler.currentTime }
        val wire=LabWire(root,{true},1,Wire {_,_,_,_->calls++;Reply(423,"")})
        val child=launch { read(LabAccess({wire},{true},telemetry)) }
        runCurrent();advanceTimeBy(200);child.cancelAndJoin();advanceUntilIdle()
        assertEquals(1,calls);assertEquals(0,telemetry.summary().number("retry_attempts_started"))
        assertEquals(200,telemetry.summary().number("actual_retry_wait_ms"))
    }
    @Test fun backgroundDuringWaitPreventsRetry() = runTest {
        var active=true;var calls=0
        val wire=LabWire(root,{active},1,Wire {_,_,_,_->calls++;Reply(423,"")})
        val child=launch { read(LabAccess({wire},{active},LabTelemetry())) }
        runCurrent();active=false;advanceUntilIdle();child.join()
        assertTrue(child.isCancelled);assertEquals(1,calls)
    }
    @Test fun operationTimeoutCancelsRetryWait() = runTest {
        var calls=0
        val wire=LabWire(root,{true},1,Wire {_,_,_,_->calls++;Reply(423,"")})
        try { withTimeout(1100) { read(LabAccess({wire},{true},LabTelemetry())) };fail() } catch(_:TimeoutCancellationException) {}
        assertEquals(2,calls)
    }
    @Test(timeout=10000) fun cancellationWhileWaitingForHttpSlotPreventsRequest() = runBlocking {
        val entered=CountDownLatch(1);val release=CountDownLatch(1);val calls=AtomicInteger()
        val wire=LabWire(root,{true},1,Wire {_,_,_,_-> calls.incrementAndGet();entered.countDown();check(release.await(5,TimeUnit.SECONDS));Reply(200,"") })
        val access=LabAccess({wire},{true},LabTelemetry())
        val first=async(Dispatchers.IO) { read(access) }
        assertTrue(entered.await(3,TimeUnit.SECONDS))
        val second=async(Dispatchers.IO) { read(access) }
        try {
            withTimeout(3000) { while(!wire.queued()) delay(5) }
            second.cancel()
        } finally { release.countDown() }
        first.await();second.join();assertEquals(1,calls.get())
    }
    @Test fun retryOfUnclearPutResolvesExistingIdenticalFileWithoutCompletingItem() = runTest {
        val secret=LoginSecret("https://cloud.example.invalid","Tempo-Test-"+"a".repeat(32),"audit-a","private-token")
        val targetRoot=Addresses.snapshot(secret.base,"audit-a",secret.folder).removeSuffix("state/current.json")
        var stored:String?=null;var puts=0;var gets=0
        val paths=mutableSetOf<String>()
        val telemetry=LabTelemetry {testScheduler.currentTime}
        val wire=LabWire(targetRoot,{true},1,Wire {method,url,headers,body->
            paths.add(url)
            if(method=="PUT") {
                puts++;assertEquals("*",headers["If-None-Match"])
                if(stored==null) {stored=body;Reply(423,"")} else {assertEquals(stored,body);Reply(412,"")}
            } else {gets++;Reply(200,stored!!)}
        })
        val item=OutboxItem("b".repeat(32),"synthetic-namespace","c".repeat(32),1,"{\"test\":\"Größe\"}".toByteArray(Charsets.UTF_8))
        LabTransport(secret,"audit-a",LabAccess({wire},{true},telemetry)).submit(item)
        assertEquals(2,puts);assertEquals(1,gets);assertEquals(1,paths.size)
        assertEquals("pending_upload",item.status) // HTTP creation does not settle a business operation.
        assertEquals(1,telemetry.summary().number("recovered_transport_operations"))
        assertFalse(telemetry.summary().toString().contains("private-token"))
        assertFalse(telemetry.summary().toString().contains("Größe"))
    }
    @Test fun networkFailureReportsResourceWithoutExportingExceptionMessage() = runTest {
        val telemetry=LabTelemetry()
        val wire=LabWire(root,{true},1,Wire {_,_,_,_->throw java.io.IOException("private-host-and-token")})
        try { read(LabAccess({wire},{true},telemetry));fail() } catch(_:java.io.IOException) {}
        val report=telemetry.summary()
        assertEquals("snapshot",report.getAsJsonObject("last_no_response_error").text("resource"))
        assertFalse(report.toString().contains("private-host"))
        assertEquals(0,report.number("retry_attempts_started"))
    }
    @Test fun telemetryIsBoundedAndDoesNotContainUrlsOrPayloads() = runTest {
        val telemetry=LabTelemetry()
        val wire=LabWire(root,{true},1,Wire {_,_,_,_->Reply(403,"private-item-and-token")})
        val access=LabAccess({wire},{true},telemetry)
        repeat(70) { try { read(access) } catch(_:LabHttpFailure) {} }
        val report=telemetry.summary()
        val nested="https://cloud.example.invalid/receipts/base/lab/"
        val labels=LabWire(nested,{true},1,Wire {_,_,_,_->Reply(200,"")})
        assertEquals("inbox",labels.resource(nested+"inbox/fixed/file.json"))
        assertEquals("control",labels.resource(nested+"benchmark-control.json"))
        assertEquals(40,report.getAsJsonArray("recent_events").size())
        assertFalse(report.toString().contains("cloud.example"));assertFalse(report.toString().contains("private-item"))
    }
}
