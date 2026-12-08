package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.time.Instant

internal data class NativeOpenItem(val name: String, val quantity: String?, val unit: String, val store: String?)
internal data class NativeClosedTrip(val store: String, val finishedAt: Instant)
internal data class NativeOverview(
    val version: Long,
    val storesCount: Long,
    val openCount: Long,
    val closedCount: Long,
    val openItems: List<NativeOpenItem>,
    val recentTrips: List<NativeClosedTrip>
)

internal class NextcloudNativeApi(secret: LoginSecret, wire: Wire) {
    private val api = NextcloudOcsApi(secret, "korbiva", wire)

    fun overview(): NativeOverview {
        val data = api.call("overview")
        val version = StrictJson.integer(data, "version")
        val storesCount = StrictJson.integer(data, "stores_count")
        val openCount = StrictJson.integer(data, "open_count")
        val closedCount = StrictJson.integer(data, "closed_count")
        val items = data.ocsArray("open_items")
        val trips = data.ocsArray("recent_trips")
        if (items.size().toLong() != minOf(openCount, 50L) || trips.size().toLong() != minOf(closedCount, 5L)) {
            StrictJson.bad()
        }
        val openItems = items.map { value ->
            if (!value.isJsonObject) StrictJson.bad()
            val item = value.asJsonObject
            val quantity = item.optionalText("quantity")
            if (quantity != null && (!quantity.matches(QUANTITY) || quantity.none { it in '1'..'9' })) StrictJson.bad()
            NativeOpenItem(item.label("name"), quantity, item.label("unit"), item.optionalText("store"))
        }
        val recent = trips.map { value ->
            if (!value.isJsonObject) StrictJson.bad()
            val trip = value.asJsonObject
            val finishedAt = try {
                parseServerInstant(StrictJson.text(trip, "finished_at"))
            } catch (_: java.time.DateTimeException) {
                StrictJson.bad()
            }
            NativeClosedTrip(trip.label("store"), finishedAt)
        }
        return NativeOverview(version, storesCount, openCount, closedCount, openItems, recent)
    }

    private fun JsonObject.label(key: String): String = StrictJson.text(this, key).also {
        if (it.isBlank() || it.length > 240 || it.any(Char::isISOControl)) StrictJson.bad()
    }

    private fun JsonObject.optionalText(key: String): String? =
        if (get(key)?.isJsonNull == true) null else label(key)

    private companion object {
        val QUANTITY = Regex("(?:0|[1-9][0-9]{0,11})(?:\\.[0-9]{1,9})?")
    }
}
