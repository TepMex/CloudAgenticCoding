package com.tepmex.konturdnya.domain

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

data class SlotWindow(
    val index: Int,
    val startEpochSec: Long,
    val endEpochSec: Long,
    val startLabel: String,
)

object DayGrid {
    const val HOURS = 16
    const val SLOT_MINUTES = 15
    const val SLOT_COUNT = HOURS * 60 / SLOT_MINUTES
    const val SLOT_SECONDS = SLOT_MINUTES * 60

    private val clock: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
    private val dayTitle: DateTimeFormatter =
        DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.forLanguageTag("ru"))

    fun slots(wakeEpochSec: Long, zone: ZoneId): List<SlotWindow> = List(SLOT_COUNT) { index ->
        val start = wakeEpochSec + index * SLOT_SECONDS
        SlotWindow(
            index = index,
            startEpochSec = start,
            endEpochSec = start + SLOT_SECONDS,
            startLabel = formatClock(start, zone),
        )
    }

    fun wakeLocalDate(wakeEpochSec: Long, zone: ZoneId): LocalDate =
        Instant.ofEpochSecond(wakeEpochSec).atZone(zone).toLocalDate()

    fun formatClock(epochSec: Long, zone: ZoneId): String =
        Instant.ofEpochSecond(epochSec).atZone(zone).toLocalTime().format(clock)

    fun formatDayTitle(date: LocalDate): String = date.format(dayTitle)
}

object DayPolicy {
    /** ISO dates `YYYY-MM-DD` sort lexicographically in calendar order. */
    fun latest(dates: Collection<String>): String? = dates.maxOrNull()

    fun isEditable(date: String, dates: Collection<String>): Boolean {
        val latest = latest(dates) ?: return false
        return date == latest
    }
}
