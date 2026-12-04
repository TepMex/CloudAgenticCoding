package com.tepmex.inbox.domain

import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.TemporalAdjusters

enum class StatsGrain {
    Day,
    Week,
    Month,
}

data class StatsBucket(
    val start: LocalDate,
    val end: LocalDate,
    val count: Int,
)

/**
 * Counts captures by local creation time. Place and processing are ignored:
 * callers pass every stored [createdAtMillis].
 *
 * Screen windows end today:
 * - days — the day after the same date one month ago, through today
 * - weeks — the day after the same date three months ago, through today (Monday weeks)
 * - months — the current month and the eleven before it
 *
 * CSV covers every bucket from the earliest capture through the later of today
 * and the latest capture, for all three grains. An empty inbox is a header only.
 */
object InboxStats {
    const val CSV_HEADER = "период,начало,конец,количество"

    fun screenWindow(grain: StatsGrain, today: LocalDate): ClosedRange<LocalDate> = when (grain) {
        StatsGrain.Day -> today.minusMonths(1).plusDays(1)..today
        StatsGrain.Week -> today.minusMonths(3).plusDays(1)..today
        StatsGrain.Month -> today.withDayOfMonth(1).minusMonths(11)..today
    }

    fun screen(
        createdAtMillis: List<Long>,
        grain: StatsGrain,
        today: LocalDate,
        zone: ZoneId,
    ): List<StatsBucket> {
        val window = screenWindow(grain, today)
        return buckets(
            createdAtMillis = createdAtMillis,
            grain = grain,
            rangeStart = window.start,
            rangeEnd = window.endInclusive,
            zone = zone,
            clipToRange = true,
        )
    }

    fun csv(createdAtMillis: List<Long>, today: LocalDate, zone: ZoneId): String {
        if (createdAtMillis.isEmpty()) return "\uFEFF$CSV_HEADER\n"
        val dates = createdAtMillis.map { localDate(it, zone) }
        val start = dates.min()
        val end = maxOf(dates.max(), today)
        return buildString {
            append('\uFEFF')
            append(CSV_HEADER)
            append('\n')
            for (grain in StatsGrain.entries) {
                for (row in buckets(
                    createdAtMillis = createdAtMillis,
                    grain = grain,
                    rangeStart = start,
                    rangeEnd = end,
                    zone = zone,
                    clipToRange = false,
                )) {
                    append(grain.csvName)
                    append(',')
                    append(row.start)
                    append(',')
                    append(row.end)
                    append(',')
                    append(row.count)
                    append('\n')
                }
            }
        }
    }

    internal fun buckets(
        createdAtMillis: List<Long>,
        grain: StatsGrain,
        rangeStart: LocalDate,
        rangeEnd: LocalDate,
        zone: ZoneId,
        clipToRange: Boolean,
    ): List<StatsBucket> {
        if (rangeEnd.isBefore(rangeStart)) return emptyList()
        val counts = HashMap<LocalDate, Int>()
        for (millis in createdAtMillis) {
            val date = localDate(millis, zone)
            if (date.isBefore(rangeStart) || date.isAfter(rangeEnd)) continue
            val key = naturalStart(date, grain)
            counts[key] = (counts[key] ?: 0) + 1
        }
        val result = ArrayList<StatsBucket>()
        var cursor = naturalStart(rangeStart, grain)
        val last = naturalStart(rangeEnd, grain)
        while (!cursor.isAfter(last)) {
            val naturalTo = naturalEnd(cursor, grain)
            val overlapStart = if (cursor.isBefore(rangeStart)) rangeStart else cursor
            val overlapEnd = if (naturalTo.isAfter(rangeEnd)) rangeEnd else naturalTo
            if (!overlapEnd.isBefore(overlapStart)) {
                result += StatsBucket(
                    start = if (clipToRange) overlapStart else cursor,
                    end = if (clipToRange) overlapEnd else naturalTo,
                    count = counts[cursor] ?: 0,
                )
            }
            cursor = when (grain) {
                StatsGrain.Day -> cursor.plusDays(1)
                StatsGrain.Week -> cursor.plusWeeks(1)
                StatsGrain.Month -> cursor.plusMonths(1)
            }
        }
        return result
    }

    private fun localDate(millis: Long, zone: ZoneId): LocalDate =
        Instant.ofEpochMilli(millis).atZone(zone).toLocalDate()

    private fun naturalStart(date: LocalDate, grain: StatsGrain): LocalDate = when (grain) {
        StatsGrain.Day -> date
        StatsGrain.Week -> date.with(TemporalAdjusters.previousOrSame(DayOfWeek.MONDAY))
        StatsGrain.Month -> date.withDayOfMonth(1)
    }

    private fun naturalEnd(start: LocalDate, grain: StatsGrain): LocalDate = when (grain) {
        StatsGrain.Day -> start
        StatsGrain.Week -> start.plusDays(6)
        StatsGrain.Month -> start.plusMonths(1).minusDays(1)
    }

    private val StatsGrain.csvName: String
        get() = when (this) {
            StatsGrain.Day -> "день"
            StatsGrain.Week -> "неделя"
            StatsGrain.Month -> "месяц"
        }
}
