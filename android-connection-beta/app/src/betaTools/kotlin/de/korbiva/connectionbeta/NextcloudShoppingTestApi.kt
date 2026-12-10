package de.korbiva.connectionbeta

import com.google.gson.JsonObject

private const val SHOPPING_TEST = "shopping-test"
private val shoppingTestId = Regex("[0-9a-f]{32}")
private val shoppingTestQuantity = Regex("[0-9]{1,12}(\\.[0-9]{1,9})?")

internal enum class ShoppingTestMode(val sample: String, val pendingPrefix: String) {
    SHOPPING("android", "native-shopping-test-"),
    START("android-start", "native-shopping-start-")
}

internal data class ShoppingTestEntry(
    val id: String, val productId: String, val revision: Long, val scope: String, val quantity: String
)

internal data class ShoppingTestPurchase(
    val id: String, val revision: Long, val sourceEntryId: String, val name: String, val quantity: String, val unit: String
)
internal data class ShoppingTestSnapshot(
    val tripId: String?, val revision: Long, val active: Boolean, val entries: List<ShoppingTestEntry>,
    val cart: List<ShoppingTestPurchase>, val storeId: String? = null, val storeName: String? = null
) {
    fun checkSources(): List<ShoppingTestEntry>? =
        entries.takeIf { active && it.isNotEmpty() && it.map(ShoppingTestEntry::productId).distinct().size == 1 }

    fun partialSources(): Pair<ShoppingTestEntry, ShoppingTestEntry>? {
        if (!active || entries.size != 2) return null
        val general = entries.singleOrNull { it.scope == "general" && it.quantity == "2.1" } ?: return null
        val store = entries.singleOrNull { it.scope == "store" && it.quantity == "1" } ?: return null
        return (general to store).takeIf { general.productId == store.productId }
    }

    fun returnCandidate(): Pair<ShoppingTestEntry, ShoppingTestPurchase>? {
        if (!active) return null
        val source = entries.singleOrNull { it.scope == "general" && it.quantity == "0.9" } ?: return null
        val purchase = cart.singleOrNull { it.sourceEntryId == source.id && it.quantity == "1.2" } ?: return null
        return source to purchase
    }
}

internal data class ShoppingTestCommand(
    val body: String, val id: String, val trip: String, val revision: Long, val action: String, val storeId: String? = null
) {
    companion object {
        const val MAX_BYTES = 16_384

        fun start(snapshot: ShoppingTestSnapshot): ShoppingTestCommand {
            val operation = JsonObject().apply {
                addProperty("id", freshId())
                addProperty("trip_id", freshId())
                addProperty("store_id", checkNotNull(snapshot.storeId))
                addProperty("action", "start")
            }
            return fromOperation(operation)
        }

        fun checkGroup(snapshot: ShoppingTestSnapshot): ShoppingTestCommand {
            val entries = checkNotNull(snapshot.checkSources())
            return create(snapshot, "check_group") {
                addProperty("product_id", entries.first().productId)
                add("expected_sources", JsonObject().apply {
                    entries.forEach { addProperty(it.id, it.revision) }
                })
            }
        }

        fun restore(snapshot: ShoppingTestSnapshot): ShoppingTestCommand {
            check(!snapshot.active)
            return create(snapshot, "restore")
        }

        fun partial(snapshot: ShoppingTestSnapshot): ShoppingTestCommand {
            val (general, store) = checkNotNull(snapshot.partialSources())
            return create(snapshot, "partial_purchase") {
                addProperty("product_id", general.productId)
                add("expected_sources", JsonObject().apply {
                    addProperty(general.id, general.revision)
                    addProperty(store.id, store.revision)
                })
                add("amounts", JsonObject().apply {
                    addProperty(general.id, "1.2")
                    addProperty(store.id, "1")
                })
            }
        }

        fun finish(snapshot: ShoppingTestSnapshot): ShoppingTestCommand {
            check(snapshot.active && snapshot.cart.isNotEmpty())
            return create(snapshot, "finish") {
                add("expected_sources", JsonObject().apply {
                    snapshot.entries.forEach { addProperty(it.id, it.revision) }
                })
                add("expected_purchases", JsonObject().apply {
                    snapshot.cart.forEach { addProperty(it.id, it.revision) }
                })
            }
        }

        fun returnPartial(snapshot: ShoppingTestSnapshot): ShoppingTestCommand {
            val (source, purchase) = checkNotNull(snapshot.returnCandidate())
            return create(snapshot, "return_partial") {
                addProperty("purchase_id", purchase.id)
                addProperty("expected_purchase_revision", purchase.revision)
                addProperty("quantity", "0.4")
                add("expected_sources", JsonObject().apply {
                    snapshot.entries.filter { it.productId == source.productId }
                        .forEach { addProperty(it.id, it.revision) }
                })
            }
        }

        private fun create(snapshot: ShoppingTestSnapshot, action: String, fields: JsonObject.() -> Unit = {}): ShoppingTestCommand {
            val operation = JsonObject().apply {
                addProperty("id", freshId())
                addProperty("trip_id", checkNotNull(snapshot.tripId))
                addProperty("expected_revision", snapshot.revision)
                addProperty("action", action)
                fields()
            }
            return fromOperation(operation)
        }

        private fun fromOperation(operation: JsonObject): ShoppingTestCommand =
            parse(JsonObject().apply { add("operation", operation) }.toString())

        fun parse(body: String): ShoppingTestCommand {
            val operation = StrictJson.parse(body, MAX_BYTES).ocsObject("operation")
            val action = operation.text("action")
            val id = operation.id("id")
            val trip = operation.id("trip_id")
            if (action == "start") {
                return ShoppingTestCommand(body, id, trip, 0, action, operation.id("store_id"))
            }
            if (action !in setOf("restore", "partial_purchase", "finish", "return_partial", "check_group")) StrictJson.bad()
            return ShoppingTestCommand(body, id, trip, operation.revision("expected_revision"), action)
        }
    }
}

