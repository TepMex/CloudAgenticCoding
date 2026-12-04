package com.tepmex.mifitglobalstat.domain

import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToInt

data class MonthCell(
    val month: Int,
    val value: Double?,
    /** Signed whole-percent change versus the same month of the previous year. */
    val yoyPercent: Int?,
)

/** Twelve months of one calendar year, oldest years first when listed. */
data class YearBand(
    val year: Int,
    val months: List<MonthCell>,
)

/**
 * Month aggregates and the year-over-year percent drawn under each year row.
 *
 * Steps and calories are the sum of recorded days. Sleep duration is the mean
 * of nights with a positive `total_duration`, in hours. Sleep score is the mean
 * of nights with a positive score. A missing month is null. The percent is
 * `(this − previous) / previous`, rounded half away from zero. It is null when
 * either month has no aggregate or the previous aggregate is 0.
 */
object MonthlyStats {
    fun bands(samples: List<DailySample>, metric: StatMetric): List<YearBand> {
        val values = HashMap<Pair<Int, Int>, Double>()
        for ((key, days) in samples.groupBy { it.date.year to it.date.monthValue }) {
            val aggregate = aggregate(days, metric) ?: continue
            values[key] = aggregate
        }
        if (values.isEmpty()) return emptyList()
        val minYear = values.keys.minOf { it.first }
        val maxYear = values.keys.maxOf { it.first }
        return (minYear..maxYear).map { year ->
            YearBand(
                year = year,
                months = (1..12).map { month ->
                    val value = values[year to month]
                    val previous = values[(year - 1) to month]
                    MonthCell(
                        month = month,
                        value = value,
                        yoyPercent = yoyPercent(value, previous),
                    )
                },
            )
        }
    }

    fun yoyPercent(current: Double?, previous: Double?): Int? {
        if (current == null || previous == null || previous == 0.0) return null
        return ((current - previous) / previous * 100.0).roundToInt()
    }

    fun formatValue(metric: StatMetric, value: Double?): String {
        if (value == null) return EMPTY
        return when (metric) {
            StatMetric.Steps, StatMetric.Calories -> formatCompact(value)
            StatMetric.SleepDuration -> String.format(Locale.US, "%.1f", value)
            StatMetric.SleepScore -> value.roundToInt().toString()
        }
    }

    fun formatPercent(percent: Int?): String = when {
        percent == null -> EMPTY
        percent > 0 -> "+$percent%"
        else -> "$percent%"
    }

    /** Compact count for a 12-column row: `8432`, `12.4k`, `284k`. */
    fun formatCompact(value: Double): String {
        val negative = value < 0
        val magnitude = abs(value)
        val body = when {
            magnitude >= 100_000.0 -> magnitude.div(1000.0).roundToInt().toString() + "k"
            magnitude >= 10_000.0 -> {
                val tenths = (magnitude / 1000.0 * 10.0).roundToInt()
                if (tenths >= 1000) {
                    (tenths / 10).toString() + "k"
                } else {
                    val whole = tenths / 10
                    val frac = tenths % 10
                    if (frac == 0) "${whole}k" else "$whole.${frac}k"
                }
            }
            else -> magnitude.roundToInt().toString()
        }
        return if (negative) "-$body" else body
    }

    private fun aggregate(days: List<DailySample>, metric: StatMetric): Double? = when (metric) {
        StatMetric.Steps -> days.mapNotNull { it.steps }.takeIf { it.isNotEmpty() }?.sum()
        StatMetric.Calories -> days.mapNotNull { it.calories }.takeIf { it.isNotEmpty() }?.sum()
        StatMetric.SleepDuration -> {
            val minutes = days.mapNotNull { it.sleepMinutes }.filter { it > 0 }
            if (minutes.isEmpty()) null else minutes.average() / 60.0
        }
        StatMetric.SleepScore -> {
            val scores = days.mapNotNull { it.sleepScore }.filter { it > 0 }
            if (scores.isEmpty()) null else scores.average()
        }
    }

    const val EMPTY = "—"
}
