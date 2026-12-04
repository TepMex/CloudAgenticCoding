package com.tepmex.mifitglobalstat.domain

import java.time.LocalDate

/** How far back a manual sync asks Mi Fitness for daily reports. */
object SyncWindow {
    const val CHUNK_DAYS = 30
    const val HISTORY_YEARS = 12

    /** 1 January, [HISTORY_YEARS] before [today]'s calendar year. */
    fun start(today: LocalDate): LocalDate = LocalDate.of(today.year - HISTORY_YEARS, 1, 1)

    fun chunks(
        from: LocalDate,
        to: LocalDate,
        size: Int = CHUNK_DAYS,
    ): List<Pair<LocalDate, LocalDate>> {
        require(size >= 1)
        if (to.isBefore(from)) return emptyList()
        val out = ArrayList<Pair<LocalDate, LocalDate>>()
        var cursor = from
        while (!cursor.isAfter(to)) {
            val chunkEnd = minOf(cursor.plusDays((size - 1).toLong()), to)
            out += cursor to chunkEnd
            cursor = chunkEnd.plusDays(1)
        }
        return out
    }
}
