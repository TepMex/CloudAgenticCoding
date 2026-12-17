package com.tepmex.reka.domain

import org.junit.Assert.assertEquals
import org.junit.Test

class RuHyphenTest {
    @Test
    fun splitsDemoLabelsOnSyllables() {
        assertParts("Безопасность", "Бе", "зо", "пас", "ность")
        assertParts("Близость", "Бли", "зость")
        assertParts("Удовольствие", "Удо", "воль", "ствие")
        assertParts("Любознательность", "Лю", "боз", "на", "тель", "ность")
        assertParts("Здоровье", "Здо", "ровье")
        assertParts("Китайский", "Ки", "тай", "ский")
        assertParts("Направления", "На", "пра", "вления")
        assertParts("Активности", "Ак", "тив", "ности")
        assertParts("Свобода", "Сво", "бода")
        assertParts("Работа", "Ра", "бота")
        assertParts("Движение", "Дви", "жение")
        assertParts("финансы", "фи", "нансы")
        assertParts("проекты", "про", "екты")
        assertParts("команда", "ко", "манда")
    }

    @Test
    fun leavesShortWordsAndExistingHyphensAlone() {
        assertEquals("Семья", RuHyphen.mark("Семья"))
        assertEquals("Отдых", RuHyphen.mark("Отдых"))
        assertEquals("Карта", RuHyphen.mark("Карта"))
        assertEquals("Ретро", RuHyphen.mark("Ретро"))
        assertEquals("что-то", RuHyphen.mark("что-то"))
        assertEquals("Anki", RuHyphen.mark("Anki"))
        assertEquals("Reverend", RuHyphen.mark("Reverend"))
    }

    @Test
    fun keepsSeparatorsAndCamelCase() {
        assertEquals("Дом и фи${RuHyphen.SHY}нансы", RuHyphen.mark("Дом и финансы"))
        assertEquals("Свои про${RuHyphen.SHY}екты", RuHyphen.mark("Свои проекты"))
        assertEquals("Hanzi${RuHyphen.SHY}Garden", RuHyphen.mark("HanziGarden"))
        assertEquals("Anki · Reverend", RuHyphen.mark("Anki · Reverend"))
    }

    @Test
    fun markingTwiceDoesNotStackSoftHyphens() {
        val once = RuHyphen.mark("Любознательность · HanziGarden")
        assertEquals(once, RuHyphen.mark(once))
        assertEquals("Любознательность · HanziGarden", once.replace(RuHyphen.SHY.toString(), ""))
    }

    private fun assertParts(word: String, vararg parts: String) {
        assertEquals(parts.toList(), RuHyphen.mark(word).split(RuHyphen.SHY))
    }
}
