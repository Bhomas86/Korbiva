package de.korbiva.connectionbeta

import java.time.Instant
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException

/** Server timestamps always carry seconds and an explicit UTC offset.
 * Use the offset parser: older Android Instant.parse accepts Z but rejects +00:00.
 */
private val serverTimestamp = Regex("[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\\.[0-9]{1,9})?(?:Z|[+-][0-9]{2}:[0-9]{2})")

fun parseServerInstant(value: String): Instant {
    if (!serverTimestamp.matches(value)) throw DateTimeParseException("Ungültiger Serverzeitstempel", "", 0)
    return OffsetDateTime.parse(value, DateTimeFormatter.ISO_OFFSET_DATE_TIME).toInstant()
}
