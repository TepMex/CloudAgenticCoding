package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate
import java.time.ZoneOffset
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class DailyAggregateParserTest {
    private val zone = ZoneOffset.UTC
    private val day = LocalDate.of(2026, 10, 20)
    private val epoch = day.atStartOfDay(zone).toEpochSecond()

    @Test
    fun stepsUseTheAggregateTimeAndAcceptAStringValue() {
        val item = JSONObject(
            """{"time": $epoch, "update_time": 9, "value": {"time": 1, "steps": 8420}}""",
        )
        val parsed = DailyAggregateParser.steps(item, zone)!!
        assertEquals(day, parsed.date)
        assertEquals(8420.0, parsed.value, 0.001)

        val encoded = JSONObject()
            .put("time", epoch)
            .put("value", JSONObject().put("steps", 12).toString())
        assertEquals(12.0, DailyAggregateParser.steps(encoded, zone)!!.value, 0.001)
        assertNull(
            DailyAggregateParser.steps(
                JSONObject().put("time", epoch).put("value", JSONObject().put("distance", 1)),
                zone,
            ),
        )
        assertEquals(0.0, DailyAggregateParser.steps(
            JSONObject().put("time", epoch).put("value", JSONObject().put("steps", 0)),
            zone,
        )!!.value, 0.001)
    }

    @Test
    fun caloriesReadCaloriesOrCalorie() {
        val primary = JSONObject()
            .put("time", epoch)
            .put("value", JSONObject().put("calories", 338))
        assertEquals(338.0, DailyAggregateParser.calories(primary, zone)!!.value, 0.001)
        val alias = JSONObject()
            .put("time", epoch)
            .put("value", JSONObject().put("calorie", 12))
        assertEquals(12.0, DailyAggregateParser.calories(alias, zone)!!.value, 0.001)
    }

    @Test
    fun sleepReadsDurationAndScoreAndFallsBackToSegments() {
        val item = JSONObject()
            .put("time", epoch)
            .put("value", JSONObject().put("total_duration", 433).put("sleep_score", 80))
        val night = DailyAggregateParser.sleep(item, zone)!!.night
        assertEquals(433, night.minutes)
        assertEquals(80, night.score)

        val segments = JSONArray()
            .put(JSONObject().put("duration", 120))
            .put(JSONObject().put("duration", 30))
        val fallback = JSONObject()
            .put("time", epoch)
            .put("value", JSONObject().put("total_duration", 0).put("sleep_score", 0).put("segment_details", segments))
        val fromSegments = DailyAggregateParser.sleep(fallback, zone)!!.night
        assertEquals(150, fromSegments.minutes)
        assertNull(fromSegments.score)

        assertNull(
            DailyAggregateParser.sleep(
                JSONObject().put("time", epoch).put("value", JSONObject().put("total_duration", 0)),
                zone,
            ),
        )
    }

    @Test
    fun latestKeepsTheNewerUpdateForTheSameDay() {
        val older = JSONObject()
            .put("time", epoch)
            .put("update_time", 1)
            .put("value", JSONObject().put("steps", 100))
        val newer = JSONObject()
            .put("time", epoch)
            .put("update_time", 5)
            .put("value", JSONObject().put("steps", 200))
        val map = DailyAggregateParser.latestSteps(listOf(older, newer), zone)
        assertEquals(200.0, map.getValue(day), 0.001)
    }
}
