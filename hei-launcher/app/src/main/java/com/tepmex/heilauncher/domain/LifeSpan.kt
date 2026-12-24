package com.tepmex.heilauncher.domain

import java.time.LocalDate
import java.time.temporal.ChronoUnit

/**
 * One pixel per local day from 21.01.1993 through 21.01.2083.
 * Days through today are filled. Days after today through 21.01.2063 are the
 * lighter unfilled run. Days after 21.01.2063 are the darker unfilled run.
 */
object LifeSpan {
    val birth: LocalDate = LocalDate.of(1993, 1, 21)
    val nearEnd: LocalDate = LocalDate.of(2063, 1, 21)
    val farEnd: LocalDate = LocalDate.of(2083, 1, 21)
    val january2048: LocalDate = LocalDate.of(2048, 1, 1)

    /** Inclusive day count from [birth] through [farEnd]. */
    val dayCount: Int = (ChronoUnit.DAYS.between(birth, farEnd) + 1).toInt()

    /** Index of 21.01.2063, the last lighter pixel. */
    val nearEndIndex: Int = ChronoUnit.DAYS.between(birth, nearEnd).toInt()

    enum class Pixel { Filled, Near, Far }

    /**
     * Index of [today] in the bar, or -1 when [today] is before [birth].
     * Clamped to the last pixel when [today] is after [farEnd].
     */
    fun todayIndex(today: LocalDate): Int = when {
        today.isBefore(birth) -> -1
        today.isAfter(farEnd) -> dayCount - 1
        else -> ChronoUnit.DAYS.between(birth, today).toInt()
    }

    fun pixel(index: Int, today: LocalDate): Pixel {
        val filledThrough = todayIndex(today)
        return when {
            index <= filledThrough -> Pixel.Filled
            index <= nearEndIndex -> Pixel.Near
            else -> Pixel.Far
        }
    }

    /**
     * Whole weeks from [today] until 01.01.2048.
     * A partial week is dropped. Zero on and after that date.
     */
    fun weeksUntilJanuary2048(today: LocalDate): Long =
        ChronoUnit.WEEKS.between(today, january2048).coerceAtLeast(0L)

    data class Grid(val columns: Int, val rows: Int)

    data class Cell(val column: Int, val row: Int)

    /**
     * Pack [dayCount] pixels into a strip [widthPx] wide.
     * Column count follows the width so the weeks label beside the bar can keep
     * its own space; row count is whatever is left to place every day.
     */
    fun grid(widthPx: Int): Grid {
        val columns = widthPx.coerceAtLeast(1).coerceAtMost(dayCount)
        val rows = (dayCount + columns - 1) / columns
        return Grid(columns, rows)
    }

    /**
     * Day [index] in [grid]. Days run down a column, then continue at the top
     * of the next column to the right, so the filled run grows from the left.
     * Column heights differ by at most one pixel: the leftmost columns that
     * hold the remainder are one pixel taller, and every column is used.
     */
    fun cell(index: Int, grid: Grid): Cell {
        val columns = grid.columns.coerceAtLeast(1)
        val base = dayCount / columns
        val extra = dayCount % columns
        if (extra == 0) {
            return Cell(column = index / base, row = index % base)
        }
        val tall = base + 1
        val tallPixels = extra * tall
        return if (index < tallPixels) {
            Cell(column = index / tall, row = index % tall)
        } else {
            val rest = index - tallPixels
            Cell(column = extra + rest / base, row = rest % base)
        }
    }
}
