package de.korbiva.connectionbeta

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import com.google.gson.JsonObject
import java.io.File
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

data class SavedSession(val secret: LoginSecret, val account: Account, val snapshot: Snapshot?, val etag: String?, val checked: String?, val device: String, val enrollmentPending: Boolean = false, val nativeListJson: String? = null)

interface SessionStorage {
    fun load(): SavedSession?
    fun save(s: SavedSession)
    fun clear()
}

/** Token, profile and confirmed snapshot share one authenticated, atomic, backup-excluded file. */
class EncryptedStore(context: Context) : SessionStorage {
    private val file = AtomicFile(File(context.noBackupFilesDir, "connection-t15.enc"))
    private val alias = "korbiva.connection.t15.v1"
    private val aad = "Korbiva-T15-Store-v1".toByteArray()
    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        return (store.getKey(alias, null) as? SecretKey) ?: KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            generateKey()
        }
    }
    @Synchronized override fun load(): SavedSession? {
        if (!file.baseFile.exists()) return null
        val bytes = file.openRead().use { input ->
            val out = java.io.ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                if (out.size() + count > 10 * 1024 * 1024) StrictJson.bad()
                out.write(buffer, 0, count)
            }
            out.toByteArray()
        }
        if (bytes.size !in 30..(10 * 1024 * 1024) || bytes[0].toInt() != 1) StrictJson.bad()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, bytes.copyOfRange(1, 13)))
        cipher.updateAAD(aad)
        val obj = StrictJson.parse(String(cipher.doFinal(bytes.copyOfRange(13, bytes.size)), Charsets.UTF_8), maxBytes = 10 * 1024 * 1024)
        fun text(name: String) = StrictJson.text(obj, name)
        fun optional(name: String) = obj.get(name)?.takeUnless { it.isJsonNull }?.asString
        val secret = LoginSecret(Addresses.base(text("base")), text("folder").let { if (it.isEmpty()) it else Addresses.folder(it) }, text("login"), text("password"))
        val snapshot = optional("snapshot")?.let { Contract.snapshot(it) }
        return SavedSession(secret, Account(text("uid"), text("display")), snapshot, optional("etag"), optional("checked"), text("device"), obj.get("enrollment_pending")?.asBoolean ?: false, optional("native_list"))
    }
    @Synchronized override fun save(s: SavedSession) {
        val obj = JsonObject().apply {
            addProperty("base", s.secret.base); addProperty("folder", s.secret.folder)
            addProperty("login", s.secret.login); addProperty("password", s.secret.password)
            addProperty("uid", s.account.uid); addProperty("display", s.account.displayName)
            // Preserve original bytes for the two-device SHA-256 comparison, including whitespace.
            addProperty("snapshot", s.snapshot?.raw); addProperty("etag", s.etag)
            addProperty("native_list", s.nativeListJson)
            addProperty("checked", s.checked); addProperty("device", s.device); addProperty("enrollment_pending",s.enrollmentPending)
        }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key()); cipher.updateAAD(aad)
        val bytes = byteArrayOf(1) + cipher.iv + cipher.doFinal(obj.toString().toByteArray(Charsets.UTF_8))
        if (bytes.size > 10 * 1024 * 1024) StrictJson.bad()
        val output = file.startWrite()
        try { output.write(bytes); file.finishWrite(output) }
        catch (e: Exception) { file.failWrite(output); throw e }
    }
    @Synchronized override fun clear() {
        file.delete()
        KeyStore.getInstance("AndroidKeyStore").apply { load(null); if (containsAlias(alias)) deleteEntry(alias) }
    }
}
