package com.tepmex.reka.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val RiverLight = lightColorScheme(
    primary = Color(0xFF176650),
    onPrimary = Color(0xFFE6F8CD),
    primaryContainer = Color(0xFFD7EFE4),
    onPrimaryContainer = Color(0xFF0E3D30),
    secondary = Color(0xFF3D6B5A),
    onSecondary = Color(0xFFF3FBF6),
    background = Color(0xFFF6F3EC),
    onBackground = Color(0xFF1C2824),
    surface = Color(0xFFFFFCF7),
    onSurface = Color(0xFF1C2824),
    surfaceVariant = Color(0xFFE7EFE8),
    onSurfaceVariant = Color(0xFF52665B),
    outline = Color(0xFFD5DDD6),
    error = Color(0xFF9C3B32),
    onError = Color(0xFFFFF7F5),
)

private val RiverDark = darkColorScheme(
    primary = Color(0xFF8FCBB4),
    onPrimary = Color(0xFF08352A),
    primaryContainer = Color(0xFF176650),
    onPrimaryContainer = Color(0xFFE6F8CD),
    secondary = Color(0xFFB7D2C6),
    onSecondary = Color(0xFF143028),
    background = Color(0xFF101816),
    onBackground = Color(0xFFE6F0EA),
    surface = Color(0xFF18211E),
    onSurface = Color(0xFFE6F0EA),
    surfaceVariant = Color(0xFF2A3833),
    onSurfaceVariant = Color(0xFFB7C6BD),
    outline = Color(0xFF3A4A44),
    error = Color(0xFFFFB4AB),
    onError = Color(0xFF690005),
)

@Composable
fun RekaTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) RiverDark else RiverLight,
        content = content,
    )
}
