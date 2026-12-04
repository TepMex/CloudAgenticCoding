package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MonthlyStatsTest {
    @Test
    fun yearsAscendWithTwelveMonthsAndYearOverYearPercents() {
        val samples = listOf(
            day(2022, 1, 10, steps = 100.0),
            day(2022, 1, 11, steps = 50.0),
            day(2022, 3, 1, steps = 40.0),
            day(2023, 1, 5, steps = 300.0),
            day(2023, 3, 2, steps = 20.0),
            day(2024, 1, 8, steps = 0.0),
        )
        val bands = MonthlyStats.bands(samples, StatMetric.Steps)
        assertEquals(listOf(2022, 2023, 2024), bands.map { it.year })
        bands.forEach { assertEquals(12, it.months.size) }
        assertEquals((1..12).toList(), bands.first().months.map { it.month })

        val y2022 = bands[0]
        assertEquals(150.0, y2022.months[0].value!!, 0.001)
        assertNull(y2022.months[0].yoyPercent)
        assertNull(y2022.months[1].value)
        assertEquals(40.0, y2022.months[2].value!!, 0.001)

        val y2023 = bands[1]
        assertEquals(300.0, y2023.months[0].value!!, 0.001)
        assertEquals(100, y2023.months[0].yoyPercent)
        assertEquals(20.0, y2023.months[2].value!!, 0.001)
        assertEquals(-50, y2023.months[2].yoyPercent)
        assertNull(y2023.months[1].value)
        assertNull(y2023.months[1].yoyPercent)

        val y2024 = bands[2]
        assertEquals(0.0, y2024.months[0].value!!, 0.001)
        assertEquals(-100, y2024.months[0].yoyPercent)
        y2024.months.drop(1).forEach { cell ->
            assertNull(cell.value)
            assertNull(cell.yoyPercent)
        }
    }

    @Test
    fun gapYearIsKeptSoLaterMonthsStillHaveARow() {
        val samples = listOf(
            day(2020, 6, 1, calories = 10.0),
            day(2022, 6, 1, calories = 15.0),
        )
        val bands = MonthlyStats.bands(samples, StatMetric.Calories)
        assertEquals(listOf(2020, 2021, 2022), bands.map { it.year })
        assertNull(bands[1].months[5].value)
        assertNull(bands[2].months[5].yoyPercent)
        assertEquals(50, MonthlyStats.yoyPercent(15.0, 10.0))
    }

    @Test
    fun sleepUsesMeanHoursAndMeanScoreAndSkipsZeros() {
        val samples = listOf(
            DailySample(LocalDate.of(2024, 2, 1), sleepMinutes = 420, sleepScore = 80),
            DailySample(LocalDate.of(2024, 2, 2), sleepMinutes = 480, sleepScore = 90),
            DailySample(LocalDate.of(2024, 2, 3), sleepMinutes = 0, sleepScore = 0),
            DailySample(LocalDate.of(2023, 2, 1), sleepMinutes = 360, sleepScore = 70),
        )
        val hours = MonthlyStats.bands(samples, StatMetric.SleepDuration).last().months[1]
        assertEquals(7.5, hours.value!!, 0.001)
        assertEquals(25, hours.yoyPercent)
        val score = MonthlyStats.bands(samples, StatMetric.SleepScore).last().months[1]
        assertEquals(85.0, score.value!!, 0.001)
        assertEquals(21, score.yoyPercent)
    }

    @Test
    fun zeroPreviousMonthHasNoPercent() {
        assertNull(MonthlyStats.yoyPercent(10.0, 0.0))
        assertNull(MonthlyStats.yoyPercent(null, 10.0))
        assertEquals(0, MonthlyStats.yoyPercent(10.0, 10.0))
        assertEquals(-20, MonthlyStats.yoyPercent(80.0, 100.0))
    }

    @Test
    fun formattingFitsAMonthCell() {
        assertEquals("—", MonthlyStats.formatValue(StatMetric.Steps, null))
        assertEquals("8432", MonthlyStats.formatCompact(8432.0))
        assertEquals("10k", MonthlyStats.formatCompact(10_000.0))
        assertEquals("12.4k", MonthlyStats.formatCompact(12_400.0))
        assertEquals("99.5k", MonthlyStats.formatCompact(99_500.0))
        assertEquals("100k", MonthlyStats.formatCompact(99_950.0))
        assertEquals("284k", MonthlyStats.formatCompact(284_321.0))
        assertEquals("-12.4k", MonthlyStats.formatCompact(-12_400.0))
        assertEquals("7.5", MonthlyStats.formatValue(StatMetric.SleepDuration, 7.5))
        assertEquals("7.0", MonthlyStats.formatValue(StatMetric.SleepDuration, 7.0))
        assertEquals("88", MonthlyStats.formatValue(StatMetric.SleepScore, 87.6))
        assertEquals("+12%", MonthlyStats.formatPercent(12))
        assertEquals("-3%", MonthlyStats.formatPercent(-3))
        assertEquals("0%", MonthlyStats.formatPercent(0))
        assertEquals("—", MonthlyStats.formatPercent(null))
    }

    @Test
    fun emptySamplesProduceNoBands() {
        assertEquals(emptyList<YearBand>(), MonthlyStats.bands(emptyList(), StatMetric.Steps))
    }

    private fun day(year: Int, month: Int, dom: Int, steps: Double? = null, calories: Double? = null) =
        DailySample(LocalDate.of(year, month, dom), steps = steps, calories = calories)
}
