package com.tepmex.reka.ui

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.CreationExtras
import androidx.lifecycle.createSavedStateHandle
import com.tepmex.reka.RekaApp
import com.tepmex.reka.data.BoardRepository
import com.tepmex.reka.data.Mutation
import com.tepmex.reka.domain.Board
import com.tepmex.reka.domain.BoardJson
import com.tepmex.reka.domain.BoardOps
import com.tepmex.reka.domain.DeleteNode
import com.tepmex.reka.domain.Focus
import com.tepmex.reka.domain.ImportOutcome
import com.tepmex.reka.domain.JournalEntry
import com.tepmex.reka.domain.RuDates
import com.tepmex.reka.domain.SaveActivity
import com.tepmex.reka.domain.SaveEntry
import com.tepmex.reka.domain.SaveValue
import com.tepmex.reka.domain.ToggleDone
import com.tepmex.reka.domain.ToggleMain
import com.tepmex.reka.domain.WeekMath
import java.time.LocalDate
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

enum class Page(val label: String) {
    Map("Карта"),
    Activities("Активности"),
    Week("Неделя"),
    Retro("Ретро"),
}

sealed interface Editor {
    data class ValueNode(val index: Int) : Editor
    data class DirectionNode(val index: Int) : Editor
    data class ActivityCard(val index: Int, val directionHint: Int) : Editor
    data class Journal(val planned: Boolean, val activityHint: Int, val index: Int, val markDone: Boolean) : Editor
    data object Settings : Editor
    data object ClearJournal : Editor
    data class ImportPreview(val activities: Int, val entries: Int) : Editor
}

data class UiState(
    val page: Page = Page.Map,
    val week: LocalDate,
    val focus: Focus = Focus.Direction(0),
    val weekLinksOnly: Boolean = false,
    val directionFilter: Int = -1,
    val mainOnly: Boolean = false,
    val doneSource: Int = 0,
    val editor: Editor? = null,
)

