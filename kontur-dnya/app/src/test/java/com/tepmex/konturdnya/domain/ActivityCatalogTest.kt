package com.tepmex.konturdnya.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ActivityCatalogTest {
    @Test
    fun resolveReusesCanonicalSpellingAndCreatesNewNames() {
        val catalog = listOf("Завтрак", "Работа")
        assertEquals(ActivityCommit.Clear, ActivityCatalog.resolve("   ", catalog))
        assertEquals(
            ActivityCommit.Keep("Завтрак", created = false),
            ActivityCatalog.resolve("  завтрак  ", catalog),
        )
        assertEquals(
            ActivityCommit.Keep("Прогулка", created = true),
            ActivityCatalog.resolve("Прогулка", catalog),
        )
        assertEquals(ActivityCommit.TooLong, ActivityCatalog.resolve("а".repeat(81), catalog))
        assertEquals("а б", NameRules.normalize("  а   б \n"))
    }

    @Test
    fun suggestionsPreferPrefixThenRecentOrder() {
        val catalog = listOf("Работа", "Прогулка", "Уборка", "Завтрак")
        assertEquals(listOf("Работа", "Прогулка"), ActivityCatalog.suggestions("", catalog, limit = 2))
        assertEquals(listOf("Работа", "Завтрак"), ActivityCatalog.suggestions("ра", catalog))
        assertEquals(listOf("Уборка"), ActivityCatalog.suggestions("уб", catalog))
        assertTrue(ActivityCatalog.suggestions("нет", catalog).isEmpty())
    }
}
