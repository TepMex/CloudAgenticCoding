package com.tepmex.konturdnya.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.tepmex.konturdnya.data.CatalogSnapshot
import com.tepmex.konturdnya.data.KonturRepository
import com.tepmex.konturdnya.data.SlotWrite
import com.tepmex.konturdnya.domain.DayGrid
import com.tepmex.konturdnya.domain.DayPolicy
import com.tepmex.konturdnya.domain.JournalTable
import com.tepmex.konturdnya.domain.SlotContent
import com.tepmex.konturdnya.domain.SlotRow
import com.tepmex.konturdnya.domain.ValueNameCheck
import com.tepmex.konturdnya.domain.ValueRef
import com.tepmex.konturdnya.mi.AuthException
import com.tepmex.konturdnya.mi.BrowserLoginCancelledException
import com.tepmex.konturdnya.mi.BrowserLoginSession
import com.tepmex.konturdnya.mi.BrowserLoginTimeoutException
import com.tepmex.konturdnya.mi.CaptchaRequiredException
import com.tepmex.konturdnya.mi.DeviceUntrustedException
import com.tepmex.konturdnya.mi.NotificationUrlRequiredException
import com.tepmex.konturdnya.ui.login.LoginStep
import com.tepmex.konturdnya.ui.login.LoginUiState
import java.time.LocalDate
import java.time.ZoneId
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

sealed interface LoginNavEvent {
    data class OpenBrowser(val url: String) : LoginNavEvent
    data class OpenWebView(val url: String, val cookieMode: Boolean = false) : LoginNavEvent
    data object CloseWebView : LoginNavEvent
}

data class Banner(
    val message: String? = null,
    val error: String? = null,
)

data class JournalUiState(
    val loading: Boolean = true,
    val syncing: Boolean = false,
    val dates: List<String> = emptyList(),
    val selectedDate: String? = null,
    val editable: Boolean = false,
    val olderDate: String? = null,
    val newerDate: String? = null,
    val dateLabel: String = "",
    val wakeLabel: String = "",
    val rows: List<SlotRow> = emptyList(),
    val activities: List<String> = emptyList(),
    val values: List<ValueRef> = emptyList(),
    val message: String? = null,
    val error: String? = null,
) {
    val hasDay: Boolean get() = selectedDate != null
}

