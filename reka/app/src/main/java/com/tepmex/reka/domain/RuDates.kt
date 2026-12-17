package com.tepmex.reka.domain

import java.time.LocalDate

object RuDates {
    private val short = listOf(
        "янв", "фев", "мар", "апр", "мая", "июн",
        "июл", "авг", "сен", "окт", "ноя", "дек",
    )
    private val long = listOf(
        "января", "февраля", "марта", "апреля", "мая", "июня",
        "июля", "августа", "сентября", "октября", "ноября", "декабря",
    )

    fun weekRange(start: LocalDate): String {
        val monday = WeekMath.monday(start)
        val end = monday.plusDays(6)
        val left = if (monday.month == end.month && monday.year == end.year) {
            monday.dayOfMonth.toString()
        } else {
            "${monday.dayOfMonth} ${short[monday.monthValue - 1]}"
        }
        return "$left – ${end.dayOfMonth} ${long[end.monthValue - 1]} ${end.year}"
    }

    fun dayMonth(date: LocalDate): String = "${date.dayOfMonth} ${short[date.monthValue - 1]}"

    fun full(date: LocalDate): String = "${date.dayOfMonth} ${long[date.monthValue - 1]} ${date.year}"
}
