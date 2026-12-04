package com.tepmex.inbox.domain

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId
import java.time.ZoneOffset
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class InboxStatsTest {
    private val moscow = ZoneId.of("Europe/Moscow")
    private val today = LocalDate.of(2026, 12, 4)

    @Test
    fun dayWindowIsAboutAMonthEndingToday() {
        val window = InboxStats.screenWindow(StatsGrain.Day, today)
        assertEquals(LocalDate.of(2026, 11, 5), window.start)
        assertEquals(today, window.endInclusive)
        assertEquals(30, InboxStats.screen(emptyList(), StatsGrain.Day, today, moscow).size)
    }

    @Test
    fun monthEndClampsTheDayWindowToTheCurrentMonth() {
        val march = LocalDate.of(2026, 3, 31)
        val window = InboxStats.screenWindow(StatsGrain.Day, march)
        assertEquals(LocalDate.of(2026, 3, 1), window.start)
        assertEquals(march, window.endInclusive)
    }

    @Test
    fun midMonthDayWindowStartsTheDayAfterTheSameDateLastMonth() {
        val march = LocalDate.of(2026, 3, 15)
        val window = InboxStats.screenWindow(StatsGrain.Day, march)
        assertEquals(LocalDate.of(2026, 2, 16), window.start)
    }

    @Test
    fun daysCountEveryCreationTimeInsideTheWindow() {
        val stamps = listOf(
            at("2026-11-04"),
            at("2026-11-05", "00:00"),
            at("2026-11-05", "23:59"),
            at("2026-12-04", "00:30"),
            at("2026-12-05"),
        )
        val series = InboxStats.screen(stamps, StatsGrain.Day, today, moscow)
        assertTrue(series.none { it.start == LocalDate.of(2026, 11, 4) || it.start == LocalDate.of(2026, 12, 5) })
        assertEquals(2, countOn(series, LocalDate.of(2026, 11, 5)))
        assertEquals(1, countOn(series, LocalDate.of(2026, 12, 4)))
        assertEquals(3, series.sumOf { it.count })
        assertTrue(series.zipWithNext().all { (left, right) -> left.start < right.start })
    }

    @Test
    fun localDateFollowsTheDeviceZone() {
        val utcLate = LocalDateTime.of(2026, 12, 4, 21, 30)
            .toInstant(ZoneOffset.UTC)
            .toEpochMilli()
        val series = InboxStats.screen(listOf(utcLate), StatsGrain.Day, LocalDate.of(2026, 12, 5), moscow)
        assertEquals(1, countOn(series, LocalDate.of(2026, 12, 5)))
        assertEquals(0, countOn(series, LocalDate.of(2026, 12, 4)))
    }

    @Test
    fun weeksCoverThreeMonthsFromMonday() {
        val series = InboxStats.screen(emptyList(), StatsGrain.Week, today, moscow)
        assertEquals(LocalDate.of(2026, 9, 5), series.first().start)
        assertEquals(LocalDate.of(2026, 9, 6), series.first().end)
        assertEquals(LocalDate.of(2026, 11, 30), series.last().start)
        assertEquals(today, series.last().end)
        assertEquals(14, series.size)
    }

    @Test
    fun weekCountsStayInsideTheThreeMonthWindow() {
        val stamps = listOf(
            at("2026-09-04", "23:00"),
            at("2026-09-05", "00:30"),
            at("2026-12-01", "09:00"),
            at("2026-12-06", "12:00"),
        )
        val series = InboxStats.screen(stamps, StatsGrain.Week, today, moscow)
        assertEquals(1, series.first().count)
        assertEquals(1, series.last().count)
        assertEquals(2, series.sumOf { it.count })
    }

    @Test
    fun monthsCoverTwelveCalendarMonths() {
        val series = InboxStats.screen(emptyList(), StatsGrain.Month, today, moscow)
        assertEquals(12, series.size)
        assertEquals(LocalDate.of(2026, 1, 1), series.first().start)
        assertEquals(LocalDate.of(2026, 1, 31), series.first().end)
        assertEquals(LocalDate.of(2026, 12, 1), series.last().start)
        assertEquals(today, series.last().end)
        val stamps = listOf(at("2025-12-31"), at("2026-01-01"), at("2026-12-04", "18:00"))
        val counted = InboxStats.screen(stamps, StatsGrain.Month, today, moscow)
        assertEquals(1, counted.first { it.start == LocalDate.of(2026, 1, 1) }.count)
        assertEquals(1, counted.last().count)
        assertEquals(2, counted.sumOf { it.count })
        assertTrue(counted.none { it.start.year == 2025 })
    }

    @Test
    fun emptyHistoryCsvIsHeaderOnly() {
        val csv = InboxStats.csv(emptyList(), today, moscow)
        assertEquals("\uFEFF${InboxStats.CSV_HEADER}\n", csv)
    }

    @Test
    fun csvCoversTheWholeHistoryForEveryGrain() {
        val stamps = listOf(at("2024-06-01", "15:00"), at("2026-12-04", "08:00"))
        val csv = InboxStats.csv(stamps, today, moscow)
        assertTrue(csv.startsWith("\uFEFF${InboxStats.CSV_HEADER}\n"))
        assertTrue(csv.contains("день,2024-06-01,2024-06-01,1\n"))
        assertTrue(csv.contains("день,2024-06-02,2024-06-02,0\n"))
        assertTrue(csv.contains("день,2026-12-04,2026-12-04,1\n"))
        assertTrue(csv.contains("неделя,2024-05-27,2024-06-02,1\n"))
        assertTrue(csv.contains("месяц,2024-06-01,2024-06-30,1\n"))
        assertTrue(csv.contains("месяц,2026-12-01,2026-12-31,1\n"))
        val dayAt = csv.indexOf("день,")
        val weekAt = csv.indexOf("неделя,")
        val monthAt = csv.indexOf("месяц,")
        assertTrue(dayAt in 0 until weekAt && weekAt < monthAt)
        val screenMonths = InboxStats.screen(stamps, StatsGrain.Month, today, moscow)
        assertFalse(screenMonths.any { it.start.year == 2024 })
    }

    @Test
    fun csvExtendsThroughAFutureCapture() {
        val stamps = listOf(at("2026-12-01"), at("2026-12-20"))
        val csv = InboxStats.csv(stamps, today, moscow)
        assertTrue(csv.contains("день,2026-12-04,2026-12-04,0\n"))
        assertTrue(csv.contains("день,2026-12-20,2026-12-20,1\n"))
        val days = InboxStats.screen(stamps, StatsGrain.Day, today, moscow)
        assertTrue(days.none { it.start == LocalDate.of(2026, 12, 20) })
        assertEquals(1, days.sumOf { it.count })
    }

    private fun at(date: String, time: String = "12:00"): Long =
        LocalDateTime.parse("${date}T$time").atZone(moscow).toInstant().toEpochMilli()

    private fun countOn(series: List<StatsBucket>, day: LocalDate): Int =
        series.first { it.start == day }.count
}
