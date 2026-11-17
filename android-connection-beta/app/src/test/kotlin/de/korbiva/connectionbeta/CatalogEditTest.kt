package de.korbiva.connectionbeta

import org.junit.Test
import org.junit.Assert.*

class CatalogEditTest {
    private val id = "1".repeat(32)
    private fun edit() = CatalogEdit("artificial", "product", id,
        """{"id":"$id","name":"Original","revision":1,"unit_ids":["u"],"default_unit_id":"u"}""",
        """{"name":"First"}""", """{"name":"First"}""", 2, "wire")
    @Test fun lastWishUsesOwnReceiptRevisionAndNeverChangesSentFields() {
        val old = edit()
        val next = old.copy(wish = mergeCatalogWish(old.wish, obj("product.rename", "name" to "Last")))
        val row = StrictJson.parse(old.base).apply { addProperty("revision", 2) }
        assertEquals("Last", nextCatalogOperation(next, row)!!.text("name"))
        assertEquals(2L, nextCatalogOperation(next, row)!!.number("expected_revision"))
        assertEquals("First", StrictJson.parse(next.sent).text("name"))
    }
    @Test fun alreadyAppliedWishDoesNotOverwriteLaterForeignChange() {
        assertNull(nextCatalogOperation(edit(), StrictJson.parse(edit().base).apply { addProperty("revision", 8) }))
    }
    @Test fun unsentWishCannotSilentlyRebaseOntoForeignChange() {
        val e = edit().copy(wish = """{"name":"Last"}""")
        assertThrows(TestFailure::class.java) { nextCatalogOperation(e, StrictJson.parse(e.base).apply { addProperty("revision", 8) }) }
    }
    @Test fun nameAndUnitWishesAreBothRetainedAcrossFollowups() {
        val e = edit().copy(wish = """{"name":"Last","unit_ids":["u","v"],"default_unit_id":"v"}""")
        val row = StrictJson.parse(e.base).apply { addProperty("revision", 2) }
        val rename = nextCatalogOperation(e, row)!!
        assertEquals("product.rename", rename.text("type"))
        val settled = e.copy(wish = remainingCatalogWish(e).toString(), sent = catalogFields(rename).toString(), revision = 3)
        row.addProperty("revision", 3)
        val units = nextCatalogOperation(settled, row)!!
        assertEquals("product.units.set", units.text("type")); assertEquals("v", units.text("default_unit_id"))
        assertEquals(2, units.getAsJsonArray("unit_ids").size())
    }
    @Test fun pendingStartIsSpecificToItsStoreAndCriticalTripCommandsStillWait() {
        assertEquals(setOf("a"), pendingStartStores(listOf(obj("store.rename", "id" to "b"), obj("trip.start", "store_id" to "a"))))
        for (type in listOf("store.create", "product.rename", "product.units.set", "entry.quantity.set", "trip.start",
            "trip.check_group", "trip.undo_group", "trip.buy_partial", "trip.return_partial")) assertTrue(allowedWithPending(obj(type)))
        for (type in listOf("trip.finish", "trip.restore", "trip.end_empty")) assertFalse(allowedWithPending(obj(type)))
    }
    @Test fun oversizedWishIsRejectedBeforePersistence() {
        assertThrows(TestFailure::class.java) { mergeCatalogWish(edit().wish, obj("product.rename", "name" to "x".repeat(17000))) }
    }
}
