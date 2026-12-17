package com.tepmex.konturdnya.domain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ValueNamesTest {
    @Test
    fun rejectsBlankLongAndDuplicateNames() {
        val existing = listOf("Здоровье")
        assertEquals(ValueNameCheck.Blank, ValueNames.validate("  ", existing))
        assertEquals(ValueNameCheck.TooLong, ValueNames.validate("ц".repeat(41), existing))
        assertEquals(ValueNameCheck.Duplicate, ValueNames.validate("здоровье", existing))
        assertEquals(ValueNameCheck.Ok("Семья"), ValueNames.validate("  Семья ", existing))
    }
}
