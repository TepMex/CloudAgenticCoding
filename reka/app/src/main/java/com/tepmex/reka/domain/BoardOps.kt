package com.tepmex.reka.domain

import java.time.LocalDate

sealed interface SaveValue {
    data class Ok(val board: Board) : SaveValue
    data object Blank : SaveValue
}

sealed interface DeleteNode {
    data class Ok(val board: Board) : DeleteNode
    data object Busy : DeleteNode
    data object Last : DeleteNode
}

sealed interface SaveActivity {
    data class Ok(val board: Board) : SaveActivity
    data object Blank : SaveActivity
}

sealed interface SaveEntry {
    data class Ok(val board: Board, val entry: JournalEntry) : SaveEntry
    data object Blank : SaveEntry
    data object NeedsWhen : SaveEntry
    data object MainCap : SaveEntry
}

sealed interface ToggleDone {
    data class Cleared(val board: Board) : ToggleDone
    data class Checked(val board: Board) : ToggleDone
    data object NeedsDate : ToggleDone
}

sealed interface ToggleMain {
    data class Ok(val board: Board) : ToggleMain
    data object Cap : ToggleMain
}

object BoardOps {
    fun saveValue(board: Board, index: Int, name: String): SaveValue {
        val trimmed = name.trim().take(35)
        if (trimmed.isEmpty()) return SaveValue.Blank
        val values = board.values.toMutableList()
        if (index in values.indices) {
            values[index] = values[index].copy(name = trimmed)
        } else {
            values += ValueNode(trimmed, "spark")
        }
        return SaveValue.Ok(board.copy(values = values))
    }

    fun deleteValue(board: Board, index: Int): DeleteNode {
        if (index !in board.values.indices) return DeleteNode.Last
        if (board.values.size <= 1) return DeleteNode.Last
        if (board.activities.any { index in it.values }) return DeleteNode.Busy
        val values = board.values.filterIndexed { i, _ -> i != index }
        val activities = board.activities.map { activity ->
            activity.copy(values = activity.values.map { value -> if (value > index) value - 1 else value })
        }
        return DeleteNode.Ok(board.copy(values = values, activities = activities))
    }

    fun saveDirection(board: Board, index: Int, name: String, color: Int): SaveValue {
        val trimmed = name.trim().take(35)
        if (trimmed.isEmpty()) return SaveValue.Blank
        val tone = color.coerceIn(0, Palette.tones.lastIndex)
        val directions = board.directions.toMutableList()
        if (index in directions.indices) {
            directions[index] = directions[index].copy(name = trimmed, color = tone)
        } else {
            directions += DirectionNode(trimmed, "book", tone)
        }
        return SaveValue.Ok(board.copy(directions = directions))
    }

    fun deleteDirection(board: Board, index: Int): DeleteNode {
        if (index !in board.directions.indices) return DeleteNode.Last
        if (board.directions.size <= 1) return DeleteNode.Last
        if (board.activities.any { it.direction == index }) return DeleteNode.Busy
        val directions = board.directions.filterIndexed { i, _ -> i != index }
        val activities = board.activities.map { activity ->
            if (activity.direction > index) activity.copy(direction = activity.direction - 1) else activity
        }
        return DeleteNode.Ok(board.copy(directions = directions, activities = activities))
    }

    fun saveActivity(
        board: Board,
        index: Int,
        name: String,
        direction: Int,
        nextAction: String,
        resume: String,
        values: List<Int>,
    ): SaveActivity {
        val title = name.trim().take(60)
        val action = nextAction.trim().take(250)
        if (title.isEmpty() || action.isEmpty()) return SaveActivity.Blank
        if (direction !in board.directions.indices) return SaveActivity.Blank
        val card = ActivityCard(
            name = title,
            direction = direction,
            nextAction = action,
            resume = resume.trim().take(800),
            values = values.distinct().filter { it in board.values.indices },
        )
        val activities = board.activities.toMutableList()
        if (index in activities.indices) activities[index] = card else activities += card
        return SaveActivity.Ok(board.copy(activities = activities))
    }

    fun deleteActivity(board: Board, index: Int): Board? {
        if (index !in board.activities.indices) return null
        val activities = board.activities.filterIndexed { i, _ -> i != index }
        val entries = board.entries.map { entry ->
            when {
                entry.activity == index -> entry.copy(activity = -1)
                entry.activity > index -> entry.copy(activity = entry.activity - 1)
                else -> entry
            }
        }
        return board.copy(activities = activities, entries = entries)
    }

    fun saveEntry(board: Board, index: Int, draft: JournalEntry): SaveEntry {
        val text = draft.text.trim().take(300)
        if (text.isEmpty()) return SaveEntry.Blank
        val plan = draft.planWeek?.let(WeekMath::monday)
        val entry = draft.copy(
            text = text,
            activity = if (draft.activity in board.activities.indices) draft.activity else -1,
            planWeek = plan,
            emoji = draft.emoji.trim().take(40),
            main = plan != null && draft.main,
        )
        if (entry.planWeek == null && entry.doneOn == null) return SaveEntry.NeedsWhen
        if (entry.main && BoardQueries.countMain(board, entry.planWeek!!, skip = index) >= MAIN_TASK_CAP) {
            return SaveEntry.MainCap
        }
        val entries = board.entries.toMutableList()
        if (index in entries.indices) entries[index] = entry else entries += entry
        return SaveEntry.Ok(board.copy(entries = entries), entry)
    }

    fun deleteEntry(board: Board, index: Int): Board? {
        if (index !in board.entries.indices) return null
        return board.copy(entries = board.entries.filterIndexed { i, _ -> i != index })
    }

    fun toggleDone(board: Board, index: Int, today: LocalDate, viewedWeek: LocalDate): ToggleDone {
        val entry = board.entries.getOrNull(index) ?: return ToggleDone.NeedsDate
        if (entry.doneOn != null) {
            val entries = board.entries.toMutableList()
            entries[index] = entry.copy(doneOn = null)
            return ToggleDone.Cleared(board.copy(entries = entries))
        }
        if (WeekMath.monday(viewedWeek) != WeekMath.monday(today)) return ToggleDone.NeedsDate
        val entries = board.entries.toMutableList()
        entries[index] = entry.copy(doneOn = today)
        return ToggleDone.Checked(board.copy(entries = entries))
    }

    fun toggleMain(board: Board, index: Int): ToggleMain {
        val entry = board.entries.getOrNull(index) ?: return ToggleMain.Cap
        val plan = entry.planWeek ?: return ToggleMain.Cap
        if (!entry.main && BoardQueries.countMain(board, plan, skip = index) >= MAIN_TASK_CAP) return ToggleMain.Cap
        val entries = board.entries.toMutableList()
        entries[index] = entry.copy(main = !entry.main)
        return ToggleMain.Ok(board.copy(entries = entries))
    }

    fun clearJournal(board: Board): Board = board.copy(entries = emptyList(), demo = false)
}
