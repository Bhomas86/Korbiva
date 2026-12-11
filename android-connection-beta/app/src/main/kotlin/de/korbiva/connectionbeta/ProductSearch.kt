package de.korbiva.connectionbeta

import com.google.gson.JsonObject
import java.text.Normalizer
import java.util.Locale

/** Suggestions only: choosing a spelling never merges or creates a product. */
fun searchProducts(products: List<JsonObject>, input: String): List<JsonObject> =
    searchProductsByName(products, input) { it.text("name") }

internal fun <T> searchProductsByName(products: List<T>, input: String, productName: (T) -> String): List<T> {
    fun normalize(s: String) = Normalizer.normalize(s, Normalizer.Form.NFC).trim().lowercase(Locale.ROOT)
    val query = normalize(input)
    if (query.isEmpty()) return emptyList()
    fun folded(s: String): String = s.replace("ae", "a").replace("oe", "o").replace("ue", "u")
        .replace("ä", "a").replace("ö", "o").replace("ü", "u").replace("ß", "ss")
    val spelling = folded(query)
    fun distance(a: String, b: String): Int {
        if (kotlin.math.abs(a.length - b.length) > 2) return 3
        val d = Array(a.length + 1) { IntArray(b.length + 1) }
        for (i in 0..a.length) d[i][0] = i
        for (j in 0..b.length) d[0][j] = j
        for (i in 1..a.length) for (j in 1..b.length) {
            d[i][j] = minOf(d[i-1][j]+1, d[i][j-1]+1, d[i-1][j-1]+if (a[i-1] == b[j-1]) 0 else 1)
            if (i > 1 && j > 1 && a[i-1] == b[j-2] && a[i-2] == b[j-1]) d[i][j] = minOf(d[i][j], d[i-2][j-2]+1)
        }
        return d[a.length][b.length]
    }
    return products.mapNotNull { p ->
        val name = normalize(productName(p))
        val score = when { name == query -> 0; name.startsWith(query) -> 1; name.contains(query) -> 2;
            folded(name).contains(spelling) -> 3;
            query.length >= 4 && distance(query, name) <= if (query.length >= 8) 2 else 1 -> 3; else -> null }
        score?.let { Triple(p, it, name) }
    }.sortedWith(compareBy<Triple<T, Int, String>> { it.second }.thenBy { it.third }).map { it.first }
}
