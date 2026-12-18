package com.tepmex.byokassistedreader.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.tepmex.byokassistedreader.domain.ReferenceKind
import com.tepmex.byokassistedreader.domain.StpvoRole

private val Ink = Color(0xFF1C1915)
private val Paper = Color(0xFFF6F1E7)
private val Night = Color(0xFF141311)

/** Passage background: the system paper, light or dark. */
fun pageBackground(dark: Boolean): Color = if (dark) Night else Paper

/** Unknown-word glossary. Cooler than the page, distinct from chengyu. */
fun dictionaryBackground(dark: Boolean): Color =
    if (dark) Color(0xFF243844) else Color(0xFFD5E6F0)

/** Chengyu block. Warmer than the page and the dictionary. */
fun chengyuBackground(dark: Boolean): Color =
    if (dark) Color(0xFF3A2E1C) else Color(0xFFF4D7B0)

/** Names, places, and terms window. Distinct from the page, both glossaries, and the three tints. */
fun referenceWindowBackground(dark: Boolean): Color =
    if (dark) Color(0xFF3D3358) else Color(0xFFDCCEF0)

/** Russian interlinear. Yellow-green, distinct from the page and the other windows. */
fun literalBackground(dark: Boolean): Color =
    if (dark) Color(0xFF2A3320) else Color(0xFFE4EDC4)

/** Russian retelling. Coral, distinct from chengyu, names, and the interlinear. */
fun retellingBackground(dark: Boolean): Color =
    if (dark) Color(0xFF4A2E28) else Color(0xFFF3C7B8)

/** Ink for characters between `(=` and `)`. */
fun glossInk(dark: Boolean): Color =
    if (dark) Color(0xFF8EE6DC) else Color(0xFF0E5E58)

/** Wash behind those characters when no structure or reference tint covers the cell. */
fun glossWash(dark: Boolean): Color =
    if (dark) Color(0xFF1A4A46) else Color(0xFFC6EBE4)

/** Floating windows are only slightly transparent, so the text behind them stays visible. */
internal const val OverlayAlpha = 0.86f

/** Reference-layer shade for names, places, or terms. Distinct from the page and both glossaries. */
fun referenceColor(kind: ReferenceKind, dark: Boolean): Color = when (kind) {
    ReferenceKind.NAME -> if (dark) Color(0xFF4C2A34) else Color(0xFFF8D0DC)
    ReferenceKind.PLACE -> if (dark) Color(0xFF1B3D36) else Color(0xFFCDE8DF)
    ReferenceKind.TERM -> if (dark) Color(0xFF332848) else Color(0xFFE3D6F5)
}

private val LightColors = lightColorScheme(
    primary = Color(0xFF1B3A4B),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFD5E3EA),
    onPrimaryContainer = Color(0xFF0E2430),
    background = pageBackground(dark = false),
    onBackground = Ink,
    surface = Color(0xFFFFFBF5),
    onSurface = Ink,
    surfaceVariant = Color(0xFFE7E0D4),
    onSurfaceVariant = Color(0xFF5C564C),
    outline = Color(0xFFC9BBA8),
    error = Color(0xFF8C3A32),
)

private val DarkColors = darkColorScheme(
    primary = Color(0xFF9EC9D6),
    onPrimary = Color(0xFF08303A),
    primaryContainer = Color(0xFF1B3A4B),
    onPrimaryContainer = Color(0xFFD5E3EA),
    background = pageBackground(dark = true),
    onBackground = Color(0xFFF3EDE3),
    surface = Color(0xFF1C1B19),
    onSurface = Color(0xFFF3EDE3),
    surfaceVariant = Color(0xFF2A2825),
    onSurfaceVariant = Color(0xFFD0C6B8),
    outline = Color(0xFF5C564C),
)

private val AppTypography = Typography(
    bodyLarge = TextStyle(fontFamily = FontFamily.SansSerif, fontSize = 18.sp, lineHeight = 26.sp),
    titleLarge = TextStyle(fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.SemiBold, fontSize = 22.sp),
    labelLarge = TextStyle(fontFamily = FontFamily.SansSerif, fontWeight = FontWeight.Medium, fontSize = 14.sp),
)

@Composable
fun ReaderTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (isSystemInDarkTheme()) DarkColors else LightColors,
        typography = AppTypography,
        content = content,
    )
}

fun roleColor(role: StpvoRole, dark: Boolean): Color = when (role) {
    StpvoRole.SUBJECT -> if (dark) Color(0xFF3D5F8A) else Color(0xFFBBD4F5)
    StpvoRole.TIME -> if (dark) Color(0xFF7A5A20) else Color(0xFFF6D7A2)
    StpvoRole.PLACE -> if (dark) Color(0xFF2E5C3A) else Color(0xFFC8E6C9)
    StpvoRole.VERB -> if (dark) Color(0xFF7A3030) else Color(0xFFF5C2C0)
    StpvoRole.OBJECT -> if (dark) Color(0xFF5C3D78) else Color(0xFFE4D0F5)
}