internal data class ShoppingTestReceipt(val snapshot: ShoppingTestSnapshot?, val rejection: String?)

internal class NextcloudShoppingTestApi(secret: LoginSecret, wire: Wire, private val mode: ShoppingTestMode = ShoppingTestMode.SHOPPING) {
    private val api = NextcloudOcsApi(secret, "korbiva", wire, sample = mode.sample)

    fun snapshot(): ShoppingTestSnapshot = api.call(SHOPPING_TEST).checkedSample().shoppingSnapshot()

    fun send(command: ShoppingTestCommand): ShoppingTestReceipt {
        check((mode == ShoppingTestMode.START) == (command.action == "start" || command.action == "check_group"))
        val (http, data) = api.exchange(SHOPPING_TEST, command.body, setOf(409))
        if (data.checkedSample().id("id") != command.id) StrictJson.bad()
        return when {
            http == 409 && data.text("status") == "rejected" -> ShoppingTestReceipt(null, data.text("code"))
            http == 200 && data.text("status") == "confirmed" -> {
                val current = data.ocsObject("snapshot").shoppingSnapshot()
                if (command.action == "start") {
                    if (current.tripId == null || !current.active || current.storeId != command.storeId) StrictJson.bad()
                } else if (current.tripId != command.trip || current.revision != command.revision + 1 ||
                    current.active != (command.action != "finish")) StrictJson.bad()
                if (command.action == "check_group") {
                    val sources = StrictJson.parse(command.body, ShoppingTestCommand.MAX_BYTES)
                        .ocsObject("operation").ocsObject("expected_sources").keySet()
                    if (current.entries.any { it.id in sources } ||
                        !current.cart.map(ShoppingTestPurchase::sourceEntryId).containsAll(sources)) StrictJson.bad()
                }
                ShoppingTestReceipt(current, null)
            }
            else -> StrictJson.bad()
        }
    }

    private fun JsonObject.checkedSample() = also { if (text("sample") != mode.sample) StrictJson.bad() }

    private fun JsonObject.shoppingSnapshot(): ShoppingTestSnapshot {
        val store = if (mode == ShoppingTestMode.START) ocsObject("store") else null
        val storeId = store?.id("id")
        val trip = if (store != null && get("trip")?.isJsonNull == true) null else ocsObject("trip")
        val active = when (trip?.text("state")) {
            "active" -> true
            "closed", null -> false
            else -> StrictJson.bad()
        }
        if (storeId != null && trip != null && trip.id("store_id") != storeId) StrictJson.bad()
        val tripId = trip?.id("id")
        val entries = ocsArray("open_entries")
        val cart = ocsArray("cart")
        if (entries.size() > 2 || cart.size() > 257 || (store == null && cart.isEmpty())) StrictJson.bad()
        val open = entries.map {
            if (!it.isJsonObject) StrictJson.bad()
            val entry = it.asJsonObject
            val scope = entry.text("list_scope")
            if (scope !in setOf("general", "store")) StrictJson.bad()
            ShoppingTestEntry(entry.id("entry_id"), entry.id("product_id"), entry.revision("revision"), scope, entry.quantity())
        }
        val purchases = cart.map {
            if (!it.isJsonObject) StrictJson.bad()
            val purchase = it.asJsonObject
            if (purchase.id("trip_id") != tripId || purchase.text("status") != (if (active) "checked" else "archived")) StrictJson.bad()
            ShoppingTestPurchase(
                purchase.id("id"), purchase.revision("revision"), purchase.id("source_entry_id"),
                purchase.label("product_name_fallback"), purchase.quantity(),
                purchase.ocsObject("unit_snapshot").label("symbol")
            )
        }
        if (open.distinctBy { it.id }.size != open.size || purchases.distinctBy { it.id }.size != purchases.size) StrictJson.bad()
        return ShoppingTestSnapshot(tripId, trip?.revision("revision") ?: 0, active, open, purchases, storeId, store?.label("name"))
    }
}

private fun JsonObject.id(key: String) = text(key).also { if (!it.matches(shoppingTestId)) StrictJson.bad() }
private fun JsonObject.revision(key: String) = number(key).also { if (it !in 1 until Long.MAX_VALUE) StrictJson.bad() }
private fun JsonObject.quantity() = text("quantity").also {
    if (!it.matches(shoppingTestQuantity) || it.toBigDecimal().signum() <= 0) StrictJson.bad()
}
private fun JsonObject.label(key: String) = text(key).also { if (it.isBlank() || it.length > 128) StrictJson.bad() }
