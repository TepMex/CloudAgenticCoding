package com.tepmex.kpt.domain

enum class Tab {
    Chains,
    Capture,
    Settings,
}

enum class CenterAction {
    Save,
    SaveDisabled,
    Finish,
    FinishDisabled,
    OpenCapture,
}

object Routes {
    const val CAPTURE = "capture"
    const val CHAINS = "chains"
    const val SETTINGS = "settings"
}

fun centerAction(tab: Tab, draft: Draft): CenterAction {
    if (tab != Tab.Capture) return CenterAction.OpenCapture
    val blank = draft.slots.getOrElse(draft.index) { "" }.isBlank()
    val last = draft.index == Step.entries.lastIndex
    return when {
        last && blank -> CenterAction.FinishDisabled
        last -> CenterAction.Finish
        blank -> CenterAction.SaveDisabled
        else -> CenterAction.Save
    }
}

fun tabForRoute(route: String?): Tab = when (route) {
    Routes.CHAINS -> Tab.Chains
    Routes.SETTINGS -> Tab.Settings
    else -> Tab.Capture
}
