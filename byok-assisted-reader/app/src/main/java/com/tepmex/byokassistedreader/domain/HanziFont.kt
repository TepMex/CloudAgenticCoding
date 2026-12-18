package com.tepmex.byokassistedreader.domain

/**
 * One face reported by the device. [fileName] is the font file, not a full path.
 * [locales] is a language-tag list such as `zh-Hans`. [weight] is 400 for regular.
 */
data class HanziFontCandidate(
    val fileName: String,
    val locales: String,
    val weight: Int,
    val italic: Boolean,
)

/**
 * How suitable a face is for reading simplified Chinese.
 * Below zero means the face is not a CJK text face.
 * A regular simplified serif outranks a simplified sans, which outranks other CJK faces.
 */
fun hanziFontScore(font: HanziFontCandidate): Int {
    if (font.italic) return -1
    val name = font.fileName.lowercase()
    val locales = font.locales.lowercase()
    if (!isCjkFace(name, locales)) return -1
    val weight = if (font.weight <= 0) 400 else font.weight
    val weightPenalty = (kotlin.math.abs(weight - 400) / 10).coerceAtMost(80)
    return regionScore(name, locales) + faceScore(name) + (80 - weightPenalty)
}

/** Highest score. Null when the device has no CJK text face in the list. */
fun pickBestHanziFont(candidates: List<HanziFontCandidate>): HanziFontCandidate? =
    candidates.filter { hanziFontScore(it) >= 0 }.maxWithOrNull(hanziFontOrder)

private val hanziFontOrder =
    compareBy<HanziFontCandidate> { hanziFontScore(it) }
        .thenBy { it.fileName.contains("serif", ignoreCase = true) }
        .thenByDescending { it.fileName }

private fun isCjkFace(name: String, locales: String): Boolean {
    if (locales.split(',', ' ').any { tag ->
            val t = tag.trim()
            t.startsWith("zh") || t.startsWith("ja") || t.startsWith("ko") || t.contains("cjk")
        }
    ) {
        return true
    }
    return cjkFile.containsMatchIn(name)
}

private val cjkFile = Regex(
    "cjk|sourcehan|droidsansfallback|droidfallback|" +
        "songti|simsun|stsong|stheiti|kaiti|stkaiti|simkai|simhei|simfang|fangsong|" +
        "mingliu|pmingliu|misans|harmonyos|opposans|" +
        "notosanssc|notoserifsc",
)

private fun regionScore(name: String, locales: String): Int = when {
    isSimplified(name, locales) -> 400
    isTraditional(name, locales) -> 160
    locales.contains("ja") -> 80
    locales.contains("ko") -> 60
    locales.contains("zh") || name.contains("cjk") || name.contains("sourcehan") -> 220
    else -> 100
}

private fun isSimplified(name: String, locales: String): Boolean {
    if (locales.contains("zh-hans") || locales.contains("zh-cn") || locales.contains("zh-sg")) return true
    return name.contains("hans") || name.contains("simplified") ||
        name.contains("cjksc") || name.contains("serifsc") || name.contains("sanssc") ||
        name.contains("sourcehanserifsc") || name.contains("sourcehansanssc") ||
        scToken.containsMatchIn(name)
}

private fun isTraditional(name: String, locales: String): Boolean {
    if (locales.contains("zh-hant") || locales.contains("zh-tw") || locales.contains("zh-hk")) return true
    return name.contains("hant") || name.contains("cjktc") || name.contains("seriftc") || name.contains("sanstc")
}

private val scToken = Regex("(?:^|[^a-z])sc(?:[^a-z]|$)")

private fun faceScore(name: String): Int = when {
    name.contains("droidsansfallback") || name.contains("droidfallback") -> 40
    name.contains("sourcehanserif") || name.contains("notoserif") ||
        (name.contains("serif") && name.contains("cjk")) -> 500
    name.contains("serif") || name.contains("song") || name.contains("ming") || name.contains("simsun") -> 420
    name.contains("kai") -> 380
    name.contains("sourcehansans") || name.contains("sans") -> 280
    else -> 120
}
