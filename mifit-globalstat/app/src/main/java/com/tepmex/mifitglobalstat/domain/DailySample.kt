package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate
import org.json.JSONArray
import org.json.JSONObject

/** One local calendar day of Mi Fitness daily-report fields. Null means “not in the cache”. */
data class DailySample(
    val date: LocalDate,
    val steps: Double? = null,
    val calories: Double? = null,
    val sleepMinutes: Int? = null,
    val sleepScore: Int? = null,
) {
    fun isEmpty(): Boolean =
        steps == null && calories == null && sleepMinutes == null && sleepScore == null
}

/** Sleep fields that arrived together on one aggregate item. */
data class SleepNight(
    val minutes: Int?,
    val score: Int?,
)

enum class StatMetric {
    Steps,
    Calories,
    SleepDuration,
    SleepScore,
}

object DailySampleCodec {
    fun encode(samples: List<DailySample>): String {
        val arr = JSONArray()
        for (sample in samples.sortedBy { it.date }) {
            val o = JSONObject()
            o.put("date", sample.date.toString())
            sample.steps?.let { o.put("steps", it) }
            sample.calories?.let { o.put("calories", it) }
            sample.sleepMinutes?.let { o.put("sleepMinutes", it) }
            sample.sleepScore?.let { o.put("sleepScore", it) }
            arr.put(o)
        }
        return arr.toString()
    }

    fun decode(raw: String): List<DailySample> {
        if (raw.isBlank()) return emptyList()
        val arr = JSONArray(raw)
        val byDate = LinkedHashMap<LocalDate, DailySample>()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val date = runCatching { LocalDate.parse(o.optString("date")) }.getOrNull() ?: continue
            byDate[date] = DailySample(
                date = date,
                steps = o.optionalDouble("steps"),
                calories = o.optionalDouble("calories"),
                sleepMinutes = o.optionalInt("sleepMinutes"),
                sleepScore = o.optionalInt("sleepScore"),
            )
        }
        return byDate.values.sortedBy { it.date }
    }

    private fun JSONObject.optionalDouble(key: String): Double? {
        if (!has(key) || isNull(key)) return null
        val value = optDouble(key)
        return value.takeUnless { it.isNaN() }
    }

    private fun JSONObject.optionalInt(key: String): Int? {
        if (!has(key) || isNull(key)) return null
        return optInt(key)
    }
}
