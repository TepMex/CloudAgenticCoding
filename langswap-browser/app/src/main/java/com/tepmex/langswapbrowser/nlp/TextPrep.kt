package com.tepmex.langswapbrowser.nlp

data class TextToken(
    val surface: String,
    val start: Int,
    val end: Int,
    val utf16Start: Int,
    val utf16End: Int,
)

object TextPrep {
    fun normalizeLemma(value: String, lowercase: Boolean, replaceYo: Boolean): String {
        var text = value
        if (lowercase) text = text.lowercase()
        if (replaceYo) text = text.replace('ё', 'е').replace('Ё', 'Е')
        return text
    }

    fun codePoints(text: String): IntArray {
        return text.codePoints().toArray()
    }

    fun fromCodePoints(points: IntArray, start: Int, end: Int): String {
        val slice = points.copyOfRange(start.coerceAtLeast(0), end.coerceAtMost(points.size))
        return String(slice, 0, slice.size)
    }

    fun utf16Index(text: String, codePointIndex: Int): Int {
        if (codePointIndex <= 0) return 0
        val count = text.codePointCount(0, text.length)
        if (codePointIndex >= count) return text.length
        return text.offsetByCodePoints(0, codePointIndex)
    }

    fun tokenize(sentence: String, pattern: Regex): List<TextToken> {
        val points = codePoints(sentence)
        val tokens = mutableListOf<TextToken>()
        var index = 0
        while (index < points.size) {
            val ch = String(intArrayOf(points[index]), 0, 1)
            if (pattern.matches(ch) || isTokenChar(points[index], pattern)) {
                val start = index
                index++
                while (index < points.size && isTokenChar(points[index], pattern)) {
                    index++
                }
                val surface = fromCodePoints(points, start, index)
                tokens += TextToken(
                    surface = surface,
                    start = start,
                    end = index,
                    utf16Start = utf16Index(sentence, start),
                    utf16End = utf16Index(sentence, index),
                )
            } else {
                index++
            }
        }
        return tokens
    }

    private fun isTokenChar(codePoint: Int, pattern: Regex): Boolean {
        val ch = String(intArrayOf(codePoint), 0, 1)
        return pattern.containsMatchIn(ch) && pattern.matches(ch)
    }

    fun splitSentences(block: String): List<String> {
        val parts = mutableListOf<String>()
        val current = StringBuilder()
        var i = 0
        while (i < block.length) {
            val ch = block[i]
            current.append(ch)
            if (ch == '.' || ch == '!' || ch == '?' || ch == '…' || ch == '\n') {
                val piece = current.toString().trim()
                if (piece.isNotEmpty()) parts += piece
                current.clear()
            }
            i++
        }
        val tail = current.toString().trim()
        if (tail.isNotEmpty()) parts += tail
        return parts
    }

    fun marked(sentence: String, start: Int, end: Int): String {
        val points = codePoints(sentence)
        return fromCodePoints(points, 0, start) +
            " [ЦЕЛЬ] " +
            fromCodePoints(points, start, end) +
            " [/ЦЕЛЬ] " +
            fromCodePoints(points, end, points.size)
    }

    fun windowMarked(sentence: String, start: Int, end: Int, window: Int, pattern: Regex): String {
        val tokens = tokenize(sentence, pattern)
        val left = tokens.filter { it.end <= start }
        val right = tokens.filter { it.start >= end }
        val points = codePoints(sentence)
        val cropStart = if (left.size >= window) left[left.size - window].start else 0
        val cropEnd = if (right.size >= window) right[window - 1].end else points.size
        val cropped = fromCodePoints(points, cropStart, cropEnd)
        return marked(cropped, start - cropStart, end - cropStart)
    }

    fun formatQuery(
        format: String,
        sentence: String,
        start: Int,
        end: Int,
        alias: String,
        window: Int,
        pattern: Regex,
    ): String {
        return when (format) {
            "legacy" -> "Целевое слово: $alias. Контекст: $sentence"
            "plain" -> sentence
            "marked" -> marked(sentence, start, end)
            "window" -> windowMarked(sentence, start, end, window, pattern)
            else -> sentence
        }
    }
}
