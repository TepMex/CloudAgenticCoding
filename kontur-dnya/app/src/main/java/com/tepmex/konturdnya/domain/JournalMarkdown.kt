package com.tepmex.konturdnya.domain

import java.time.LocalDate
import java.time.ZoneId

data class ValueRef(
    val id: Long,
    val name: String,
)

data class SlotContent(
    val activity: String = "",
    val valueIds: Set<Long> = emptySet(),
)

data class SlotRow(
    val index: Int,
    val timeLabel: String,
    val activity: String,
    val valueIds: Set<Long>,
    val valueLabel: String,
)

data class DayDocument(
    val date: LocalDate,
    val wakeEpochSec: Long,
    val slots: Map<Int, SlotContent>,
)

object JournalTable {
    fun rows(
        wakeEpochSec: Long,
        zone: ZoneId,
        slots: Map<Int, SlotContent>,
        valuesInOrder: List<ValueRef>,
    ): List<SlotRow> = DayGrid.slots(wakeEpochSec, zone).map { window ->
        val content = slots[window.index] ?: SlotContent()
        val names = valuesInOrder.filter { it.id in content.valueIds }.map { it.name }
        SlotRow(
            index = window.index,
            timeLabel = window.startLabel,
            activity = content.activity,
            valueIds = content.valueIds,
            valueLabel = names.joinToString(" · "),
        )
    }
}

object JournalMarkdown {
    fun renderDay(
        date: LocalDate,
        wakeEpochSec: Long,
        zone: ZoneId,
        slots: Map<Int, SlotContent>,
        valuesInOrder: List<ValueRef>,
        heading: String = "#",
    ): String = buildString {
        append(heading).append(' ').append(DayGrid.formatDayTitle(date)).append('\n')
        append("Пробуждение: ").append(DayGrid.formatClock(wakeEpochSec, zone)).append("\n\n")
        append("| Время | Занятие | Ценности |\n")
        append("| --- | --- | --- |\n")
        for (window in DayGrid.slots(wakeEpochSec, zone)) {
            val content = slots[window.index] ?: SlotContent()
            val values = valuesInOrder
                .filter { it.id in content.valueIds }
                .joinToString(", ") { markdownCell(it.name) }
            append("| ")
                .append(window.startLabel)
                .append(" | ")
                .append(markdownCell(content.activity))
                .append(" | ")
                .append(values)
                .append(" |\n")
        }
    }

    /** Oldest day first. */
    fun renderAll(
        days: List<DayDocument>,
        valuesInOrder: List<ValueRef>,
        zone: ZoneId,
    ): String = buildString {
        append("# Контур дня\n")
        val ordered = days.sortedBy { it.date }
        if (ordered.isEmpty()) return@buildString
        append('\n')
        ordered.forEachIndexed { index, day ->
            if (index > 0) append('\n')
            append(
                renderDay(
                    date = day.date,
                    wakeEpochSec = day.wakeEpochSec,
                    zone = zone,
                    slots = day.slots,
                    valuesInOrder = valuesInOrder,
                    heading = "##",
                ),
            )
        }
    }

    fun markdownCell(text: String): String =
        text.replace("\r\n", " ").replace('\n', ' ').replace("|", "\\|").trim()
}
