package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate

/**
 * Replace cached fields inside a sync window without wiping the other metrics
 * or days outside that window. A metric map replaces that metric for every
 * day in [range]: days absent from the map become null. A null map leaves the
 * metric untouched.
 */
object SampleMerge {
    fun apply(
        existing: List<DailySample>,
        range: ClosedRange<LocalDate>,
        steps: Map<LocalDate, Double>? = null,
        calories: Map<LocalDate, Double>? = null,
        sleep: Map<LocalDate, SleepNight>? = null,
    ): List<DailySample> {
        val byDate = existing.associateBy { it.date }.toMutableMap()
        val touched = LinkedHashSet<LocalDate>()
        for (sample in existing) {
            if (sample.date in range) touched += sample.date
        }
        steps?.keys?.forEach { if (it in range) touched += it }
        calories?.keys?.forEach { if (it in range) touched += it }
        sleep?.keys?.forEach { if (it in range) touched += it }
        for (date in touched) {
            var sample = byDate[date] ?: DailySample(date)
            if (steps != null) sample = sample.copy(steps = steps[date])
            if (calories != null) sample = sample.copy(calories = calories[date])
            if (sleep != null) {
                val night = sleep[date]
                sample = sample.copy(
                    sleepMinutes = night?.minutes,
                    sleepScore = night?.score,
                )
            }
            if (sample.isEmpty()) byDate.remove(date) else byDate[date] = sample
        }
        return byDate.values.sortedBy { it.date }
    }
}
