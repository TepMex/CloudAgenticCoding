package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SampleMergeTest {
    private val jan = LocalDate.of(2024, 1, 1)..LocalDate.of(2024, 1, 31)

    @Test
    fun stepsReplaceInsideTheWindowAndLeaveCaloriesAlone() {
        val existing = listOf(
            DailySample(LocalDate.of(2024, 1, 2), steps = 10.0, calories = 400.0, sleepScore = 80),
            DailySample(LocalDate.of(2024, 1, 4), steps = 7.0),
            DailySample(LocalDate.of(2023, 12, 31), steps = 9.0, calories = 100.0),
        )
        val merged = SampleMerge.apply(
            existing = existing,
            range = jan,
            steps = mapOf(LocalDate.of(2024, 1, 3) to 20.0),
        )
        val kept = merged.first { it.date == LocalDate.of(2023, 12, 31) }
        assertEquals(9.0, kept.steps!!, 0.001)
        assertEquals(100.0, kept.calories!!, 0.001)
        assertNull(merged.find { it.date == LocalDate.of(2024, 1, 4) })
        val cleared = merged.first { it.date == LocalDate.of(2024, 1, 2) }
        assertNull(cleared.steps)
        assertEquals(400.0, cleared.calories!!, 0.001)
        assertEquals(80, cleared.sleepScore)
        val added = merged.first { it.date == LocalDate.of(2024, 1, 3) }
        assertEquals(20.0, added.steps!!, 0.001)
        assertNull(added.calories)
    }

    @Test
    fun sleepUpdateReplacesBothSleepFieldsTogether() {
        val existing = listOf(
            DailySample(LocalDate.of(2024, 1, 2), steps = 10.0, sleepMinutes = 400, sleepScore = 70),
        )
        val merged = SampleMerge.apply(
            existing = existing,
            range = jan,
            sleep = mapOf(LocalDate.of(2024, 1, 2) to SleepNight(minutes = 420, score = null)),
        )
        val day = merged.single()
        assertEquals(10.0, day.steps!!, 0.001)
        assertEquals(420, day.sleepMinutes)
        assertNull(day.sleepScore)
    }
}

class DailySampleCodecTest {
    @Test
    fun roundTripOmitsNullsAndSortsByDate() {
        val samples = listOf(
            DailySample(LocalDate.of(2024, 5, 2), calories = 12.0),
            DailySample(LocalDate.of(2024, 5, 1), steps = 100.0, sleepMinutes = 400, sleepScore = 88),
        )
        val decoded = DailySampleCodec.decode(DailySampleCodec.encode(samples))
        assertEquals(samples.sortedBy { it.date }, decoded)
    }
}

class SyncWindowTest {
    @Test
    fun historyStartsOnJanuaryTwelveYearsEarlier() {
        assertEquals(LocalDate.of(2014, 1, 1), SyncWindow.start(LocalDate.of(2026, 12, 4)))
    }

    @Test
    fun chunksCoverTheRangeInThirtyDayPieces() {
        val chunks = SyncWindow.chunks(LocalDate.of(2024, 1, 1), LocalDate.of(2024, 2, 5))
        assertEquals(LocalDate.of(2024, 1, 1) to LocalDate.of(2024, 1, 30), chunks[0])
        assertEquals(LocalDate.of(2024, 1, 31) to LocalDate.of(2024, 2, 5), chunks[1])
        assertEquals(2, chunks.size)
        assertEquals(emptyList<Pair<LocalDate, LocalDate>>(), SyncWindow.chunks(
            LocalDate.of(2024, 2, 2),
            LocalDate.of(2024, 2, 1),
        ))
    }
}
