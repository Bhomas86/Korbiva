package de.korbiva.connectionbeta

import android.graphics.Bitmap
import android.util.Base64
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest

@RunWith(RobolectricTestRunner::class)
@Config(sdk=[31], manifest=Config.NONE)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class StoreLogosRoomTest {
    private fun image(color: Int): ByteArray {
        val bitmap=Bitmap.createBitmap(64,64,Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(color)
        return ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.PNG,100,it);bitmap.recycle() }.toByteArray()
    }
    @Test fun explicitDiscoveryOffersDistinctIconsAndNormalizesToWorkerAcceptedPng() {
        val a=image(0xff00ff00.toInt());val b=image(0xffff0000.toInt());val calls=mutableListOf<String>()
        val result=StoreLogos.candidates("https://example.org") { url,_ ->
            calls+=url
            when {
                url=="https://example.org" -> "<link rel='icon' href='/a.png'><link rel='apple-touch-icon' href='/b.png'><link rel='icon' href='http://localhost/no'>".toByteArray()
                url.endsWith("a.png") -> a
                url.endsWith("b.png") -> b
                else -> "<svg/>".toByteArray()
            }
        }
        assertEquals(2,result.size);assertFalse(calls.any { it.startsWith("http:") })
        val root=generateSequence(File(requireNotNull(System.getProperty("user.dir"))).absoluteFile) { it.parentFile }.first { File(it,"worker/store_logos.py").isFile }
        for (candidate in result) {
            assertTrue(candidate.png.size<=StoreLogos.LIMIT)
            val process=ProcessBuilder("python3","-c","import base64,sys; from worker.store_logos import png; png(base64.b64decode(sys.stdin.buffer.read())); print('valid')").directory(root).redirectErrorStream(true).start()
            process.outputStream.use { it.write(Base64.encode(candidate.png,Base64.NO_WRAP)) }
            assertEquals("valid",process.inputStream.bufferedReader().readText().trim())
            assertEquals(0,process.waitFor())
        }
        assertThrows(TestFailure::class.java) { StoreLogos.normalize("<svg/>".toByteArray()) }
    }
    @Test fun verifiedLogoCacheWorksWithoutNetworkAndIsolatedByAccountAndVersion() {
        val raw=StoreLogos.normalize(image(0xff112233.toInt()))
        val digest=MessageDigest.getInstance("SHA-256").digest(raw).joinToString("") { "%02x".format(it) }
        val ref=com.google.gson.JsonObject().apply { addProperty("path","catalog/logo-$digest.png");addProperty("bytes",raw.size);addProperty("sha256",digest) }
        val secret=LoginSecret("https://cloud.example.invalid","AP14-Test","alice","synthetic-token")
        val cache=MemoryResourceStore();val dataset="a".repeat(32)
        val key=sha256(listOf(secret.base,"alice",secret.folder,dataset,ref.text("path"),digest).joinToString("\u0000"))
        cache.put(key,Base64.encodeToString(raw,Base64.NO_WRAP))
        assertArrayEquals(raw,LogoFiles.read(secret,"alice",dataset,ref,cache) { false })
        assertThrows(java.util.concurrent.CancellationException::class.java) { LogoFiles.read(secret,"bob",dataset,ref,cache) { false } }
        val tampered=ref.deepCopy().apply { addProperty("sha256","f".repeat(64));addProperty("path","catalog/logo-${"f".repeat(64)}.png") }
        assertThrows(java.util.concurrent.CancellationException::class.java) { LogoFiles.read(secret,"alice",dataset,tampered,cache) { false } }
    }
}
