package com.tepmex.langswapbrowser

import com.tepmex.langswapbrowser.nlp.XlmTokenizer
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import java.io.File

class TokenizerTest {
    private lateinit var tokenizer: XlmTokenizer

    @Before
    fun load() {
        val file = File("src/main/assets/tokenizer.json")
        assumeTrue(file.exists())
        tokenizer = XlmTokenizer.load(file)
    }

    @Test
    fun encodesRussianQueryLikeXlmRoberta() {
        assertEquals(
            listOf(0, 41, 1294, 12, 12786, 60529, 551, 57317, 29, 17641, 84, 143600, 5, 2),
            tokenizer.encodeIds("query: Она положила ключ на стол у двери."),
        )
    }

    @Test
    fun encodesMarkedTarget() {
        assertEquals(
            listOf(0, 41, 1294, 12, 12786, 60529, 551, 378, 100279, 82124, 268, 57317, 378, 64, 100279, 82124, 268, 29, 17641, 84, 143600, 5, 2),
            tokenizer.encodeIds("query: Она положила  [ЦЕЛЬ] ключ [/ЦЕЛЬ]  на стол у двери."),
        )
    }

    @Test
    fun normalizesCompatibilityCharacters() {
        assertEquals(
            listOf(0, 41, 1294, 12, 47457, 15930, 2),
            tokenizer.encodeIds("query: ＡＢＣ　тест"),
        )
    }

    @Test
    fun padsAndTruncatesTo128() {
        val encoded = tokenizer.encode("query: Она положила ключ на стол у двери.")
        assertEquals(128, encoded.ids.size)
        assertEquals(128, encoded.mask.size)
        assertEquals(1, encoded.mask[0])
        assertEquals(0, encoded.mask.last())
    }
}
