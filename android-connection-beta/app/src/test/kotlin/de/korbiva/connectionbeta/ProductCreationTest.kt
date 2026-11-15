package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test

class ProductCreationTest {
    private fun commands(): ShoppingCommands {
        val raw = javaClass.classLoader!!.getResourceAsStream("native-worker-scenarios.json")!!.bufferedReader().use { StrictJson.parse(it.readText()) }
        return ShoppingCommands(Contract.snapshot(raw.getAsJsonObject("initial").toString()))
    }
    @Test fun newProductAndListEntryShareExactIdentityUnitAndQuantity() {
        val c = commands(); val unit = c.rows("units").first().text("id")
        val product = obj("product.create", "id" to freshId(), "name" to "Haferdrink", "unit_ids" to listOf(unit), "default_unit_id" to unit)
        val store = c.rows("stores").first().text("id")
        val batch = productAndListEntry(product, store, quantityInput("2,5"), freshId(), c)
        assertEquals(2, batch.size); assertEquals("Haferdrink", batch[0].text("name"))
        assertEquals(product.text("id"), batch[1].text("product_id"))
        assertEquals("2.5", batch[1].text("quantity")); assertEquals(unit, batch[1].text("unit_id"))
        assertEquals(store, batch[1].text("store_id"))
    }
    @Test fun optionalQuantityStaysUnspecifiedAndGeneralListStaysGeneral() {
        val c = commands(); val unit = c.rows("units").first().text("id")
        val p = obj("product.create", "id" to freshId(), "name" to "Brot", "default_unit_id" to unit)
        val entry = productAndListEntry(p, null, null, freshId(), c)[1]
        assertTrue(entry.get("quantity").isJsonNull); assertTrue(entry.get("store_id").isJsonNull)
        assertEquals("general", entry.text("list_scope"))
    }
    @Test fun rejectedDependentEntryRetainsProductNameFromDurableConflict() {
        val create = obj("product.create", "id" to "a".repeat(32), "name" to "Haferdrink")
        val add = obj("entry.add", "product_id" to "a".repeat(32))
        val first = SyncConflict("1", "n", "NAME_EXISTS", obj("unused", "operation" to create).toString())
        val second = SyncConflict("2", "n", "ENTITY_NOT_FOUND", obj("unused", "operation" to add).toString())
        assertEquals("„Haferdrink“: ", productConflictLabel(second, listOf(first, second)))
    }
}
