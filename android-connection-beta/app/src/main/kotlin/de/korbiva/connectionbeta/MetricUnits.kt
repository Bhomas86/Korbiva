package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.math.BigDecimal
import java.util.UUID

/** Opt-in catalogue additions. Never rename/rebind existing custom units. */
object MetricUnits {
    data class Preset(val name: String, val symbol: String, val family: String, val factor: String) {
        val id: String get() = UUID.nameUUIDFromBytes("korbiva-metric-v1:$symbol".toByteArray(Charsets.UTF_8)).toString().replace("-", "")
    }
    val presets = listOf(
        Preset("Milliliter", "ml", "metric-volume-litre-v1", "0.001"),
        Preset("Liter", "l", "metric-volume-litre-v1", "1"),
        Preset("Gramm", "g", "metric-mass-kilogram-v1", "0.001"),
        Preset("Kilogramm", "kg", "metric-mass-kilogram-v1", "1")
    )
    fun setup(rows: List<JsonObject>): List<JsonObject> = presets.mapNotNull { p ->
        val existing = rows.firstOrNull { it.text("id") == p.id }
        if (existing != null) {
            if (existing.text("compatibility_key") != p.family || existing.text("base_factor").toBigDecimal().compareTo(p.factor.toBigDecimal()) != 0 || existing.text("symbol") != p.symbol)
                throw TestFailure("Die metrische Vorbelegung wurde verändert. Bitte die Einheiten prüfen.")
            null
        } else {
            var label = p.name
            var suffix = 1
            while (rows.any { it.text("name").equals(label, true) }) {
                label = "${p.name} (metrisch${if (suffix == 1) "" else " $suffix"})"; suffix++
            }
            obj("unit.create", "id" to p.id, "name" to label, "symbol" to p.symbol,
                "compatibility_key" to p.family, "base_factor" to p.factor)
        }
    }
    fun compatible(default: String, rows: List<JsonObject>): List<String> {
        val unit = rows.firstOrNull { it.text("id") == default } ?: return listOf(default)
        val preset = presets.firstOrNull { it.id == default } ?: return listOf(default)
        return rows.filter { row -> presets.any { it.id == row.text("id") && it.family == preset.family } &&
            row.text("compatibility_key") == unit.text("compatibility_key") }.map { it.text("id") }.sorted()
    }
    fun display(totalBase: BigDecimal, units: List<JsonObject>, available: List<JsonObject> = units): JsonObject? {
        val family = units.firstOrNull()?.text("compatibility_key") ?: return null
        if (units.any { u -> presets.none { it.id == u.text("id") && it.family == family &&
                it.symbol == u.text("symbol") && it.factor.toBigDecimal().compareTo(u.text("base_factor").toBigDecimal()) == 0 } }) return null
        // Exact display only; no rounding or mutation of source amounts.
        return available.firstOrNull { candidate -> presets.any { p -> p.id == candidate.text("id") && p.family == family && p.symbol == candidate.text("symbol") &&
            p.factor.toBigDecimal().compareTo(candidate.text("base_factor").toBigDecimal()) == 0 } &&
            candidate.text("compatibility_key") == family && candidate.text("base_factor").toBigDecimal().compareTo(if (totalBase >= BigDecimal.ONE) BigDecimal.ONE else BigDecimal("0.001")) == 0 }
    }
}
