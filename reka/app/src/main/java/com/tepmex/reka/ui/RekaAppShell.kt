package com.tepmex.reka.ui

import android.content.pm.PackageManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AssistChip
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.tepmex.reka.domain.RuHyphen
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.tepmex.reka.ui.theme.RiverMark
import java.time.LocalDate

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RekaAppShell(factory: RekaViewModelFactory, modifier: Modifier = Modifier) {
    val viewModel: RekaViewModel = viewModel(factory = factory)
    val board by viewModel.board.collectAsStateWithLifecycle()
    val ui by viewModel.ui.collectAsStateWithLifecycle()
    val snackbar = remember { SnackbarHostState() }
    val context = LocalContext.current
    val today = LocalDate.now()
    val version = remember {
        context.packageManager.getPackageInfo(context.packageName, PackageManager.PackageInfoFlags.of(0)).versionName
            ?: "1.0"
    }
    LaunchedEffect(viewModel) {
        viewModel.notices.collect { snackbar.showSnackbar(it) }
    }
    val exportLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        context.contentResolver.openOutputStream(uri)?.use { stream ->
            stream.write(viewModel.exportText().toByteArray(Charsets.UTF_8))
        }
    }
    val importLauncher = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val text = context.contentResolver.openInputStream(uri)?.use { it.bufferedReader().readText() } ?: return@rememberLauncherForActivityResult
        viewModel.stageImport(text)
    }
    if (ui.editor != null) {
        BackHandler { viewModel.dismissEditor() }
    }
    Scaffold(
        modifier = modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 12.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                RiverMark()
                Text(
                    "РЕКА",
                    style = MaterialTheme.typography.titleLarge,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(start = 8.dp),
                )
                if (board.demo) {
                    AssistChip(
                        onClick = { viewModel.openEditor(Editor.Settings) },
                        label = { Text("Пример") },
                        modifier = Modifier.padding(start = 8.dp),
                    )
                }
                Spacer(Modifier.weight(1f))
                androidx.compose.material3.FilledTonalButton(onClick = {
                    viewModel.openEditor(Editor.Journal(planned = false, activityHint = -1, index = -1, markDone = false))
                }) { Text("Запись") }
                IconButton(onClick = { viewModel.openEditor(Editor.Settings) }) {
                    Icon(Icons.Filled.Settings, contentDescription = "Настройки")
                }
            }
        },
        bottomBar = {
            NavigationBar {
                Page.entries.forEach { page ->
                    NavigationBarItem(
                        selected = ui.page == page,
                        onClick = { viewModel.setPage(page) },
                        icon = { Icon(pageIcon(page), contentDescription = page.label) },
                        label = {
                            Text(
                                RuHyphen.mark(page.label),
                                style = MaterialTheme.typography.labelMedium.syllableWrap(),
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                        },
                    )
                }
            }
        },
    ) { padding ->
        Box(Modifier.padding(padding).fillMaxSize()) {
            val body = Modifier.fillMaxSize()
            when (ui.page) {
                Page.Map -> MapScreen(board, ui, viewModel, body)
                Page.Activities -> ActivitiesScreen(board, viewModel, body)
                Page.Week -> WeekScreen(board, ui, today, viewModel, body)
                Page.Retro -> RetroScreen(board, ui, viewModel, body)
            }
            EditorHost(
                board = board,
                ui = ui,
                today = today,
                viewModel = viewModel,
                onExport = { exportLauncher.launch(viewModel.exportName()) },
                onImport = { importLauncher.launch(arrayOf("application/json", "text/plain", "*/*")) },
                version = version,
            )
        }
    }
}
