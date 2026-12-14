package de.korbiva.connectionbeta

import android.graphics.Bitmap
import android.graphics.BitmapFactory

/** Bounded favicon decoder. Android's BitmapFactory does not support ICO. */
internal object IconImage {
    const val FILE_LIMIT = 8 * 1024 * 1024

    fun decodeFile(raw: ByteArray): Bitmap {
        if (raw.size > FILE_LIMIT) throw TestFailure("Bild ist zu groß.")
        if (raw.size >= 6 && u16(raw, 0) == 0 && u16(raw, 2) == 1) return decode(raw)
        return raster(raw, maxEdge = 8192, sampleLarge = true)
    }

    fun decode(raw: ByteArray): Bitmap {
        if (raw.size > 256 * 1024) throw TestFailure("Bild ist zu groß.")
        if (raw.size >= 6 && u16(raw, 0) == 0 && u16(raw, 2) == 1) {
            val count = u16(raw, 4)
            if (count !in 1..64 || 6 + count * 16 > raw.size) bad()
            val entries = (0 until count).map { 6 + it * 16 }.filter { i ->
                val w = raw[i].toInt() and 255; val h = raw[i+1].toInt() and 255
                w == h
            }.sortedByDescending { i -> (raw[i].toInt() and 255).let { if (it == 0) 256 else it } }
            for (i in entries) {
                val size = u32(raw, i+8); val offset = u32(raw, i+12)
                if (size <= 0 || offset < 6 + count*16 || offset.toLong()+size > raw.size) continue
                val data = raw.copyOfRange(offset,offset+size)
                try { return if (data.size >= 4 && u32(data,0) == 40) dib(data) else raster(data) }
                catch (_: TestFailure) { /* Try the next bounded representation. */ }
            }
            bad()
        }
        return raster(raw)
    }
    private fun raster(raw: ByteArray, maxEdge: Int = 1024, sampleLarge: Boolean = false): Bitmap {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(raw,0,raw.size,bounds)
        if (bounds.outWidth !in 1..maxEdge || bounds.outHeight != bounds.outWidth ||
            bounds.outMimeType !in setOf("image/png","image/jpeg","image/webp")) bad()
        val options = BitmapFactory.Options()
        options.inSampleSize = 1
        if (sampleLarge) {
            while (bounds.outWidth / options.inSampleSize > 512) {
                options.inSampleSize *= 2
            }
        }
        return BitmapFactory.decodeByteArray(raw, 0, raw.size, options) ?: bad()
    }
    private fun dib(raw: ByteArray): Bitmap {
        if (raw.size < 40) bad()
        val w=u32(raw,4); val height=u32(raw,8); val bits=u16(raw,14)
        if (w !in 1..256 || height != w*2 || u16(raw,12) != 1 || bits !in setOf(24,32) || u32(raw,16) != 0) bad()
        val stride=((w*bits+31)/32)*4; val maskStride=((w+31)/32)*4
        val maskStart=40+stride*w
        if (maskStart+maskStride*w > raw.size) bad()
        val pixels=IntArray(w*w)
        val hasAlpha=bits==32 && (0 until w).any { y -> (0 until w).any { x -> raw[40+y*stride+x*4+3].toInt()!=0 } }
        for (y in 0 until w) for (x in 0 until w) {
            val row=w-1-y; val p=40+row*stride+x*(bits/8)
            val transparent=(raw[maskStart+row*maskStride+x/8].toInt() and (128 shr (x%8))) != 0
            val a=if (transparent) 0 else if (hasAlpha) raw[p+3].toInt() and 255 else 255
            pixels[y*w+x]=(a shl 24) or ((raw[p+2].toInt() and 255) shl 16) or
                ((raw[p+1].toInt() and 255) shl 8) or (raw[p].toInt() and 255)
        }
        return Bitmap.createBitmap(pixels,w,w,Bitmap.Config.ARGB_8888)
    }
    private fun u16(b: ByteArray,i: Int): Int = (b[i].toInt() and 255) or ((b[i+1].toInt() and 255) shl 8)
    private fun u32(b: ByteArray,i: Int): Int = u16(b,i) or (u16(b,i+2) shl 16)
    private fun bad(): Nothing = throw TestFailure("Kein unterstütztes quadratisches Bild.")
}
