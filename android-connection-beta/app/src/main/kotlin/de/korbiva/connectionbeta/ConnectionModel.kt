package de.korbiva.connectionbeta

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import java.io.IOException
import java.time.Instant
import java.util.UUID
import com.google.gson.JsonObject

class ConnectionModel internal constructor(application: Application, private val dependencies: ConnectionDependencies) : AndroidViewModel(application) {
    constructor(application: Application) : this(application, ConnectionDependencies.production(application))
    private val store = dependencies.sessions
    private val scope = dependencies.scope
    private var diagnosticPhase by mutableStateOf("Verbindung prüfen")
    private var diagnosticQueue by mutableStateOf<List<DiagnosticWork>>(emptyList())
    private var diagnosticError by mutableStateOf<String?>(null)
    private var diagnosticSuccess by mutableStateOf<String?>(null)
    private var diagnosticRetry by mutableStateOf<String?>(null)
    val diagnostics: String get() = diagnostics(null)
    internal fun diagnostics(labels: AppStrings?): String = diagnosticReport(diagnosticPhase, foreground, online, busy,
        session?.snapshot?.version, session?.snapshot?.takeIf { it.isModelOne }?.ack(session!!.device),
        session?.checked, diagnosticQueue, planningEdits.size + catalogEdits.size, undoProduct != null,
        diagnosticError, diagnosticSuccess, diagnosticRetry, labels) + (client.cacheWarning?.let { "\n" + it.describe() } ?: "")
    private val requests = Mutex()
    private val wake = Channel<Unit>(Channel.CONFLATED)
    @Volatile private var foreground = false
    private val client = NextcloudClient(dependencies.wire { foreground }, dependencies.resources)
    private val syncStore = dependencies.queue
    private var namespace: String? = null
    private var localViewRequest = 0L
    private var shoppingTrip: String? = null
    private var presenceTrip: String? = null
    private var presenceAt = 0L
    private var undoJob: Job? = null
    private var undoEpoch = 0L
    var undoProduct by mutableStateOf<String?>(null); private set
    var undoProducts by mutableStateOf<Set<String>>(emptySet()); private set
    private val undoJobs = mutableMapOf<String, Job>()
    private val undoTokens = mutableMapOf<String, Any>()
    private var reserving by mutableStateOf(false)
    var planningEdits by mutableStateOf<List<PlanningEdit>>(emptyList()); private set
    var catalogEdits by mutableStateOf<List<CatalogEdit>>(emptyList()); private set
    private var pendingWork by mutableStateOf(PendingWork.empty())
    val pendingOperations: List<JsonObject> get() = pendingWork.operations
    var pendingRemovalEntryIds by mutableStateOf<Set<String>>(emptySet()); private set
    var pendingProductLines by mutableStateOf<List<ProductListLine>>(emptyList()); private set
    val pendingCount: Int get() = pendingWork.changeCount
    var conflicts by mutableStateOf<List<SyncConflict>>(emptyList()); private set
    val canEdit: Boolean get() = canPlan && pendingCount == 0 && undoProducts.isEmpty()
    val canPlan: Boolean get() = foreground && online && session?.let {
        it.snapshot?.deviceApproved(it.device, it.account.uid) == true
    } == true
    val serverNowMillis: Long? get() = client.serverClock?.let { (server, at) -> server + (dependencies.nanoTime() - at) / 1_000_000 }
    private var job: Job? = null
    private var pending: PendingLogin? = null
    private var pendingSince = 0L
    var session by mutableStateOf<SavedSession?>(null); private set
    var message by mutableStateOf("Bitte deine Nextcloud-Adresse eingeben."); private set
    internal var nativeList by mutableStateOf<NativeList?>(null); private set
    @Volatile private var nativeReservation = 0L
    private var reservingNativeOperation = false
    internal var nativePending by mutableStateOf(false); private set
    internal var nativeNotice by mutableStateOf<String?>(null); private set
    private var nativeLearningCache by mutableStateOf<LearningCache?>(null)
    private var nativeLearningKey: String? = null
    private var nativeLearningJob: Job? = null
    private var nativeLearningRetryAt = 0L

    internal fun nativeRanking(list: NativeList): LearningRanking = nativeVerifiedRanking(nativeLearningCache, list)

    private fun refreshNativeLearning(saved: SavedSession, list: NativeList) {
        val generation = list.learningGeneration ?: return
        val key = sha256(WeeklyLearning.key(saved.secret, saved.account.uid, list.dataset) + ":native")
        if (nativeLearningKey != key) {
            resetNativeLearning()
            nativeLearningKey = key
        }
        val now = System.currentTimeMillis()
        if (nativeLearningJob?.isActive == true || now < nativeLearningRetryAt || !WeeklyLearning.due(nativeLearningCache, generation, now)) return
        nativeLearningJob = scope.launch {
            try {
                val cached = nativeLearningCache ?: withContext(dependencies.io) { WeeklyLearning.read(dependencies.resources, key) }
                if (nativeLearningKey != key || !foreground) return@launch
                nativeLearningCache = cached?.takeIf { it.version <= list.version }
                if (!WeeklyLearning.due(nativeLearningCache, generation, now)) return@launch
                val refreshed = network { NextcloudListApi(saved.secret, dependencies.nativeWire { foreground }).learning(list.dataset, saved.account.uid) }
                if (nativeLearningKey != key || !foreground) return@launch
                if (refreshed.version < list.version) StrictJson.bad()
                withContext(dependencies.io) { WeeklyLearning.save(dependencies.resources, key, refreshed) }
                nativeLearningCache = refreshed
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                nativeLearningRetryAt = System.currentTimeMillis() + 60_000L
            }
        }
    }

