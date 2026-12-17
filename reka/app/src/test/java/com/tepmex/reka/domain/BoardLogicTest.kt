package com.tepmex.reka.domain

import com.tepmex.reka.data.BoardRepository
import java.nio.file.Files
import java.time.LocalDate
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BoardLogicTest {
    private val thursday = LocalDate.of(2026, 12, 17)
    private val monday = LocalDate.of(2026, 12, 14)

    @Test
    fun weekStartsOnMondayAndContainsThatWeekOnly() {
        assertEquals(monday, WeekMath.monday(thursday))
        assertEquals(monday, WeekMath.monday(monday))
        assertTrue(WeekMath.inWeek(thursday, monday))
        assertFalse(WeekMath.inWeek(monday.minusDays(1), monday))
        assertFalse(WeekMath.inWeek(monday.plusDays(7), monday))
        assertEquals(monday.plusDays(7), WeekMath.shift(thursday, 7))
    }

    @Test
    fun demoOnThursdayPlansTheCurrentWeekAndMarksTwoMains() {
        val board = DemoBoard.create(thursday)
        assertTrue(board.demo)
        assertEquals(6, board.values.size)
        assertEquals(7, board.directions.size)
        assertEquals(16, board.activities.size)
        assertEquals(2, BoardQueries.countMain(board, monday))
        val lists = BoardQueries.weekLists(board, thursday, -1, false, 0)
        assertEquals(4, lists.todo.size)
        assertEquals(4, lists.done.size)
        assertEquals(3, lists.unplannedDone.size)
        assertEquals("Глава 1, абзац 4. Проверить чтение 行 в контексте.", board.activities[1].resume)
    }

    @Test
    fun demoOnMondayUsesTodayWhenYesterdayIsLastWeek() {
        val board = DemoBoard.create(monday)
        assertEquals(monday, board.entries[2].doneOn)
        assertEquals(monday, board.entries[5].doneOn)
    }

    @Test
    fun streamsSplitACardAcrossItsLinksAndFollowTheSelection() {
        val board = DemoBoard.create(thursday)
        val ribbons = BoardQueries.ribbons(board, monday, false, Focus.Direction(0))
        val chinese = ribbons.filter { it.direction == 0 }
        assertEquals(listOf(0, 3, 4), chinese.map { it.value })
        assertTrue(chinese.all { it.directionSlots == 3 && it.active })
        val curiosity = ribbons.filter { it.value == 4 }
        assertTrue(curiosity.size > 1)
        assertTrue(curiosity.all { it.valueSlots == curiosity.size })
        val valueFocus = BoardQueries.ribbons(board, monday, false, Focus.Value(4))
        assertTrue(valueFocus.filter { it.value == 4 }.all { it.active })
        assertTrue(valueFocus.filter { it.value != 4 }.none { it.active })
    }

    @Test
    fun weekFilterKeepsActivitiesThatWereDone() {
        val board = DemoBoard.create(thursday)
        assertTrue(BoardQueries.activityLive(board, 1, monday, true))
        assertFalse(BoardQueries.activityLive(board, 0, monday, true))
        assertEquals(listOf(3, 4), BoardQueries.links(board, 0, monday, true))
        assertTrue(BoardQueries.directionDimmed(board, 2, monday, true))
        val pulse = BoardQueries.pulse(board, monday)
        assertEquals(4, pulse.done)
        assertEquals(3, pulse.unplanned)
        assertEquals(0, pulse.unlinked)
    }

    @Test
    fun starStopsAtSevenIncludingDoneTasks() {
        val board = DemoBoard.create(thursday)
        val filled = (0 until 5).fold(board) { current, _ ->
            val saved = BoardOps.saveEntry(
                current,
                -1,
                JournalEntry("Ещё", -1, monday, null, main = true, emoji = ""),
            ) as SaveEntry.Ok
            saved.board
        }
        assertEquals(7, BoardQueries.countMain(filled, monday))
        assertTrue(BoardOps.saveEntry(filled, -1, JournalEntry("Лишняя", -1, monday, null, true, "")) is SaveEntry.MainCap)
        assertTrue(BoardOps.toggleMain(filled, 1) is ToggleMain.Cap)
        val cleared = (BoardOps.toggleMain(filled, 0) as ToggleMain.Ok).board
        assertEquals(6, BoardQueries.countMain(cleared, monday))
    }

    @Test
    fun checkOnTheOpenWeekWritesTodayAndAnotherWeekAsksForADate() {
        val board = DemoBoard.create(thursday)
        val checked = BoardOps.toggleDone(board, 0, thursday, monday) as ToggleDone.Checked
        assertEquals(thursday, checked.board.entries[0].doneOn)
        val cleared = BoardOps.toggleDone(checked.board, 0, thursday, monday) as ToggleDone.Cleared
        assertEquals(null, cleared.board.entries[0].doneOn)
        assertTrue(BoardOps.toggleDone(board, 0, thursday, monday.plusDays(7)) is ToggleDone.NeedsDate)
    }

    @Test
    fun retrospectiveSeparatesIntentionsFromFacts() {
        val board = DemoBoard.create(thursday)
        val retro = BoardQueries.retro(board, monday)
        assertEquals(4, retro.intentions.size)
        assertEquals(listOf(2), retro.fulfilled)
        assertEquals(listOf(0, 1, 3), retro.unfinished)
        assertTrue(retro.doneElsewhere.isEmpty())
        assertEquals(3, retro.unplanned.size)
        assertEquals(1, retro.fromThisPlan.size)
        assertTrue(4 in retro.valuesInFact)
        val work = retro.directions.first { it.direction == 1 }
        assertEquals(2, work.intentions)
        assertEquals(1, work.facts)
    }

    @Test
    fun deleteRemapsLaterIndexesAndBlocksALinkedNode() {
        val board = DemoBoard.create(thursday)
        assertTrue(BoardOps.deleteValue(board, 4) is DeleteNode.Busy)
        assertTrue(BoardOps.deleteDirection(board, 0) is DeleteNode.Busy)
        val small = Board(
            values = listOf(ValueNode("А", "spark"), ValueNode("Б", "spark"), ValueNode("В", "spark")),
            directions = listOf(
                DirectionNode("Первое", "book", 0),
                DirectionNode("Пустое", "book", 1),
                DirectionNode("Третье", "book", 2),
            ),
            activities = listOf(ActivityCard("Дело", 2, "Шаг", "", listOf(0, 2))),
            entries = emptyList(),
            demo = false,
        )
        val removedValue = (BoardOps.deleteValue(small, 1) as DeleteNode.Ok).board
        assertEquals(listOf(0, 1), removedValue.activities.single().values)
        val removedDirection = (BoardOps.deleteDirection(small, 1) as DeleteNode.Ok).board
        assertEquals(1, removedDirection.activities.single().direction)
        val dropped = BoardOps.deleteActivity(board, 1)!!
        assertEquals(-1, dropped.entries.first { it.text.startsWith("Нашёл") }.activity)
        assertEquals(15, dropped.activities.size)
        assertEquals(2, dropped.entries.first { it.text.startsWith("Познакомиться") }.activity)
    }

    @Test
    fun jsonRoundTripKeepsTheBoardAndRefusesAnEighthMain() {
        val board = DemoBoard.create(thursday).copy(demo = false)
        val restored = (BoardJson.import(BoardJson.encode(board)) as ImportOutcome.Ok).board
        assertEquals(board, restored)
        val wednesday = """
            {"v":[{"n":"А","k":"spark"}],"s":[{"n":"Б","k":"book","c":2}],"a":[],"r":[
              {"t":"Среда","a":-1,"p":"2026-12-16","d":"","main":true,"emoji":""}
            ]}
        """.trimIndent()
        val imported = (BoardJson.import(wednesday) as ImportOutcome.Ok).board
        assertEquals(monday, imported.entries.single().planWeek)
        val eight = buildString {
            append("""{"v":[{"n":"А","k":"spark"}],"s":[{"n":"Б","k":"book","c":0}],"a":[],"r":[""")
            repeat(8) { index ->
                if (index > 0) append(',')
                append("""{"t":"$index","a":-1,"p":"2026-12-14","d":"","main":true}""")
            }
            append("]}")
        }
        val refused = BoardJson.import(eight) as ImportOutcome.TooManyMains
        assertEquals(monday, refused.week)
        assertTrue(BoardJson.import("{") is ImportOutcome.Invalid)
    }

    @Test
    fun clearJournalDropsTheExampleFlagAndKeepsTheMap() {
        val cleared = BoardOps.clearJournal(DemoBoard.create(thursday))
        assertTrue(cleared.entries.isEmpty())
        assertFalse(cleared.demo)
        assertEquals(16, cleared.activities.size)
    }

    @Test
    fun repositorySeedsTheExampleAndReplacesABrokenFile() = runTest {
        val dir = Files.createTempDirectory("reka").toFile()
        val file = dir.resolve("reka-board.json")
        val repository = BoardRepository(file) { thursday }
        assertTrue(repository.board.value.demo)
        assertTrue(file.exists())
        file.writeText("nope")
        val again = BoardRepository(file) { thursday }
        assertTrue(again.board.value.demo)
        assertTrue(dir.resolve("reka-board.bad.json").exists())
        val changed = again.mutate { board ->
            com.tepmex.reka.data.Mutation(BoardOps.clearJournal(board), "ok")
        }
        assertEquals("ok", changed.notice)
        assertFalse(again.board.value.demo)
        val reloaded = BoardRepository(file) { thursday }
        assertFalse(reloaded.board.value.demo)
        assertTrue(reloaded.board.value.entries.isEmpty())
    }
}
