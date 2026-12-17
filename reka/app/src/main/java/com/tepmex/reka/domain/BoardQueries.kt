package com.tepmex.reka.domain

import java.time.LocalDate

data class Ribbon(
    val value: Int,
    val direction: Int,
    val directionColor: Int,
    val valueSlot: Int,
    val valueSlots: Int,
    val directionSlot: Int,
    val directionSlots: Int,
    val active: Boolean,
)

data class WeekPulse(val done: Int, val unplanned: Int, val unlinked: Int)

data class WeekLists(
    val todo: List<Int>,
    val done: List<Int>,
    val unplannedDone: List<Int>,
)

data class DirectionCompare(val direction: Int, val intentions: Int, val facts: Int)

data class Retro(
    val intentions: List<Int>,
    val fulfilled: List<Int>,
    val unfinished: List<Int>,
    val doneElsewhere: List<Int>,
    val facts: List<Int>,
    val fromThisPlan: List<Int>,
    val fromOtherPlan: List<Int>,
    val unplanned: List<Int>,
    val intentWithoutValue: Int,
    val factWithoutValue: Int,
    val valuesInIntent: Set<Int>,
    val valuesInFact: Set<Int>,
    val directions: List<DirectionCompare>,
)

object BoardQueries {
    fun countMain(board: Board, week: LocalDate, skip: Int = -1): Int {
        val monday = WeekMath.monday(week)
        return board.entries.countIndexed { index, entry ->
            index != skip && entry.main && entry.planWeek == monday
        }
    }

    fun directionOf(board: Board, entry: JournalEntry): Int {
        val activity = board.activities.getOrNull(entry.activity) ?: return -1
        return if (activity.direction in board.directions.indices) activity.direction else -1
    }

    fun lacksValue(board: Board, entry: JournalEntry): Boolean {
        val activity = board.activities.getOrNull(entry.activity) ?: return true
        return activity.values.none { it in board.values.indices }
    }

    fun activityLive(board: Board, activity: Int, week: LocalDate, weekOnly: Boolean): Boolean {
        if (!weekOnly) return true
        return board.entries.any { entry ->
            entry.activity == activity && WeekMath.inWeek(entry.doneOn, week)
        }
    }

    fun links(board: Board, direction: Int, week: LocalDate, weekOnly: Boolean): List<Int> {
        val found = sortedSetOf<Int>()
        board.activities.forEachIndexed { index, activity ->
            if (activity.direction != direction) return@forEachIndexed
            if (!activityLive(board, index, week, weekOnly)) return@forEachIndexed
            activity.values.forEach { value ->
                if (value in board.values.indices) found.add(value)
            }
        }
        return found.toList()
    }

    fun valueDimmed(board: Board, value: Int, week: LocalDate, weekOnly: Boolean): Boolean {
        if (!weekOnly) return false
        return board.directions.indices.none { value in links(board, it, week, true) }
    }

    fun directionDimmed(board: Board, direction: Int, week: LocalDate, weekOnly: Boolean): Boolean =
        weekOnly && links(board, direction, week, true).isEmpty()

    fun detailActivities(board: Board, focus: Focus, week: LocalDate, weekOnly: Boolean): List<Int> {
        val ids = when (focus) {
            is Focus.Value -> board.activities.indices.filter { focus.index in board.activities[it].values }
            is Focus.Direction -> board.activities.indices.filter { board.activities[it].direction == focus.index }
        }
        return if (weekOnly) ids.filter { activityLive(board, it, week, true) } else ids
    }

    fun ribbons(board: Board, week: LocalDate, weekOnly: Boolean, focus: Focus): List<Ribbon> {
        val linked = board.directions.indices.map { links(board, it, week, weekOnly) }
        val outputs = List(board.values.size) { value ->
            linked.mapIndexedNotNull { direction, values -> if (value in values) direction else null }
        }
        val drawn = mutableListOf<Ribbon>()
        linked.forEachIndexed { direction, values ->
            values.forEachIndexed { slot, value ->
                val outs = outputs[value]
                val active = when (focus) {
                    is Focus.Direction -> focus.index == direction
                    is Focus.Value -> focus.index == value
                }
                drawn += Ribbon(
                    value = value,
                    direction = direction,
                    directionColor = board.directions[direction].color,
                    valueSlot = outs.indexOf(direction),
                    valueSlots = outs.size,
                    directionSlot = slot,
                    directionSlots = values.size,
                    active = active,
                )
            }
        }
        return drawn
    }

    fun pulse(board: Board, week: LocalDate): WeekPulse {
        val done = board.entries.filter { WeekMath.inWeek(it.doneOn, week) }
        return WeekPulse(
            done = done.size,
            unplanned = done.count { it.planWeek == null },
            unlinked = done.count { lacksValue(board, it) },
        )
    }

