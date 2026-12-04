package com.tepmex.mifitglobalstat.domain

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import org.json.JSONArray
import org.json.JSONObject

/**
 * Daily Mi Fitness aggregates from `get_aggregated_fitness_data_by_time`.
 * The calendar day is the item `time` (not `value.time`).
 * Steps are `value.steps`. Calories are `value.calories` (or `calorie`).
 * Sleep minutes are `value.total_duration`, or the sum of `segment_details[].duration`
 * when that total is missing or zero. Sleep score is `value.sleep_score`.
 * A recorded 0 for steps or calories is kept. A 0 sleep duration or score is dropped.
 */
object DailyAggregateParser {
    fun latestSteps(items: List<JSONObject>, zone: ZoneId): Map<LocalDate, Double> =
        latest(items.mapNotNull { steps(it, zone) })

    fun latestCalories(items: List<JSONObject>, zone: ZoneId): Map<LocalDate, Double> =
        latest(items.mapNotNull { calories(it, zone) })

    fun latestSleep(items: List<JSONObject>, zone: ZoneId): Map<LocalDate, SleepNight> {
        val best = HashMap<LocalDate, DatedSleep>()
        for (item in items) {
            val parsed = sleep(item, zone) ?: continue
            val prev = best[parsed.date]
            if (prev == null || parsed.updatedEpochSec >= prev.updatedEpochSec) {
                best[parsed.date] = parsed
            }
        }
        return best.mapValues { it.value.night }
    }

    fun steps(item: JSONObject, zone: ZoneId): DatedNumber? =
        number(item, zone) { value ->
            if (!value.has("steps")) null else value.optDouble("steps").takeUnless { it.isNaN() }
        }

    fun calories(item: JSONObject, zone: ZoneId): DatedNumber? =
        number(item, zone) { value ->
            val raw = when {
                value.has("calories") -> value.optDouble("calories")
                value.has("calorie") -> value.optDouble("calorie")
                else -> Double.NaN
            }
            raw.takeUnless { it.isNaN() }
        }

    fun sleep(item: JSONObject, zone: ZoneId): DatedSleep? {
        val value = valueObject(item) ?: return null
        val date = dateOf(item, zone) ?: return null
        var minutes = if (value.has("total_duration")) value.optInt("total_duration", 0) else 0
        if (minutes <= 0) minutes = segmentMinutes(value.opt("segment_details"))
        val minutesOrNull = minutes.takeIf { it > 0 }
        val score = if (value.has("sleep_score")) value.optInt("sleep_score", 0).takeIf { it > 0 } else null
        if (minutesOrNull == null && score == null) return null
        return DatedSleep(
            date = date,
            night = SleepNight(minutesOrNull, score),
            updatedEpochSec = item.optLong("update_time", 0L),
        )
    }

    private fun latest(parsed: List<DatedNumber>): Map<LocalDate, Double> {
        val best = HashMap<LocalDate, DatedNumber>()
        for (item in parsed) {
            val prev = best[item.date]
            if (prev == null || item.updatedEpochSec >= prev.updatedEpochSec) best[item.date] = item
        }
        return best.mapValues { it.value.value }
    }

    private fun number(
        item: JSONObject,
        zone: ZoneId,
        read: (JSONObject) -> Double?,
    ): DatedNumber? {
        val value = valueObject(item) ?: return null
        val number = read(value) ?: return null
        val date = dateOf(item, zone) ?: return null
        return DatedNumber(date, number, item.optLong("update_time", 0L))
    }

    private fun segmentMinutes(raw: Any?): Int {
        val arr = when (raw) {
            is JSONArray -> raw
            is String -> if (raw.isBlank()) return 0 else JSONArray(raw)
            else -> return 0
        }
        var total = 0
        for (i in 0 until arr.length()) {
            total += arr.optJSONObject(i)?.optInt("duration", 0) ?: 0
        }
        return total
    }

    private fun dateOf(item: JSONObject, zone: ZoneId): LocalDate? {
        val epoch = item.optLong("time", 0L)
        if (epoch <= 0L) return null
        return Instant.ofEpochSecond(epoch).atZone(zone).toLocalDate()
    }

    private fun valueObject(item: JSONObject): JSONObject? = when (val raw = item.opt("value")) {
        is JSONObject -> raw
        is String -> if (raw.isBlank()) null else JSONObject(raw)
        else -> null
    }
}

data class DatedNumber(
    val date: LocalDate,
    val value: Double,
    val updatedEpochSec: Long,
)

data class DatedSleep(
    val date: LocalDate,
    val night: SleepNight,
    val updatedEpochSec: Long,
)
