package com.tepmex.konturdnya.ui

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.tepmex.konturdnya.ui.journal.JournalScreen
import com.tepmex.konturdnya.ui.login.LoginScreen
import com.tepmex.konturdnya.ui.login.XiaomiAuthWebActivity
import com.tepmex.konturdnya.ui.login.XiaomiBrowserAuth
import com.tepmex.konturdnya.ui.settings.SettingsScreen
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

private enum class Page { Journal, Settings }

@Composable
fun KonturAppShell(
    factory: JournalViewModelFactory,
    modifier: Modifier = Modifier,
) {
    val vm: JournalViewModel = viewModel(factory = factory)
    val signedIn by vm.signedIn.collectAsStateWithLifecycle()
    val login by vm.login.collectAsStateWithLifecycle()
    val journal by vm.ui.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val snackbar = remember { SnackbarHostState() }
    var page by remember { mutableStateOf(Page.Journal) }

    val webLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        when (result.resultCode) {
            Activity.RESULT_OK -> {
                val data = result.data
                val pass = data?.getStringExtra(XiaomiAuthWebActivity.EXTRA_PASS_TOKEN).orEmpty()
                val userId = data?.getStringExtra(XiaomiAuthWebActivity.EXTRA_USER_ID).orEmpty()
                val deviceId = data?.getStringExtra(XiaomiAuthWebActivity.EXTRA_DEVICE_ID).orEmpty()
                if (pass.isNotBlank() && userId.isNotBlank()) {
                    vm.onWebViewCookies(pass, userId, deviceId)
                }
            }
            XiaomiAuthWebActivity.RESULT_LONG_POLL_DONE -> Unit
            else -> vm.onWebViewCancelled()
        }
    }

    val exportLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.CreateDocument("text/markdown"),
    ) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        scope.launch {
            try {
                val text = vm.allMarkdown()
                val stream = context.contentResolver.openOutputStream(uri)
                if (stream == null) {
                    vm.flashError("Не удалось открыть файл")
                } else {
                    stream.use { it.write(text.toByteArray(Charsets.UTF_8)) }
                    vm.flash("Файл сохранён")
                }
            } catch (e: Exception) {
                vm.flashError(e.message ?: "Не удалось сохранить файл")
            }
        }
    }

    LaunchedEffect(vm) {
        vm.navEvents.collectLatest { event ->
            when (event) {
                is LoginNavEvent.OpenBrowser -> XiaomiBrowserAuth.openCustomTab(context, event.url)
                is LoginNavEvent.OpenWebView -> {
                    val mode = if (event.cookieMode) {
                        XiaomiAuthWebActivity.MODE_COOKIE
                    } else {
                        XiaomiAuthWebActivity.MODE_LONG_POLL
                    }
                    webLauncher.launch(XiaomiAuthWebActivity.intent(context, event.url, mode))
                }
                LoginNavEvent.CloseWebView -> XiaomiAuthWebActivity.finishIfOpen()
            }
        }
    }

    LaunchedEffect(journal.message, journal.error) {
        val text = journal.error ?: journal.message ?: return@LaunchedEffect
        snackbar.showSnackbar(text)
        vm.consumeBanner()
    }

    Scaffold(
        modifier = modifier,
        snackbarHost = { SnackbarHost(snackbar) },
    ) { padding ->
        if (!signedIn) {
            LoginScreen(
                state = login,
                onUsernameChange = vm::onUsernameChange,
                onPasswordChange = vm::onPasswordChange,
                onRegionChange = vm::onRegionChange,
                onSmsCodeChange = vm::onSmsCodeChange,
                onSignInBrowser = vm::startBrowserSignIn,
                onSignInWebView = vm::startWebViewSignIn,
                onCancelBrowser = vm::cancelBrowserSignIn,
                onTogglePasswordForm = vm::togglePasswordForm,
                onSubmitCredentials = vm::submitCredentials,
                onSubmitSms = vm::submitSms,
                onBackToCredentials = vm::backToCredentials,
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
            )
        } else if (page == Page.Settings) {
            SettingsScreen(
                values = journal.values,
                hasJournals = journal.hasDay,
                onBack = { page = Page.Journal },
                onAddValue = vm::addValue,
                onRenameValue = vm::renameValue,
                onDeleteValue = vm::deleteValue,
                onCopyAll = {
                    scope.launch {
                        copyText(context.getSystemService(ClipboardManager::class.java), vm.allMarkdown())
                        vm.flash("Все журналы скопированы")
                    }
                },
                onExport = { exportLauncher.launch("kontur-dnya.md") },
                onSignOut = {
                    page = Page.Journal
                    vm.signOut()
                },
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
            )
        } else {
            JournalScreen(
                state = journal,
                onShowDate = vm::showDate,
                onSync = { vm.sync(manual = true) },
                onOpenSettings = { page = Page.Settings },
                onCopyDay = {
                    val date = journal.selectedDate ?: return@JournalScreen
                    scope.launch {
                        val text = vm.dayMarkdown(date)
                        if (text.isBlank()) return@launch
                        copyText(context.getSystemService(ClipboardManager::class.java), text)
                        vm.flash("Журнал дня скопирован")
                    }
                },
                onActivity = { index, name ->
                    val date = journal.selectedDate ?: return@JournalScreen
                    vm.setActivity(date, index, name)
                },
                onValues = { index, ids ->
                    val date = journal.selectedDate ?: return@JournalScreen
                    vm.setValues(date, index, ids)
                },
                modifier = Modifier
                    .fillMaxSize()
                    .padding(padding),
            )
        }
    }
}

private fun copyText(clipboard: ClipboardManager, text: String) {
    clipboard.setPrimaryClip(ClipData.newPlainText("Контур дня", text))
}
