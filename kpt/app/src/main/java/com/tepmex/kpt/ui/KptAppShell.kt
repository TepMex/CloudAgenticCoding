package com.tepmex.kpt.ui

import android.view.HapticFeedbackConstants
import androidx.activity.compose.BackHandler
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.tepmex.kpt.R
import com.tepmex.kpt.domain.CenterAction
import com.tepmex.kpt.domain.DiaryActions
import com.tepmex.kpt.domain.Routes
import com.tepmex.kpt.domain.Tab
import com.tepmex.kpt.domain.centerAction
import com.tepmex.kpt.domain.tabForRoute

@Composable
fun KptAppShell(
    factory: KptViewModelFactory,
    modifier: Modifier = Modifier,
    viewModel: KptViewModel = viewModel(factory = factory),
) {
    val nav = rememberNavController()
    val snackbar = remember { SnackbarHostState() }
    val context = LocalContext.current
    val view = LocalView.current
    val backStack by nav.currentBackStackEntryAsState()
    val tab = tabForRoute(backStack?.destination?.route)
    val draft by viewModel.draft.collectAsStateWithLifecycle()
    val hapticOn by viewModel.haptic.collectAsStateWithLifecycle()
    val center = centerAction(tab, draft)
    val backEnabled = tab == Tab.Capture && DiaryActions.canBack(draft)
    val forwardEnabled = tab == Tab.Capture && DiaryActions.canForward(draft)

    BackHandler(enabled = tab != Tab.Capture || backEnabled) {
        if (tab == Tab.Capture) viewModel.back() else nav.openTab(Routes.CAPTURE)
    }

    LaunchedEffect(viewModel) {
        viewModel.notices.collect { notice ->
            val text = when (notice) {
                Notice.Committed -> context.getString(R.string.notice_committed)
                is Notice.Incomplete -> context.getString(R.string.notice_incomplete, notice.letter)
                Notice.SaveFailed -> context.getString(R.string.notice_save_failed)
                Notice.DeleteFailed -> context.getString(R.string.notice_delete_failed)
                Notice.Copied -> context.getString(R.string.notice_copied)
                Notice.Deleted -> context.getString(R.string.notice_deleted)
            }
            snackbar.showSnackbar(text)
        }
    }

    Scaffold(
        modifier = modifier.imePadding(),
        snackbarHost = { SnackbarHost(snackbar) },
        bottomBar = {
            KptBottomBar(
                tab = tab,
                center = center,
                backEnabled = backEnabled,
                forwardEnabled = forwardEnabled,
                onChains = { nav.openTab(Routes.CHAINS) },
                onBack = { viewModel.back() },
                onCenter = {
                    when (center) {
                        CenterAction.Save, CenterAction.Finish -> {
                            val outcome = viewModel.save()
                            if (
                                hapticOn &&
                                (outcome == SaveOutcome.Advanced || outcome == SaveOutcome.Committed)
                            ) {
                                view.performHapticFeedback(HapticFeedbackConstants.CONFIRM)
                            }
                        }
                        CenterAction.OpenCapture -> nav.openTab(Routes.CAPTURE)
                        CenterAction.SaveDisabled, CenterAction.FinishDisabled -> Unit
                    }
                },
                onForward = { viewModel.forward() },
                onSettings = { nav.openTab(Routes.SETTINGS) },
            )
        },
    ) { padding ->
        NavHost(
            navController = nav,
            startDestination = Routes.CAPTURE,
            modifier = Modifier
                .fillMaxSize()
                .padding(padding),
            enterTransition = { EnterTransition.None },
            exitTransition = { ExitTransition.None },
            popEnterTransition = { EnterTransition.None },
            popExitTransition = { ExitTransition.None },
        ) {
            composable(Routes.CAPTURE) { CaptureScreen(viewModel = viewModel) }
            composable(Routes.CHAINS) { ChainsScreen(viewModel = viewModel) }
            composable(Routes.SETTINGS) { SettingsScreen(viewModel = viewModel) }
        }
    }
}

private fun NavHostController.openTab(route: String) {
    if (currentDestination?.route == route) return
    navigate(route) {
        popUpTo(graph.findStartDestination().id) { saveState = true }
        launchSingleTop = true
        restoreState = true
    }
}
