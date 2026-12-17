package com.tepmex.reka.domain

import java.time.LocalDate

object WeekMath {
    fun monday(date: LocalDate): LocalDate = date.minusDays((date.dayOfWeek.value - 1).toLong())

    fun inWeek(date: LocalDate?, week: LocalDate): Boolean {
        if (date == null) return false
        val start = monday(week)
        return !date.isBefore(start) && date.isBefore(start.plusDays(7))
    }

    fun shift(week: LocalDate, days: Long): LocalDate = monday(week).plusDays(days)
}