class RekaViewModel(
    private val repository: BoardRepository,
    private val savedState: SavedStateHandle,
    private val today: () -> LocalDate = { LocalDate.now() },
) : ViewModel() {
    val board: StateFlow<Board> = repository.board

    private val _ui = MutableStateFlow(readUi())
    val ui: StateFlow<UiState> = _ui.asStateFlow()

    private val _notices = MutableSharedFlow<String>(extraBufferCapacity = 1)
    val notices: SharedFlow<String> = _notices.asSharedFlow()

    private var pendingImport: Board? = null

    fun setPage(page: Page) = updateUi { it.copy(page = page) }

    fun select(focus: Focus, openMap: Boolean = false) = updateUi {
        it.copy(
            focus = focus,
            page = if (openMap) Page.Map else it.page,
            weekLinksOnly = if (openMap) false else it.weekLinksOnly,
        )
    }

    fun setWeekLinks(only: Boolean) = updateUi { it.copy(weekLinksOnly = only) }

    fun shiftWeek(days: Long) = updateUi { it.copy(week = WeekMath.shift(it.week, days)) }

    fun currentWeek() = updateUi { it.copy(week = WeekMath.monday(today())) }

    fun setFilter(filter: Int) = updateUi { it.copy(directionFilter = filter) }

    fun setMainOnly(only: Boolean) = updateUi { it.copy(mainOnly = only) }

    fun setDoneSource(source: Int) = updateUi { it.copy(doneSource = source) }

    fun openEditor(editor: Editor) = updateUi { it.copy(editor = editor) }

    fun editNode(focus: Focus) = updateUi {
        val editor = when (focus) {
            is Focus.Value -> Editor.ValueNode(focus.index)
            is Focus.Direction -> Editor.DirectionNode(focus.index)
        }
        it.copy(focus = focus, editor = editor)
    }

    fun dismissEditor() {
        pendingImport = null
        updateUi { it.copy(editor = null) }
    }

    fun exportName(): String = "reka-${today()}.json"

    fun exportText(): String = BoardJson.encode(repository.board.value)

    fun stageImport(text: String) {
        when (val outcome = BoardJson.import(text)) {
            is ImportOutcome.Ok -> {
                pendingImport = outcome.board
                updateUi {
                    it.copy(editor = Editor.ImportPreview(outcome.board.activities.size, outcome.board.entries.size))
                }
            }
            is ImportOutcome.TooManyMains -> notify(
                "Импорт отменён. На неделе с ${RuDates.dayMonth(outcome.week)} больше семи главных задач.",
            )
            ImportOutcome.Invalid -> notify(Copy.ImportInvalid)
        }
    }

    fun confirmImport() {
        val next = pendingImport ?: return
        pendingImport = null
        step({ Step(Mutation(next, Copy.Replaced)) }) {
            it.copy(
                editor = null,
                page = Page.Map,
                week = WeekMath.monday(today()),
                focus = Focus.Direction(0),
                weekLinksOnly = false,
                directionFilter = -1,
                mainOnly = false,
                doneSource = 0,
            )
        }
    }

    fun saveValue(index: Int, name: String) = step({ board ->
        when (val result = BoardOps.saveValue(board, index, name)) {
            is SaveValue.Ok -> Step(Mutation(result.board)) { ui ->
                val focus = if (index !in board.values.indices) Focus.Value(result.board.values.lastIndex) else ui.focus
                ui.copy(editor = null, focus = focus)
            }
            SaveValue.Blank -> Step(Mutation(board))
        }
    })

    fun deleteValue(index: Int) = step({ board ->
        when (val result = BoardOps.deleteValue(board, index)) {
            is DeleteNode.Ok -> Step(Mutation(result.board)) {
                it.copy(editor = null, focus = Focus.Direction(0), directionFilter = -1)
            }
            else -> Step(Mutation(board))
        }
    })

    fun saveDirection(index: Int, name: String, color: Int) = step({ board ->
        when (val result = BoardOps.saveDirection(board, index, name, color)) {
            is SaveValue.Ok -> Step(Mutation(result.board)) { ui ->
                val focus = if (index !in board.directions.indices) {
                    Focus.Direction(result.board.directions.lastIndex)
                } else {
                    ui.focus
                }
                ui.copy(editor = null, focus = focus)
            }
            SaveValue.Blank -> Step(Mutation(board))
        }
    })

    fun deleteDirection(index: Int) = step({ board ->
        when (val result = BoardOps.deleteDirection(board, index)) {
            is DeleteNode.Ok -> Step(Mutation(result.board)) {
                it.copy(editor = null, focus = Focus.Direction(0), directionFilter = -1)
            }
            else -> Step(Mutation(board))
        }
    })

    fun saveActivity(
        index: Int,
        name: String,
        direction: Int,
        nextAction: String,
        resume: String,
        values: List<Int>,
    ) = step({ board ->
        when (val result = BoardOps.saveActivity(board, index, name, direction, nextAction, resume, values)) {
            is SaveActivity.Ok -> Step(Mutation(result.board)) {
                it.copy(editor = null, focus = Focus.Direction(direction), weekLinksOnly = false)
            }
            SaveActivity.Blank -> Step(Mutation(board))
        }
    })

    fun deleteActivity(index: Int) = step({ board ->
        val next = BoardOps.deleteActivity(board, index)
        if (next == null) Step(Mutation(board)) else Step(Mutation(next)) { it.copy(editor = null) }
    })

    fun saveEntry(index: Int, draft: JournalEntry) = step({ board ->
        when (val result = BoardOps.saveEntry(board, index, draft)) {
            is SaveEntry.Ok -> {
                val notice = when {
                    index in board.entries.indices -> Copy.Updated
                    result.entry.planWeek != null -> Copy.AddedTodo
                    else -> Copy.AddedDone
                }
                Step(Mutation(result.board, notice)) { ui ->
                    ui.copy(
                        editor = null,
                        week = result.entry.planWeek ?: result.entry.doneOn?.let(WeekMath::monday) ?: ui.week,
                        directionFilter = -1,
                        doneSource = 0,
                        mainOnly = if (result.entry.planWeek != null && !result.entry.main) false else ui.mainOnly,
                    )
                }
            }
            SaveEntry.MainCap -> Step(Mutation(board, Copy.Cap))
            else -> Step(Mutation(board))
        }
    })

    fun deleteEntry(index: Int) = step({ board ->
        val next = BoardOps.deleteEntry(board, index)
        if (next == null) Step(Mutation(board)) else Step(Mutation(next)) { it.copy(editor = null) }
    })

    fun toggleStar(index: Int) = step({ board ->
        when (val result = BoardOps.toggleMain(board, index)) {
            is ToggleMain.Ok -> Step(Mutation(result.board))
            ToggleMain.Cap -> Step(Mutation(board, Copy.Cap))
        }
    })

    fun toggleCheck(index: Int) = step({ board ->
        when (val result = BoardOps.toggleDone(board, index, today(), _ui.value.week)) {
            is ToggleDone.Checked -> Step(Mutation(result.board, Copy.Checked))
            is ToggleDone.Cleared -> Step(Mutation(result.board, Copy.Unchecked))
            ToggleDone.NeedsDate -> {
                val entry = board.entries.getOrNull(index)
                Step(Mutation(board)) {
                    it.copy(editor = Editor.Journal(true, entry?.activity ?: -1, index, markDone = true))
                }
            }
        }
    })

    fun clearJournal() = step({ board ->
        Step(Mutation(BoardOps.clearJournal(board), Copy.Cleared)) {
            it.copy(
                editor = null,
                page = Page.Map,
                week = WeekMath.monday(today()),
                weekLinksOnly = false,
                directionFilter = -1,
                mainOnly = false,
                doneSource = 0,
            )
        }
    })

    private fun step(block: (Board) -> Step, follow: ((UiState) -> UiState)? = null) {
        viewModelScope.launch {
            try {
                var nextUi: (UiState) -> UiState = follow ?: { it }
                val mutation = repository.mutate { board ->
                    val planned = block(board)
                    if (follow == null) nextUi = planned.follow
                    planned.mutation
                }
                updateUi(nextUi)
                mutation.notice?.let { _notices.emit(it) }
            } catch (_: Exception) {
                _notices.emit(Copy.SaveFailed)
            }
        }
    }

    private fun notify(message: String) {
        viewModelScope.launch { _notices.emit(message) }
    }

    private fun updateUi(block: (UiState) -> UiState) {
        val next = block(_ui.value).let { state ->
            state.copy(focus = clamp(repository.board.value, state.focus))
        }
        _ui.value = next
        savedState["page"] = next.page.ordinal
        savedState["week"] = next.week.toEpochDay().toInt()
        savedState["focusValue"] = next.focus is Focus.Value
        savedState["focusIndex"] = when (val focus = next.focus) {
            is Focus.Value -> focus.index
            is Focus.Direction -> focus.index
        }
        savedState["weekLinksOnly"] = next.weekLinksOnly
        savedState["directionFilter"] = next.directionFilter
        savedState["mainOnly"] = next.mainOnly
        savedState["doneSource"] = next.doneSource
    }

    private fun readUi(): UiState {
        val week = savedState.get<Int>("week")?.let { LocalDate.ofEpochDay(it.toLong()) }
            ?: WeekMath.monday(today())
        val page = Page.entries.getOrElse(savedState.get<Int>("page") ?: 0) { Page.Map }
        val focusIndex = savedState.get<Int>("focusIndex") ?: 0
        val focus: Focus = if (savedState.get<Boolean>("focusValue") == true) {
            Focus.Value(focusIndex)
        } else {
            Focus.Direction(focusIndex)
        }
        return UiState(
            page = page,
            week = WeekMath.monday(week),
            focus = focus,
            weekLinksOnly = savedState.get<Boolean>("weekLinksOnly") == true,
            directionFilter = savedState.get<Int>("directionFilter") ?: -1,
            mainOnly = savedState.get<Boolean>("mainOnly") == true,
            doneSource = savedState.get<Int>("doneSource") ?: 0,
        )
    }

    private fun clamp(board: Board, focus: Focus): Focus = when (focus) {
        is Focus.Value -> if (focus.index in board.values.indices) focus else Focus.Direction(0)
        is Focus.Direction -> if (focus.index in board.directions.indices) focus else Focus.Direction(0)
    }

    private data class Step(
        val mutation: Mutation,
        val follow: (UiState) -> UiState = { it },
    )
}

class RekaViewModelFactory(private val app: RekaApp) : ViewModelProvider.Factory {
    override fun <T : ViewModel> create(modelClass: Class<T>, extras: CreationExtras): T {
        @Suppress("UNCHECKED_CAST")
        return RekaViewModel(app.repository, extras.createSavedStateHandle()) as T
    }
}
