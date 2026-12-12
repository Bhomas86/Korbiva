package de.korbiva.connectionbeta

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import java.math.BigDecimal

internal fun nativeShoppingBaseUnit(symbol: String?): String? = when (symbol) {
    "kg" -> "g"
    "l" -> "ml"
    else -> symbol
}

internal fun nativeShoppingUnitScale(symbol: String?): Int = if (symbol == "kg" || symbol == "l") 3 else 0

internal data class NativePartialSource(val entry: NativeListItem, val unit: String?)

internal fun nativeAllocatePartial(sources: List<NativePartialSource>, amount: String): Map<String, String> {
    val first = sources.first()
    var remaining = amount.toBigDecimal().movePointRight(nativeShoppingUnitScale(first.unit))
    val allocation = linkedMapOf<String, String>()
    for (source in sources) {
        if (remaining.signum() == 0) break
        val scale = nativeShoppingUnitScale(source.unit)
        val available = source.entry.quantity!!.toBigDecimal().movePointRight(scale)
        val bought = remaining.min(available)
        val originalAmount = bought.movePointLeft(scale).stripTrailingZeros()
        if (originalAmount.scale() > 6) throw TestFailure("Die Menge lässt sich in den ursprünglichen Einheiten nicht exakt aufteilen.")
        allocation[source.entry.id] = originalAmount.toPlainString()
        remaining -= bought
    }
    if (remaining.signum() > 0) throw TestFailure("Die Teilmenge überschreitet die offene Menge.")
    return allocation
}

@Composable
internal fun NativePartialPurchaseDialog(
    entries: List<NativeListItem>, units: List<NativeCatalogItem>, store: String?,
    enabled: Boolean, changed: Boolean, dismiss: () -> Unit, confirm: (Map<String, String?>) -> Unit,
) {
    val sources = entries.sortedBy { it.storeId == null }.map { entry ->
        NativePartialSource(entry, units.firstOrNull { it.id == entry.unitId }?.symbol)
    }
    val canAllocate = sources.all { it.entry.quantity != null } && sources.map { nativeShoppingBaseUnit(it.unit) }.distinct().size == 1
    var manual by remember { mutableStateOf(!canAllocate) }
    var total by remember { mutableStateOf("") }
    var error by remember { mutableStateOf<String?>(null) }
    val amounts = remember { mutableStateMapOf<String, String>() }
    val whole = remember { mutableStateMapOf<String, Boolean>() }
    val save = {
        try {
            val bought: Map<String, String?> = if (manual) buildMap {
                for ((entry, _) in sources) {
                    if (entry.quantity == null) {
                        if (whole[entry.id] == true) put(entry.id, null)
                    } else {
                        val amount = quantityInput(amounts[entry.id].orEmpty()) ?: continue
                        if (amount.toBigDecimal() > entry.quantity.toBigDecimal()) throw TestFailure("Die Teilmenge überschreitet die offene Menge.")
                        put(entry.id, amount)
                    }
                }
                if (isEmpty()) throw TestFailure("Bitte mindestens einen Anteil auswählen.")
            } else {
                nativeAllocatePartial(sources, quantityInput(total) ?: throw TestFailure("Bitte eine Menge eingeben."))
            }
            confirm(bought)
        } catch (e: TestFailure) {
            error = e.safeMessage
        }
    }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text("Teilmenge gekauft") },
        text = {
            Column(Modifier.heightIn(max = 400.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(entries.first().name, style = MaterialTheme.typography.titleMedium)
                if (sources.size > 1 && canAllocate) Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(manual, { manual = it; error = null })
                    Text("Mengen je Listenposten eingeben")
                }
                if (manual) {
                    sources.forEach { (entry, unit) ->
                        val origin = if (entry.storeId == null) "Allgemeine Liste" else store.orEmpty()
                        val amount = nativeShoppingAmount(listOf(entry.quantity to unit))
                        Text(listOf(origin, amount).filter(String::isNotEmpty).joinToString(" · "))
                        if (entry.quantity == null) Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(whole[entry.id] == true, { whole[entry.id] = it; error = null })
                            Text("Posten ohne Mengenangabe vollständig kaufen")
                        } else NativePartialQuantityField(amounts[entry.id].orEmpty(), unit) { amounts[entry.id] = it; error = null }
                    }
                } else {
                    NativePartialQuantityField(total, sources.first().unit) { total = it; error = null }
                    Text("Offen ${nativeShoppingAmount(sources.map { it.entry.quantity to it.unit })}")
                    if (sources.any { it.entry.storeId != null } && sources.any { it.entry.storeId == null }) {
                        Text("Zuerst wird die Menge aus der Geschäftsliste angerechnet.")
                    }
                }
                if (changed) Text("Die offene Menge wurde inzwischen geändert. Bitte öffne den Teilkauf erneut.", color = MaterialTheme.colorScheme.error)
                else error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
            }
        },
        confirmButton = { TextButton(save, enabled = enabled && !changed) { Text("Teilkauf bestätigen") } },
        dismissButton = { TextButton(dismiss) { Text("Abbrechen") } },
    )
}

@Composable
private fun NativePartialQuantityField(value: String, unit: String?, update: (String) -> Unit) {
    OutlinedTextField(value, update, modifier = Modifier.fillMaxWidth(),
        label = { Text(unit?.let { "Gekaufte Menge ($it)" } ?: "Gekaufte Menge") },
        singleLine = true, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal))
}
