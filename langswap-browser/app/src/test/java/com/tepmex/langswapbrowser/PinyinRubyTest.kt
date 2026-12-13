package com.tepmex.langswapbrowser

import com.tepmex.langswapbrowser.ui.PinyinRuby
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PinyinRubyTest {
    @Test
    fun alignsConcatenatedPinyinWithCharacters() {
        assertEquals(
            listOf(PinyinRuby.Pairing("钥", "yào"), PinyinRuby.Pairing("匙", "shi")),
            PinyinRuby.align("钥匙", "yàoshi"),
        )
        assertEquals(
            listOf(PinyinRuby.Pairing("任", "rèn"), PinyinRuby.Pairing("务", "wu")),
            PinyinRuby.align("任务", "rènwu"),
        )
        assertEquals(
            listOf(PinyinRuby.Pairing("关", "guān"), PinyinRuby.Pairing("键", "jiàn")),
            PinyinRuby.align("关键", "guānjiàn"),
        )
        assertEquals(
            listOf(PinyinRuby.Pairing("了", "liǎo"), PinyinRuby.Pairing("解", "jiě")),
            PinyinRuby.align("了解", "liǎojiě"),
        )
        assertEquals(
            listOf(PinyinRuby.Pairing("知", "zhī"), PinyinRuby.Pairing("道", "dao")),
            PinyinRuby.align("知道", "zhīdao"),
        )
    }

    @Test
    fun keepsAlreadySeparatedSyllables() {
        assertEquals(
            listOf(
                PinyinRuby.Pairing("不", "bù"),
                PinyinRuby.Pairing("得", "dé"),
                PinyinRuby.Pairing("不", "bù"),
            ),
            PinyinRuby.align("不得不", "bù dé bù"),
        )
    }

    @Test
    fun splitsApostropheSyllables() {
        assertEquals(
            listOf(PinyinRuby.Pairing("西", "xī"), PinyinRuby.Pairing("安", "ān")),
            PinyinRuby.align("西安", "xī'ān"),
        )
    }

    @Test
    fun alignsSingleCharacter() {
        assertEquals(
            listOf(PinyinRuby.Pairing("会", "huì")),
            PinyinRuby.align("会", "huì"),
        )
    }

    @Test
    fun returnsNullWhenSyllablesCannotMatchCharacters() {
        assertNull(PinyinRuby.align("会", "yàoshi"))
        assertNull(PinyinRuby.align("", "huì"))
        assertNull(PinyinRuby.align("会", " "))
    }
}
