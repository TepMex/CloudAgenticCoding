package com.tepmex.mifitglobalstat.domain

import java.math.BigDecimal

/**
 * One CSV of the whole yearbook: every month from the earliest year that has
 * any metric through the latest, with all four aggregates and their
 * year-over-year percents. Numbers are plain (dot decimal, no `k` suffix);
 * a missing month or percent is an empty cell.
 */
object StatsCsv {
    const val HEADER =
        "year,month,steps,steps_yoy_percent,calories,calories_yoy_percent," +
            "sleep_hours,sleep_hours_yoy_percent,sleep_score,sleep_score_yoy_percent"

    private val metrics = listOf(
        StatMetric.Steps,
        StatMetric.Calories,
        StatMetric.SleepDuration,
        StatMetric.SleepScore,
    )

    fun render(samples: List<DailySample>): String {
        val byMetric = metrics.associateWith { metric ->
            index(MonthlyStats.bands(samples, metric))
        }
        val years = byMetric.values.flatMap { cells -> cells.keys.map { it.first } }
        val body = StringBuilder(HEADER).append('\n')
        if (years.isEmpty()) return body.toString()
        for (year in years.min()..years.max()) {
            for (month in 1..12) {
                body.append(year).append(',').append(month)
                for (metric in metrics) {
                    val cell = byMetric.getValue(metric)[year to month]
                    body.append(',')
                    cell?.value?.let { body.append(formatNumber(it)) }
                    body.append(',')
                    cell?.yoyPercent?.let { body.append(it) }
                }
                body.append('\n')
            }
        }
        return body.toString()
    }

    /** Shortest plain decimal that round-trips the aggregate. `150`, `7.5`, `0`. */
    fun formatNumber(value: Double): String =
        BigDecimal.valueOf(value).stripTrailingZeros().toPlainString()

    private fun index(bands: List<YearBand>): Map<Pair<Int, Int>, MonthCell> {
        val cells = HashMap<Pair<Int, Int>, MonthCell>()
        for (band in bands) {
            for (cell in band.months) {
                cells[band.year to cell.month] = cell
            }
        }
        return cells
    }
}
