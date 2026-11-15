package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test

class ProductSearchTest {
    private val products = listOf("Milch", "Vollmilch", "Hafermilch", "Honig").map { name -> obj("unused", "id" to name, "name" to name).apply { remove("type") } }
    @Test fun partialMatchesIncludeWordInteriorAndStaySeparate() {
        assertEquals(setOf("Milch", "Vollmilch", "Hafermilch"), searchProducts(products, "mi").map { it.text("name") }.toSet())
        assertEquals("Milch", searchProducts(products, "  MILCH  ").first().text("name"))
    }
    @Test fun typingErrorsAndTransposedLettersSuggestWithoutModifyingCatalog() {
        assertEquals("Milch", searchProducts(products, "nilch").single().text("name"))
        assertEquals("Milch", searchProducts(products, "milhc").single().text("name"))
        assertTrue(searchProducts(products, "xi").isEmpty())
        assertEquals(4, products.size)
    }
}
