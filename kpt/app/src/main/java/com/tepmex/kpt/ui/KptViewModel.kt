package com.tepmex.kpt.ui

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.createSavedStateHandle
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.CreationExtras
import com.tepmex.kpt.KptApp
import com.tepmex.kpt.data.ChainRepository
import com.tepmex.kpt.domain.Chain
import com.tepmex.kpt.domain.DiaryActions
import com.tepmex.kpt.domain.Draft
import com.tepmex.kpt.domain.SaveResult
import com.tepmex.kpt.domain.Step
import com.tepmex.kpt.domain.isPristine
import com.tepmex.kpt.settings.KptSettings
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

enum class SaveOutcome {
    Ignored,
    Advanced,
    Committed,
    Incomplete,
}

sealed interface Notice {
    data object Committed : Notice
    data class Incomplete(val letter: String) : Notice
    data object SaveFailed : Notice
    data object DeleteFailed : Notice
    data object Copied : Notice
    data object Deleted : Notice
}

class KptViewModel(
    private val savedState: SavedStateHandle,
    private val repository: ChainRepository,
    private val settings: KptSettings,
    private val clock: () -> Long = System::currentTimeMillis,
) : ViewModel() {
    private val _draft = MutableStateFlow(readDraft())
    val draft: StateFlow<Draft> = _draft.asStateFlow()

    val chains: StateFlow<List<Chain>> = repository.observe()
        .stateIn(viewModelScope, SharingStarted.Eagerly, emptyList())
    val chainsReady: StateFlow<Boolean> = repository.observe()
        .map { true }
        .stateIn(viewModelScope, SharingStarted.Eagerly, false)

    val haptic = settings.haptic
    val openKeyboard = settings.openKeyboard

    private val _notices = MutableSharedFlow<Notice>(extraBufferCapacity = 8)
    val notices = _notices.asSharedFlow()

    fun updateCurrent(value: String) {
        setDraft(DiaryActions.edit(_draft.value, value))
    }

    fun save(): SaveOutcome {
        return when (val result = DiaryActions.save(_draft.value)) {
            SaveResult.Blank -> SaveOutcome.Ignored
            is SaveResult.Advanced -> {
                setDraft(result.draft)
                SaveOutcome.Advanced
            }
            is SaveResult.NeedStep -> {
                setDraft(result.draft)
                _notices.tryEmit(Notice.Incomplete(result.step.name))
                SaveOutcome.Incomplete
            }
            is SaveResult.Ready -> {
                val snapshot = result.draft
                setDraft(DiaryActions.reset(snapshot))
                viewModelScope.launch {
                    try {
                        repository.insert(snapshot.slots, clock())
                        _notices.emit(Notice.Committed)
                    } catch (_: Exception) {
                        if (_draft.value.isPristine()) setDraft(snapshot)
                        _notices.emit(Notice.SaveFailed)
                    }
                }
                SaveOutcome.Committed
            }
        }
    }

    fun back(): Boolean = move(DiaryActions.back(_draft.value))

    fun forward(): Boolean = move(DiaryActions.forward(_draft.value))

    fun jump(index: Int): Boolean = move(DiaryActions.jump(_draft.value, index))

    fun resetDraft() {
        setDraft(DiaryActions.reset(_draft.value))
    }

    fun delete(id: Long) {
        viewModelScope.launch {
            try {
                repository.delete(id)
                _notices.emit(Notice.Deleted)
            } catch (_: Exception) {
                _notices.emit(Notice.DeleteFailed)
            }
        }
    }

    fun clearAll() {
        viewModelScope.launch {
            try {
                repository.deleteAll()
            } catch (_: Exception) {
                _notices.emit(Notice.DeleteFailed)
            }
        }
    }

    fun copied() {
        _notices.tryEmit(Notice.Copied)
    }

    fun setHaptic(value: Boolean) = settings.setHaptic(value)

    fun setOpenKeyboard(value: Boolean) = settings.setOpenKeyboard(value)

    private fun move(next: Draft?): Boolean {
        if (next == null) return false
        setDraft(next)
        return true
    }

    private fun setDraft(draft: Draft) {
        _draft.value = draft
        savedState[KEY_INDEX] = draft.index
        savedState[KEY_REACHED] = draft.reached
        savedState[KEY_EPOCH] = draft.epoch
        draft.slots.forEachIndexed { index, text ->
            savedState[slotKey(index)] = text
        }
    }

    private fun readDraft(): Draft {
        val size = Step.entries.size
        val slots = List(size) { index -> savedState.get<String>(slotKey(index)).orEmpty() }
        val reached = (savedState.get<Int>(KEY_REACHED) ?: 0).coerceIn(0, size - 1)
        val index = (savedState.get<Int>(KEY_INDEX) ?: 0).coerceIn(0, reached)
        val epoch = savedState.get<Int>(KEY_EPOCH) ?: 0
        return Draft(slots = slots, index = index, reached = reached, epoch = epoch)
    }

    companion object {
        private const val KEY_INDEX = "kpt_index"
        private const val KEY_REACHED = "kpt_reached"
        private const val KEY_EPOCH = "kpt_epoch"

        private fun slotKey(index: Int) = "kpt_slot_$index"
    }
}

class KptViewModelFactory(private val app: KptApp) : ViewModelProvider.Factory {
    override fun <T : ViewModel> create(modelClass: Class<T>, extras: CreationExtras): T {
        @Suppress("UNCHECKED_CAST")
        return KptViewModel(
            savedState = extras.createSavedStateHandle(),
            repository = app.repository,
            settings = app.settings,
        ) as T
    }
}
