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
        assertEquals(
            listOf(PinyinRuby.Pairing("明", "míng"), PinyinRuby.Pairing("白", "bai")),
            PinyinRuby.align("明白", "míngbai"),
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
    fun keepsWholeReadingAboveASingleCharacter() {
        assertEquals(
            listOf(PinyinRuby.Pairing("会", "yàoshi")),
            PinyinRuby.align("会", "yàoshi"),
        )
    }

    @Test
    fun returnsNullWhenSyllablesCannotMatchCharacters() {
        assertNull(PinyinRuby.align("钥匙", "xyz"))
        assertNull(PinyinRuby.align("", "huì"))
        assertNull(PinyinRuby.align("会", " "))
    }

    @Test
    fun alignsEverySampleLexeme() {
        val samples = listOf(
            "钥匙" to "yàoshi",
            "关键" to "guānjiàn",
            "知道" to "zhīdao",
            "认识" to "rènshi",
            "了解" to "liǎojiě",
            "懂" to "dǒng",
            "明白" to "míngbai",
            "会" to "huì",
            "能" to "néng",
            "可以" to "kěyǐ",
            "开" to "kāi",
            "开始" to "kāishǐ",
            "看" to "kàn",
            "看见" to "kànjiàn",
            "读" to "dú",
            "问题" to "wèntí",
            "题" to "tí",
            "花" to "huā",
            "以前" to "yǐqián",
            "本来" to "běnlái",
            "原来" to "yuánlái",
            "只好" to "zhǐhǎo",
            "不得不" to "bù dé bù",
            "靠" to "kào",
            "堆" to "duī",
            "群" to "qún",
            "意思" to "yìsi",
            "意义" to "yìyì",
            "银行" to "yínháng",
        )
        for ((expression, pinyin) in samples) {
            val aligned = PinyinRuby.align(expression, pinyin)
            assertEquals("$expression $pinyin", expression.length, aligned?.size)
        }
    }
}