    private fun resetNativeLearning() {
        nativeLearningJob?.cancel()
        nativeLearningKey = null
        nativeLearningCache = null
        nativeLearningRetryAt = 0
    }

    internal suspend fun readNativeCheckout(dataset: String, id: String) = readNative(dataset) { it.checkout(dataset, id) }
    internal suspend fun readNativeArchive(dataset: String, cursor: Long, store: String?) = readNative(dataset) { it.archive(dataset, cursor, store) }

    private suspend fun <T> readNative(dataset: String, read: (NextcloudListApi) -> T): T {
        val saved = session?.takeIf { it.secret.isNative } ?: throw CancellationException()
        if (nativeList?.dataset != dataset) throw CancellationException()
        val result = network { read(NextcloudListApi(saved.secret, dependencies.nativeWire { foreground })) }
        if (session?.device != saved.device || nativeList?.dataset != dataset) throw CancellationException()
        return result
    }
    var enrollmentProgress by mutableStateOf<EnrollmentProgress?>(null); private set
    var maintenance by mutableStateOf("Wartungsstatus noch nicht abgerufen."); private set
    var maintenanceBusy by mutableStateOf(false); private set
    fun readMaintenance() {
        val saved=session?.takeUnless { it.secret.isNative } ?: return
        if(!foreground || maintenanceBusy) return
        maintenanceBusy=true
        scope.launch {
            try {
                val result=network { client.maintenance(saved.secret,saved.account.uid) }
                if(foreground && session?.device==saved.device) maintenance=result ?: "Noch kein Wartungsstatus veröffentlicht."
            } catch(e: CancellationException) { throw e }
            catch(_: Exception) {
                if(session?.device==saved.device) maintenance="Wartungsstatus nicht abrufbar. Verbindung und Zugriffsrechte prüfen."
            } finally { maintenanceBusy=false }
        }
    }

