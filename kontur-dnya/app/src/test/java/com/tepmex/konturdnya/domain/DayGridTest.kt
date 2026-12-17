package com.tepmex.konturdnya.domain

import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.LocalDateTime
import java.time.ZoneId

class DayGridTest {
    private val zone = ZoneId.of("Europe/Moscow")

    @Test
    fun sixtyFourSlotsCoverSixteenHoursFromWake() {
        val wake = LocalDateTime.of(2026, 12, 17, 7, 7).atZone(zone).toEpochSecond()
        val slots = DayGrid.slots(wake, zone)

        assertEquals(64, slots.size)
        assertEquals(64, DayGrid.SLOT_COUNT)
        assertEquals("07:07", slots.first().startLabel)
        assertEquals("07:22", slots[1].startLabel)
        assertEquals(wake, slots.first().startEpochSec)
        assertEquals(wake + 16 * 3600, slots.last().endEpochSec)
        assertEquals(15 * 60, (slots[0].endEpochSec - slots[0].startEpochSec).toInt())
        for (i in 1 until slots.size) {
            assertEquals(slots[i - 1].endEpochSec, slots[i].startEpochSec)
        }
        assertEquals("22:52", slots.last().startLabel)
        assertEquals(
            LocalDateTime.of(2026, 12, 17, 7, 7).toLocalDate(),
            DayGrid.wakeLocalDate(wake, zone),
        )
    }

    @Test
    fun slotsAfterMidnightStayOnTheSameWakeDay() {
        val wake = LocalDateTime.of(2026, 12, 17, 22, 0).atZone(zone).toEpochSecond()
        val slots = DayGrid.slots(wake, zone)
        assertEquals("22:00", slots.first().startLabel)
        assertEquals("00:00", slots[8].startLabel)
        assertEquals(
            java.time.LocalDate.of(2026, 12, 17),
            DayGrid.wakeLocalDate(wake, zone),
        )
    }
}
