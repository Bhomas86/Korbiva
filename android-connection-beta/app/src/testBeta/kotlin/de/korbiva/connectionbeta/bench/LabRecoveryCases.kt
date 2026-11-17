package de.korbiva.connectionbeta.bench

import android.content.Context
import de.korbiva.connectionbeta.*
import kotlinx.coroutines.*
import org.junit.Assert.*

/** Same scenario with in-memory and reopened real Room queues. */
internal object LabRecoveryCases {
    suspend fun durableReceiptRecovery(context: Context, open: () -> BenchQueue, cancel: Boolean) = coroutineScope {
        BenchPeer().use { peer ->
            var locked=true
            var receiptCalls=0
            val waiting=CompletableDeferred<Unit>()
            var saved=""
            val writes=mutableMapOf<String,MutableList<String>>()
            fun factory(root: String, active: () -> Boolean, parallel: Int) = LabWire(root,active,parallel,object:Wire {
                override fun request(method:String,url:String,headers:Map<String,String>,body:String?):Reply {
                    val path=url.removePrefix(root)
                    if(method=="GET" && path.startsWith("receipts/") && locked) { receiptCalls++;return Reply(423,"private-response") }
                    if(method=="PUT" && path.startsWith("inbox/")) synchronized(writes) { writes.getOrPut(path) { mutableListOf() }.add(body!!) }
                    return peer.http(method,path,body,headers)
                }
            })
            fun lab() = SpeedLab(context,peer.session,peer.folder,{true}, { if(it.startsWith("Dateisperre")) waiting.complete(Unit) }, ::factory,open, {saved=it})
            if(cancel) {
                val job=launch { lab().run(8,1,3000) }
                withTimeout(15000) { waiting.await() }
                job.cancelAndJoin()
                assertEquals(1,receiptCalls)
                assertEquals("cancelled",StrictJson.parse(saved).text("status"))
            } else {
                val report=StrictJson.parse(lab().run(8,1,3000))
                assertEquals("failed",report.text("status"))
                assertEquals(423,report.getAsJsonObject("failure").number("http_status"))
                assertEquals(4,receiptCalls)
                assertEquals("receipt",report.getAsJsonObject("failure").text("resource"))
            }
            val manifest=StrictJson.parse(peer.http("GET","benchmark.json",null,emptyMap()).body)
            val ns=syncNamespace(peer.session.secret.copy(folder=peer.folder),peer.session.account.uid,manifest.text("dataset"))+":"+manifest.getAsJsonArray("devices")[0].asString
            val first=open()
            val frozen=try { first.store.pending(ns).single() } finally { first.close() }
            assertEquals("uploaded_unconfirmed",frozen.status)
            assertTrue(saved.isNotEmpty());assertFalse(saved.contains("private-response"))
            val qstate=StrictJson.parse(saved).getAsJsonArray("queue_progress")[0].asJsonObject
            assertEquals(1,qstate.number("pending"))
            locked=false
            val resumed=StrictJson.parse(lab().run(8,1,3000))
            assertEquals(resumed.toString(),"completed",resumed.text("status"))
            val last=open()
            try { assertTrue(last.store.pending(ns).isEmpty());assertTrue(last.store.identity(ns).nextSequence>frozen.sequence) } finally { last.close() }
            assertTrue(writes.values.any { it.contains(String(frozen.bytes)) })
            assertTrue(writes.values.all { it.distinct().size==1 })
        }
    }
}