    var online by mutableStateOf(false); private set
    var busy by mutableStateOf(false); private set
    var waiting by mutableStateOf(false); private set
    var archiveMonths by mutableStateOf<List<String>>(emptyList()); private set
    var archiveGeneration by mutableStateOf<String?>(null); private set
    var archiveSnapshot by mutableStateOf<Snapshot?>(null); private set
    var archiveMessage by mutableStateOf<String?>(null); private set
    var learned by mutableStateOf(LearningRanking(emptyList(), emptyList())); private set
    var logos by mutableStateOf<Map<String, ByteArray>>(emptyMap()); private set
    private val logoJobs = mutableMapOf<String, Job>()
    private val logoTokens = mutableMapOf<String, Any>()
    private val logoDigests = mutableMapOf<String, String>()
    private val logoReads = Semaphore(2)
    fun loadLogo(id: String) {
        val saved = session ?: return
        val snapshot = saved.snapshot ?: return
        val row = ShoppingCommands(snapshot).rows("stores").firstOrNull { it.text("id") == id } ?: return
        val ref = StoreLogos.reference(row)
        if (ref == null) { logos = logos - id; logoDigests.remove(id); return }
        val digest = ref.text("sha256")
        if (!foreground || logoJobs[id]?.isActive == true || logoDigests[id] == digest && logos.containsKey(id)) return
        val token = Any(); logoTokens[id] = token
        logoJobs[id] = scope.launch {
            try {
                val context = currentCoroutineContext()
                val raw = logoReads.withPermit { withContext(dependencies.io) {
                    LogoFiles.read(saved.secret, saved.account.uid, snapshot.dataset!!, ref, dependencies.resources) { foreground && online && context.isActive }
                } }
                if (foreground && session?.account?.uid == saved.account.uid && session?.snapshot?.dataset == snapshot.dataset &&
                    session?.snapshot?.let { ShoppingCommands(it).rows("stores").firstOrNull { r -> r.text("id") == id } }?.let { StoreLogos.reference(it)?.text("sha256") } == digest) {
                    logos = (logos - id).entries.toList().takeLast(79).associate { it.key to it.value } + (id to raw)
                    logoDigests.keys.retainAll(logos.keys)
                    logoDigests[id] = digest
                }
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { if (logoTokens[id] === token) logos = logos - id }
            finally {
                if (logoTokens[id] === token) {
                    logoJobs.remove(id); logoTokens.remove(id)
                    val latestDigest = session?.snapshot?.let { ShoppingCommands(it).rows("stores").firstOrNull { s -> s.text("id") == id } }?.let { StoreLogos.reference(it)?.text("sha256") }
                    if (foreground && online && latestDigest != digest) loadLogo(id)
                }
            }
        }
    }
    suspend fun findLogos(website: String, detailed: Boolean = false): List<StoreLogos.Candidate> {
        val context = currentCoroutineContext()
        if (!foreground) throw CancellationException()
        return withContext(dependencies.io) { StoreLogos.candidates(website, detailed = detailed,
            page = { url, limit -> LogoWeb.page(url, limit) { foreground && context.isActive } }
        ) { url, limit -> LogoWeb.fetch(url, limit) { foreground && context.isActive } } }
    }
    private var historyIndex: com.google.gson.JsonObject? = null
    private var historyGeneration: String? = null
    private var historyCheckAfter = 0L
    private var historyJob: Job? = null
    private var archiveJob: Job? = null
    private var loadedMonth: String? = null
    private var loadedMonthGeneration: String? = null

    fun learning(snapshot: Snapshot): LearningRanking = if (snapshot.partitionedCurrent == null)
        LearningRanking.from(ShoppingCommands(snapshot)) else learned

    private fun refreshHistory(saved: SavedSession) {
        val snapshot = saved.snapshot ?: return
        val current = snapshot.partitionedCurrent ?: return
        val ref = PartitionedSnapshots.reference(current, "archive_index")
        val generation = snapshot.dataset + ":" + ref.digest
        if (historyGeneration == generation && (historyJob?.isActive == true || System.currentTimeMillis() < historyCheckAfter)) return
        historyJob?.cancel()
        if (historyGeneration != generation) {
            learned = LearningRanking(emptyList(), emptyList())
            historyIndex = null; archiveSnapshot = null; archiveGeneration = null
        }
        historyGeneration = generation
        historyCheckAfter = System.currentTimeMillis() + 60_000
        historyJob = scope.launch {
            try {
                val raw = network { client.readResource(saved.secret, saved.account.uid, snapshot.dataset!!, ref) }
                val index = HistoryRepository.index(raw, snapshot)
                if (!foreground || historyGeneration != generation) return@launch
                historyIndex = index
                archiveGeneration = generation
                archiveMonths = HistoryRepository.months(index).map { it.path.removePrefix("archive/").removeSuffix(".json") }
                val key = WeeklyLearning.key(saved.secret, saved.account.uid, snapshot.dataset!!)
                val cache = withContext(dependencies.io) { WeeklyLearning.read(dependencies.resources, key) }
                learned = WeeklyLearning.usable(cache, index)
                if (WeeklyLearning.due(cache, index.text("learning_generation"), System.currentTimeMillis())) {
                    val archives = mutableListOf<com.google.gson.JsonObject>()
                    var bytes = 0L
                    for (month in HistoryRepository.months(index)) {
                        currentCoroutineContext().ensureActive()
                        bytes += month.bytes
                        if (bytes > 64L * 1024 * 1024) throw TestFailure("Die Lernhistorie überschreitet das lokale Verarbeitungslimit.")
                        val body = network { client.readResource(saved.secret, saved.account.uid, snapshot.dataset!!, month) }
                        archives.add(withContext(dependencies.io) { HistoryRepository.month(body, month, snapshot) })
                        yield()
                    }
                    val ranking = withContext(dependencies.io) { LearningRanking.from(ShoppingCommands(HistoryRepository.view(snapshot, archives))) }
                    currentCoroutineContext().ensureActive()
                    if (!foreground || historyGeneration != generation) return@launch
                    withContext(dependencies.io) {
                        currentCoroutineContext().ensureActive()
                        if (!foreground || historyGeneration != generation) throw CancellationException()
                        WeeklyLearning.save(dependencies.resources, key, LearningCache(System.currentTimeMillis(), index.text("learning_generation"), snapshot.version, ranking))
                    }
                    learned = ranking
                }
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { archiveMessage = "Archiv oder Lernen noch nicht aktualisiert. Der bestätigte Stand bleibt erhalten." }
        }
    }
    fun loadMonth(month: String?, force: Boolean = false) {
        if (!foreground) return
        if (!force && month != null && loadedMonth == month && loadedMonthGeneration == historyGeneration && archiveSnapshot != null) return
        archiveJob?.cancel(); archiveSnapshot = null
        if (month == null) { archiveMessage = null; return }
        val saved = session ?: return
        val snapshot = saved.snapshot ?: return
        val index = historyIndex ?: return
        val ref = HistoryRepository.months(index).singleOrNull { it.path == "archive/$month.json" } ?: return
        val generation = historyGeneration
        archiveMessage = "Monat wird geladen …"
        archiveJob = scope.launch {
            try {
                val raw = network { client.readResource(saved.secret, saved.account.uid, snapshot.dataset!!, ref) }
                val view = withContext(dependencies.io) { HistoryRepository.view(snapshot, listOf(HistoryRepository.month(raw, ref, snapshot))) }
                if (foreground && historyGeneration == generation) { archiveSnapshot = view; archiveMessage = null; loadedMonth = month; loadedMonthGeneration = generation }
            } catch (e: CancellationException) { throw e }
            catch (_: Exception) { archiveMessage = "Monat konnte nicht vollständig geladen werden. Bitte erneut wählen." }
        }
    }

    init {
        try {
            session = store.load()
            if (session != null) {
                val saved = session!!
                if (saved.secret.isNative) {
                    nativeList = saved.nativeListJson?.let { raw ->
                        runCatching { NextcloudListApi.cached(raw) }.getOrNull()
                    }
                }
                message = if (nativeList != null) "Gespeicherter Stand · nur ansehen"
                    else if (saved.secret.isNative) "Verbindung zur Einkaufsliste wird geprüft."
                    else "Gespeicherter Stand – Verbindung wird im Vordergrund geprüft."
                saved.snapshot?.takeIf { it.isModelOne }?.let { snapshot ->
                    val ns = syncNamespace(saved.secret, saved.account.uid, snapshot.dataset!!)
                    namespace = ns
                    scope.launch {
                        try { refreshLocalView(ns, snapshot) }
                        catch (e: CancellationException) { throw e }
                        catch (_: Exception) { message = "Lokale Vormerkungen konnten nicht geladen werden. Bitte erneut öffnen." }
                    }
                }
            }
        } catch (_: Exception) {
            try { store.clear() } catch (_: Exception) { /* key already unavailable */ }
            message = "Der geschützte lokale Bestand konnte nicht geöffnet werden. Bitte erneut anmelden."
        }
    }
    private suspend fun refreshLocalView(ns: String, snapshot: Snapshot? = session?.snapshot) {
        val request = ++localViewRequest
        val items = syncStore.pending(ns)
        val edits = syncStore.edits(ns)
        val catalogs = syncStore.catalogs(ns)
        val issues = syncStore.conflicts(ns)
        val deferred = syncStore.deferred(ns)
        if (namespace != ns || request != localViewRequest) return
        diagnosticQueue = items.map { diagnosticWork(it, snapshot) }
        pendingWork = PendingWork.from(items, deferred)
        pendingProductLines = pendingProductLines(items, snapshot)
        planningEdits = edits
        catalogEdits = catalogs
        pendingRemovalEntryIds = pendingPlanningRemovals(items, edits)
        conflicts = issues
    }
    fun catalogRows(table: String): List<JsonObject> = session?.snapshot?.let { catalogRows(it, catalogEdits, table) } ?: emptyList()
    fun catalogPending(family: String, id: String): Boolean = catalogEdits.any { it.family == family && it.objectId == id && it.status == "pending" }
    fun requiredProductUnits(id: String): Set<String> {
        val data = session?.snapshot?.data ?: return emptySet()
        // Archived references may be absent from current; the worker checks the
        // complete DB and can reject removal without damaging old snapshots.
        return data.getAsJsonArray("entries").map { it.asJsonObject }.filter { it.text("product_id") == id }.map { it.text("unit_id") }.toSet() +
            data.getAsJsonArray("purchased_entries").map { it.asJsonObject }.filter { it.text("product_id") == id }.map { it.getAsJsonObject("unit_snapshot").text("id") } +
            pendingOperations.filter { it.nullText("product_id") == id }.mapNotNull { it.nullText("unit_id") }
    }
    fun startPending(store: String): Boolean = store in pendingStartStores(pendingOperations)
    fun canStartShopping(store: String): Boolean = canPlan && !startPending(store)
    fun hasShoppingItems(store: String): Boolean = session?.snapshot?.let { ShoppingCommands(it).open(store).isNotEmpty() } == true ||
        planningEdits.any { it.status == "pending" && it.isAddition && !it.removed && (it.operation().nullText("store_id") == null || it.operation().nullText("store_id") == store) }
    fun startShopping(store: String) {
        if (!canStartShopping(store) || !hasShoppingItems(store)) return
        session?.snapshot?.let { snapshot -> if (ShoppingCommands(snapshot).tripFor(store) == null) submit(ShoppingCommands(snapshot).start(store)) }
    }
    fun start() { foreground = true; resume() }
    fun stop() {
        foreground = false; job?.cancel(); job = null; online = false
        cancelLogoJobs(logoJobs, logoTokens)
        historyJob?.cancel(); archiveJob?.cancel(); nativeLearningJob?.cancel()
        cancelUndo()
    }
    private suspend fun <T> network(block: () -> T): T = requests.withLock {
        currentCoroutineContext().ensureActive()
        if (!foreground) throw CancellationException()
        withContext(dependencies.io) { block() }
    }
    fun begin(server: String, folder: String, native: Boolean = false, browser: (String) -> Unit) {
        if (!foreground || busy || session != null) return
        job?.cancel()
        job = scope.launch {
            busy = true
            try {
                enrollmentProgress = EnrollmentProgress(1,"Bei Nextcloud anmelden")
                pending = network { client.begin(server, folder, native) }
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
        enrollmentProgress = null
        job?.cancel(); pending = null; waiting = false
        message = "Anmeldung abgebrochen. Eine neue Anmeldung kann gestartet werden."
    }
    fun refresh() { if (!busy || session?.secret?.isNative == true) { historyCheckAfter = 0; resume(force = true) } }
    private fun resume(force: Boolean = false) {
        if (!foreground || (session == null && pending == null)) return
        if (job?.isActive == true) { if (force) wake.trySend(Unit); return }
        job?.cancel()
        job = scope.launch {
            var retry = 5_000L
            var checkedNativeAccount = false
            while (isActive && foreground && (session != null || pending != null)) {
                busy = session?.secret?.isNative != true
                diagnosticRetry = null
                diagnosticPhase = "Konto und Verbindung prüfen"
                var pause = 5_000L
                var serverPauseRequired = false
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
                        val fresh = SavedSession(secret, account, null, null, null, UUID.randomUUID().toString().replace("-", ""), enrollmentPending = !secret.isNative)
                        store.save(fresh); session = fresh; pending = null; waiting = false
                        checkedNativeAccount = secret.isNative
                    }
                    val original = session ?: break
                    val account = if (original.secret.isNative && checkedNativeAccount) original.account
                        else network { client.account(original.secret) }
                    requireSameAccount(original, account)
                    if (original.secret.isNative) {
                        checkedNativeAccount = true
                        syncNativeList(original)
                    } else {
                        if(original.enrollmentPending) enrollmentProgress=EnrollmentProgress(2,"Zugang und Worker prüfen",enrollmentProgress?.workerAt)
                        diagnosticPhase = "Bestätigten Serverstand lesen"
                        val loaded = try { network { client.read(original.secret, original.snapshot, original.etag, account.uid) } }
                        catch(e: HttpFailure) { if(original.enrollmentPending && original.snapshot==null && e.status in listOf(403,404)) null else throw e }
                        if(original.enrollmentPending && (loaded==null || loaded.first.isModelOne && !loaded.first.deviceApproved(original.device,account.uid))) {
                            online = false
                            enrollmentProgress = network { client.enroll(original.secret,account,original.device) }
                            message = "Einrichtung läuft. Bei Verbindungsabbruch wird sie beim erneuten Öffnen fortgesetzt."
                            delay(1_000)
                            continue
                        }
                        val (snapshot, etag) = loaded ?: throw TestFailure("Der Datenbestand ist noch nicht verfügbar.")
                        var actualSnapshot = snapshot
                        var actualEtag = etag
                        var device = original.device
                        if (snapshot.isModelOne) {
                            val ns = syncNamespace(original.secret, account.uid, snapshot.dataset!!)
                            namespace = ns
                            val identity = syncStore.attach(ns, device, snapshot, etag)
                            device = identity.device
                            val transport = NextcloudDavTransport(original.secret, account.uid, dependencies.wire { foreground }, dependencies.io, dependencies.resources)
                            val pump = SyncEngine(syncStore, transport, { foreground }, { it.deviceApproved(device, account.uid) })
                            diagnosticPhase = "Aufträge übertragen und Ergebnis/Snapshot abgleichen"
                            actualSnapshot = if (syncStore.count(ns) > 0) requests.withLock { pump.pump(ns, snapshot to etag) } else snapshot
                            actualEtag = syncStore.cached(ns)?.etag
                            refreshLocalView(ns, actualSnapshot)
                        }
                        val next = original.copy(account = account, device = device, snapshot = actualSnapshot, etag = actualEtag, checked = Instant.now().toString(), enrollmentPending = false)
                        diagnosticPhase = "Bestätigten Stand lokal sichern"
                        store.save(next); session = next; online = true
                        enrollmentProgress = null
                        refreshHistory(next)
                        diagnosticSuccess = next.checked
                        message = when {
                            pendingCount > 0 -> "Änderung übertragen oder noch ungeklärt – fachliche Bestätigung steht aus."
                            snapshot.isModelOne -> "Verbindung bestätigt"
                            else -> "Verbindung bestätigt · Legacy-Bestand ohne Fachmodell 1. Nur Verbindungsmetadaten verfügbar."
                        }
                        updatePresence(next)
                        if (pendingWork.totalCount > 0) pause = 1_000L
                        namespace?.let { ns ->
                            if (syncStore.pending(ns).any { it.status == "pending_upload" }) pause = 0L
                        }
                    }
                    retry = 5_000L
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) {
                    failure(e)
                    if (e is HttpFailure && e.status in listOf(401, 403, 404)) break
                    if (e !is IOException && e !is HttpFailure) break
                    diagnosticRetry = Instant.now().plusMillis(maxOf(retry, (e as? HttpFailure)?.retryAfterMillis ?: 0)).toString()
                    pause = maxOf(retry, (e as? HttpFailure)?.retryAfterMillis ?: 0)
                    serverPauseRequired = e is HttpFailure && e.retryAfterMillis > 0
                    retry = (retry * 2).coerceAtMost(60_000)
                } finally { busy = false }
                if (serverPauseRequired) {
                    delay(pause)
                    // A manual retry cannot bypass an explicit server Retry-After.
                    while (wake.tryReceive().isSuccess) { }
                } else withTimeoutOrNull(pause) { wake.receive() }
            }
        }
    }
    private fun nativeOutbox(s: SavedSession) = NativePendingRequest(
        getApplication<Application>().noBackupFilesDir, s.secret.base, s.account.uid, "native-list-", NextcloudListApi.MAX_REQUEST_BYTES
    )

    internal suspend fun loadNativeLogo(store: NativeCatalogItem): ByteArray? {
        val saved = session?.takeIf { it.secret.isNative } ?: return null
        val dataset = nativeList?.dataset ?: return null
        val logo = store.logo ?: return null
        val key = sha256(listOf("native-logo", saved.secret.base, saved.account.uid, dataset, logo.sha256).joinToString("\u0000"))
        val connected = online
        val context = currentCoroutineContext()
        return logoReads.withPermit {
            withContext(dependencies.io) {
                dependencies.resources.get(key)?.let(logo::decode)?.let { return@withContext it }
                if (!connected || !foreground) return@withContext null
                val api = NextcloudListApi(saved.secret, dependencies.nativeWire { foreground && context.isActive })
                val encoded = api.logo(store.id, logo)
                val verified = logo.decode(encoded) ?: return@withContext null
                dependencies.resources.put(key, encoded)
                verified
            }
        }
    }

    private suspend fun syncNativeList(saved: SavedSession) {
        diagnosticPhase = "Native Einkaufsliste abgleichen"
        val api = NextcloudListApi(saved.secret, dependencies.nativeWire { foreground })
        val outbox = nativeOutbox(saved)
        val reservation = nativeReservation
        val pendingBody = network { outbox.load() }
        // A tap may reserve a command while a poll is reading the outbox.
        if (pendingBody != null || reservation == nativeReservation && !reservingNativeOperation) {
            nativePending = pendingBody != null
        }
        val receipt = pendingBody?.let { body ->
            requireSameAccount(saved, network { client.account(saved.secret) })
            network { outbox.send(body) { api.add(body) } }
        }
        if (receipt != null) {
            nativeNotice = when (receipt.status) {
                "confirmed" -> null
                "checkout_conflict" -> when (receipt.code) {
                    "EMPTY_TRIP" -> "Für diesen Einkauf gibt es keine offenen Artikel."
                    "RESTORE_TOO_OLD", "RESTORE_NEWER_STORE_TRIP", "TRIP_ALREADY_ACTIVE" -> "Dieser Einkauf kann wegen neuerer Einkäufe nicht wiederhergestellt werden."
                    "CART_FULL" -> "Der Einkaufswagen ist voll. Bitte schließe den Einkauf ab."
                    "LIST_FULL" -> "Die Liste ist voll. Der Artikel bleibt im Einkaufswagen."
                    "INVALID_QUANTITY" -> "Die eingegebene Menge passt nicht zur offenen Menge. Bitte prüfe die Artikelzeile."
                    else -> "Der Einkauf wurde inzwischen geändert. Die Aktion wurde nicht übernommen."
                }
                "list_full" -> "Die Liste ist voll. Der Artikel wurde nicht gespeichert."
                "catalog_full" -> "Für weitere Stammdaten ist kein Platz."
                "already_exists" -> "Dieser Eintrag ist bereits vorhanden."
                "store_changed" -> "Das Geschäft wurde inzwischen geändert. Bitte prüfe den aktuellen Stand."
                "entry_changed", "product_changed" -> "Der Artikel wurde inzwischen geändert. Bitte prüfe den aktuellen Stand."
                "unknown_store", "unknown_unit" -> "Geschäft oder Einheit ist nicht mehr verfügbar."
                else -> "Der Auftrag passt nicht mehr zum aktuellen Stand. Bitte erneut eingeben."
            }
        }
        val (list, json) = network { api.readConfirmed() }
        val previous = nativeList
        if (previous != null && !list.follows(previous) ||
            receipt?.version != null && list.version < receipt.version) StrictJson.bad()
        if (previous != list) {
            val current = saved.copy(nativeListJson = json)
            store.save(current)
            session = current
        }
        nativeList = list
        if (receipt != null) nativePending = false
        refreshNativeLearning(saved, list)
        online = true
        enrollmentProgress = null
        diagnosticSuccess = Instant.now().toString()
        message = "Verbindung bestätigt"
    }

    private fun requireSameAccount(saved: SavedSession, account: Account) {
        if (account.uid == saved.account.uid) return
        store.clear()
        session = null; nativeList = null; resetNativePending(); resetNativeLearning()
        throw TestFailure("Die Kontoidentität hat sich geändert. Lokale Daten wurden entfernt. Bitte neu anmelden.")
    }

    internal fun submitNativeOperation(operation: JsonObject): Boolean {
        val saved = session?.takeIf { it.secret.isNative } ?: return false
        val list = nativeList ?: return false
        if (!foreground || !online || nativePending) return false
        val body = NextcloudListApi.command(list.dataset, operation)
        nativeNotice = null
        nativePending = true
        reservingNativeOperation = true
        val reservation = ++nativeReservation
        scope.launch {
            try {
                network {
                    if (reservation != nativeReservation) throw CancellationException()
                    nativeOutbox(saved).reserve(body)
                }
                wake.trySend(Unit)
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                if (reservation == nativeReservation) {
                    nativePending = false
                    nativeNotice = "Die Änderung konnte auf diesem Gerät nicht vorgemerkt werden."
                }
            } finally {
                if (reservation == nativeReservation) reservingNativeOperation = false
            }
        }
        return true
    }

    private fun resetNativePending() {
        nativeReservation++
        reservingNativeOperation = false
        nativePending = false
        nativeNotice = null
    }

    private fun failure(e: Exception) {
        online = false
        if (session?.secret?.isNative == true && e is HttpFailure && e.status in listOf(401, 403, 404)) {
            nativeList = null
            resetNativePending()
            resetNativeLearning()
        }
        diagnosticError = Instant.now().toString() + " · " + diagnosticPhase + " · " + when (e) {
            is HttpFailure -> "HTTP ${e.status}"
            is TransportIoFailure -> "${e.role.label} · ${e.kind.label}"
            is IOException -> "Lokale Ein-/Ausgabe · ${IoKind.of(e).label}"
            is ProtocolFormatFailure -> "Ungültiges Antwortformat: ${e.response?.label ?: "nicht zugeordnet"}"
            is TestFailure -> "Protokoll-/Zustandsprüfung fehlgeschlagen"
            else -> "Verbindung oder geschützte Speicherung fehlgeschlagen"
        }
        namespace?.let { ns -> scope.launch {
            try { refreshLocalView(ns) }
            catch (cancel: CancellationException) { throw cancel }
            catch (_: Exception) { /* Keep last known diagnostic queue if Room is unavailable. */ }
        } }
        when {
            e is HttpFailure && e.status == 401 -> {
                namespace?.let { ns -> scope.launch { syncStore.dropCache(ns) } }
                store.clear(); session = null; pending = null; waiting = false
                message = "Anmeldung ungültig (HTTP 401). Lokale Kontodaten wurden entfernt. Bitte erneut anmelden."
            }
            e is HttpFailure && e.status == 403 -> {
                namespace?.let { ns -> scope.launch { syncStore.dropCache(ns) } }
                val s = session?.copy(snapshot = null, etag = null, checked = null, nativeListJson = null)
                if (s != null) { store.save(s); session = s }
                message = "Zugriff verweigert (HTTP 403). Der lokale Daten-Cache wurde entfernt. Bitte Freigabe prüfen."
            }
            e is HttpFailure && e.status == 404 && session?.secret?.isNative == true -> {
                session?.copy(nativeListJson = null)?.let { store.save(it); session = it }
                message = "Die native Einkaufsliste ist nicht erreichbar. Bitte prüfe die Korbiva-Version in Nextcloud."
            }
            e is HttpFailure && e.status == 503 && session?.secret?.isNative == true ->
                message = "Die native Einkaufsliste ist gerade nicht verfügbar. Bitte Einrichtung in Nextcloud prüfen."
            e is HttpFailure && e.status == 404 -> {
                namespace?.let { ns -> scope.launch { syncStore.dropCache(ns) } }
                // A previously readable DAV resource may now be hidden by ACLs.
                val s = session?.copy(snapshot = null, etag = null, checked = null, nativeListJson = null)
                if (s != null) { store.save(s); session = s }
                message = "Datenpfad nicht erreichbar (HTTP 404). Syncordner oder Freigabe prüfen; zum Ändern bitte abmelden."
            }
            e is HttpFailure -> message = "Serverantwort HTTP ${e.status}. Kein neuer Datenstand bestätigt."
            e is TestFailure -> message = e.safeMessage
            e is TransportIoFailure -> message = "${e.role.label} fehlgeschlagen: ${e.kind.label}. Bitte Verbindung erneut prüfen. Der zuletzt bestätigte Stand ist nur lesbar."
            e is IOException && session?.secret?.isNative == true -> message = "Verbindung zur Einkaufsliste oder lokaler Zugriff fehlgeschlagen."
            e is IOException -> message = "Lokale Speicherung fehlgeschlagen: ${IoKind.of(e).label}. Bitte Gerätespeicher prüfen. Der zuletzt bestätigte Stand bleibt erhalten."
            else -> message = "Verbindung oder geschützte Speicherung fehlgeschlagen. Bestätigung und gespeicherten Stand bitte erneut prüfen."
        }
    }
    fun logout() {
        enrollmentProgress = null
        if (!foreground) return
        val old = session
        cancelLogoJobs(logoJobs, logoTokens); logoDigests.clear(); logos = emptyMap()
        diagnosticQueue = emptyList(); diagnosticError = null; diagnosticSuccess = null; diagnosticRetry = null
        client.clearCacheWarning()
        namespace?.let { ns -> scope.launch { syncStore.dropCache(ns) } }
        maintenance = "Wartungsstatus noch nicht abgerufen."
        namespace = null; planningEdits = emptyList(); catalogEdits = emptyList(); pendingWork = PendingWork.empty(); pendingRemovalEntryIds = emptySet(); pendingProductLines = emptyList(); conflicts = emptyList(); shoppingTrip = null; cancelUndo()
        job?.cancel(); pending = null; waiting = false; online = false
        try { store.clear() } catch (_: Exception) {
            message = "Lokales Abmelden fehlgeschlagen. Bitte die App-Daten über Android entfernen."; return
        }
        session = null
        nativeList = null; resetNativePending(); resetNativeLearning()
        historyJob?.cancel(); archiveJob?.cancel(); historyGeneration = null; historyIndex = null
        archiveSnapshot = null; archiveGeneration = null; archiveMonths = emptyList(); learned = LearningRanking(emptyList(), emptyList())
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
    fun submit(operation: JsonObject, onQueued: (Boolean) -> Unit = {}) = submitBatch(listOf(operation), onQueued)
    fun finishShopping(trip: String, done: (Boolean) -> Unit) {
        if (reserving || undoProducts.isNotEmpty()) { done(false); return }
        if (pendingOperations.any { it.nullText("trip_id") == trip && it.text("type") in setOf("trip.finish", "trip.finish.request") }) { done(false); return }
        val snapshot = session?.snapshot ?: return
        val commands = ShoppingCommands(snapshot)
        val predecessors = pendingOperations.filter { it.nullText("trip_id") == trip && it.text("type") != "presence.update" }
        val operation = if (predecessors.isEmpty()) commands.finish(trip) else {
            if (predecessors.any { it.text("type") !in setOf("trip.check_group", "trip.buy_partial") }) { done(false); return }
            val preview = ShoppingPreview.from(commands, trip, predecessors)
            obj("trip.finish.request", "trip_id" to trip, "expected_revision" to commands.entity("trips",trip).number("revision"),
                "open_source_revisions" to commands.guards(preview.open,"entry_id"))
        }
        submit(operation, done)
    }
    fun submitBatch(operations: List<JsonObject>, onQueued: (Boolean) -> Unit = {}) {
        // Preserve the connection/format failure instead of masking it with a
        // misleading pending-change message on a later disabled action.
        if (!online) { onQueued(false); return }
        if (!canPlan || pendingCount > 0 && operations.any { !allowedWithPending(it) }) { message = "Diese Aktion wartet noch auf die Bestätigung vorheriger Änderungen."; onQueued(false); return }
        val ns = namespace ?: return
        val snap = session?.snapshot ?: return
        reserving = true
        scope.launch {
            try {
                syncStore.enqueueBatch(ns, operations, snap.version)
                refreshLocalView(ns)
                message = "Änderung vorgemerkt – noch nicht fachlich bestätigt."
                onQueued(true)
                resume(force = true)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { failure(e); onQueued(false) }
            finally { reserving = false }
        }
    }
    fun editPlanning(id: String, quantity: String?, unit: String, removed: Boolean, done: () -> Unit = {}) {
        if (!canPlan) return
        val ns = namespace ?: return
        scope.launch {
            try {
                syncStore.changeEdit(ns, id, quantity, unit, removed)
                refreshLocalView(ns)
                done(); resume(force = true)
            } catch (e: CancellationException) { throw e }
            catch (e: Exception) { failure(e) }
        }
    }
    fun clearConflicts() {
        val ns = namespace ?: return
        val seen = conflicts.map { it.id }
        scope.launch { syncStore.clearConflicts(ns, seen); conflicts = syncStore.conflicts(ns) }
    }
    fun enterTrip(trip: String?) { if (shoppingTrip != trip) { shoppingTrip = trip; cancelUndo(); presenceAt = 0 } }
    fun cancelUndo() {
        undoEpoch++; undoJob?.cancel(); undoJob = null
        undoJobs.values.toList().forEach { it.cancel() }; undoJobs.clear()
        undoTokens.clear()
        undoProducts = emptySet(); undoProduct = null
    }
    fun canCheck(product: String): Boolean = canPlan && pendingOperations.none {
        it.nullText("product_id") == product && it.text("type").startsWith("trip.") ||
            it.text("type") in setOf("trip.finish", "trip.finish.request", "trip.restore", "trip.end_empty")
    }
    fun checkAfterUndo(trip: String, product: String) {
        if (product in undoProducts) {
            undoTokens.remove(product); undoJobs.remove(product)?.cancel(); undoProducts = undoProducts - product; undoProduct = undoProducts.firstOrNull(); return
        }
        if (!canCheck(product)) return
        val initial = session?.snapshot ?: return
        val operation = ShoppingCommands(initial).check(trip, product)
        undoProducts = undoProducts + product; undoProduct = undoProducts.firstOrNull()
        val token = undoEpoch
        val productToken = Any(); undoTokens[product] = productToken
        undoJobs[product] = UndoWindow.start(scope, stillValid = {
            val current = session?.snapshot
            foreground && shoppingTrip == trip && current != null && runCatching {
                val now = ShoppingCommands(current).check(trip, product).apply { remove("expected_revision") }
                now == operation.deepCopy().apply { remove("expected_revision") }
            }.getOrDefault(false)
        }, commit = {
            submit(ShoppingCommands(session!!.snapshot!!).check(trip, product))
        }, aborted = {
            message = "Vorgemerkter Kauf abgebrochen: Ansicht oder Artikelstand wurde geändert."
        }, finished = { if (undoEpoch == token && undoTokens[product] === productToken) {
            undoTokens.remove(product)
            undoJobs.remove(product); undoProducts = undoProducts - product; undoProduct = undoProducts.firstOrNull()
        } }, wait = dependencies.undoWait)
    }
    private suspend fun updatePresence(s: SavedSession) {
        val ns = namespace ?: return
        val snap = s.snapshot ?: return
        if (!foreground || reserving || undoProduct != null || !snap.deviceApproved(s.device, s.account.uid) || syncStore.count(ns) != 0) return
        val activeTrip = shoppingTrip?.takeIf { wanted -> snap.data.getAsJsonArray("trips").any {
            it.asJsonObject.get("id")?.asString == wanted && it.asJsonObject.get("state")?.asString == "active"
        } }
        if (activeTrip == null && presenceTrip == null) return
        if (activeTrip == presenceTrip && dependencies.nanoTime() - presenceAt < 15_000_000_000L) return
        val id = activeTrip ?: presenceTrip ?: return
        val initials = s.account.displayName.split(Regex("\\s+")).mapNotNull { it.firstOrNull { c -> c.isLetter() } }.take(2).joinToString("").ifEmpty { "K" }
        val operation = JsonObject().apply { addProperty("type", "presence.update"); addProperty("trip_id", id); addProperty("active", activeTrip != null); addProperty("initials", initials) }
        syncStore.enqueue(ns, operation, snap.version)
        refreshLocalView(ns, snap)
        presenceTrip = activeTrip; presenceAt = dependencies.nanoTime()
    }
    override fun onCleared() { foreground = false; scope.cancel(); dependencies.close() }
}
