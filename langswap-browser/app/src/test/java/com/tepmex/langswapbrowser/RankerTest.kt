package com.tepmex.langswapbrowser

import com.tepmex.langswapbrowser.nlp.FormatDecision
import com.tepmex.langswapbrowser.nlp.Policy
import com.tepmex.langswapbrowser.nlp.Ranker
import com.tepmex.langswapbrowser.nlp.ScoredLabel
import com.tepmex.langswapbrowser.nlp.Vectors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RankerTest {
    private val plain = Policy(score = null, margin = 0.015f, negativeMargin = 0.02f)

    @Test
    fun ranksNegativeLabelsBeforeKnowledgeGate() {
        val ranked = Ranker.rank(
            listOf(
                ScoredLabel("钥匙", 0.80f, false, 1, 1),
                ScoredLabel("钥匙", 0.84f, false, 1, 1),
                ScoredLabel("!key_spring", 0.70f, true, null, 50),
                ScoredLabel("关键", 0.60f, false, 2, 2),
            ),
        )
        assertEquals(listOf("钥匙", "!key_spring", "关键"), ranked.map { it.label })
        assertEquals(0.84f, ranked.first().score)
    }

    @Test
    fun rejectsWhenNegativeLabelIsTooClose() {
        val decision = Ranker.decide(
            listOf(
                ScoredLabel("钥匙", 0.82f, false, 1, 1),
                ScoredLabel("关键", 0.70f, false, 2, 2),
                ScoredLabel("!key_spring", 0.81f, true, null, 50),
            ),
            plain,
        )
        assertFalse(decision.accepted)
        assertTrue(decision.ranked.any { it.reject })
    }

    @Test
    fun acceptsClearPositiveWinner() {
        val decision = Ranker.decide(
            listOf(
                ScoredLabel("钥匙", 0.90f, false, 1, 1),
                ScoredLabel("关键", 0.70f, false, 2, 2),
                ScoredLabel("!key_spring", 0.60f, true, null, 50),
            ),
            plain,
        )
        assertTrue(decision.accepted)
        assertEquals("钥匙", decision.label)
    }

    @Test
    fun strictCascadeStopsWhenPlainRejects() {
        val seen = mutableListOf<String>()
        val result = Ranker.cascade(listOf("plain", "marked", "window"), 3, true) { format ->
            seen += format
            FormatDecision(false, null, null, null, 0f, emptyList())
        }
        assertFalse(result.accepted)
        assertEquals(listOf("plain"), seen)
    }

    @Test
    fun strictCascadeStopsWhenMarkedDisagrees() {
        val seen = mutableListOf<String>()
        val result = Ranker.cascade(listOf("plain", "marked", "window"), 3, true) { format ->
            seen += format
            when (format) {
                "plain" -> FormatDecision(true, "钥匙", 1, 1, 0.9f, emptyList())
                else -> FormatDecision(true, "关键", 2, 2, 0.8f, emptyList())
            }
        }
        assertFalse(result.accepted)
        assertEquals(listOf("plain", "marked"), seen)
    }

    @Test
    fun strictCascadeRequiresAllThreeVotes() {
        val seen = mutableListOf<String>()
        val result = Ranker.cascade(listOf("plain", "marked", "window"), 3, true) { format ->
            seen += format
            if (format == "window") {
                FormatDecision(false, null, null, null, 0f, emptyList())
            } else {
                FormatDecision(true, "钥匙", 1, 1, 0.9f, emptyList())
            }
        }
        assertFalse(result.accepted)
        assertEquals(listOf("plain", "marked", "window"), seen)
    }

    @Test
    fun knowledgeGateRunsAfterDecisionAndDoesNotFallback() {
        assertTrue(Ranker.knowledgeAllows(1, setOf(1, 2)))
        assertFalse(Ranker.knowledgeAllows(9, setOf(1, 2)))
        assertFalse(Ranker.knowledgeAllows(null, setOf(1)))
    }

    @Test
    fun decodeLittleEndianFloat32() {
        val values = floatArrayOf(0.5f, -1.25f, 2f)
        val bytes = ByteArray(values.size * 4)
        val buffer = java.nio.ByteBuffer.wrap(bytes).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        values.forEach { buffer.putFloat(it) }
        val decoded = Vectors.decode(bytes, 3)
        assertEquals(0.5f, decoded[0])
        assertEquals(-1.25f, decoded[1])
        assertEquals(2f, decoded[2])
    }

    @Test
    fun tieBreakUsesLabelAscending() {
        val ranked = Ranker.rank(
            listOf(
                ScoredLabel("能", 0.8f, false, 9, 15),
                ScoredLabel("会", 0.8f, false, 8, 14),
            ),
        )
        assertEquals("会", ranked.first().label)
    }
}