@OptIn(ExperimentalCoroutinesApi::class)
class JournalViewModel(
    private val repository: KonturRepository,
    private val zone: ZoneId = ZoneId.systemDefault(),
) : ViewModel() {
    private val _signedIn = MutableStateFlow(repository.isSignedIn())
    val signedIn = _signedIn.asStateFlow()

    private val _login = MutableStateFlow(LoginUiState())
    val login = _login.asStateFlow()

    private val _nav = MutableSharedFlow<LoginNavEvent>(extraBufferCapacity = 4)
    val navEvents = _nav.asSharedFlow()

    private val selection = MutableStateFlow<String?>(null)
    private val syncing = MutableStateFlow(false)
    private val banner = MutableStateFlow(Banner())

    private var browserJob: Job? = null
    private var syncJob: Job? = null
    private var activeSession: BrowserLoginSession? = null

    val ui = combine(repository.observeCatalog(), selection) { catalog, picked ->
        catalog to picked
    }.flatMapLatest { (catalog, picked) ->
        val latest = DayPolicy.latest(catalog.days.map { it.localDate })
        val selected = picked?.takeIf { date -> catalog.days.any { it.localDate == date } } ?: latest
        if (selected == null) {
            flowOf(assemble(catalog, null, emptyMap()))
        } else {
            repository.observeDaySlots(selected).map { slots ->
                assemble(catalog, selected, slots)
            }
        }
    }.combine(syncing) { state, busy ->
        state.copy(syncing = busy)
    }.combine(banner) { state, note ->
        state.copy(message = note.message, error = note.error)
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), JournalUiState())

    init {
        if (_signedIn.value) sync(manual = false)
    }

    fun showDate(iso: String) {
        selection.value = iso
    }

    fun setActivity(date: String, index: Int, raw: String) {
        viewModelScope.launch {
            when (repository.setActivity(date, index, raw)) {
                SlotWrite.Ok -> Unit
                SlotWrite.Archived -> flashError("Архивный день нельзя править")
                SlotWrite.TooLong -> flashError("Слишком длинное название")
                SlotWrite.MissingDay -> flashError("Сначала синхронизируйте пробуждение")
            }
        }
    }

    fun setValues(date: String, index: Int, valueIds: Set<Long>) {
        viewModelScope.launch {
            when (repository.setValues(date, index, valueIds)) {
                SlotWrite.Archived -> flashError("Архивный день нельзя править")
                SlotWrite.MissingDay -> flashError("Сначала синхронизируйте пробуждение")
                else -> Unit
            }
        }
    }

    suspend fun addValue(raw: String): ValueNameCheck = repository.addValue(raw)

    suspend fun renameValue(id: Long, raw: String): ValueNameCheck = repository.renameValue(id, raw)

    fun deleteValue(id: Long) {
        viewModelScope.launch { repository.deleteValue(id) }
    }

    suspend fun dayMarkdown(date: String): String = repository.markdownFor(date, zone)

    suspend fun allMarkdown(): String = repository.markdownAll(zone)

    fun flash(message: String) {
        banner.value = Banner(message = message)
    }

    fun flashError(message: String) {
        banner.value = Banner(error = message)
    }

    fun consumeBanner() {
        banner.value = Banner()
    }

    fun sync(manual: Boolean = true) {
        if (syncJob?.isActive == true) return
        syncJob = viewModelScope.launch {
            syncing.value = true
            if (manual) banner.value = Banner()
            try {
                val outcome = repository.syncWake(zone = zone)
                if (manual) {
                    selection.value = outcome.localDate
                    banner.value = Banner(message = "Синхронизировано")
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: AuthException) {
                banner.value = Banner(error = e.message ?: "Нет входа")
                if (e.message?.contains("входа", ignoreCase = true) == true ||
                    e.message?.contains("Not signed in", ignoreCase = true) == true
                ) {
                    _signedIn.value = false
                }
            } catch (e: Exception) {
                banner.value = Banner(error = e.message ?: "Не удалось синхронизировать")
            } finally {
                syncing.value = false
            }
        }
    }

    fun onUsernameChange(value: String) = _login.update { it.copy(username = value, error = null) }
    fun onPasswordChange(value: String) = _login.update { it.copy(password = value, error = null) }
    fun onRegionChange(value: String) = _login.update { it.copy(region = value) }
    fun onSmsCodeChange(value: String) = _login.update { it.copy(smsCode = value, error = null) }

    fun togglePasswordForm() = _login.update {
        it.copy(showPasswordForm = !it.showPasswordForm, error = null)
    }

    fun backToCredentials() = _login.update {
        it.copy(step = LoginStep.Credentials, smsCode = "", error = null, busy = false)
    }

    fun startBrowserSignIn() = startInteractiveSignIn(useWebView = false)

    fun startWebViewSignIn() = startInteractiveSignIn(useWebView = true)

    fun cancelBrowserSignIn() {
        browserJob?.cancel()
        browserJob = null
        activeSession = null
        _nav.tryEmit(LoginNavEvent.CloseWebView)
        _login.update { it.copy(busy = false, waitingBrowser = false, statusMessage = null, error = null) }
    }

    fun onWebViewCookies(passToken: String, userId: String, deviceId: String) {
        val region = _login.value.region
        viewModelScope.launch {
            _login.update { it.copy(busy = true, waitingBrowser = false, error = null, statusMessage = "Обмен токенов Xiaomi…") }
            try {
                repository.loginWithPassToken(passToken, userId, region, deviceId)
                onSignedIn(region)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _login.update { it.copy(busy = false, error = e.message ?: "Не удалось завершить вход") }
            }
        }
    }

    fun onWebViewCancelled() {
        if (_login.value.waitingBrowser) {
            cancelBrowserSignIn()
            _login.update { it.copy(error = "Вход отменён") }
        }
    }

    fun submitCredentials() {
        val state = _login.value
        viewModelScope.launch {
            _login.update { it.copy(busy = true, error = null) }
            try {
                repository.login(state.username.trim(), state.password, state.region)
                onSignedIn(state.region)
            } catch (e: NotificationUrlRequiredException) {
                _login.update {
                    it.copy(busy = true, waitingBrowser = true, statusMessage = "Xiaomi просит дополнительную проверку…", error = null)
                }
                _nav.emit(LoginNavEvent.OpenWebView(e.notificationUrl, cookieMode = true))
                _login.update { it.copy(busy = false) }
            } catch (_: DeviceUntrustedException) {
                try {
                    val phone = repository.sendSmsCode()
                    _login.update {
                        it.copy(busy = false, step = LoginStep.SmsCode, maskedPhone = phone, error = null)
                    }
                } catch (_: CaptchaRequiredException) {
                    _login.update {
                        it.copy(busy = false, error = "Нужна капча. Войдите через браузер.")
                    }
                } catch (e: Exception) {
                    _login.update { it.copy(busy = false, error = e.message ?: "Не удалось отправить SMS") }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _login.update { it.copy(busy = false, error = e.message ?: "Не удалось войти") }
            }
        }
    }

    fun submitSms() {
        val code = _login.value.smsCode.trim()
        viewModelScope.launch {
            _login.update { it.copy(busy = true, error = null) }
            try {
                repository.confirmSms(code)
                onSignedIn(_login.value.region)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _login.update { it.copy(busy = false, error = e.message ?: "Неверный код") }
            }
        }
    }

    fun signOut() {
        cancelBrowserSignIn()
        syncJob?.cancel()
        repository.signOut()
        _signedIn.value = false
        selection.value = null
        banner.value = Banner()
        _login.value = LoginUiState()
    }

    private fun onSignedIn(region: String) {
        _signedIn.value = true
        activeSession = null
        _login.update { LoginUiState(region = region) }
        sync(manual = false)
    }

    private fun startInteractiveSignIn(useWebView: Boolean) {
        val region = _login.value.region
        browserJob?.cancel()
        browserJob = viewModelScope.launch {
            _login.update {
                it.copy(busy = true, waitingBrowser = true, error = null, statusMessage = "Открываем вход Xiaomi…")
            }
            try {
                val session = repository.startBrowserLogin()
                activeSession = session
                if (useWebView) {
                    _nav.emit(LoginNavEvent.OpenWebView(session.loginUrl, cookieMode = false))
                } else {
                    _nav.emit(LoginNavEvent.OpenBrowser(session.loginUrl))
                }
                _login.update {
                    it.copy(
                        statusMessage = if (useWebView) {
                            "Завершите вход во встроенном браузере…"
                        } else {
                            "Завершите вход в браузере и вернитесь сюда…"
                        },
                    )
                }
                repository.completeBrowserLogin(session, region)
                _nav.emit(LoginNavEvent.CloseWebView)
                onSignedIn(region)
            } catch (e: CancellationException) {
                throw e
            } catch (_: BrowserLoginCancelledException) {
                _login.update {
                    it.copy(busy = false, waitingBrowser = false, statusMessage = null, error = "Вход отменён")
                }
            } catch (e: BrowserLoginTimeoutException) {
                _nav.emit(LoginNavEvent.CloseWebView)
                _login.update {
                    it.copy(busy = false, waitingBrowser = false, statusMessage = null, error = e.message ?: "Время входа истекло")
                }
            } catch (e: Exception) {
                _nav.emit(LoginNavEvent.CloseWebView)
                _login.update {
                    it.copy(busy = false, waitingBrowser = false, statusMessage = null, error = e.message ?: "Не удалось войти")
                }
            } finally {
                activeSession = null
                browserJob = null
            }
        }
    }

    private fun assemble(
        catalog: CatalogSnapshot,
        selected: String?,
        slots: Map<Int, SlotContent>,
    ): JournalUiState {
        val dates = catalog.days.map { it.localDate }.sortedDescending()
        val day = catalog.days.firstOrNull { it.localDate == selected }
        val editable = selected != null && DayPolicy.isEditable(selected, dates)
        val index = if (selected == null) -1 else dates.indexOf(selected)
        val date = selected?.let(LocalDate::parse)
        val label = when {
            date == null -> ""
            editable -> "${DayGrid.formatDayTitle(date)} · сегодня"
            else -> DayGrid.formatDayTitle(date)
        }
        return JournalUiState(
            loading = false,
            dates = dates,
            selectedDate = selected,
            editable = editable,
            olderDate = if (index >= 0) dates.getOrNull(index + 1) else null,
            newerDate = if (index > 0) dates[index - 1] else null,
            dateLabel = label,
            wakeLabel = if (day == null) "" else "Пробуждение ${DayGrid.formatClock(day.wakeEpochSec, zone)} · 16 часов",
            rows = if (day == null) emptyList() else JournalTable.rows(day.wakeEpochSec, zone, slots, catalog.values),
            activities = catalog.activities,
            values = catalog.values,
        )
    }
}

class JournalViewModelFactory(
    private val repository: KonturRepository,
) : ViewModelProvider.Factory {
    @Suppress("UNCHECKED_CAST")
    override fun <T : ViewModel> create(modelClass: Class<T>): T {
        if (modelClass.isAssignableFrom(JournalViewModel::class.java)) {
            return JournalViewModel(repository) as T
        }
        error("Unknown ViewModel: ${modelClass.name}")
    }
}
