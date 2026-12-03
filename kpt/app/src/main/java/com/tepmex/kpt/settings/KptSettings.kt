package com.tepmex.kpt.settings

import android.content.Context
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class KptSettings(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    private val _haptic = MutableStateFlow(prefs.getBoolean(KEY_HAPTIC, true))
    val haptic: StateFlow<Boolean> = _haptic.asStateFlow()

    private val _openKeyboard = MutableStateFlow(prefs.getBoolean(KEY_KEYBOARD, true))
    val openKeyboard: StateFlow<Boolean> = _openKeyboard.asStateFlow()

    fun setHaptic(value: Boolean) = write(KEY_HAPTIC, value, _haptic)

    fun setOpenKeyboard(value: Boolean) = write(KEY_KEYBOARD, value, _openKeyboard)

    private fun write(key: String, value: Boolean, flow: MutableStateFlow<Boolean>) {
        prefs.edit().putBoolean(key, value).apply()
        flow.value = value
    }

    companion object {
        private const val PREFS = "kpt_settings"
        private const val KEY_HAPTIC = "haptic"
        private const val KEY_KEYBOARD = "open_keyboard"
    }
}