    fun weekLists(
        board: Board,
        week: LocalDate,
        directionFilter: Int,
        mainOnly: Boolean,
        doneSource: Int,
    ): WeekLists {
        val monday = WeekMath.monday(week)
        val base = board.entries.indices.filter { matches(board, board.entries[it], directionFilter) }
        val todo = base.filter { index ->
            val entry = board.entries[index]
            entry.planWeek == monday && (!mainOnly || entry.main)
        }
        val doneAll = base
            .filter { WeekMath.inWeek(board.entries[it].doneOn, monday) }
            .sortedWith(compareByDescending<Int> { board.entries[it].doneOn }.thenByDescending { it })
        val unplanned = doneAll.filter { board.entries[it].planWeek == null }
        val done = when (doneSource) {
            1 -> unplanned
            2 -> doneAll.filter { board.entries[it].planWeek != null }
            else -> doneAll
        }
        return WeekLists(todo = todo, done = done, unplannedDone = unplanned)
    }

    fun group(board: Board, indices: List<Int>): List<Pair<Int, List<Int>>> {
        val buckets = linkedMapOf<Int, MutableList<Int>>()
        for (index in indices) {
            val key = directionOf(board, board.entries[index])
            buckets.getOrPut(key) { mutableListOf() }.add(index)
        }
        return buckets.map { (key, rows) -> key to rows.toList() }
    }

    fun retro(board: Board, week: LocalDate): Retro {
        val monday = WeekMath.monday(week)
        val intentions = board.entries.indices.filter { board.entries[it].planWeek == monday }
        val fulfilled = intentions.filter { WeekMath.inWeek(board.entries[it].doneOn, monday) }
        val unfinished = intentions.filter { board.entries[it].doneOn == null }
        val doneElsewhere = intentions.filter { index ->
            val done = board.entries[index].doneOn
            done != null && !WeekMath.inWeek(done, monday)
        }
        val facts = board.entries.indices
            .filter { WeekMath.inWeek(board.entries[it].doneOn, monday) }
            .sortedWith(compareByDescending<Int> { board.entries[it].doneOn }.thenByDescending { it })
        val fromThisPlan = facts.filter { board.entries[it].planWeek == monday }
        val fromOtherPlan = facts.filter { entry ->
            val plan = board.entries[entry].planWeek
            plan != null && plan != monday
        }
        val unplanned = facts.filter { board.entries[it].planWeek == null }
        val directions = board.directions.indices.map { direction ->
            DirectionCompare(
                direction = direction,
                intentions = intentions.count { directionOf(board, board.entries[it]) == direction },
                facts = facts.count { directionOf(board, board.entries[it]) == direction },
            )
        }.toMutableList()
        val looseIntent = intentions.count { directionOf(board, board.entries[it]) == -1 }
        val looseFact = facts.count { directionOf(board, board.entries[it]) == -1 }
        if (looseIntent > 0 || looseFact > 0) {
            directions += DirectionCompare(-1, looseIntent, looseFact)
        }
        return Retro(
            intentions = intentions,
            fulfilled = fulfilled,
            unfinished = unfinished,
            doneElsewhere = doneElsewhere,
            facts = facts,
            fromThisPlan = fromThisPlan,
            fromOtherPlan = fromOtherPlan,
            unplanned = unplanned,
            intentWithoutValue = intentions.count { lacksValue(board, board.entries[it]) },
            factWithoutValue = facts.count { lacksValue(board, board.entries[it]) },
            valuesInIntent = valueSet(board, intentions),
            valuesInFact = valueSet(board, facts),
            directions = directions,
        )
    }

    fun nextColor(board: Board): Int {
        val used = board.directions.map { it.color }.toSet()
        return (0 until Palette.tones.size).firstOrNull { it !in used } ?: 0
    }

    private fun valueSet(board: Board, indices: List<Int>): Set<Int> {
        val found = sortedSetOf<Int>()
        for (index in indices) {
            val activity = board.activities.getOrNull(board.entries[index].activity) ?: continue
            activity.values.forEach { value ->
                if (value in board.values.indices) found.add(value)
            }
        }
        return found
    }

    private fun matches(board: Board, entry: JournalEntry, filter: Int): Boolean = when (filter) {
        -1 -> true
        -2 -> directionOf(board, entry) == -1
        else -> directionOf(board, entry) == filter
    }

    private inline fun <T> List<T>.countIndexed(predicate: (Int, T) -> Boolean): Int {
        var count = 0
        for (index in indices) if (predicate(index, this[index])) count++
        return count
    }
}
