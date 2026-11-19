package de.korbiva.connectionbeta

import org.junit.Test
import org.junit.Assert.*

class EnrollmentTest {
    private val device="a".repeat(32)
    private val secret=LoginSecret("https://example.invalid","Synthetic","alias","PRIVATE")
    private fun status(stage:String="ready")="""{"schema":1,"device_id":"$device","request_id":"$device","stage":"$stage","updated_at":"2026-11-19T10:00:00Z","state_version":42}"""
    @Test fun requestsArePersonalCreateOnlyAndNeverContainCredentials() {
        val calls=mutableListOf<String>()
        val client=NextcloudClient(Wire { method,url,headers,body ->
            calls+=method
            assertTrue(url.startsWith("https://example.invalid/remote.php/dav/files/verified/"))
            when(method){
                "MKCOL"->Reply(405,"")
                "PUT"->{assertEquals("*",headers["If-None-Match"]);assertFalse(body!!.contains("PRIVATE"));assertFalse(body.contains("alias"));Reply(201,"")}
                else->Reply(200,status())
            }
        })
        assertEquals(4,client.enroll(secret,Account("verified","Synthetic"),device).step)
        assertEquals(listOf("MKCOL","MKCOL","MKCOL","PUT","GET"),calls)
    }
    @Test fun retryDoesNotReplaceChangedRequestAndMissingHeartbeatDoesNotClaimWorkerResponse() {
        val missing=NextcloudClient(Wire { method,_,_,_ -> when(method){"MKCOL"->Reply(405,"");"PUT"->Reply(201,"");else->Reply(404,"")} })
        val pending=missing.enroll(secret,Account("verified","Synthetic"),device)
        assertEquals(2,pending.step);assertNull(pending.workerAt)
        val changed=NextcloudClient(Wire { method,_,_,_ -> when(method){"MKCOL"->Reply(405,"");"PUT"->Reply(412,"");else->Reply(200,"different")} })
        assertThrows(TestFailure::class.java){changed.enroll(secret,Account("verified","Synthetic"),device)}
    }
    @Test fun statusIdentityAndBoundsAreValidated() {
        assertEquals(3,Enrollment.status(status("waiting_worker"),device).step)
        assertThrows(TestFailure::class.java){Enrollment.status(status(),"b".repeat(32))}
        assertThrows(TestFailure::class.java){Enrollment.status(status("unknown"),device)}
        assertThrows(TestFailure::class.java){Enrollment.request("../bad","Synthetic")}
    }
}
