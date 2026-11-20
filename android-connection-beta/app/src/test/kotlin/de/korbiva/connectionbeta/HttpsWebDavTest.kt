package de.korbiva.connectionbeta

import okhttp3.*
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.*
import org.junit.Test

class HttpsWebDavTest {
    private fun wire(status:Int=201,headers:Map<String,String> = emptyMap(),content:String="",inspect:(Request)->Unit = {}):HttpsWire {
        val client=OkHttpClient.Builder().addInterceptor { chain ->
            inspect(chain.request())
            Response.Builder().request(chain.request()).protocol(Protocol.HTTP_1_1).code(status).message("synthetic")
                .headers(Headers.headersOf(*headers.flatMap { listOf(it.key,it.value) }.toTypedArray()))
                .body(content.toResponseBody()).build()
        }.build()
        return HttpsWire({true},client)
    }
    @Test fun platformConnectionRejectsMkcolButRealOkHttpPipelinePreservesIt() {
        val connection=java.net.URL("https://example.invalid").openConnection() as javax.net.ssl.HttpsURLConnection
        assertThrows(java.net.ProtocolException::class.java) {connection.requestMethod="MKCOL"}
        var called=false
        assertEquals(201,wire { request -> called=true;assertEquals("MKCOL",request.method);assertNull(request.body) }
            .request("MKCOL","https://example.invalid/Korbiva-Anmeldung",emptyMap(),null).status)
        assertTrue(called)
    }
    @Test fun immutablePutPreservesConditionalHeaderAndExactUtf8Body() {
        val raw="{\"name\":\"Äpfel\"}"
        wire { request ->
            assertEquals("PUT",request.method);assertEquals("*",request.header("If-None-Match"))
            val out=okio.Buffer();request.body!!.writeTo(out);assertArrayEquals(raw.toByteArray(),out.readByteArray())
        }.request("PUT","https://example.invalid/requests/synthetic.json",mapOf("If-None-Match" to "*"),raw)
    }
    @Test fun statusRetryAfterAndErrorBodyPolicyRemainUnchanged() {
        val result=wire(423,mapOf("Retry-After" to "2"),"PRIVATE").request("MKCOL","https://example.invalid/status",emptyMap(),null)
        assertEquals(423,result.status);assertEquals(2000L,result.retryAfterMillis);assertEquals("",result.body)
    }
    @Test fun validReplyRetainsEtagAndUtf8AndHttpIsRejected() {
        val transport=wire(200,mapOf("ETag" to "synthetic"),"Äpfel")
        val result=transport.request("GET","https://example.invalid/state/current.json",emptyMap(),null)
        assertEquals("Äpfel",result.body);assertEquals("synthetic",result.etag)
        assertThrows(TestFailure::class.java) {transport.request("GET","http://example.invalid",emptyMap(),null)}
    }
    @Test fun foregroundGatePreventsAnyRequest() {
        val transport=HttpsWire({false},OkHttpClient.Builder().addInterceptor {error("must not send")}.build())
        assertThrows(TestFailure::class.java) {transport.request("MKCOL","https://example.invalid",emptyMap(),null)}
    }
}
