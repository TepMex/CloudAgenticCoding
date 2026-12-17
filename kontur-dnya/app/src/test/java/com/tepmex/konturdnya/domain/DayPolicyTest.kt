package com.tepmex.konturdnya.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DayPolicyTest {
    @Test
    fun onlyLatestIsoDateIsEditable() {
        val dates = listOf("2026-12-09", "2026-12-10", "2026-12-17")
        assertEquals("2026-12-17", DayPolicy.latest(dates))
        assertTrue(DayPolicy.isEditable("2026-12-17", dates))
        assertFalse(DayPolicy.isEditable("2026-12-09", dates))
        assertFalse(DayPolicy.isEditable("2026-12-17", emptyList()))
    }
}
