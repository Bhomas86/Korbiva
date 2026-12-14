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
    private fun image(color: Int, edge: Int = 64): ByteArray {
        val bitmap=Bitmap.createBitmap(edge,edge,Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(color)
        return ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.PNG,100,it);bitmap.recycle() }.toByteArray()
    }
    @Test fun detailedFilePreservesMorePixelsAndKeepsLegacyOutputAvailable() {
        val source = image(0xff112233.toInt(), edge = 2048)
        val detailed = StoreLogos.normalizeFile(source, detailed = true)
        val legacy = StoreLogos.normalizeFile(source, detailed = false)
        val thumbnail = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        android.graphics.BitmapFactory.decodeByteArray(detailed, 0, detailed.size, thumbnail)
        assertEquals(192, thumbnail.outWidth)
        assertEquals(192, thumbnail.outHeight)
        assertTrue(detailed.size <= StoreLogos.DETAILED_LIMIT)
        android.graphics.BitmapFactory.decodeByteArray(legacy, 0, legacy.size, thumbnail)
        assertEquals(32, thumbnail.outWidth)
        assertTrue(legacy.size <= StoreLogos.LIMIT)
    }
    @Test fun detailedDiscoveryPrefersLargerDeclaredIconsAndPreservesTheirPixels() {
        val html = "<link rel='icon' sizes='16x16' href='/small.png'>" +
            "<link rel='icon' sizes='192x192' href='/large.png'>"
        val logos = StoreLogos.candidates("https://example.org", detailed = true) { url, _ ->
            when (url) {
                "https://example.org" -> html.toByteArray()
                "https://example.org/small.png" -> image(0xffff0000.toInt(), edge = 16)
                "https://example.org/large.png" -> image(0xff112233.toInt(), edge = 192)
                else -> throw TestFailure("missing")
            }
        }
        assertEquals(listOf("https://example.org/large.png", "https://example.org/small.png"), logos.map { it.source })
        val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        val widths = logos.map { candidate ->
            android.graphics.BitmapFactory.decodeByteArray(candidate.png, 0, candidate.png.size, bounds)
            bounds.outWidth
        }
        assertEquals(listOf(192, 16), widths)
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
    @Test fun redirectedLargePageHeadUsesFinalBaseAndPngInsideIco() {
        val png=image(0xff112233.toInt())
        val ico=java.nio.ByteBuffer.allocate(22+png.size).order(java.nio.ByteOrder.LITTLE_ENDIAN).apply {
            putShort(0);putShort(1);putShort(1);put(64);put(64);put(0);put(0)
            putShort(1);putShort(32);putInt(png.size);putInt(22);put(png)
        }.array()
        val calls=mutableListOf<String>()
        val result=StoreLogos.candidates("https://example.org",page={ _,limit ->
            assertEquals(256*1024,limit)
            LogoWeb.Page("https://icons.example.org/shop/",("<link rel='icon' href='icon.ico?a=1&amp;b=2'>"+" ".repeat(limit)).take(limit).toByteArray())
        }) { url,_ -> calls+=url; if(url=="https://icons.example.org/shop/icon.ico?a=1&b=2") ico else throw TestFailure("missing") }
        assertEquals(1,result.size)
        assertEquals("https://icons.example.org/shop/icon.ico?a=1&b=2",result.single().source)
        assertTrue(calls.all { it.startsWith("https://icons.example.org/") })
    }
    @Test fun dibIconPreservesTransparencyAndRejectsTruncatedOffsets() {
        val dib=java.nio.ByteBuffer.allocate(40+16+8).order(java.nio.ByteOrder.LITTLE_ENDIAN).apply {
            putInt(40);putInt(2);putInt(4);putShort(1);putShort(32);putInt(0)
            position(40)
            repeat(4) { put(0);put(0);put(255.toByte());put(255.toByte()) }
            put(0);put(0);put(0);put(0);put(128.toByte());put(0);put(0);put(0)
        }.array()
        val ico=java.nio.ByteBuffer.allocate(22+dib.size).order(java.nio.ByteOrder.LITTLE_ENDIAN).apply {
            putShort(0);putShort(1);putShort(1);put(2);put(2);put(0);put(0)
            putShort(1);putShort(32);putInt(dib.size);putInt(22);put(dib)
        }.array()
        val bitmap=IconImage.decode(ico)
        assertEquals(0,android.graphics.Color.alpha(bitmap.getPixel(0,0)))
        assertEquals(255,android.graphics.Color.alpha(bitmap.getPixel(1,0)))
        bitmap.recycle()
        assertThrows(TestFailure::class.java) { IconImage.decode(ico.copyOf(25)) }
        assertThrows(java.util.concurrent.CancellationException::class.java) {
            StoreLogos.candidates("https://example.org") { _,_ -> throw java.util.concurrent.CancellationException() }
        }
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
