package com.tepmex.byokassistedreader.ui

import android.graphics.Typeface
import android.graphics.fonts.Font
import android.graphics.fonts.FontStyle
import android.graphics.fonts.SystemFonts
import com.tepmex.byokassistedreader.domain.HanziFontCandidate
import com.tepmex.byokassistedreader.domain.hanziFontScore

/**
 * The CJK face the reading grid uses.
 * Picks the highest-ranked installed face and falls back to the system serif.
 */
object DeviceHanziTypeface {
    @Volatile
    private var cached: Typeface? = null

    fun load(): Typeface {
        cached?.let { return it }
        return synchronized(this) {
            cached ?: pick().also { cached = it }
        }
    }

    private fun pick(): Typeface {
        val ranked = SystemFonts.getAvailableFonts()
            .mapNotNull { font ->
                val file = font.file ?: return@mapNotNull null
                val candidate = HanziFontCandidate(
                    fileName = file.name,
                    locales = font.localeList?.toLanguageTags().orEmpty(),
                    weight = font.style?.weight ?: 400,
                    italic = (font.style?.slant ?: FontStyle.FONT_SLANT_UPRIGHT) != FontStyle.FONT_SLANT_UPRIGHT,
                )
                if (hanziFontScore(candidate) < 0) null else font to candidate
            }
            .sortedWith(
                compareByDescending<Pair<Font, HanziFontCandidate>> { hanziFontScore(it.second) }
                    .thenByDescending { it.second.fileName.contains("serif", ignoreCase = true) }
                    .thenBy { it.second.fileName }
                    .thenBy { it.first.ttcIndex },
            )
        for ((font, _) in ranked) {
            build(font)?.let { return it }
        }
        return Typeface.create(Typeface.SERIF, Typeface.NORMAL)
    }

    private fun build(font: Font): Typeface? {
        val file = font.file ?: return null
        val weight = font.style?.weight?.takeIf { it in 1..1000 } ?: 400
        return try {
            Typeface.Builder(file)
                .setTtcIndex(font.ttcIndex)
                .setWeight(weight)
                .setItalic(false)
                .build()
        } catch (_: Exception) {
            try {
                Typeface.Builder(file).setTtcIndex(font.ttcIndex).build()
            } catch (_: Exception) {
                null
            }
        }
    }
}
