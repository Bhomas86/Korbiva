package de.korbiva.nextcloud

/**
 * Finds candidates only; never creates tables or silently picks duplicate titles.
 * A real setup screen must confirm a unique shared dataset (context / owner and IDs).
 */
object KorbivaTableDiscovery {
    val expectedNames: List<String> = listOf(
        "Geschäfte", "Artikel", "Einheiten", "Artikel-Einheiten",
        "Einkaufsposten", "Einkäufe", "Einkaufspositionen",
        "Ereignisse", "Operationen", "Teilnahmen"
    )

    data class Result(
        val unique: Map<String, Int>,
        val missing: List<String>,
        val ambiguous: Map<String, List<Int>>
    ) {
        val completeAndUnambiguous: Boolean get() =
            missing.isEmpty() && ambiguous.isEmpty()
    }

    fun inspect(tables: List<NextcloudTables.Table>): Result {
        val groups = tables.groupBy { it.title.trim() }
        val unique = mutableMapOf<String, Int>()
        val missing = mutableListOf<String>()
        val ambiguous = mutableMapOf<String, List<Int>>()
        for (name in expectedNames) {
            val matches = groups[name].orEmpty()
            when (matches.size) {
                0 -> missing += name
                1 -> unique[name] = matches.single().id
                else -> ambiguous[name] = matches.map { it.id }
            }
        }
        return Result(unique.toMap(), missing, ambiguous.toMap())
    }
}
