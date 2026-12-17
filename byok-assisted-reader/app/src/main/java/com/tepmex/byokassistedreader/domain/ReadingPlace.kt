package com.tepmex.byokassistedreader.domain

/**
 * Where the reader is in one EPUB.
 * The place is the first sentence of the current page, so a later layout
 * with a different column count still opens on that sentence.
 */
object ReadingPlace {
    const val ANCHOR = 80

    fun anchorOf(sentence: String): String {
        var count = 0
        var i = 0
        while (i < sentence.length && count < ANCHOR) {
            i += Character.charCount(sentence.codePointAt(i))
            count++
        }
        return sentence.substring(0, i)
    }
}

/** First sentence of [pageIndex], counted through [pages] in order. */
fun sentenceIndexOnPage(pages: List<List<Sentence>>, pageIndex: Int): Int {
    if (pages.isEmpty()) return 0
    val page = pageIndex.coerceIn(0, pages.lastIndex)
    var seen = 0
    for (i in 0 until page) seen += pages[i].size
    return seen
}

/** Page whose sentence range contains [sentenceIndex]. The last page holds a cursor past the end. */
fun pageForSentence(pages: List<List<Sentence>>, sentenceIndex: Int): Int {
    if (pages.isEmpty()) return 0
    var seen = 0
    for ((i, page) in pages.withIndex()) {
        val next = seen + page.size
        if (sentenceIndex < next) return i
        seen = next
    }
    return pages.lastIndex
}

/**
 * Sentence to reopen.
 * The stored index wins when that sentence still begins with [anchor].
 * Otherwise the first sentence that begins with the anchor is used.
 * An empty anchor, or an anchor that is no longer in the book, keeps the index.
 */
fun resolveSentence(sentences: List<Sentence>, index: Int, anchor: String): Int {
    if (sentences.isEmpty()) return 0
    val fallback = index.coerceIn(0, sentences.lastIndex)
    val key = anchor.take(ReadingPlace.ANCHOR)
    if (key.isEmpty()) return fallback
    if (sentences[fallback].text.startsWith(key)) return fallback
    val found = sentences.indexOfFirst { it.text.startsWith(key) }
    return if (found >= 0) found else fallback
}
