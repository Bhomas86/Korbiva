package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test
import java.io.File
import java.io.IOException
import java.nio.file.Files

class ResourceCacheFailureTest {
    private fun scenario() = javaClass.classLoader!!.getResourceAsStream("partitioned-worker-scenarios.json")!!.bufferedReader().use {
        StrictJson.parse(it.readText()).getAsJsonArray("scenarios")[0].asJsonObject
    }
    private fun client(cache: ResourceStore): NextcloudClient {
        val fixture=scenario()
        return NextcloudClient(Wire { _,url,_,_ ->
            Reply(200,if(url.endsWith("state/current.json")) fixture.text("current") else fixture.getAsJsonObject("resources").text("catalog/current.json"))
        },cache)
    }
    private val secret=LoginSecret("https://example.invalid","Synthetic","member","PRIVATE")

    @Test fun unreadableOptionalCacheDoesNotBlockVerifiedSnapshot() {
        val cache=object:ResourceStore {
            override fun get(key:String):String?=throw IOException("PRIVATE PATH")
            override fun put(key:String,raw:String) {throw IOException("PRIVATE PATH")}
        }
        val result=client(cache).read(secret,null,null).first
        assertTrue(result.isModelOne)
        assertNotNull(result.partitionedCurrent)
    }

    @Test fun actualCacheDirectoryFailureDoesNotMasqueradeAsNetworkFailure() {
        val root=Files.createTempDirectory("cache-failure").toFile()
        try {
            val blocked=File(root,"blocked").apply {writeText("not a directory")}
            val result=client(FileResourceStore(blocked)).read(secret,null,null).first
            assertTrue(result.isModelOne)
        } finally {root.deleteRecursively()}
    }
    @Test fun optionalCacheFailureNeverSkipsResourceHashValidation() {
        val fixture=scenario();var writes=0
        val cache=object:ResourceStore {
            override fun get(key:String):String?=throw IOException("PRIVATE")
            override fun put(key:String,raw:String) {writes++}
        }
        val client=NextcloudClient(Wire {_,url,_,_->Reply(200,if(url.endsWith("state/current.json")) fixture.text("current") else "{}")},cache)
        assertThrows(ResourceGenerationChanged::class.java) {client.read(secret,null,null)}
        assertEquals(0,writes)
    }

}
