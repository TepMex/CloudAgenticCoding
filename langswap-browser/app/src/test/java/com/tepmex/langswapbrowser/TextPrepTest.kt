package com.tepmex.langswapbrowser

import com.tepmex.langswapbrowser.nlp.TextPrep
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class TextPrepTest {
    private val pattern = Regex("[а-яё]+", RegexOption.IGNORE_CASE)

    @Test
    fun windowDropsTrailingPunctuationWhenRightSideReachesWindow() {
        val sentence = "Она положила ключ на стол у двери."
        val tokens = TextPrep.tokenize(sentence, pattern)
        val key = tokens.first { it.surface.equals("ключ", ignoreCase = true) }
        val window = TextPrep.windowMarked(sentence, key.start, key.end, 4, pattern)
        assertEquals("Она положила  [ЦЕЛЬ] ключ [/ЦЕЛЬ]  на стол у двери", window)
    }

    @Test
    fun windowKeepsSentenceEdgeWhenFewerThanWindowTokens() {
        val sentence = "Я потерял ключ от квартиры."
        val tokens = TextPrep.tokenize(sentence, pattern)
        val key = tokens.first { it.surface.equals("ключ", ignoreCase = true) }
        val window = TextPrep.windowMarked(sentence, key.start, key.end, 4, pattern)
        assertEquals("Я потерял  [ЦЕЛЬ] ключ [/ЦЕЛЬ]  от квартиры.", window)
    }

    @Test
    fun windowCropsLeftContextToLastWindowTokens() {
        val sentence = "Вода в ручье начинается там, где из земли выходит ключ."
        val tokens = TextPrep.tokenize(sentence, pattern)
        val key = tokens.last { it.surface.equals("ключ", ignoreCase = true) }
        val window = TextPrep.windowMarked(sentence, key.start, key.end, 4, pattern)
        assertEquals("где из земли выходит  [ЦЕЛЬ] ключ [/ЦЕЛЬ] .", window)
    }

    @Test
    fun windowCropsRightContextAndKeepsInnerPunctuation() {
        val sentence = "Ключевой вопрос заключается в том, как найти время."
        val tokens = TextPrep.tokenize(sentence, pattern)
        val key = tokens.first()
        val window = TextPrep.windowMarked(sentence, key.start, key.end, 4, pattern)
        assertEquals(" [ЦЕЛЬ] Ключевой [/ЦЕЛЬ]  вопрос заключается в том", window)
    }

    @Test
    fun markedFormatKeepsOriginalCaseAndSpaces() {
        val sentence = "Он открыл окно, чтобы проветрить комнату."
        val tokens = TextPrep.tokenize(sentence, pattern)
        val verb = tokens.first { it.surface.equals("открыл", ignoreCase = true) }
        assertEquals(
            "Он  [ЦЕЛЬ] открыл [/ЦЕЛЬ]  окно, чтобы проветрить комнату.",
            TextPrep.marked(sentence, verb.start, verb.end),
        )
    }

    @Test
    fun splitSentencesKeepsTerminalPunctuation() {
        val parts = TextPrep.splitSentences("Первое предложение. Второе предложение!")
        assertEquals(listOf("Первое предложение.", "Второе предложение!"), parts)
    }

    @Test
    fun tokenizeFindsUppercaseRussianWords() {
        val tokens = TextPrep.tokenize("Ключ лежит здесь.", pattern)
        assertTrue(tokens.any { it.surface == "Ключ" })
    }
}
