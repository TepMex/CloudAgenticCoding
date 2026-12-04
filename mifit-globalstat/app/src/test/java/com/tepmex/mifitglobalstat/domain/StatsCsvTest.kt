package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

class StatsCsvTest {
    @Test
    fun emptyCacheIsHeaderOnly() {
        assertEquals("${StatsCsv.HEADER}\n", StatsCsv.render(emptyList()))
    }

    @Test
    fun allMetricsSpanGapYearsWithPlainNumbersAndPercents() {
        val samples = listOf(
            DailySample(LocalDate.of(2022, 1, 10), steps = 100.0, calories = 20.0),
            DailySample(LocalDate.of(2022, 1, 11), steps = 50.0),
            DailySample(LocalDate.of(2022, 3, 1), steps = 40.0),
            DailySample(
                LocalDate.of(2023, 1, 5),
                steps = 300.0,
                calories = 10.0,
                sleepMinutes = 420,
                sleepScore = 80,
            ),
            DailySample(LocalDate.of(2023, 1, 6), sleepMinutes = 480, sleepScore = 90),
            DailySample(LocalDate.of(2024, 1, 8), steps = 0.0),
            DailySample(LocalDate.of(2024, 6, 1), sleepMinutes = 360, sleepScore = 70),
            DailySample(LocalDate.of(2024, 6, 2), sleepMinutes = 400),
            DailySample(LocalDate.of(2026, 1, 2), steps = 10.0),
        )
        val rows = StatsCsv.render(samples).trimEnd('\n').lines()
        assertEquals(StatsCsv.HEADER, rows.first())
        assertEquals(1 + 5 * 12, rows.size)

        assertEquals(listOf("150", "", "20", "", "", "", "", ""), cells(rows, 2022, 1))
        assertEquals(List(8) { "" }, cells(rows, 2022, 2))
        assertEquals(listOf("40", "", "", "", "", "", "", ""), cells(rows, 2022, 3))
        assertEquals(listOf("300", "100", "10", "-50", "7.5", "", "85", ""), cells(rows, 2023, 1))
        assertEquals(listOf("0", "-100", "", "", "", "", "", ""), cells(rows, 2024, 1))
        val june = cells(rows, 2024, 6)
        val juneHours = (360 + 400) / 2.0 / 60.0
        assertEquals("", june[0])
        assertEquals("", june[1])
        assertEquals("6.333333333333333", june[4])
        assertEquals("6.3", MonthlyStats.formatValue(StatMetric.SleepDuration, juneHours))
        assertEquals("", june[5])
        assertEquals("70", june[6])
        assertEquals("", june[7])
        assertEquals(List(8) { "" }, cells(rows, 2025, 6))
        assertEquals(listOf("10", "", "", "", "", "", "", ""), cells(rows, 2026, 1))

        val csv = rows.joinToString("\n")
        assertFalse(csv.contains("k"))
        assertFalse(csv.contains("%"))
        assertFalse(csv.contains("—"))
        assertFalse(csv.contains(", "))
    }

    @Test
    fun zeroAndWholeNumbersStayPlain() {
        assertEquals("0", StatsCsv.formatNumber(0.0))
        assertEquals("150", StatsCsv.formatNumber(150.0))
        assertEquals("7.5", StatsCsv.formatNumber(7.5))
        assertEquals("284321", StatsCsv.formatNumber(284_321.0))
        assertEquals("-12.5", StatsCsv.formatNumber(-12.5))
    }

    private fun cells(rows: List<String>, year: Int, month: Int): List<String> {
        val row = rows.single { it.startsWith("$year,$month,") }
        val fields = row.split(",")
        assertEquals(10, fields.size)
        assertEquals(year.toString(), fields[0])
        assertEquals(month.toString(), fields[1])
        return fields.drop(2)
    }
}
