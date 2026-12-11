package de.korbiva.connectionbeta

import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption

/** One pending request per operation category, server and account. Stores no credentials. */
internal class NativePendingRequest(
    directory: File, base: String, uid: String, private val prefix: String, private val maxBytes: Int
) {
    private val file = File(directory, prefix + sha256(Addresses.base(base) + "\u0000" + uid) + ".json")

    fun load(): String? = synchronized(lock) {
        if (!file.exists()) return@synchronized null
        if (!file.isFile || file.length() > maxBytes) StrictJson.bad()
        file.readText(Charsets.UTF_8)
    }

    fun reserve(body: String): Unit = synchronized(lock) {
        check(!file.exists())
        val bytes = body.toByteArray(Charsets.UTF_8)
        check(bytes.size <= maxBytes)
        val temp = File.createTempFile(prefix, ".tmp", file.parentFile)
        try {
            temp.outputStream().use { output ->
                output.write(bytes)
                output.fd.sync()
            }
            Files.move(temp.toPath(), file.toPath(), StandardCopyOption.ATOMIC_MOVE)
        } finally {
            temp.delete()
        }
    }

    fun <T> send(body: String, request: () -> T): T {
        check(load() == body)
        val receipt = request()
        synchronized(lock) {
            if (load() == body) Files.delete(file.toPath())
        }
        return receipt
    }

    private companion object {
        val lock = Any()
    }
}
