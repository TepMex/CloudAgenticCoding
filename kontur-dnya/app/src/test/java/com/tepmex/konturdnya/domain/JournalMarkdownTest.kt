package com.tepmex.konturdnya.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.ZoneId

class JournalMarkdownTest {
    private val zone = ZoneId.of("Europe/Moscow")
    private val values = listOf(
        ValueRef(1, "Здоровье"),
        ValueRef(2, "Семья"),
        ValueRef(3, "A | B"),
    )

    @Test
    fun dayTableKeepsValueOrderAndEscapesPipes() {
        val wake = LocalDateTime.of(2026, 12, 17, 7, 7).atZone(zone).toEpochSecond()
        val slots = mapOf(
            0 to SlotContent("Завтрак", setOf(2, 1)),
            1 to SlotContent("A | B\nещё", setOf(3)),
        )
        val md = JournalMarkdown.renderDay(
            date = LocalDate.of(2026, 12, 17),
            wakeEpochSec = wake,
            zone = zone,
            slots = slots,
            valuesInOrder = values,
        )
        val title = DayGrid.formatDayTitle(LocalDate.of(2026, 12, 17))
        assertTrue(md.startsWith("# $title\nПробуждение: 07:07\n"))
        assertTrue(md.contains("| 07:07 | Завтрак | Здоровье, Семья |"))
        assertTrue(md.contains("| 07:22 | A \\| B ещё | A \\| B |"))
        val bodyRows = md.lines().count { it.startsWith("| ") && !it.contains("---") && !it.startsWith("| Время") }
        assertEquals(64, bodyRows)

        val rows = JournalTable.rows(wake, zone, slots, values)
        assertEquals("Здоровье · Семья", rows[0].valueLabel)
        assertEquals("07:22", rows[1].timeLabel)
        assertEquals("", rows[2].activity)
    }

    @Test
    fun allJournalsAreOldestFirst() {
        val olderWake = LocalDateTime.of(2026, 12, 16, 6, 0).atZone(zone).toEpochSecond()
        val newerWake = LocalDateTime.of(2026, 12, 17, 7, 7).atZone(zone).toEpochSecond()
        val md = JournalMarkdown.renderAll(
            days = listOf(
                DayDocument(LocalDate.of(2026, 12, 17), newerWake, emptyMap()),
                DayDocument(LocalDate.of(2026, 12, 16), olderWake, mapOf(0 to SlotContent("Сон"))),
            ),
            valuesInOrder = values,
            zone = zone,
        )
        val older = DayGrid.formatDayTitle(LocalDate.of(2026, 12, 16))
        val newer = DayGrid.formatDayTitle(LocalDate.of(2026, 12, 17))
        assertTrue(md.startsWith("# Контур дня\n"))
        assertTrue(md.indexOf("## $older") < md.indexOf("## $newer"))
        assertTrue(md.contains("| 06:00 | Сон |  |"))
    }
}
