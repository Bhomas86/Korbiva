package de.korbiva.connectionbeta

import java.time.format.DateTimeParseException
import org.junit.Assert.*
import org.junit.Test

class ServerTimeTest {
    @Test fun utcFormsAndPythonMicrosecondsMatch() {
        assertEquals(parseServerInstant("2026-11-17T05:37:40.123456Z"), parseServerInstant("2026-11-17T05:37:40.123456+00:00"))
    }
    @Test fun explicitOffsetsNormalizeAcrossDayBoundary() {
        assertEquals(parseServerInstant("2026-11-16T23:30:00Z"), parseServerInstant("2026-11-17T01:30:00+02:00"))
        assertEquals(parseServerInstant("2026-11-17T05:30:00Z"), parseServerInstant("2026-11-17T01:30:00-04:00"))
    }
    @Test fun secondsAndNanosecondsRemainExact() {
        assertEquals(123456789, parseServerInstant("2026-11-17T05:37:40.123456789+00:00").nano)
        assertEquals(0, parseServerInstant("2026-11-17T05:37:40Z").nano)
    }
    @Test fun malformedOrAmbiguousTimesAreRejected() {
        for (bad in listOf("2026-11-17T05:37:40", "2026-11-17", "2026-11-17T05:37Z", "2026-02-30T05:37:40Z", "2026-11-17T05:37:40+25:00", "2026-11-17T05:37:40.1234567890Z", "2026-11-17T05:37:40Z trailing", " 2026-11-17T05:37:40Z", "")) {
            try { parseServerInstant(bad); fail("Invalid timestamp accepted") } catch (_: DateTimeParseException) { }
        }
    }
}
