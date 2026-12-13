package com.tepmex.langswapbrowser.ui

/**
 * Splits dictionary pinyin into syllables and aligns them with characters for ruby text.
 */
object PinyinRuby {
    data class Pairing(val glyph: String, val reading: String)

    private val initials = listOf(
        "zh", "ch", "sh",
        "b", "p", "m", "f", "d", "t", "n", "l", "g", "k", "h",
        "j", "q", "x", "r", "z", "c", "s", "y", "w",
    )

    private val finals = listOf(
        "iang", "iong", "uang", "ueng",
        "ang", "eng", "ong", "ian", "iao", "uai", "uan",
        "van",
        "ai", "ei", "ao", "ou", "an", "en", "er", "ia", "ie", "iu", "in", "ing",
        "ua", "uo", "ui", "un", "ue", "ve", "vn",
        "a", "o", "e", "i", "u", "v", "n", "m", "ng",
    )

    fun align(expression: String, pinyin: String): List<Pairing>? {
        val glyphs = glyphs(expression).filter { it.isNotBlank() }
        if (glyphs.isEmpty()) return null
        val reading = pinyin.trim()
        if (reading.isEmpty()) return null

        val tokens = tokenize(reading)
        val syllables = when {
            tokens.size == glyphs.size -> tokens
            tokens.size == 1 -> segmentExact(tokens[0], glyphs.size)
            else -> {
                val pieces = tokens.flatMap { token ->
                    segmentGreedy(token) ?: listOf(token)
                }
                pieces.takeIf { it.size == glyphs.size }
                    ?: segmentExact(tokens.joinToString(""), glyphs.size)
            }
        } ?: return null

        if (syllables.size != glyphs.size) return null
        return glyphs.zip(syllables) { glyph, syllable -> Pairing(glyph, syllable) }
    }

    internal fun tokenize(pinyin: String): List<String> {
        return pinyin
            .replace('’', '\'')
            .replace('\'', ' ')
            .replace('·', ' ')
            .replace('-', ' ')
            .split(Regex("\\s+"))
            .map { it.trim() }
            .filter { it.isNotEmpty() }
    }

    internal fun segmentExact(token: String, targetCount: Int): List<String>? {
        if (targetCount <= 0 || token.isBlank()) return null
        val source = IndexedPinyin(token)
        if (source.length == 0) return null
        val found = mutableListOf<String>()
        return if (searchExact(source, 0, targetCount, found)) found.toList() else null
    }

    private fun searchExact(
        source: IndexedPinyin,
        index: Int,
        remaining: Int,
        found: MutableList<String>,
    ): Boolean {
        if (remaining == 0) return index == source.length
        if (index >= source.length) return false
        for (option in syllablesAt(source, index)) {
            found += source.originalSlice(index, option)
            if (searchExact(source, option, remaining - 1, found)) return true
            found.removeAt(found.lastIndex)
        }
        return false
    }

    private fun segmentGreedy(token: String): List<String>? {
        val source = IndexedPinyin(token)
        if (source.length == 0) return null
        val pieces = mutableListOf<String>()
        var index = 0
        while (index < source.length) {
            val option = syllablesAt(source, index).firstOrNull() ?: return null
            pieces += source.originalSlice(index, option)
            index = option
        }
        return pieces.takeIf { it.isNotEmpty() }
    }

    private fun syllablesAt(source: IndexedPinyin, start: Int): List<Int> {
        val matches = mutableListOf<Int>()
        val initial = initials.firstOrNull { source.matches(start, it) }
        val afterInitial = if (initial != null) start + initial.length else start
        for (final in finals) {
            if (!source.matches(afterInitial, final)) continue
            var end = afterInitial + final.length
            end = source.consumeToneDigits(end)
            if (canAttachErhua(source, end)) {
                end += 1
                end = source.consumeToneDigits(end)
            }
            matches += end
        }
        return matches.distinct().sortedByDescending { it - start }
    }

    private fun canAttachErhua(source: IndexedPinyin, end: Int): Boolean {
        if (end >= source.length || source.normalized[end] != 'r') return false
        val next = end + 1
        if (next >= source.length) return true
        val following = source.normalized[next]
        if (following.isDigit()) return true
        return following !in "aeiouv"
    }

    private fun glyphs(expression: String): List<String> {
        val out = mutableListOf<String>()
        var index = 0
        while (index < expression.length) {
            val codePoint = expression.codePointAt(index)
            out += String(Character.toChars(codePoint))
            index += Character.charCount(codePoint)
        }
        return out
    }

    private class IndexedPinyin(original: String) {
        private val originalChars: List<Char> = original.toList()
        val normalized: String
        private val originalIndex: IntArray

        init {
            val mapped = StringBuilder()
            val indexes = mutableListOf<Int>()
            originalChars.forEachIndexed { index, char ->
                val folded = fold(char) ?: return@forEachIndexed
                mapped.append(folded)
                indexes += index
            }
            normalized = mapped.toString()
            originalIndex = indexes.toIntArray()
        }

        val length: Int get() = normalized.length

        fun matches(start: Int, piece: String): Boolean {
            if (start + piece.length > normalized.length) return false
            return normalized.regionMatches(start, piece, 0, piece.length)
        }

        fun consumeToneDigits(end: Int): Int {
            var cursor = end
            while (cursor < normalized.length && normalized[cursor].isDigit()) cursor++
            return cursor
        }

        fun originalSlice(start: Int, end: Int): String {
            if (start >= end || start >= originalIndex.size) return ""
            val from = originalIndex[start]
            val to = if (end >= originalIndex.size) originalChars.size else originalIndex[end]
            return originalChars.subList(from, to).joinToString("").trim()
        }
    }

    private fun fold(char: Char): Char? {
        val lower = char.lowercaseChar()
        return when (lower) {
            'ā', 'á', 'ǎ', 'à', 'a' -> 'a'
            'ē', 'é', 'ě', 'è', 'e' -> 'e'
            'ī', 'í', 'ǐ', 'ì', 'i' -> 'i'
            'ō', 'ó', 'ǒ', 'ò', 'o' -> 'o'
            'ū', 'ú', 'ǔ', 'ù', 'u' -> 'u'
            'ǖ', 'ǘ', 'ǚ', 'ǜ', 'ü' -> 'v'
            'ń', 'ň', 'ǹ' -> 'n'
            'ḿ' -> 'm'
            in 'a'..'z' -> lower
            in '0'..'9' -> lower
            else -> null
        }
    }
}
