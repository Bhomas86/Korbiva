package de.korbiva.connectionbeta

import org.junit.Assert.*
import org.junit.Test

class ProductSearchTest {
    @Test fun germanSpellingsSuggestWithoutChangingIdentityAndExactNameRanksFirst() {
        val rows = listOf("Äpfel", "Apfel", "Öl", "Müsli", "Straße").map { obj("unused", "id" to it, "name" to it) }
        val before = rows.map { it.toString() }
        for (query in listOf("apfel", "aepfel", "äpfel"))
            assertTrue(searchProducts(rows,query).any { it.text("name") == "Äpfel" })
        assertEquals("Apfel",searchProducts(rows,"Apfel").first().text("name"))
        for ((query,target) in listOf("oel" to "Öl", "muesli" to "Müsli", "strasse" to "Straße"))
            assertTrue(searchProducts(rows,query).any { it.text("name") == target })
        assertEquals(before,rows.map { it.toString() })
    }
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
