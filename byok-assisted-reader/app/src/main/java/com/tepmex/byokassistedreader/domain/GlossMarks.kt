package com.tepmex.byokassistedreader.domain

/**
 * Characters that sit between `(=` and `)`.
 * Whitespace is ignored: it may appear inside the opening mark, before `)`,
 * and inside the marked text, and it is not colored. Fullwidth
 * `（＝` and `）` are the same marks. An opening mark without `)` colors nothing.
 */
fun glossMarkStarts(text: String): Set<Int> {
    val marks = LinkedHashSet<Int>()
    var i = 0
    while (i < text.length) {
        val content = glossContentStart(text, i) ?: break
        val close = glossClose(text, content) ?: break
        var j = content
        while (j < close) {
            val cp = text.codePointAt(j)
            if (!isGlossSpace(cp)) marks.add(j)
            j += Character.charCount(cp)
        }
        i = close + Character.charCount(text.codePointAt(close))
    }
    return marks
}

private fun glossContentStart(text: String, from: Int): Int? {
    var i = from
    while (i < text.length) {
        val cp = text.codePointAt(i)
        val next = i + Character.charCount(cp)
        if (isGlossOpen(cp)) {
            var j = next
            while (j < text.length && isGlossSpace(text.codePointAt(j))) {
                j += Character.charCount(text.codePointAt(j))
            }
            if (j < text.length && isGlossEquals(text.codePointAt(j))) {
                return j + Character.charCount(text.codePointAt(j))
            }
        }
        i = next
    }
    return null
}

private fun glossClose(text: String, from: Int): Int? {
    var i = from
    while (i < text.length) {
        val cp = text.codePointAt(i)
        if (isGlossClose(cp)) return i
        i += Character.charCount(cp)
    }
    return null
}

private fun isGlossOpen(cp: Int): Boolean = cp == '('.code || cp == '（'.code

private fun isGlossClose(cp: Int): Boolean = cp == ')'.code || cp == '）'.code

private fun isGlossEquals(cp: Int): Boolean = cp == '='.code || cp == '＝'.code

private fun isGlossSpace(cp: Int): Boolean =
    cp == ' '.code || cp == '\t'.code || cp == '\n'.code || cp == '\r'.code ||
        cp == '\u00A0'.code || Character.isWhitespace(cp)
