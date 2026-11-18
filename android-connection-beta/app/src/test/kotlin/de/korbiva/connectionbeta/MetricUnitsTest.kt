package de.korbiva.connectionbeta

import com.google.gson.JsonArray
import org.junit.Assert.*
import org.junit.Test

class MetricUnitsTest {
    private fun units() = MetricUnits.setup(emptyList()).map { it.deepCopy().apply { remove("type"); addProperty("revision",1) } }
    @Test fun setupIsExplicitIdempotentAndPreservesCustomUnits() {
        val custom = obj("unit.create", "id" to "a".repeat(32), "name" to "Liter", "symbol" to "l", "compatibility_key" to "custom", "base_factor" to "17")
        val before = custom.deepCopy()
        val additions = MetricUnits.setup(listOf(custom))
        assertEquals(4, additions.size)
        assertEquals("Liter (metrisch)", additions.single { it.text("symbol") == "l" }.text("name"))
        assertEquals(before, custom)
        assertTrue(MetricUnits.setup(units()).isEmpty())
        assertEquals(listOf(custom.text("id")), MetricUnits.compatible(custom.text("id"), units()+custom))
    }
    @Test fun exactMixedAmountsChooseReadableUnitWithoutCrossingFamiliesOrInventingAmounts() {
        val fixture = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        val original = Contract.snapshot(fixture.getAsJsonObject("initial").toString())
        val rows = units()
        val data = original.json.deepCopy().apply { getAsJsonObject("data").add("units", JsonArray().apply { rows.forEach { add(it) } }) }
        val commands = ShoppingCommands(original.copy(json=data))
        fun entries(a: String?, symbolA: String, b: String?, symbolB: String) = listOf(a to symbolA,b to symbolB).map { (q,s) ->
            com.google.gson.JsonObject().apply { addProperty("quantity",q); addProperty("unit_id", rows.single { it.text("symbol")==s }.text("id")) }
        }
        assertEquals("1.5 l", commands.quantity(entries("500","ml","1","l")))
        assertEquals("750 g", commands.quantity(entries("250","g","0.5","kg")))
        assertEquals("1.5 l", commands.quantity(entries("1500","ml","1","l").take(1)))
        assertEquals("500 ml + 1 kg",commands.quantity(entries("500","ml","1","kg")))
        assertTrue(commands.quantity(entries(null,"ml","1","l")).contains("Menge offen"))
        val ml = rows.single { it.text("symbol")=="ml" }
        assertEquals(2,MetricUnits.compatible(ml.text("id"),rows).size)
        assertEquals("0.001",ml.text("base_factor"))
    }
}
