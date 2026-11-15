package de.korbiva.connectionbeta

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.IOException
import java.time.Instant
import java.util.UUID

class ConnectionModel(application: Application) : AndroidViewModel(application) {
    private val store = EncryptedStore(application)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val requests = Mutex()
    @Volatile private var foreground = false
    private val client = NextcloudClient(HttpsWire { foreground })
    private var job: Job? = null
    private var pending: PendingLogin? = null
    private var pendingSince = 0L
    var session by mutableStateOf<SavedSession?>(null); private set
    var message by mutableStateOf("Bitte deine Nextcloud und den freigegebenen Syncordner eingeben."); private set
    var online by mutableStateOf(false); private set
    var busy by mutableStateOf(false); private set
    var waiting by mutableStateOf(false); private set

    init {
        try {
            session = store.load()
            if (session != null) message = "Gespeicherter Stand – Verbindung wird im Vordergrund geprüft."
        } catch (_: Exception) {
            try { store.clear() } catch (_: Exception) { /* key already unavailable */ }
            message = "Der geschützte lokale Bestand konnte nicht geöffnet werden. Bitte erneut anmelden."
        }
    }
    fun start() { foreground = true; resume() }
    fun stop() {
        foreground = false; job?.cancel(); job = null; online = false
    }
    private suspend fun <T> network(block: () -> T): T = requests.withLock {
        currentCoroutineContext().ensureActive()
        if (!foreground) throw CancellationException()
        withContext(Dispatchers.IO) { block() }
    }
    fun begin(server: String, folder: String, browser: (String) -> Unit) {
        if (!foreground || busy || session != null) return
        job?.cancel()
        job = scope.launch {
            busy = true
            try {
                pending = network { client.begin(server, folder) }
                pendingSince = System.currentTimeMillis()
                waiting = true
                message = "Bitte die Anmeldung im Browser bestätigen und danach zur App zurückkehren."
                browser(pending!!.browser)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { failure(e) }
            finally { busy = false }
        }
    }
    fun cancelLogin() {
        job?.cancel(); pending = null; waiting = false
        message = "Anmeldung abgebrochen. Eine neue Anmeldung kann gestartet werden."
    }
    fun refresh() { if (!busy) resume(force = true) }
    private fun resume(force: Boolean = false) {
        if (!foreground || (session == null && pending == null)) return
        if (job?.isActive == true && !force) return
        job?.cancel()
        job = scope.launch {
            var retry = 5_000L
            while (isActive && foreground && (session != null || pending != null)) {
                busy = true
                var pause = 5_000L
                try {
                    val p = pending
                    if (p != null) {
                        if (System.currentTimeMillis() - pendingSince > 10 * 60_000) {
                            pending = null; waiting = false
                            message = "Anmeldung abgelaufen. Bitte neu starten."
                            break
                        }
                        val secret = network { client.poll(p) }
                        if (secret == null) {
                            message = "Warte auf die Bestätigung. Falls nötig die App im Browser erneut autorisieren."
                            busy = false
                            delay(5_000)
                            continue
                        }
                        val account = network { client.account(secret) }
                        val fresh = SavedSession(secret, account, null, null, null, UUID.randomUUID().toString().replace("-", ""))
                        store.save(fresh); session = fresh; pending = null; waiting = false
                    }
                    val original = session ?: break
                    val account = network { client.account(original.secret) }
                    if (account.uid != original.account.uid) {
                        store.clear(); session = null
                        throw TestFailure("Die Kontoidentität hat sich geändert. Lokale Daten wurden entfernt. Bitte neu anmelden.")
                    }
                    val (snapshot, etag) = network { client.read(original.secret, original.snapshot, original.etag, account.uid) }
                    val next = original.copy(account = account, snapshot = snapshot, etag = etag, checked = Instant.now().toString())
                    store.save(next); session = next; online = true
                    message = if (snapshot.isModelOne) "Verbindung bestätigt · gemeinsamer Bestand nur lesend" else
                        "Verbindung bestätigt · Legacy-Bestand ohne Fachmodell 1. Nur Verbindungsmetadaten verfügbar."
                    retry = 5_000L
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    failure(e)
                    if (e is HttpFailure && e.status in listOf(401, 403, 404)) break
                    if (e !is IOException && e !is HttpFailure) break
                    pause = maxOf(retry, (e as? HttpFailure)?.retryAfterMillis ?: 0)
                    retry = (retry * 2).coerceAtMost(60_000)
                } finally { busy = false }
                delay(pause)
            }
        }
    }
    private fun failure(e: Exception) {
        online = false
        when {
            e is HttpFailure && e.status == 401 -> {
                store.clear(); session = null; pending = null; waiting = false
                message = "Anmeldung ungültig (HTTP 401). Lokale Kontodaten wurden entfernt. Bitte erneut anmelden."
            }
            e is HttpFailure && e.status == 403 -> {
                val s = session?.copy(snapshot = null, etag = null, checked = null)
                if (s != null) { store.save(s); session = s }
                message = "Zugriff verweigert (HTTP 403). Der lokale Daten-Cache wurde entfernt. Bitte Freigabe prüfen."
            }
            e is HttpFailure && e.status == 404 -> {
                // A previously readable DAV resource may now be hidden by ACLs.
                val s = session?.copy(snapshot = null, etag = null, checked = null)
                if (s != null) { store.save(s); session = s }
                message = "Datenpfad nicht erreichbar (HTTP 404). Syncordner oder Freigabe prüfen; zum Ändern bitte abmelden."
            }
            e is HttpFailure -> message = "Serverantwort HTTP ${e.status}. Kein neuer Datenstand bestätigt."
            e is TestFailure -> message = e.safeMessage
            e is IOException -> message = "Offline oder TLS-/Netzverbindung fehlgeschlagen. Der zuletzt bestätigte Stand ist nur lesbar."
            else -> message = "Verbindung oder geschützte Speicherung fehlgeschlagen. Es wurden keine Einkaufsdaten geschrieben."
        }
    }
    fun logout() {
        if (!foreground) return
        val old = session
        job?.cancel(); pending = null; waiting = false; online = false
        try { store.clear() } catch (_: Exception) {
            message = "Lokales Abmelden fehlgeschlagen. Bitte die App-Daten über Android entfernen."; return
        }
        session = null
        message = "Lokal abgemeldet. Serverwiderruf noch nicht bestätigt; den Gerätetoken bei Bedarf in Nextcloud widerrufen."
        if (old != null) job = scope.launch {
            busy = true
            try {
                val revoked = network { client.revoke(old.secret) }
                message = if (revoked) "Dieses Gerät ist abgemeldet; sein App-Token wurde serverseitig widerrufen." else
                    "Lokal abgemeldet. Serverwiderruf nicht bestätigt; den Gerätetoken in Nextcloud widerrufen."
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { /* keep explicit unconfirmed-revocation notice */ }
            finally { busy = false }
        }
    }
    override fun onCleared() { foreground = false; scope.cancel() }
}
