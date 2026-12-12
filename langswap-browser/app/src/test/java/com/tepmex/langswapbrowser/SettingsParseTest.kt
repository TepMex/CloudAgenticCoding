package com.tepmex.langswapbrowser

import com.tepmex.langswapbrowser.data.LexiconDatabase
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SettingsParseTest {
    @Test
    fun defaultModeIsStrict3() {
        val settings = LexiconDatabase.parseSettings(
            """
            {
              "schema_version": "2.0",
              "alias_map": {"понять": "понимать"},
              "window": 4,
              "token_regex": "[а-яё]+",
              "token_case_insensitive": true,
              "lowercase": true,
              "replace_yo_with_e": true,
              "query_prefix": "query: ",
              "default_mode": "strict_3",
              "policies": {
                "plain": {"score": null, "margin": 0.015, "negative_margin": 0.02, "selection_mode": "target_met"}
              },
              "modes": {
                "strict_3": {"formats": ["plain", "marked", "window"], "min_votes": 3, "no_accepted_dissent": true}
              }
            }
            """.trimIndent(),
        )
        assertEquals("strict_3", settings.defaultMode)
        assertEquals(listOf("plain", "marked", "window"), settings.modes["strict_3"]?.formats)
        assertEquals(3, settings.modes["strict_3"]?.minVotes)
        assertEquals("понимать", settings.aliasMap["понять"])
        assertTrue(settings.policies["plain"]?.score == null)
        assertEquals(0.015f, settings.policies["plain"]!!.margin, 0.0001f)
    }
}
